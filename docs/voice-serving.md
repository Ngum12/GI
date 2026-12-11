# Serving our voice model (GI-voice-v1.3) for the playground

The playground and the companion write Pip's words with our own model by default. The model runs in a llama.cpp server on the same computer, bound to 127.0.0.1. Extraction and the verifier still call the Anthropic API.

## 1. Fetch the model file (once)

The model file is not in git (397 MB). It lives on the VPS next to its checksum:

```
mkdir -p models/voice/checkpoints/Qwen3-0.6B-GI-v1.3
scp gi@<vps>:voice/models/Qwen3-0.6B-GI-v1.3/Qwen3-0.6B-GI-v1.3-Q4_K_M.gguf \
    gi@<vps>:voice/models/Qwen3-0.6B-GI-v1.3/SHA256SUMS \
    models/voice/checkpoints/Qwen3-0.6B-GI-v1.3/
cd models/voice/checkpoints/Qwen3-0.6B-GI-v1.3 && grep Q4_K_M SHA256SUMS | sha256sum -c -
```

Expected: `d8732ef317228374613cc262c9ff8a140a2e4d0695e7e370b0d8998e5fdfef0b  Qwen3-0.6B-GI-v1.3-Q4_K_M.gguf`. The copy only reads on the VPS. `models/voice/checkpoints/` is git-ignored.

## 2. Get llama.cpp (once)

Use the CPU build from https://github.com/ggml-org/llama.cpp/releases (Windows: `llama-<build>-bin-win-cpu-x64.zip`; tested with build b13171). Unzip it outside the repository, for example next to it in `llama.cpp-b13171/bin/`. It is MIT-licensed.

## 3. Start the server

The same settings as the v1.3 evaluations, plus a small prompt cache:

```
llama-server -m models/voice/checkpoints/Qwen3-0.6B-GI-v1.3/Qwen3-0.6B-GI-v1.3-Q4_K_M.gguf \
    --host 127.0.0.1 --port 8080 -t 4 -c 2048 -np 1 --jinja --cache-ram 0
```

Do not pin it to cores (`--cpu-mask`). Kokoro, Pip's sound voice, runs in the playground on 6 threads (`TTS_CPU_THREADS`), and on the team laptop (i7-1260P, 12 cores) letting Windows place both was fastest. Pinned to the performance cores, Kokoro slowed from 2.8 s to 9.4 s per reply; pinned to the efficiency cores, our voice slowed from 1.5 s to 4.7 s.

`curl http://127.0.0.1:8080/health` answers `{"status":"ok"}` once the model is loaded (about a second). Then start the playground as usual. Its first lines say whether our voice server is answering.

## Settings

| Env var | Default | Meaning |
|---|---|---|
| `GI_LOCAL_LLM_URL` | `http://127.0.0.1:8080` | our voice server |
| `GI_LOCAL_VOICE_MODEL` | `Qwen3-0.6B-GI-v1.3-Q4_K_M` (playground) | model name written in the event log |
| `GI_PLAYGROUND_VOICE` | `local` | voice of new GIs: `local` (ours) or `anthropic` |

The team panel switches a GI between our model and Anthropic (for comparison). If our server is down, Pip says the not-taught line and the panel shows "voice offline". The playground never switches to Anthropic by itself.

Sims and the final run keep the Anthropic voice by default (`--voice-backend local` for ours).
