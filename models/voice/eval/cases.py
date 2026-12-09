"""Baseline voice cases: YAML scenarios -> VoiceRequests (memory lines become recalled items)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import yaml

from gi_engine.memory.models import (
    CardState,
    ItemKind,
    Language,
    MemoryItem,
    RecalledItem,
    RecallStrength,
)
from gi_engine.voice import Mode, VoiceRequest

CASES_FILE = Path(__file__).with_name("baseline_cases.yaml")
T0 = datetime(2026, 1, 1, tzinfo=UTC)
AGENT_ID = "gi_voice_baseline"


@dataclass(frozen=True)
class Case:
    id: str
    scenario: str
    language: str
    age: int
    request: VoiceRequest
    expect: dict = field(default_factory=dict)
    # written into the engine's rules: reported apart, never scored (e.g. held-out v2 closings)
    seen: bool = False


def _recalled(m: dict, language: Language) -> RecalledItem:
    item = MemoryItem(
        id=m["id"],
        agent_id=AGENT_ID,
        created_at=T0,
        claim=m["claim"],
        child_words=m["claim"].lower().rstrip("."),
        language=language,
        kind=ItemKind.FACT,
        card=CardState(state=2, stability=1.0, difficulty=5.0, due=T0, last_review=T0),
    )
    fuzzy = bool(m.get("fuzzy"))
    strength = RecallStrength.FUZZY if fuzzy else RecallStrength.CLEAR
    return RecalledItem(item=item, strength=strength, r_eff=0.6 if fuzzy else 0.9)


def load_cases(path: Path = CASES_FILE) -> list[Case]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases = []
    for sc in data["scenarios"]:
        for lang in ("en", "fr"):
            if lang not in sc:  # a one-language scenario (e.g. the fresh closing lines)
                continue
            language = Language(lang)
            for age in sc.get("ages", data["ages"]):
                spec = sc[lang]
                req = VoiceRequest(
                    agent_id=AGENT_ID,
                    session_id=f"{sc['id']}_{lang}_{age}",
                    mode=Mode(sc["mode"]),
                    language=language,
                    child_age=age,
                    child_turn=spec["child"],
                    recalled=[_recalled(m, language) for m in spec["memory"]],
                )
                cases.append(
                    Case(
                        f"{sc['id']}_{lang}_{age}",
                        sc["id"],
                        lang,
                        age,
                        req,
                        sc.get("expect", {}),
                        bool(sc.get("seen")),
                    )
                )
    return cases
