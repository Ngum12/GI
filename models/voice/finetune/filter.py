"""Offline filter for fine-tune pairs. Rule checks only: no model, no API verdicts.

A pair passes when its reply keeps the Character Bible rules (models/voice/eval/rules.py)
and is grounded: every content word and number comes from memory or the child's message.
A not-taught reply may only reuse the child's own words.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from gi_engine.locales import Locales
from gi_engine.text import fold
from gi_engine.voice.align import split_sentences
from models.voice.eval.rules import WORD_RE, RuleChecker

ROOT = Path(__file__).resolve().parents[3]
FILTER_CONFIG = ROOT / "models" / "voice" / "configs" / "finetune_filter.yaml"
DIGITS_RE = re.compile(r"\d+")
MIN_STEM = 3


@dataclass(frozen=True)
class Verdict:
    failures: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.failures


class PairFilter:
    def __init__(self) -> None:
        # BaseLoader keeps every scalar a string: "true" and "no" stay words.
        cfg = yaml.load(FILTER_CONFIG.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        self.rules = RuleChecker()
        self._vocab = Locales().vocabulary()
        stop = yaml.safe_load((ROOT / "content" / "locales" / "stopwords.yaml").read_text("utf-8"))
        self._stop = {fold(w) for lang in ("en", "fr") for w in stop[lang]}
        self._voice = {fold(w) for ws in cfg["voice_words"].values() for w in ws}
        self._common = self._stop | self._voice
        self._not_taught = {k: {fold(w) for w in v} for k, v in cfg["not_taught_markers"].items()}
        self._forgetting = {k: {fold(w) for w in v} for k, v in cfg["forgetting_markers"].items()}
        self._celebrate = fold(cfg["celebrate_word"])
        self._endings = self._vocab.endings

    # ------------------------------------------------------------------ helpers

    def _stems(self, token: str) -> set[str]:
        t = fold(token)
        out = {t}
        for suffix, repl in self._endings:
            if t.endswith(suffix) and len(t) - len(suffix) >= MIN_STEM:
                out.add(t[: -len(suffix)] + repl)
        return out

    def _is_common(self, token: str) -> bool:
        t = fold(token)
        return t in self._common or self._vocab.knows(t)

    def content_words(self, text: str, strict: bool = False) -> list[str]:
        """Words that carry content. strict: common child words count too; only stopwords
        and GI voice words are free."""
        if strict:
            return [w for w in WORD_RE.findall(text) if fold(w) not in self._common]
        return [w for w in WORD_RE.findall(text) if not self._is_common(w)]

    def _source_stems(self, texts: list[str]) -> set[str]:
        return {s for t in texts for w in WORD_RE.findall(t) for s in self._stems(w)}

    def _grounded(self, token: str, stems: set[str]) -> bool:
        return bool(self._stems(token) & stems)

    def _uses_memory(self, reply: str, memory: list[str]) -> bool:
        """The reply repeats a memory word that is not a stopword or a GI voice word.
        Common words count here: "the bus stops at the big tree" is still memory content."""
        mem_stems = self._source_stems(memory)
        words = [w for w in WORD_RE.findall(reply) if fold(w) not in self._common]
        return any(self._grounded(w, mem_stems) for w in words)

    # ------------------------------------------------------------------ check

    def check(self, rec: dict) -> Verdict:
        reply, lang, move = rec["reply"], rec["lang"], rec["move"]
        memory = [m["text"] for m in rec["memory"]]
        sources = [rec["child"]] if move == "say_not_taught" else [*memory, rec["child"]]
        res = self.rules.check(reply, 0, lang, rec["age"], {"celebrate": move == "celebrate"})
        fails = list(res.failures)
        if any(not self.rules.in_length_range(n) for n in res.words_per_sentence):
            fails.append("sentence_length")
        folded = fold(reply)
        if move != "celebrate" and (self._celebrate in folded or "keyone" in folded):
            fails.append("keyone_outside_celebrate")

        stems = self._source_stems(sources)
        # A not-taught reply may say nothing of its own, not even in everyday words.
        words = self.content_words(reply, strict=move == "say_not_taught")
        if any(not self._grounded(w, stems) for w in words):
            fails.append("ungrounded_word")
        allowed_digits = {d for t in sources for d in DIGITS_RE.findall(t)}
        if set(DIGITS_RE.findall(reply)) - allowed_digits:
            fails.append("ungrounded_number")

        sentences = split_sentences(reply)
        if move == "say_not_taught":
            markers = self._not_taught[lang]
            for s in sentences:
                words = {fold(w) for w in WORD_RE.findall(s)}
                if not s.rstrip().endswith("?") and not words & markers:
                    fails.append("not_taught_claim")
                    break
        if move == "admit_forgetting":
            words = {fold(w) for w in WORD_RE.findall(reply)}
            if not words & self._forgetting[lang]:
                fails.append("no_forgetting_marker")
        if move in ("recall_point", "notice_clash", "ask_what_if") and not self._uses_memory(
            reply, memory
        ):
            fails.append("no_memory_content")
        return Verdict(tuple(dict.fromkeys(fails)))
