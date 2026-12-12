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

`python -m gi_engine.playground` now starts it (and the listening server) itself: each one only if nothing answers at its address yet, waiting until `/health` answers, with its output sent nowhere. It starts a server again if one it started stops, and stops the ones it started when the playground stops. `--no-servers` skips this (for servers started by hand, as below). Paths: `GI_LLAMA_SERVER`, `GI_WHISPER_SERVER`, or the defaults in `gi_engine/playground/config.py`. Grown-ups see both servers' state in the child app's grown-up area, and a small dot on its button when one a child needs is not answering.

Before it serves, the playground warms up: it builds the API client (nothing is sent) and sends our voice model one hidden request (shown in the console, never in a GI's log). The first turn's extraction call took 14 s when the client was first built inside it, while Kokoro warmed up beside it.

By hand:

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

## Listening: speech to text (English only, per child with consent)

whisper.cpp's `whisper-server` with the multilingual base model, on our server only. Audio is held in memory for one transcription, never written to disk, never sent anywhere else; only the text is kept. The app's client (`gi_engine/playground/listen.py`) refuses any address that is not loopback.

1. Model (once): `models/stt/ggml-base.bin` from huggingface.co/ggerganov/whisper.cpp (147,951,465 bytes, sha256 60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe; git-ignored).
2. whisper.cpp b5907 CPU build (`whisper-bin-x64.zip`, sha256 ecca07b2…db582b), unpacked outside the repo at `../whisper.cpp-b5907/bin/Release/`.
3. The playground starts it (see above). By hand, from that folder:

```
whisper-server.exe -m <repo>/models/stt/ggml-base.bin --host 127.0.0.1 --port 8081 -t 4 --public <an empty folder>
```

No `--convert`: the server then reads 16 kHz mono 16-bit WAV only and writes no temporary files. `GI_STT_URL` (default `http://127.0.0.1:8081`) points the client at it.

Measuring: record the sentences in `models/stt/eval/sentences.yaml` into a folder (`models/stt/eval/recordings/` is git-ignored), then `python -m models.stt.eval.measure FOLDER --name NAME`. Results (text and timings only) go to `models/stt/eval/results/`.
