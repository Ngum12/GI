#!/usr/bin/env bash
# Phase 1B CPU baseline setup on the VPS (no sudo). Builds llama.cpp at a pinned tag, then
# downloads each shortlisted model from Hugging Face, converts it to GGUF f16 and quantizes it to
# Q4_K_M and Q8_0. Run inside tmux; every step logs. Usage: vps_setup.sh [model_id ...]
set -euo pipefail

LLAMA_TAG="${LLAMA_TAG:-b13085}"
BASE="$HOME/voice"
VENV="$BASE/.venv"
LLAMA="$BASE/llama.cpp"
MODELS="$BASE/models"
DEFAULT_MODELS=(Qwen/Qwen3-0.6B Qwen/Qwen3-1.7B ibm-granite/granite-4.0-1b croissantllm/CroissantLLMChat-v0.1)

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

if [ ! -x "$LLAMA/build/bin/llama-server" ]; then
  log "build llama.cpp $LLAMA_TAG"
  rm -rf "$LLAMA"
  git clone --depth 1 --branch "$LLAMA_TAG" https://github.com/ggml-org/llama.cpp "$LLAMA"
  cmake -S "$LLAMA" -B "$LLAMA/build" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DLLAMA_CURL=OFF
  cmake --build "$LLAMA/build" -j 4 --target llama-server llama-quantize llama-bench llama-cli
fi

if ! "$VENV/bin/python" -c "import gguf, torch, transformers, huggingface_hub" 2>/dev/null; then
  log "install conversion requirements (CPU torch)"
  "$VENV/bin/pip" install -q --extra-index-url https://download.pytorch.org/whl/cpu \
    -r "$LLAMA/requirements/requirements-convert_hf_to_gguf.txt" huggingface_hub
fi

mkdir -p "$MODELS"
for repo in "${@:-${DEFAULT_MODELS[@]}}"; do
  name="${repo##*/}"
  dir="$MODELS/$name"
  if [ -f "$dir/$name-Q4_K_M.gguf" ] && [ -f "$dir/$name-Q8_0.gguf" ]; then
    log "skip $repo (done)"; continue
  fi
  log "download $repo"
  "$VENV/bin/hf" download "$repo" --local-dir "$dir/hf" \
    --include "*.json" "*.safetensors" "tokenizer*" "*.model" "*.txt" "*.jinja" "LICENSE*"
  log "convert $repo to f16"
  "$VENV/bin/python" "$LLAMA/convert_hf_to_gguf.py" "$dir/hf" --outtype f16 --outfile "$dir/$name-f16.gguf"
  for q in Q4_K_M Q8_0; do
    log "quantize $name $q"
    "$LLAMA/build/bin/llama-quantize" "$dir/$name-f16.gguf" "$dir/$name-$q.gguf" "$q" > "$dir/quantize-$q.log" 2>&1
  done
  rm -f "$dir/$name-f16.gguf"
  (cd "$dir" && sha256sum ./*.gguf > SHA256SUMS)
  log "done $repo"
done
log "ALL DONE"
