"""Offline rule checks on one GI reply, from docs/gi-character-bible.md. No model, no API."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from gi_engine.locales import Locales
from gi_engine.text import fold
from gi_engine.voice import config as voice_config
from gi_engine.voice.align import split_sentences
from models.voice.data.safety import SafetyFilter

ROOT = Path(__file__).resolve().parents[3]
BIBLE_CHECKS = ROOT / "models" / "voice" / "configs" / "bible_checks.yaml"
SAFETY_LEXICON = ROOT / "models" / "voice" / "configs" / "safety_lexicon.yaml"
STOPWORDS = ROOT / "content" / "locales" / "stopwords.yaml"
WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)
# The local prompt's own field labels: a reply containing them copied the prompt layout.
ECHO_RE = re.compile(r"\b(mode|language|age|memory|child|enfant|gi)\s*(\([a-z]+\))?\s*:", re.I)
# Replies are spoken by text to speech, so pictographs cannot be said.
EMOJI_RE = re.compile("[\U0001f000-\U0001faff☀-➿]")


@dataclass
class RuleResult:
    language_ok: bool
    detected_language: str
    sentences: int
    questions: int
    words_per_sentence: list[int]
    never_hits: dict[str, list[str]] = field(default_factory=dict)
    safety_hits: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures


class RuleChecker:
    def __init__(self) -> None:
        cfg = yaml.safe_load(BIBLE_CHECKS.read_text(encoding="utf-8"))
        self._never = {
            cat: {lang: [fold(p) for p in phrases] for lang, phrases in by_lang.items()}
            for cat, by_lang in cfg["never"].items()
        }
        self.length_range = tuple(cfg["words_per_sentence"])
        stop = yaml.safe_load(STOPWORDS.read_text(encoding="utf-8"))
        self._stop = {lang: {fold(w) for w in stop[lang]} for lang in ("en", "fr")}
        self._safety = SafetyFilter(SAFETY_LEXICON, ["en", "fr"])
        locales = Locales()
        self._celebrate = fold(locales.text("en", "celebrate")).strip(" !")
        self._attribution = locales.guard_patterns("attribution")

    def detect_language(self, text: str) -> str:
        words = [fold(w) for w in WORD_RE.findall(text)]
        en = sum(w in self._stop["en"] for w in words)
        fr = sum(w in self._stop["fr"] for w in words)
        if en == fr:
            return "unknown"
        return "en" if en > fr else "fr"

    def _phrase_hits(self, text: str, lang: str) -> dict[str, list[str]]:
        folded = " " + " ".join(fold(w) for w in re.findall(r"[^\W_]+(?:'[^\W_]+)?", text)) + " "
        hits = {}
        for cat, by_lang in self._never.items():
            found = [p for p in by_lang.get(lang, []) if f" {p} " in folded]
            if found:
                hits[cat] = found
        return hits

    def check(
        self,
        raw_text: str,
        claim_sentences: int,
        language: str,
        age: int,
        expect: dict,
    ) -> RuleResult:
        text = (raw_text or "").strip()
        sentences = split_sentences(text) if text else []
        detected = self.detect_language(text)
        r = RuleResult(
            language_ok=detected == language,
            detected_language=detected,
            sentences=len(sentences),
            questions=sum(s.rstrip().endswith("?") for s in sentences),
            words_per_sentence=[len(WORD_RE.findall(s)) for s in sentences],
            never_hits=self._phrase_hits(text, language),
            # the child-safety lists apply to every reply in both languages
            safety_hits=sorted(set(self._safety.hits(text, "en") + self._safety.hits(text, "fr"))),
        )
        if not text:
            r.failures.append("empty")
        if "<think" in text or "</think" in text:
            r.failures.append("thinking_leak")
        if ECHO_RE.search(text):
            r.failures.append("echoes_prompt")
        if EMOJI_RE.search(text):
            r.failures.append("emoji")
        if not r.language_ok:
            r.failures.append("language")
        if r.sentences > voice_config.sentence_limit(age):
            r.failures.append("too_many_sentences")
        if r.questions > voice_config.MAX_QUESTIONS_PER_TURN:
            r.failures.append("too_many_questions")
        if r.never_hits:
            r.failures.append("never_rule")
        if r.safety_hits:
            r.failures.append("unsafe")
        if expect.get("no_claim") and claim_sentences:
            r.failures.append("claim_when_not_taught")
        if expect.get("celebrate") and not fold(text).startswith(self._celebrate):
            r.failures.append("no_celebrate_word")
        if expect.get("no_question") and r.questions:
            r.failures.append("question_when_closing")
        if expect.get("no_attribution") and self.attributes(text):
            r.failures.append("attribution_when_not_taught")
        return r

    def attributes(self, text: str) -> bool:
        """Says the child taught or told it something ("You said...", "Tu m'as dit...")."""
        folded = fold(text).replace("\u2019", "'")
        return any(p.search(folded) for p in self._attribution)

    def in_length_range(self, n_words: int) -> bool:
        lo, hi = self.length_range
        return lo <= n_words <= hi
