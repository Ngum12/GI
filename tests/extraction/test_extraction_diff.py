"""Fix 3 diff report tool: offline checks (fake transport, no network)."""

from __future__ import annotations

import json
from typing import Any

from gi_engine.events import EventLog
from gi_engine.extraction.prompt import PHASE1_SYSTEM, REFERENT_RULE, SYSTEM
from gi_engine.llm import LLM, FakeTransport, LLMRequest, Role
from gi_engine.locales import Locales
from gi_engine.sim import config as sim_config
from gi_engine.sim.matching import Matcher
from models.voice.eval import extraction_diff as diff

from .conftest import full_output, utterance_of

MODELS = {r: "fake-model" for r in Role}
CONTINUED = "et 1/8 c'est encore plus grand, le 8 il est très grand"


def test_phase1_prompt_is_the_recorded_phase1_prompt() -> None:
    path = sim_config.CASSETTE_DIR / "math.fractions.intro" / "wrong_fr_seed7_anthropic.json"
    entries = json.loads(path.read_text(encoding="utf-8"))["entries"].values()
    recorded = {e["request"]["system"] for e in entries if e["request"]["role"] == "extract"}
    assert recorded == {PHASE1_SYSTEM}
    assert SYSTEM != PHASE1_SYSTEM and REFERENT_RULE in SYSTEM


def test_cases_cover_every_teaching_turn_with_the_childs_earlier_turns() -> None:
    cases = diff.script_cases()
    assert len(cases) == 101
    assert {c.pack for c in cases} == set(diff.PACKS)
    case = next(c for c in cases if c.inp.utterance == CONTINUED)
    assert [t.speaker for t in case.inp.recent_turns] == ["child"]
    assert case.inp.recent_turns[0].text.startswith("1/4 c'est plus grand que 1/2")
    assert all(c.inp.recalled == [] for c in cases)
    firsts = [c for c in cases if c.turn == 0]
    assert all(c.inp.recent_turns == [] for c in firsts)


def _responder(request: LLMRequest) -> Any:
    keeps_referent = request.system == SYSTEM
    utterance = utterance_of(request)
    claim = utterance
    if utterance == CONTINUED:
        claim = "1/8 est encore plus grand"
        claim += " que 1/4." if keeps_referent else "."
    return full_output({"teaching": True, "claims": [{"claim": claim, "child_words": "x"}]})


def test_only_the_continued_comparison_changes_with_a_fake_model(events: EventLog) -> None:
    cases = [c for c in diff.script_cases(("math.fractions.intro",)) if c.teacher == "wrong_fr"]
    transport = FakeTransport({Role.EXTRACT: _responder})
    rows = diff.extract_all(cases, LLM(transport, events, MODELS, sleep=lambda s: None))
    assert len(transport.requests) == 2 * len(cases)
    assert {r.system for r in transport.requests} == {PHASE1_SYSTEM, SYSTEM}
    changed = [r for r in rows if diff.changed(r)]
    assert [r["child"] for r in changed] == [CONTINUED]
    assert changed[0]["fix3"]["claims"] == ["1/8 est encore plus grand que 1/4."]
    locales = Locales()
    text = diff.report(rows, Matcher(locales.stopwords(), locales.normalization()))
    assert "Turns whose kept claims or drops differ: 1; with a comparison word" in text
    assert "1/8 est encore plus grand que 1/4." in text
