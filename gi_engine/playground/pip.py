"""Pip's pose and screen mood for a turn, chosen from what the turn already returns.

The engine's own results come first: the recall attempts it logged (clear, fuzzy, failed),
the not-taught fallback, the grade, and whether the reply answered a question with any claim
grounded in memory. Phrases in the reply (content/locales/pip_cues.yaml, and the locale's
not_taught fallback line) are a backup for when the voice words a not-taught answer itself.
The mood is what the companion's screen shows (config.MOOD_FOR_POSE); a child who greets Pip
gets a happy face. The acting energy is calm while the child explains, high at greetings,
celebrations and mistakes.
"""

from __future__ import annotations

from functools import cache
from typing import Any

import yaml

from gi_engine.locales import Locales
from gi_engine.playground import config

ANSWER_MODE = "answer_question"
REPEATS = "reply repeats what was just taught"
THANKS = "reply praises being taught"
HIGH_ENERGY = ("celebrating", "confused")  # celebrations and mistakes (not-taught is calm)


@cache
def cues() -> dict[str, Any]:
    data = yaml.safe_load(config.PIP_CUES_FILE.read_text(encoding="utf-8")) or {}
    locales = Locales()
    not_taught = {lang: list(words) for lang, words in (data.get("not_taught") or {}).items()}
    for lang in ("en", "fr"):  # the voice's own fallback line counts too
        not_taught.setdefault(lang, []).append(_norm(locales.text(lang, "not_taught")))
    return {
        "celebrate_words": list(data.get("celebrate_words") or []),
        "praise": data.get("praise") or {},
        "not_taught": not_taught,
        "greetings": data.get("greetings") or {},
    }


def _norm(text: str) -> str:
    return text.lower().replace("’", "'").replace("ʼ", "'")


def _find(text: str, phrases: list[str]) -> str | None:
    return next((p for p in phrases if _norm(p) in text), None)


def greets(child: str, language: str) -> bool:
    """The child's line starts with a greeting word ("hello", "bonjour", ...)."""
    text = _norm(child or "").strip()
    return any(
        text == g or text.startswith((g + " ", g + ",", g + "!", g + "."))
        for g in cues()["greetings"].get(language, [])
    )


def mood_for(name: str, why: str, greeting: bool = False) -> tuple[str, str]:
    """(mood, energy) for a pose. Energy: "calm" or "high"."""
    if greeting and name == "listening":
        return "happy", "high"
    mood = config.MOOD_FOR_POSE[name]
    if name == "listening" and why == REPEATS:
        mood = "happy"
    high = name in HIGH_ENERGY and not why.startswith("not taught")
    return mood, "high" if high else "calm"


def pose(entry: dict[str, Any], brain: list[dict[str, Any]], language: str) -> dict[str, Any]:
    """{"pose", "why", "memory_ids", "mood", "energy"} for a teach, quiz or probe entry."""
    c = cues()
    text = _norm(entry.get("gi") or "")
    details = entry.get("details") or {}
    sentences = details.get("sentences") or []
    cited = list(
        dict.fromkeys(i for s in sentences if s["type"] == "claim" for i in s["memory_ids"])
    )
    greeting = entry.get("kind") == "teach" and greets(entry.get("child") or "", language)

    def out(name: str, why: str, ids: list[str] | None = None) -> dict[str, Any]:
        mood, energy = mood_for(name, why, greeting)
        return {"pose": name, "why": why, "memory_ids": ids or [], "mood": mood, "energy": energy}

    attempts = entry.get("recall") or []
    outcome = {a["item_id"]: a for a in attempts}

    # Forgetting: the engine's recall was fuzzy for a memory the reply uses, or failed and
    # the reply has no memory to stand on.
    fuzzy = [i for i in cited if outcome.get(i, {}).get("outcome") == "fuzzy"]
    if fuzzy:
        return out(
            "forgetting", f"fuzzy recall of {fuzzy[0]} (R_eff {outcome[fuzzy[0]]['r_eff']:.2f})"
        )
    failed = [a for a in attempts if a["outcome"] == "failed"]
    if failed and not cited:
        lost = ", ".join(f"{a['item_id']} (R_eff {a['r_eff']:.2f})" for a in failed)
        return out("forgetting", f"forgot {lost}")

    # Confused, from the engine: not taught.
    if details.get("fallback_used"):
        return out("confused", "not taught: the voice's not-taught fallback")
    if entry.get("grade") == "not_taught":
        return out("confused", "not taught: graded not_taught")
    if details.get("mode") == ANSWER_MODE and not cited:
        recalled = [a for a in attempts if a["outcome"] in ("clear", "fuzzy")]
        why = "nothing recalled" if not recalled else "no claim uses what was recalled"
        return out("confused", f"not taught: answered a question with no memory ({why})")
    # Confused, from the words (backup).
    phrase = _find(text, c["not_taught"].get(language, []))
    if phrase:
        return out("confused", f'not taught: reply says "{phrase}"')

    word = _find(text, c["celebrate_words"])
    if word:
        return out("celebrating", f'reply says "{word}"')
    praise = _find(text, c["praise"].get(language, []))
    if praise:
        return out("celebrating", f'{THANKS} ("{praise}")')

    fresh = {x["item_id"] for x in entry.get("extracted") or [] if x.get("item_id")}
    clash = next((i for i in brain if i["id"] in fresh and i["conflicts_with"]), None)
    if clash:
        return out(
            "confused", f"clash: {clash['id']} conflicts with {', '.join(clash['conflicts_with'])}"
        )
    if entry.get("needs_clarification"):
        return out("confused", f"asks to clarify: {entry['needs_clarification']}")

    clear = [i for i in cited if outcome.get(i, {}).get("outcome") == "clear"]
    if clear:
        return out("pointing", f"clear recall of {', '.join(clear)}", clear)
    if cited:
        return out("listening", REPEATS)
    return out("listening", "no recall cue in the reply")
