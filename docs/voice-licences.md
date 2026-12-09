# Voice licences

Pip's sound voice (text to speech) in the playground. This is not the GI's own voice model, which writes what the GI says. The sound voice only reads that text aloud. It runs on the team member's own computer. Only text goes in; no audio is recorded or sent.

| Component | Use | Licence | Credit / source |
|---|---|---|---|
| Kokoro-82M (model weights, voice packs) | Speech synthesis | Apache-2.0 | hexgrad, https://huggingface.co/hexgrad/Kokoro-82M |
| Kokoro-82M ONNX export, timestamped (`onnx/model.onnx`, `voices/*.bin`) | Main /tts backend: the same weights converted to ONNX, with phoneme durations | Apache-2.0 | onnx-community, https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX-timestamped |
| `onnxruntime` (Python package) | Runs the ONNX model on the CPU | MIT | Microsoft, https://github.com/microsoft/onnxruntime |
| `kokoro` (Python package) | Text to phonemes and chunking for both backends; runs the PyTorch model (the fallback backend) | Apache-2.0 | https://github.com/hexgrad/kokoro |
| English voices `af_sky`, `am_eric`, `af_aoede`, `af_alloy` | Base voices of the English settings | Apache-2.0 (part of Kokoro-82M) | hexgrad |
| French voice `ff_siwis` | Base voice of the French settings | CC BY 4.0 | Trained on the SIWIS French Speech Synthesis Database (Honnet, Lazaridis, Garner and Yamagishi, Idiap Research Institute, 2017). Credit SIWIS wherever Pip's French voice is heard or shipped. |
| `misaki` | English text to phonemes | MIT | hexgrad |
| spaCy `en_core_web_sm` | Used by misaki | MIT | Explosion |
| espeak-ng (bundled by `espeakng-loader`) | French text to phonemes | GPL-3.0 | https://github.com/espeak-ng/espeak-ng |
| `phonemizer` (fork) | Calls espeak-ng | GPL-3.0 | https://github.com/bootphon/phonemizer |

## Notes

- espeak-ng and phonemizer are GPL-3.0. Server use (running them on our own machines or servers, as the playground does) is OK. Review before shipping them inside an app we distribute: check how they are linked and distributed, or produce the French phonemes another way.
- The ONNX backend is called through `onnxruntime` directly; the `kokoro-onnx` package is not used.
- CC BY 4.0 requires attribution: show the SIWIS credit in the app's credits or about page when the French voice is used.
- Pitch raises (+2 and +3 semitones) and speed changes are made by our own resampling. They do not change the licences above.
