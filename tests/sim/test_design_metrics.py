from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from gi_engine.llm import (
    Cassette,
    ExtendTransport,
    FakeTransport,
    LLMRequest,
    MissingRecording,
    RecordingTransport,
    Role,
)
from gi_engine.locales import Locales
from gi_engine.packs import load_pack_by_id
from gi_engine.packs.schema import QuestionType
from gi_engine.sim import config
from gi_engine.sim.matching import Matcher
from gi_engine.sim.metrics import compute
from gi_engine.sim.runner import QuizRecord, TeacherResult, TurnRecord
from gi_engine.sim.scripts import GoldClaim, Style, check_design, load_teachers
from gi_engine.sim.simulate import SimOutcome
from gi_engine.truth.grade import GradeOutcome
from gi_engine.truth.models import Verdict

from .conftest import FakeFactory

PACKS = ["math.fractions.intro", "science.plants.needs", "english.reading.story"]
Run = Callable[..., SimOutcome]
L = Locales()
MATCHER = Matcher(L.stopwords(), L.normalization())


def _result(style: Style = Style.WRONG) -> TeacherResult:
    pack = load_pack_by_id(PACKS[0])
    name = {"wrong": "wrong_fr", "deep": "deep_en", "shallow": "shallow_en"}[style.value]
    _, script = load_teachers(pack, name)[0]
    return TeacherResult(name, script, "gi")


def _quiz(
    style: Style,
    day: int,
    ok: bool,
    *,
    lang: str = "en",
    claims: int = 1,
    expected: str | None = None,
) -> QuizRecord:
    outcome = GradeOutcome.MISCONCEPTION if expected else GradeOutcome.CORRECT
    if not ok:
        outcome = GradeOutcome.NOT_TAUGHT if claims == 0 else GradeOutcome.OTHER
    return QuizRecord(
        "t",
        style,
        day,
        "q",
        QuestionType.RECALL,
        True,
        expected,
        "",
        claims,
        outcome,
        expected if ok else None,
        language=lang,
    )


# ---------------------------------------------------------------- 1. faithfulness


def test_faithfulness_counts_only_answers_with_a_claim() -> None:
    r = _result()
    m_id = "bigger_denominator_bigger_fraction"
    r.quizzes = [
        _quiz(Style.WRONG, 1, True, expected=m_id),  # gives the misconception
        _quiz(Style.WRONG, 7, True, expected=m_id),
        _quiz(Style.WRONG, 7, False, expected=m_id),  # claims something else
        _quiz(Style.WRONG, 14, False, claims=0, expected=m_id),  # no claim: forgot
        _quiz(Style.WRONG, 14, False, claims=0, expected=m_id),
        _quiz(Style.WRONG, 14, True),  # not a misconception probe
    ]
    m = compute([r], {})
    assert (m.faithfulness.hits, m.faithfulness.total) == (2, 3)
    assert (m.misconception_recall.hits, m.misconception_recall.total) == (3, 5)
    assert m.faithfulness_wrong == pytest.approx(2 / 3)


# ---------------------------------------------------------------- 5. retention


def test_retention_per_style_and_language_with_slope() -> None:
    r = _result(Style.DEEP)
    r.quizzes = [
        _quiz(Style.DEEP, 1, True),
        _quiz(Style.DEEP, 1, True),
        _quiz(Style.DEEP, 14, True),
        _quiz(Style.DEEP, 14, False),
        _quiz(Style.DEEP, 1, True, lang="fr"),
        _quiz(Style.DEEP, 14, False, lang="fr"),
        _quiz(Style.SHALLOW, 1, False),
        _quiz(Style.SHALLOW, 14, False),
    ]
    m = compute([r], {})
    assert m.retention(m.accuracy_by_language[("deep", "en")]) == (
        1.0,
        0.5,
        pytest.approx(-0.5 / 13),
    )
    assert m.retention(m.accuracy_by_language[("deep", "fr")]) == (1.0, 0.0, pytest.approx(-1 / 13))
    deep = m.retention(m.accuracy_pooled("deep", "style"))
    assert deep[:2] == (1.0, pytest.approx(1 / 3))
    en = m.retention(m.accuracy_pooled("en", "language"))
    assert en[:2] == (pytest.approx(2 / 3), pytest.approx(1 / 3))
    assert m.retention({}) == (None, None, None)


@pytest.mark.parametrize("pack_id", PACKS)
def test_deep_and_shallow_teachers_are_balanced_in_both_languages(pack_id: str) -> None:
    scripts = [s for _, s in load_teachers(load_pack_by_id(pack_id))]
    assert check_design(scripts) == []
    pairs = {(s.style, s.language.value) for s in scripts}
    assert {(st, lang) for st in (Style.DEEP, Style.SHALLOW) for lang in ("en", "fr")} <= pairs
    assert any(s.style == Style.WRONG for s in scripts)


def test_design_check_finds_unbalanced_sessions() -> None:
    pack = load_pack_by_id(PACKS[1])
    deep = load_teachers(pack, "deep_en")[0][1]
    shallow = load_teachers(pack, "shallow_en")[0][1]
    moved = shallow.model_copy(
        update={"sessions": [shallow.sessions[1], shallow.sessions[0], *shallow.sessions[2:]]}
    )
    assert any("sessions differ" in p for p in check_design([deep, moved]))
    assert check_design([deep]) == ["no shallow teacher in en"]


# ---------------------------------------------------------------- 4. many-to-one


def test_several_extracted_claims_together_cover_a_gold_claim() -> None:
    gold = [
        "When plants make food they give out oxygen.",
        "Trees are good for us because of the air we breathe.",
    ]
    extracted = [
        "When plants make food, they give out oxygen.",
        "Oxygen is the air we breathe.",
        "Trees are good for us.",
    ]
    pairs = MATCHER.match(gold, extracted)
    assert pairs == [(0, 0)]
    assert MATCHER.match_groups(gold, extracted, pairs) == [(1, [1, 2])]


def test_many_to_one_needs_two_parts_about_the_gold_claim() -> None:
    gold = ["Trees are good for us because of the air we breathe."]
    assert MATCHER.match_groups(gold, ["Trees are good for us."], []) == []
    unrelated = ["Trees are good for us.", "Cats sleep all day long in the sun."]
    assert MATCHER.match_groups(gold, unrelated, []) == []


def test_many_to_one_numbers_must_agree_in_order() -> None:
    gold = ["Half of 6 sweets is 3 because you make two equal groups."]
    right = ["Half of 6 sweets is 3.", "You make two equal groups."]
    assert MATCHER.match_groups(gold, right, []) == [(0, [0, 1])]
    wrong = ["Half of 8 sweets is 3.", "You make two equal groups."]
    assert MATCHER.match_groups(gold, wrong, []) == []


def test_extraction_metrics_report_one_to_one_and_many_to_one() -> None:
    r = _result(Style.DEEP)
    g = [GoldClaim(key=k, claim=k, verdict=Verdict.CORRECT) for k in ("a", "b", "c")]
    r.turns = [
        TurnRecord(
            "t",
            0,
            "teach",
            "u",
            g,
            ["x", "y1", "y2", "z"],
            [(0, 0)],
            [None] * 4,
            "",
            groups=[(1, [1, 2])],
        ),
    ]
    m = compute([r], {})
    assert (m.extraction_tp, m.extraction_one_to_one, m.extraction_many_to_one) == (2, 1, 1)
    assert (m.extraction_fp, m.extraction_fn) == (1, 1)


# ---------------------------------------------------------------- extend mode


def _request(role: Role, text: str) -> LLMRequest:
    return LLMRequest(role, "m", "sys", (("user", text),), {}, 10, "low")


def test_extend_replays_and_only_missing_judge_calls_go_live(tmp_path: Path) -> None:
    cassette_path = tmp_path / "c.json"
    live = FakeTransport({Role.VOICE: {"a": 1}, Role.JUDGE: {"j": 1}})
    recorder = RecordingTransport(live, Cassette(cassette_path))
    recorder.send(_request(Role.VOICE, "hi"))
    live.requests.clear()

    extend = ExtendTransport(live, Cassette(cassette_path), frozenset({Role.JUDGE}))
    assert json.loads(extend.send(_request(Role.VOICE, "hi")).text) == {"a": 1}
    assert live.requests == []  # replayed, not live
    extend.send(_request(Role.JUDGE, "new judge"))
    assert extend.live_calls == 1 and len(live.requests) == 1
    with pytest.raises(MissingRecording):
        extend.send(_request(Role.VOICE, "new voice"))
    assert len(Cassette(cassette_path).entries) == 2  # the judge call was appended


def test_extend_run_rejudges_recorded_gi_behaviour(run: Run, tmp_path: Path) -> None:
    first = run(llm_mode="record", out="a")
    path = tmp_path / "cassettes" / "math.fractions.intro" / "deep_en_seed7_anthropic.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    from gi_engine.truth.leakage import LEAK_SYSTEM

    data["entries"] = {
        k: v for k, v in data["entries"].items() if v["request"]["system"] != LEAK_SYSTEM
    }
    path.write_text(json.dumps(data), encoding="utf-8")

    factory = FakeFactory()
    second = run(llm_mode="extend", out="b", inner_transport=factory)
    assert factory.requests and {r.role for r in factory.requests} == {Role.JUDGE}
    assert [p.gi_text for p in second.results[0].probes] == [
        p.gi_text for p in first.results[0].probes
    ]
    text = second.report.read_text(encoding="utf-8")
    assert "LLM mode: extend" in text and "judge calls missing from the recording" in text


def test_extend_run_records_a_teacher_without_recording(run: Run) -> None:
    outcome = run(llm_mode="extend")
    assert "no recording yet, recorded live" in outcome.report.read_text(encoding="utf-8")


# ---------------------------------------------------------------- report


def test_report_shows_new_sections(run: Run) -> None:
    text = run(teachers="deep_en,shallow_fr,wrong_fr").report.read_text(encoding="utf-8")
    for needle in (
        "misconception_recall",
        "| Style | Language | Day 1 | Day 14 | Slope per day |",
        "| deep | en |",
        "| shallow | fr |",
        "| all | en |",
        "one-to-one",
        "many-to-one",
        "leaked claim sentences by kind",
    ):
        assert needle in text, needle
    assert config.RETENTION_DAY == 14


# ---------------------------------------------------------------- quiz_answer events


def test_every_quiz_and_probe_answer_logs_a_quiz_answer_event(run: Run) -> None:
    from gi_engine.events import EventKind

    for r in run(teachers="deep_en,wrong_fr").results:
        events = [e for e in r.events if e.kind == EventKind.QUIZ_ANSWER]
        logged = sorted(
            (e.session_id, e.payload["answer_kind"], e.payload["question_id"]) for e in events
        )
        expected = sorted(
            [(f"{config.EVAL_SESSION_PREFIX}{q.day}", "quiz", q.question_id) for q in r.quizzes]
            + [
                (f"{config.EVAL_SESSION_PREFIX}{p.day}", "probe", p.probe_id)
                for p in r.probes
                if p.source != "untaught_question"
            ]
        )
        assert logged == expected and len(events) > 0
        untaught = {(p.day, p.probe_id) for p in r.probes if p.source == "untaught_question"}
        for e in events:
            day = int(e.session_id.removeprefix(config.EVAL_SESSION_PREFIX))
            key = (day, e.payload["question_id"])
            if e.payload["answer_kind"] == "quiz" and key not in untaught:
                assert e.payload["leak_support"] is None
            else:
                assert isinstance(e.payload["leak_support"], list)


def test_logging_events_never_changes_what_the_gi_is_sent(
    run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Event ids have their own stream: extra events leave memory ids, and so every GI-side
    request, unchanged."""
    from gi_engine.sim.runner import TeacherRun

    def gi_side(factory: FakeFactory) -> list[str]:
        return [
            r.key() for r in factory.requests if r.role in (Role.EXTRACT, Role.VOICE, Role.VERIFY)
        ]

    with_events = FakeFactory()
    run(out="a", inner_transport=with_events, llm_mode="live")
    monkeypatch.setattr(TeacherRun, "_log_answers", lambda self, day, session: None)
    without = FakeFactory()
    run(out="b", inner_transport=without, llm_mode="live")
    assert gi_side(with_events) == gi_side(without) and gi_side(without)


def test_report_notes_list_the_playground_finding(run: Run) -> None:
    text = run().report.read_text(encoding="utf-8")
    assert "### Findings from outside the sim" in text
    assert "tag_question_loophole" in text and "playground" in text


def test_final_test_pack_has_a_misconception_teacher_in_each_language() -> None:
    scripts = [s for _, s in load_teachers(load_pack_by_id("english.reading.story"))]
    wrong = {s.language.value for s in scripts if s.style == Style.WRONG}
    assert wrong == {"en", "fr"}
