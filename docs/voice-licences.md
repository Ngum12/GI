# Voice licences

## Sound voice: text to speech (playground)

Pip's sound voice (text to speech) in the playground. This is not the GI's own voice model, which writes what the GI says. The sound voice only reads that text aloud. It runs on the team member's own computer. Only text goes in; no audio is recorded or sent.

| Component | Use | Licence | Credit / source |
|---|---|---|---|
| Kokoro-82M (model weights, voice packs) | Speech synthesis | Apache-2.0 | hexgrad, https://huggingface.co/hexgrad/Kokoro-82M |
| Kokoro-82M ONNX export, timestamped (`onnx/model.onnx`, `voices/*.bin`) | Fallback /tts backend: the same weights converted to ONNX, with phoneme durations | Apache-2.0 | onnx-community, https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX-timestamped |
| `onnxruntime` (Python package) | Runs the ONNX model on the CPU | MIT | Microsoft, https://github.com/microsoft/onnxruntime |
| `kokoro` (Python package) | Text to phonemes and chunking for both backends; runs the PyTorch model (the main backend) | Apache-2.0 | https://github.com/hexgrad/kokoro |
| English voices `af_sky`, `am_eric`, `af_aoede`, `af_alloy` | Base voices of the English settings | Apache-2.0 (part of Kokoro-82M) | hexgrad |
| French voice `ff_siwis` | Base voice of the French settings | CC BY 4.0 | Trained on the SIWIS French Speech Synthesis Database (Honnet, Lazaridis, Garner and Yamagishi, Idiap Research Institute, 2017). Credit SIWIS wherever Pip's French voice is heard or shipped. |
| `misaki` | English text to phonemes | MIT | hexgrad |
| spaCy `en_core_web_sm` | Used by misaki | MIT | Explosion |
| espeak-ng (bundled by `espeakng-loader`) | French text to phonemes | GPL-3.0 | https://github.com/espeak-ng/espeak-ng |
| `phonemizer` (fork) | Calls espeak-ng | GPL-3.0 | https://github.com/bootphon/phonemizer |

### Notes

- espeak-ng and phonemizer are GPL-3.0. Server use (running them on our own machines or servers, as the playground does) is OK. Review before shipping them inside an app we distribute: check how they are linked and distributed, or produce the French phonemes another way.
- The ONNX backend is called through `onnxruntime` directly; the `kokoro-onnx` package is not used.
- CC BY 4.0 requires attribution: show the SIWIS credit in the app's credits or about page when the French voice is used.
- Pitch raises (+2 and +3 semitones) and speed changes are made by our own resampling. They do not change the licences above.

## Piper voices (candidates, not switched on, 2026-12-12)

Our own runner, `gi_engine/playground/piper_synth.py`, runs Piper voice files with `onnxruntime`. It uses no code from the Piper package (piper-tts 1.3 and later, "piper1-gpl", is GPL-3.0). It is not switched on: Kokoro stays Pip's sound voice until a voice is chosen.

Each voice's dataset licence was checked on 2026-12-12 from its MODEL_CARD in huggingface.co/rhasspy/piper-voices. The repo's own licence field (MIT) covers the repo, not the recordings. This is an engineering record, not legal advice.

### English medium voices with a clearly documented permissive dataset licence

| Voice | Speakers | Dataset licence | Dataset source | Trained from |
|---|---|---|---|---|
| en_US-hifi_tts_92 | 1 (female, Hi-Fi TTS reader 92) | CC BY 4.0 | https://www.openslr.org/109/ (NVIDIA Hi-Fi Multi-Speaker English TTS) | scratch |
| en_US-kathleen | 1 | CC0 | https://github.com/OHF-Voice/voice-datasets | hifi_tts_92 |
| en_US-kristin | 1 (female) | public domain (LibriVox) | https://librivox.org, https://brycebeattie.com/files/tts/ | scratch |
| en_GB-cori | 1 (female, LibriVox reader) | CC BY 4.0 | https://www.openslr.org/109/ | hifi_tts_92 |
| en_GB-alba | 1 | CC BY 4.0 | https://datashare.ed.ac.uk/handle/10283/3270 | hifi_tts_92 |
| en_GB-aru | 12 | CC BY 4.0 | https://www.liverpool.ac.uk/architecture/research/acoustics-research-unit/speech-corpus/ | hifi_tts_92 |
| en_GB-vctk | 109 | CC BY 4.0 | https://datashare.ed.ac.uk/handle/10283/3443 | hifi_tts_92 |
| en_GB-northern_english_male | 1 | CC BY-SA 4.0 | http://www.openslr.org/83/ | rdh (nl_BE, CC0) |
| en_US-joe, en_US-mike | 1 each | CC0 | https://github.com/OHF-Voice/voice-datasets | rdh (nl_BE, CC0) |
| en_US-john, en_US-norman | 1 each | public domain (LibriVox) | https://librivox.org | john: kristin; norman: scratch |
| en_US-ljspeech | 1 | public domain | https://keithito.com/LJ-Speech-Dataset/ | scratch |
| en_US-bryce | 1 | public domain (the author's own voice) | https://brycebeattie.com/files/tts/ | an unreleased voice: base not documented |

Permissive dataset, but trained from a restricted base: en_US-libritts_r (CC BY 4.0, 904 speakers) and en_US-reza_ibrahim (CC0) were fine-tuned from en_US-lessac, whose dataset is under the Blizzard 2013 licence. Not candidates until that lineage is cleared. en_US-sam is Apache-2.0, which is permissive, but it is outside the licences asked for (public domain, CC0, CC BY, CC BY-SA).

Not permissive or not clear: en_US-amy and en_US-kusal ("See URL"; amy's source repo has no amy), en_GB-jenny_dioco ("See URL"), en_GB-alan (all rights reserved), en_US-lessac (Blizzard licence), en_US-arctic (11 of its 18 speakers have no licence statement), and en_GB-semaine, en_US-hfc_female, en_US-hfc_male, en_US-l2arctic and en_US-ryan (non-commercial).

### French

| Voice | Speakers | Dataset licence | Dataset source |
|---|---|---|---|
| fr_FR-siwis | 1 | CC BY 4.0 | SIWIS French Speech Synthesis Database (Idiap) |
| fr_FR-upmc | 2 (0 Jessica, 1 Pierre) | CC BY-SA 4.0 | UPMC (see the voice's MODEL_CARD) |

### Listening files

The files are in design/tts-compare/ (not committed): `<lang>-<sentence>-ours-<voice>.wav` for sentences 03, 05, 08 and 09. The English voices are hifi_tts_92, kathleen, kristin and cori. The French voices are upmc speaker 0 (Jessica), upmc speaker 1 (Pierre) and siwis. All were made with our runner.

### espeak-ng

Piper voices take espeak-ng IPA phonemes. Our runner calls espeak-ng through `phonemizer` and `espeakng-loader`, the same GPL-3.0 components Kokoro's French already uses (table above).

- Using them in the pilot, on our own devices and servers, is fine.
- Before we ship them inside an app we distribute, they need a legal review. That review covers how espeak-ng is linked and distributed, or whether to produce phonemes another way.

### Phoneme timings

A Piper voice computes each phoneme's length but returns only audio. `piper_synth.with_durations` copies the voice's graph once, offline, and adds those lengths as a second output named `durations`. It needs the `onnx` package (Apache-2.0); running the voice does not. The voice file itself is unchanged in licence.

## Serving our voice model (playground)

| Component | Use | Licence | Credit / source |
|---|---|---|---|
| llama.cpp (`llama-server`, CPU build) | Runs GI-voice-v1.3 on the team member's computer (docs/voice-serving.md) | MIT | ggml-org, https://github.com/ggml-org/llama.cpp |
| Qwen3-0.6B (base of GI-voice-v1.3) | Our fine-tuned voice model | Apache-2.0 | Qwen team, Alibaba Cloud (see the base model record below) |

## Voice model corpus (phase 1B)

Checked 2026-12-08 from the Hugging Face dataset cards, the generator repos and the providers' current terms. This is an engineering record, not legal advice.

### Training data rule (team decision, 2026-12-08)

No output from proprietary APIs (OpenAI, Anthropic, Mistral API or any other hosted model) in any training data, whatever licence the dataset itself carries. Allowed sources: public domain, permissive open licences, and output of open-weight models whose licence allows training on it, run by us.

### Status

| Source | Language | Dataset licence | Generator | Decision |
|---|---|---|---|---|
| SimpleStories/SimpleStories | EN | MIT | OpenAI gpt-4o-mini-2024-07-18 (Batch API) | Excluded: proprietary API output |
| MaxLSB/LeCarnet (dataset) | FR | ODC-By 1.0 | Mistral-Large-Instruct-2411 via the Mistral API | Excluded: proprietary API output |
| MaxLSB/le-carnet (code, prompts, vocabulary lists) | FR | MIT | n/a | Allowed: may be reused for our own generation, keeping the MIT notice |
| Mistral-Small-24B-Instruct-2501 (self-hosted) | EN, FR | Apache 2.0 | n/a | Allowed as generator for our own corpus (planned, not run) |

### SimpleStories (English): excluded

- Card: https://huggingface.co/datasets/SimpleStories/SimpleStories. Licence field `mit`. Train 2,115,696, test 21,371.
- Every story is gpt-4o-mini output (the `model` column has one value, `gpt-4o-mini-2024-07-18`). OpenAI's terms say: "Use Output to develop models that compete with OpenAI." The dataset's MIT licence cannot lift that.

### LeCarnet (French): excluded

- Card: https://huggingface.co/datasets/MaxLSB/LeCarnet. Licence field `odc-by`. Train 2,006,397, validation 20,542, test 50.
- The card says the stories were "synthetically generated by Mistral-Large-Instruct-2411". The repo's generation script (src/data/mistral.py) calls the hosted Mistral API (`mistralai` SDK, `client.chat.complete`, default model `mistral-large-2411`, `MISTRAL_API_KEY`). The Makefile default is the same. There is no self-hosted generation path, and Mistral-Small-24B appears nowhere in it.
- The dataset's commit history was squashed into one commit on 2026-08-10, so earlier card versions cannot be checked.
- The code repo https://github.com/MaxLSB/le-carnet is MIT, "Copyright (c) 2025 Maxence Lasbordes". Its prompts and vocabulary lists can be reused, with the MIT notice kept in our copy.

### Base models for the words layer (checked 2026-12-08, from model cards)

| Model | Licence | Commercial use, fine-tune, redistribution | Notes |
|---|---|---|---|
| Qwen/Qwen3-0.6B, Qwen/Qwen3-1.7B | Apache-2.0 (Qwen3-1.7B LICENSE file verified) | Allowed | Keep the licence and notices; mark modified files |
| Qwen/Qwen2.5-0.5B-Instruct, Qwen2.5-1.5B-Instruct | Apache-2.0 (card) | Allowed | Qwen2.5 3B and larger are under other licences: excluded unless checked |
| ibm-granite/granite-4.0-1b, granite-4.0-h-1b | Apache-2.0 (card) | Allowed | |
| utter-project/EuroLLM-1.7B-Instruct | Apache-2.0 (card) | Allowed | Gated on Hugging Face (accept and share contact info) |
| croissantllm/CroissantLLMChat-v0.1 | MIT (card) | Allowed | Keep copyright and MIT notice |
| HuggingFaceTB/SmolLM2-360M-Instruct, SmolLM3-3B | Apache-2.0 (card) | Allowed | SmolLM2 is English only |

Excluded by licence: Gemma (Gemma terms), Llama (community licence), Qwen research-licence models. Fine-tune data follows the training data rule above.

### Recording

Every source and decision goes into models/voice/data/manifest.yaml when the corpus pipeline is built.

## Child app assets (/app, 2026-12-11)

| Asset | Source | Licence | Kept at |
|---|---|---|---|
| Nunito (variable TTF), the app's type | Google Fonts, github.com/googlefonts/nunito | SIL Open Font License 1.1 | gi_engine/playground/static/app/fonts/ (Nunito.ttf, OFL.txt) |
| Icons (duotone: mic, keyboard, garden, animals and others), combined into one sprite | Phosphor Icons, github.com/phosphor-icons/core | MIT | gi_engine/playground/static/app/icons/ (icons.svg, LICENSE-phosphor.txt) |
| Speech to text engine (trial) | whisper.cpp b5907, github.com/ggml-org/whisper.cpp | MIT | outside the repo, ../whisper.cpp-b5907/ |
| Speech to text model (trial) | OpenAI Whisper base, ggml conversion from huggingface.co/ggerganov/whisper.cpp | MIT | models/stt/ggml-base.bin (git-ignored) |

Pip, the desk scene, topic cards and plant stages are our own art (design/pip-real), served as for /companion.
