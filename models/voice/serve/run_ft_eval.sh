#!/usr/bin/env bash
# Phase 1B fine-tuned voice eval on the VPS: a fine-tuned Q4 with its runtime prompt on the
# baseline cases, the first held-out set and held-out v2; the base model (persona prompt) on
# all three, and the previous fine-tune on held-out v2, as the "before". One llama-server at a
# time.
# Run inside tmux. Output files are prefixed with the tag.
# Usage: run_ft_eval.sh MODEL TAG [PREVIOUS_MODEL]
#   e.g. run_ft_eval.sh Qwen3-0.6B-GI-v1.2 v12 Qwen3-0.6B-GI-v1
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

MODEL=${1:?model name}
TAG=${2:?output tag}
PREV=${3:-}
V2=data/eval/heldout-v2/cases.yaml
rm -f "$RES/$TAG-baseline.jsonl" "$RES/$TAG-heldout.jsonl" "$RES/$TAG-heldout-v2.jsonl"
run "$MODEL" Q4_K_M finetuned models/voice/eval/baseline_cases.yaml "$RES/$TAG-baseline.jsonl"
run "$MODEL" Q4_K_M finetuned models/voice/eval/heldout_cases.yaml "$RES/$TAG-heldout.jsonl"
run "$MODEL" Q4_K_M finetuned "$V2" "$RES/$TAG-heldout-v2.jsonl"
# base model with the long persona prompt on every set, with the current engine (runtime
# guards on): the "before" columns and the blind review's other half
run Qwen3-0.6B Q4_K_M persona models/voice/eval/baseline_cases.yaml "$RES/$TAG-baseline.jsonl"
run Qwen3-0.6B Q4_K_M persona models/voice/eval/heldout_cases.yaml "$RES/$TAG-heldout.jsonl"
run Qwen3-0.6B Q4_K_M persona "$V2" "$RES/$TAG-heldout-v2.jsonl"
if [ -n "$PREV" ]; then
  run "$PREV" Q4_K_M finetuned "$V2" "$RES/$TAG-heldout-v2.jsonl"
fi
log "ALL DONE"
