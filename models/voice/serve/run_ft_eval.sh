#!/usr/bin/env bash
# Phase 1B fine-tuned voice eval on the VPS: the fine-tuned Q4 with its runtime prompt on the
# baseline cases and on the held-out cases, and the base model with the persona prompt on the
# held-out cases for comparison. One llama-server at a time. Run inside tmux.
# Usage: run_ft_eval.sh
set -euo pipefail

BASE="$HOME/voice"
LLAMA="$BASE/llama.cpp/build/bin/llama-server"
PORT=8090
RES="$BASE/results"
cd "$BASE/repo"
mkdir -p "$RES"

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

# name quant prompt cases out
run() {
  local name=$1 q=$2 prompt=$3 cases=$4 out=$5
  local gguf="$BASE/models/$name/$name-$q.gguf"
  log "serve $name $q ($prompt, $(basename "$cases"))"
  # --cache-ram 0: the default 8 GB prompt cache breaks the 5 GB memory limit
  "$LLAMA" -m "$gguf" --port "$PORT" --host 127.0.0.1 -t 4 -c 2048 -np 1 --jinja --cache-ram 0 \
    > "$BASE/logs/server-$name-$q-$prompt.log" 2>&1 &
  local pid=$!
  for _ in $(seq 1 120); do
    curl -sf "http://127.0.0.1:$PORT/health" > /dev/null && break
    sleep 1
  done
  if ../.venv/bin/python -m models.voice.eval.baseline --url "http://127.0.0.1:$PORT" \
      --model "$name" --quant "$q" --prompt "$prompt" --cases "$cases" --out "$out"; then
    log "done, peak rss $(grep VmHWM /proc/$pid/status | awk '{print $2}') KB"
  else
    log "FAILED $name $q $prompt"
  fi
  kill "$pid"; wait "$pid" 2>/dev/null || true
}

rm -f "$RES/ft-baseline.jsonl" "$RES/ft-heldout.jsonl"
run Qwen3-0.6B-GI-v1 Q4_K_M finetuned models/voice/eval/baseline_cases.yaml "$RES/ft-baseline.jsonl"
run Qwen3-0.6B-GI-v1 Q4_K_M finetuned models/voice/eval/heldout_cases.yaml "$RES/ft-heldout.jsonl"
run Qwen3-0.6B Q4_K_M persona models/voice/eval/heldout_cases.yaml "$RES/ft-heldout.jsonl"
log "ALL DONE"
