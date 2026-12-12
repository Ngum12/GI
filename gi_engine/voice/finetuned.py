"""Our fine-tuned voice (GI-voice-v1.3) built as the voice evals ran it: the runtime prompt
(the training layout) and its own system prompt, over the local backend's guards and alignment.
Equal to finetuned_voice in models/voice/eval/leakage_run.py and to baseline.py --prompt
finetuned (tested)."""

from __future__ import annotations

import os
from collections.abc import Mapping

from gi_engine import config as engine_config
from gi_engine.llm import LLM
from gi_engine.locales import Locales
from gi_engine.voice import config
from gi_engine.voice.backends import LLMTextGenerator, LocalVoiceBackend
from gi_engine.voice.runtime_prompt import RuntimePrompt


def finetuned_voice_backend(
    llm: LLM, locales: Locales, env: Mapping[str, str] | None = None
) -> LocalVoiceBackend:
    env = os.environ if env is None else env
    runtime = RuntimePrompt(locales)
    model = env.get(engine_config.LOCAL_VOICE_MODEL_ENV, engine_config.LOCAL_VOICE_DEFAULT_MODEL)
    generator = LLMTextGenerator(llm, model, runtime.system, engine_config.LOCAL_VOICE_MAX_TOKENS)
    return LocalVoiceBackend(
        generator,
        locales.stopwords(),
        [locales.text(lang, config.NOT_TAUGHT_KEY) for lang in ("en", "fr")],
        locales.question_markers(),
        prompt=runtime,
        move=runtime.move,
    )
