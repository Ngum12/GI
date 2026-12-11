#!/usr/bin/env bash
# Phase 1B CPU baseline on the VPS: for each converted model and quant, start llama-server,
# run the baseline cases through the local voice path, stop the server. Run inside tmux.
# Usage: run_baseline.sh [model_dir_name ...]   (default: every model with both GGUF files)
set -euo pipefail

BASE="$HOME/voice"
LLAMA="$BASE/llama.cpp/build/bin/llama-server"
PORT=8090
OUT="$BASE/results/baseline.jsonl"
cd "$BASE/repo"

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

names=("$@")
if [ ${#names[@]} -eq 0 ]; then
  for d in "$BASE"/models/*/; do names+=("$(basename "$d")"); done
fi

mkdir -p "$(dirname "$OUT")"
for name in "${names[@]}"; do
  for q in Q4_K_M Q8_0; do
    gguf="$BASE/models/$name/$name-$q.gguf"
    [ -f "$gguf" ] || { log "missing $gguf, skip"; continue; }
    if grep -q "\"model\": \"$name\", \"quant\": \"$q\", \"n\"" "$OUT" 2>/dev/null; then
      log "skip $name $q (done)"; continue
    fi
    log "serve $name $q"
    "$LLAMA" -m "$gguf" --port "$PORT" --host 127.0.0.1 -t 4 -c 2048 -np 1 --jinja \
      > "$BASE/logs/server-$name-$q.log" 2>&1 &
    pid=$!
    for _ in $(seq 1 120); do
      curl -sf "http://127.0.0.1:$PORT/health" > /dev/null && break
      sleep 1
    done
    log "rss before: $(ps -o rss= -p $pid) KB"
    if ../.venv/bin/python -m models.voice.eval.baseline --url "http://127.0.0.1:$PORT" \
        --model "$name" --quant "$q" --out "$OUT"; then
      log "done $name $q, peak rss $(grep VmHWM /proc/$pid/status | awk '{print $2}') KB"
    else
      log "FAILED $name $q"
    fi
    kill "$pid"; wait "$pid" 2>/dev/null || true
  done
done
log "ALL DONE"
