"""Who speaks as the GI. Both backends produce the same structure; verification is identical."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Mapping
from typing import Protocol

from gi_engine import config as engine_config
from gi_engine.llm import LLM, Role
from gi_engine.locales import Locales, QuestionMarkers, normalize_phrase
from gi_engine.memory.models import Language
from gi_engine.voice import config
from gi_engine.voice.align import align, split_sentences
from gi_engine.voice.fuzzy_ask import FuzzyAsk
from gi_engine.voice.guards import FrenchSpelling, cut_to_age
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
        move: Callable[[VoiceRequest], str] | None = None,
    ) -> None:
        """prompt: renders a turn for the model; the fine-tuned voice uses its own layout.
        move: the turn's move (the fine-tuned voice's RuntimePrompt.move); its engine
        question move asks no model (config.ENGINE_QUESTION_MOVE)."""
        self._generator = generator
        self._prompt = prompt
        self._move = move
        self._questions = questions or Locales().question_markers()
        self._stopwords = tuple(stopwords)
        # Meta phrases (e.g. the not_taught line) are matched sentence by sentence.
        self._meta = tuple(s for phrase in meta_phrases for s in split_sentences(phrase))
        locales = Locales()
        self._not_taught = locales.not_taught_patterns()
        self._spelling = FrenchSpelling(locales)
        self._safe = {lang: locales.text(lang.value, config.NOT_TAUGHT_KEY) for lang in Language}
        self._numbers = locales.number_words()
        self._ask_number = FuzzyAsk(locales)
        # hedge phrases as word-bounded patterns over normalized text, per language
        self._hedges = {
            lang: [
                rf"(?:^|\s){re.escape(normalize_phrase(h))}(?=$|[\s,.!?'-])"
                for h in locales.hedges(lang.value)
            ]
            for lang in Language
        }

    def _text(self, req: VoiceRequest, prompt: str) -> str:
        text = self._generator.generate_text(
            prompt, agent_id=req.agent_id, session_id=req.session_id
        )
        return cut_to_age(text, req.child_age)

    def generate(self, req: VoiceRequest, feedback: str | None = None) -> Draft:
        """Runtime guards: the reply is cut to the age's sentences; a French reply with a
        spelling problem is regenerated once, then replaced by the safe not-taught line; a
        reply that states a number from a fuzzy recalled item (see fuzzy_numbers) is
        regenerated once, then replaced by a line asking for the number again that names the
        item's topic in the child's words (FuzzyAsk), never the number."""
        if self._move is not None and self._move(req) == config.ENGINE_QUESTION_MOVE:
            return Draft(
                sentences=[],
                backend=self.name,
                model=None,
                guard=["engine question"],
                engine_question=True,
            )
        prompt = self._prompt(req)
        if feedback:
            prompt = f"avoid: {feedback}\n{prompt}"
        text = self._text(req, prompt)
        guard: list[str] = []
        if req.language == Language.FR:
            problems = self._spelling.problems(text)
            if problems:
                guard += problems
                text = self._text(req, f"avoid: {'; '.join(problems)}\n{prompt}")
                again = self._spelling.problems(text)
                if again:
                    guard += [*again, "fallback: safe line after one regeneration"]
                    text = self._safe[req.language]
                else:
                    guard.append("regenerated: spelling fixed")
        text = self._fuzzy_number(req, prompt, text, guard)
        return Draft(
            sentences=align(
                text, req.recalled, self._stopwords, self._meta, self._questions, self._not_taught
            ),
            backend=self.name,
            model=self._generator.model_name,
            raw_text=text,
            guard=guard,
        )

    def fuzzy_numbers(self, text: str, req: VoiceRequest) -> list[str]:
        """Numbers from a fuzzy recalled item that a reply may not state. A number a clear item
        also holds is free to say. The child's own number may be echoed only in a question or
        a hedged sentence ("40? I'm not sure...", not "Yes, 40 seats!"). Numbers from nowhere
        are the verifier's job, not this guard's."""
        fuzzy: set[str] = set()
        clear: set[str] = set()
        for r in req.recalled:
            spoken = self._numbers.spoken(f"{r.item.claim} {r.item.child_words}")
            if r.fuzzy:
                fuzzy |= spoken
            else:
                clear |= spoken
        guarded = fuzzy - clear
        if not guarded:
            return []
        said = self._numbers.spoken(req.child_turn)
        hedges = self._hedges[req.language]
        found: set[str] = set()
        for sentence in split_sentences(text):
            numbers = self._numbers.spoken(sentence) & guarded
            found |= numbers - said
            asks = sentence.rstrip().endswith("?")
            hedged = any(re.search(p, normalize_phrase(sentence)) for p in hedges)
            if not (asks or hedged):
                found |= numbers & said
        return sorted(found)

    def _fuzzy_number(self, req: VoiceRequest, prompt: str, text: str, guard: list[str]) -> str:
        found = self.fuzzy_numbers(text, req)
        if not found:
            return text
        guard.append(f"fuzzy number: {', '.join(found)}")
        text = self._text(req, f"avoid: exact number from a fuzzy memory\n{prompt}")
        again = self.fuzzy_numbers(text, req)
        if again:
            guard += [f"fuzzy number: {', '.join(again)}", "fallback: ask for the number"]
            return self._ask_number.line(req, again)
        guard.append("regenerated: fuzzy number gone")
        return text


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
