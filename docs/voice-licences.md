# Voice licences

Pip's sound voice (text to speech) in the playground. This is not the GI's own voice model, which writes what the GI says. The sound voice only reads that text aloud. It runs on the team member's own computer. Only text goes in; no audio is recorded or sent.

| Component | Use | Licence | Credit / source |
|---|---|---|---|
| Kokoro-82M (model weights, voice packs) | Speech synthesis | Apache-2.0 | hexgrad, https://huggingface.co/hexgrad/Kokoro-82M |
| `kokoro` (Python package) | Runs the model | Apache-2.0 | https://github.com/hexgrad/kokoro |
| English voices `af_sky`, `am_eric`, `af_aoede`, `af_alloy` | Base voices of the English settings | Apache-2.0 (part of Kokoro-82M) | hexgrad |
| French voice `ff_siwis` | Base voice of the French settings | CC BY 4.0 | Trained on the SIWIS French Speech Synthesis Database (Honnet, Lazaridis, Garner and Yamagishi, Idiap Research Institute, 2017). Credit SIWIS wherever Pip's French voice is heard or shipped. |
| `misaki` | English text to phonemes | MIT | hexgrad |
| spaCy `en_core_web_sm` | Used by misaki | MIT | Explosion |
| espeak-ng (bundled by `espeakng-loader`) | French text to phonemes | GPL-3.0 | https://github.com/espeak-ng/espeak-ng |
| `phonemizer` (fork) | Calls espeak-ng | GPL-3.0 | https://github.com/bootphon/phonemizer |

## Notes

- espeak-ng and phonemizer are GPL-3.0. Using them on our own machines, as the playground does, is fine. Before Pip's voice ships inside an app we distribute, check how they are linked and distributed, or produce the French phonemes another way.
- CC BY 4.0 requires attribution: show the SIWIS credit in the app's credits or about page when the French voice is used.
- Pitch raises (+2 and +3 semitones) and speed changes are made by our own resampling. They do not change the licences above.
