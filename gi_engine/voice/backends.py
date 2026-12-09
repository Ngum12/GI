"""Who speaks as the GI. Both backends produce the same structure; verification is identical."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping
from typing import Protocol

from gi_engine import config as engine_config
from gi_engine.llm import LLM, Role
from gi_engine.locales import Locales, QuestionMarkers
from gi_engine.voice import config
from gi_engine.voice.align import align, split_sentences
from gi_engine.voice.models import Draft, VoiceOutput, VoiceRequest
from gi_engine.voice.prompt import (
    build_local_system,
    build_system,
    build_user_message,
    local_prompt,
)


class VoiceBackend(Protocol):
    name: str

    def generate(self, req: VoiceRequest, feedback: str | None = None) -> Draft: ...


class AnthropicVoiceBackend:
    """The temporary voice baseline: an API model returning sentences with memory ids."""

    name = "anthropic"

    def __init__(self, llm: LLM, celebrate_word: dict[str, str]) -> None:
        self._llm = llm
        self._celebrate = celebrate_word

    def generate(self, req: VoiceRequest, feedback: str | None = None) -> Draft:
        result = self._llm.call(
            Role.VOICE,
            system=build_system(req, self._celebrate[req.language.value]),
            messages=[("user", build_user_message(req, feedback))],
            output=VoiceOutput,
            agent_id=req.agent_id,
            session_id=req.session_id,
        )
        return Draft(
            sentences=result.value.sentences, backend=self.name, model=result.response.model
        )


class TextGenerator(Protocol):
    """Our own model (phase 1B): prompt in, plain text out."""

    model_name: str

    def generate_text(
        self, prompt: str, *, agent_id: str | None = None, session_id: str | None = None
    ) -> str: ...


class LLMTextGenerator:
    """A TextGenerator over the LLM wrapper's voice role: with GI_VOICE_BACKEND=local the
    wrapper sends it to the llama.cpp server, and every call is logged like any other."""

    def __init__(self, llm: LLM, model_name: str, system: str, max_tokens: int) -> None:
        self._llm = llm
        self.model_name = model_name
        self.system = system
        self._max_tokens = max_tokens

    def generate_text(
        self, prompt: str, *, agent_id: str | None = None, session_id: str | None = None
    ) -> str:
        result = self._llm.text(
            Role.VOICE,
            system=self.system,
            messages=[("user", prompt)],
            max_tokens=self._max_tokens,
            model=self.model_name,
            agent_id=agent_id,
            session_id=session_id,
        )
        return result.text


class LocalVoiceBackend:
    """Our own voice model. It emits plain text; alignment adds types and memory ids."""

    name = "local"

    def __init__(
        self,
        generator: TextGenerator,
        stopwords: Iterable[str],
        meta_phrases: Iterable[str],
        questions: QuestionMarkers | None = None,
        prompt: Callable[[VoiceRequest], str] = local_prompt,
    ) -> None:
        """prompt: renders a turn for the model; the fine-tuned voice uses its own layout."""
        self._generator = generator
        self._prompt = prompt
        self._questions = questions or Locales().question_markers()
        self._stopwords = tuple(stopwords)
        # Meta phrases (e.g. the not_taught line) are matched sentence by sentence.
        self._meta = tuple(s for phrase in meta_phrases for s in split_sentences(phrase))
        self._not_taught = Locales().not_taught_patterns()

    def generate(self, req: VoiceRequest, feedback: str | None = None) -> Draft:
        prompt = self._prompt(req)
        if feedback:
            prompt = f"avoid: {feedback}\n{prompt}"
        text = self._generator.generate_text(
            prompt, agent_id=req.agent_id, session_id=req.session_id
        )
        return Draft(
            sentences=align(
                text, req.recalled, self._stopwords, self._meta, self._questions, self._not_taught
            ),
            backend=self.name,
            model=self._generator.model_name,
            raw_text=text,
        )


class LocalModelNotReady(RuntimeError):
    pass


def backend_name(env: dict[str, str] | None = None) -> str:
    env = dict(os.environ) if env is None else env
    return env.get(config.VOICE_BACKEND_ENV, config.DEFAULT_VOICE_BACKEND).lower()


def local_voice_backend(
    llm: LLM, locales: Locales, env: Mapping[str, str] | None = None
) -> LocalVoiceBackend:
    """The local voice over the LLM wrapper: persona from the Character Bible, not-taught and
    celebrate lines from the locale files, model name from GI_LOCAL_VOICE_MODEL."""
    env = os.environ if env is None else env
    languages = ("en", "fr")
    not_taught = {lang: locales.text(lang, config.NOT_TAUGHT_KEY) for lang in languages}
    celebrate = locales.text("en", config.CELEBRATE_KEY).strip(" !")
    model = env.get(engine_config.LOCAL_VOICE_MODEL_ENV, engine_config.LOCAL_VOICE_DEFAULT_MODEL)
    generator = LLMTextGenerator(
        llm, model, build_local_system(celebrate, not_taught), engine_config.LOCAL_VOICE_MAX_TOKENS
    )
    return LocalVoiceBackend(
        generator, locales.stopwords(), not_taught.values(), locales.question_markers()
    )
