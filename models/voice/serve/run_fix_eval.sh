#!/usr/bin/env bash
# Rerun of one fine-tuned Q4 with the current engine (the v1.2-review fixes on) on every set:
# the baseline cases, the first held-out set, held-out v2 (seen), held-out v3 (the clean
# score) and the fresh closing lines. No retraining, no other model. One llama-server.
# Run inside tmux. Output files are prefixed with the tag.
# Usage: run_fix_eval.sh MODEL TAG [SET...]   (SET: baseline, heldout, heldout-v2, heldout-v3,
#   heldout-v4,
#   closing-fresh, closing-fresh-2; default all)   e.g. run_fix_eval.sh Qwen3-0.6B-GI-v1.2 v12fix
set -euo pipefail

BASE="$HOME/voice"
LLAMA="$BASE/llama.cpp/build/bin/llama-server"
PORT=8090
RES="$BASE/results"
cd "$BASE/repo"
mkdir -p "$RES"

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

MODEL=${1:?model name}
TAG=${2:?output tag}
shift 2
ONLY=" $* "
GGUF="$BASE/models/$MODEL/$MODEL-Q4_K_M.gguf"

log "serve $MODEL Q4_K_M (finetuned)"
# --cache-ram 0: the default 8 GB prompt cache breaks the 5 GB memory limit
"$LLAMA" -m "$GGUF" --port "$PORT" --host 127.0.0.1 -t 4 -c 2048 -np 1 --jinja --cache-ram 0 \
  > "$BASE/logs/server-$MODEL-Q4_K_M-$TAG.log" 2>&1 &
PID=$!
trap 'kill "$PID" 2>/dev/null || true' EXIT
for _ in $(seq 1 120); do
  curl -sf "http://127.0.0.1:$PORT/health" > /dev/null && break
  sleep 1
done

for pair in \
  baseline:models/voice/eval/baseline_cases.yaml \
  heldout:models/voice/eval/heldout_cases.yaml \
  heldout-v2:data/eval/heldout-v2/cases.yaml \
  heldout-v3:data/eval/heldout-v3/cases.yaml \
  heldout-v4:data/eval/heldout-v4/cases.yaml \
  closing-fresh:data/eval/closing-fresh/cases.yaml \
  closing-fresh-2:data/eval/closing-fresh-2/cases.yaml; do
  name=${pair%%:*}
  cases=${pair#*:}
  if [ "$ONLY" != "  " ] && [[ "$ONLY" != *" $name "* ]]; then
    continue
  fi
  out="$RES/$TAG-$name.jsonl"
  rm -f "$out"
  log "cases $name"
  if ../.venv/bin/python -m models.voice.eval.baseline --url "http://127.0.0.1:$PORT" \
      --model "$MODEL" --quant Q4_K_M --prompt finetuned --cases "$cases" --out "$out"; then
    log "done $name, peak rss $(grep VmHWM /proc/$PID/status | awk '{print $2}') KB"
  else
    log "FAILED $name"
  fi
done
log "ALL DONE"
