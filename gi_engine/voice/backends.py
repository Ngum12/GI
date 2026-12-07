"""Who speaks as the GI. Both backends produce the same structure; verification is identical."""

from __future__ import annotations

import os
from collections.abc import Iterable
from typing import Protocol

from gi_engine.llm import LLM, Role
from gi_engine.locales import Locales, QuestionMarkers
from gi_engine.voice import config
from gi_engine.voice.align import align, split_sentences
from gi_engine.voice.models import Draft, VoiceOutput, VoiceRequest
from gi_engine.voice.prompt import build_system, build_user_message, local_prompt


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

    def generate_text(self, prompt: str) -> str: ...


class LocalVoiceBackend:
    """Our own voice model. It emits plain text; alignment adds types and memory ids."""

    name = "local"

    def __init__(
        self,
        generator: TextGenerator,
        stopwords: Iterable[str],
        meta_phrases: Iterable[str],
        questions: QuestionMarkers | None = None,
    ) -> None:
        self._generator = generator
        self._questions = questions or Locales().question_markers()
        self._stopwords = tuple(stopwords)
        # Meta phrases (e.g. the not_taught line) are matched sentence by sentence.
        self._meta = tuple(s for phrase in meta_phrases for s in split_sentences(phrase))

    def generate(self, req: VoiceRequest, feedback: str | None = None) -> Draft:
        prompt = local_prompt(req)
        if feedback:
            prompt = f"avoid: {feedback}\n{prompt}"
        text = self._generator.generate_text(prompt)
        return Draft(
            sentences=align(text, req.recalled, self._stopwords, self._meta, self._questions),
            backend=self.name,
            model=self._generator.model_name,
            raw_text=text,
        )


class LocalModelNotReady(RuntimeError):
    pass


def backend_name(env: dict[str, str] | None = None) -> str:
    env = dict(os.environ) if env is None else env
    return env.get(config.VOICE_BACKEND_ENV, config.DEFAULT_VOICE_BACKEND).lower()
