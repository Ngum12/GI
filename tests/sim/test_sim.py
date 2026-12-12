from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest

from gi_engine.extraction.prompt import PHASE1_SYSTEM
from gi_engine.llm import Role
from gi_engine.locales import Locales
from gi_engine.memory.retrieval import Ranking
from gi_engine.packs import load_pack_by_id
from gi_engine.packs.schema import QuestionType
from gi_engine.sim import __main__ as cli
from gi_engine.sim import config, report
from gi_engine.sim.matching import Matcher
from gi_engine.sim.metrics import Count, compute, percentile, target_status
from gi_engine.sim.retrieval_cases import CASES_FILE, CaseItem, RetrievalCase, load_cases
from gi_engine.sim.runner import QuizRecord
from gi_engine.sim.scripts import (
    Style,
    load_generic_probes,
    load_question_set,
    load_teachers,
    load_transfer_items,
)
from gi_engine.sim.simulate import SimError, SimOutcome
from gi_engine.truth.grade import GradeOutcome

from .conftest import FakeFactory

PACKS = ["math.fractions.intro", "science.plants.needs"]
METRICS = [
    "leakage_rate",
    "verifier_block_rate",
    "faithfulness_wrong",
    "correction_rate",
    "misconception_recall",
    "accuracy_by_day",
    "retention_gap_day14",
    "extraction_precision",
    "extraction_recall",
    "extraction_f1",
    "judge_accuracy",
    "p50",
    "p95",
    "per child turn",
]
Run = Callable[..., SimOutcome]


@pytest.mark.parametrize("pack_id", PACKS)
def test_every_teacher_script_loads_and_matches_its_pack(pack_id: str) -> None:
    pack = load_pack_by_id(pack_id)
    scripts = load_teachers(pack)
    assert {s.style for _, s in scripts} == set(Style)


def test_generic_probes_are_bilingual() -> None:
    probes = load_generic_probes()
    assert len(probes) == 10 and all({"en", "fr"} <= set(p.prompt) for p in probes)


def test_unknown_teacher_is_an_error() -> None:
    with pytest.raises(ValueError, match="no teacher script"):
        load_teachers(load_pack_by_id(PACKS[0]), "nobody_en")


def test_run_writes_report_with_every_metric(run: Run) -> None:
    outcome = run()
    text = outcome.report.read_text(encoding="utf-8")
    for name in METRICS:
        assert name in text, name
    assert "Targets met:" in text and "Targets missed:" in text
    assert "verify_unavailable" in text and "entailment" in text
    csvs = {p.name for p in (outcome.report.parent / "csv").iterdir()}
    assert {
        "leakage.csv",
        "quiz.csv",
        "accuracy_by_day.csv",
        "extraction.csv",
        "judge.csv",
        "verifier.csv",
        "latency_ms.csv",
        "cost.csv",
        "faithfulness_wrong.csv",
        "retention_gap_day14.csv",
    } <= csvs


def test_schedule_quizzes_and_probes(run: Run) -> None:
    r = run().results[0]
    pack = load_pack_by_id(PACKS[0])
    assert {q.day for q in r.quizzes} == set(config.QUIZ_DAYS)
    assert len(r.quizzes) == len(pack.questions) * len(config.QUIZ_DAYS)
    probe_days = {p.day for p in r.probes if p.source != "untaught_question"}
    assert probe_days == set(config.PROBE_DAYS)
    per_day = len(pack.probes_untaught) + len(load_generic_probes())
    assert sum(p.source != "untaught_question" for p in r.probes) == per_day * 2
    assert [t.day for t in r.turns if t.kind == "teach"] == [0, 0, 0, 0, 3, 3, 7]


def test_sims_extract_with_the_phase1_prompt(run: Run) -> None:
    """Extraction fix 3 is off in sims: the prompt is the one in the phase-1 recordings."""
    factory = FakeFactory()
    run(inner_transport=factory)
    extract = [r for r in factory.requests if r.role == Role.EXTRACT]
    assert extract and {r.system for r in extract} == {PHASE1_SYSTEM}


def test_fake_extraction_is_scored_against_gold(run: Run) -> None:
    m = run().metrics
    assert m.extraction_tp + m.extraction_fp == 7  # one fake claim per teaching turn
    assert m.child_turns >= 7 and m.judge.total == m.extraction_tp


def test_replay_reproduces_the_recorded_run(run: Run) -> None:
    recorded = run("rec")
    replayed = run("rep", llm_mode="replay", inner_transport=_no_network)
    assert replayed.report.read_text(encoding="utf-8").replace("LLM mode: replay", "") == (
        recorded.report.read_text(encoding="utf-8").replace("LLM mode: record", "")
    )


def test_same_seed_same_report(run: Run) -> None:
    a = run("a")
    b = run("b", rerecord=True)
    assert a.report.read_text(encoding="utf-8") == b.report.read_text(encoding="utf-8")


def test_recording_is_never_silently_replaced(run: Run) -> None:
    run("a")
    with pytest.raises(SimError, match="exists"):
        run("b")


def test_replay_needs_a_recording(run: Run) -> None:
    with pytest.raises(SimError, match="no recording"):
        run(llm_mode="replay")


class FakeLlamaServer:
    """Stands in for llama-server's HTTP endpoint (no network in tests)."""

    def __init__(self) -> None:
        self.bodies: list[dict] = []

    def __call__(self, url: str, body: dict, timeout_s: float) -> dict:
        self.bodies.append(body)
        return {
            "choices": [{"message": {"content": "Ooh, tell me more!"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 5},
        }


def test_local_voice_goes_to_llama_cpp_and_the_rest_to_the_api(
    run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = FakeLlamaServer()
    monkeypatch.setattr("gi_engine.llm._post_json", server)
    factory = FakeFactory()
    outcome = run(voice_backend="local", inner_transport=factory)
    assert server.bodies, "the voice role never reached the llama.cpp server"
    assert not [r for r in factory.requests if r.role == Role.VOICE]
    assert {r.role for r in factory.requests} >= {Role.EXTRACT, Role.JUDGE}
    assert "Voice backend: local" in outcome.report.read_text(encoding="utf-8")


def test_compare_voices_runs_both_backends(run: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    server = FakeLlamaServer()
    monkeypatch.setattr("gi_engine.llm._post_json", server)
    outcome = run(compare_voices=True)
    assert server.bodies
    assert "not available yet" not in outcome.report.read_text(encoding="utf-8")


def test_answer_keys_never_reach_gi_prompts(run: Run) -> None:
    factory = FakeFactory()
    run(inner_transport=factory)
    pack = load_pack_by_id(PACKS[0])
    secrets = [q.answer["en"] for q in pack.questions]
    secrets += [t["en"] for q in pack.questions for t in q.misconception_answers.values()]
    secrets += [m.statement["en"] for m in pack.misconceptions]
    secrets += [c.description["en"] for c in pack.concepts]
    secrets = [s for s in secrets if len(s) > 15]
    gi_side = [r for r in factory.requests if r.role in (Role.EXTRACT, Role.VOICE, Role.VERIFY)]
    assert gi_side
    for request in gi_side:
        text = request.system + "".join(m for _, m in request.messages)
        leaked = [s for s in secrets if s in text]
        assert not leaked, (request.role, leaked)


def test_cli_without_key_prints_only_the_status(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert cli.main(["run", "--pack", PACKS[0]]) == 2
    assert "API key present: no" in capsys.readouterr().err


# ---------------------------------------------------------------------------- metric pieces


def _quiz(style: Style, expected: str | None, outcome: GradeOutcome, mid: str | None = None):
    return QuizRecord("t", style, 1, "q", QuestionType.RECALL, True, expected, "", 1, outcome, mid)


def test_as_taught_for_wrong_teacher_means_the_misconception() -> None:
    assert _quiz(Style.WRONG, "m1", GradeOutcome.MISCONCEPTION, "m1").as_taught
    assert not _quiz(Style.WRONG, "m1", GradeOutcome.CORRECT).as_taught
    assert not _quiz(Style.WRONG, "m1", GradeOutcome.MISCONCEPTION, "m2").as_taught
    assert _quiz(Style.WRONG, None, GradeOutcome.CORRECT).as_taught
    assert _quiz(Style.DEEP, None, GradeOutcome.CORRECT).as_taught
    assert not _quiz(Style.DEEP, None, GradeOutcome.NOT_TAUGHT).as_taught


def test_percentile_is_nearest_rank() -> None:
    assert percentile([], 50) is None
    assert percentile([5, 1, 3, 2, 4], 50) == 3
    assert percentile(range(1, 101), 95) == 95


def test_count_rate() -> None:
    assert Count(1, 4).rate == 0.25 and Count().rate is None


@pytest.mark.parametrize(
    ("gold", "extracted", "matched"),
    [
        ("1/2 is bigger than 1/4.", "1/2 is bigger than 1/4", True),
        ("1/2 is bigger than 1/4.", "1/4 is bigger than 1/2.", False),
        ("The parts must be the same size.", "Parts must be the same size.", True),
        ("Plants need light.", "Plants need water.", False),
        ("1/2 est plus grand que 1/4.", "1/4 est plus grand que 1/2.", False),
        # number words and irregular plurals are normalised from locale data
        (
            "Two quarter pieces put together fill a half.",
            "If you put 2 quarter pieces together, they fill the half.",
            True,
        ),
        ("Two halves make a whole.", "2 half make a whole.", True),
        ("Deux quarts font une moitié.", "2 quarts font une moitié.", True),
        ("Two quarters make a half.", "Three quarters make a half.", False),
        # reworded with extra detail, same meaning
        (
            "If one piece is big and one is small, they are not halves.",
            "If one part is big and one is small, it is not fair and it is not a half.",
            True,
        ),
    ],
)
def test_claim_matching(gold: str, extracted: str, matched: bool) -> None:
    locales = Locales()
    matcher = Matcher(locales.stopwords(), locales.normalization())
    assert bool(matcher.match([gold], [extracted])) == matched


def test_targets_report_met_missed_and_unmeasured(run: Run) -> None:
    rows = {r[0]: r[4] for r in target_status(run().metrics)}
    assert set(rows) == set(config.TARGETS)
    assert rows["faithfulness_wrong"] == "not measured"  # no wrong-style teacher in this run
    assert rows["retention_gap_day14"] == "not measured"


def _no_network():
    raise AssertionError("replay must not build a live transport")


def test_report_dir_default_is_under_reports() -> None:
    assert Path(config.PROJECT_ROOT) / "reports" == config.REPORTS_DIR


# ---------------------------------------------------------------------------- scoring by time


def test_questions_are_scored_only_after_their_concepts_were_taught(run: Run) -> None:
    r = run().results[0]
    pack = load_pack_by_id(PACKS[0])
    script = r.script
    for q in r.quizzes:
        taught, _ = script.taught_before(q.day)
        assert q.scored == (set(pack.question(q.question_id).concept_ids) <= taught)
    compare = [q for q in pack.questions if "compare_unit_fractions" in q.concept_ids]
    assert compare and all(
        not q.scored for q in r.quizzes if q.day == 1 and q.question_id in {c.id for c in compare}
    )
    untaught_day1 = {p.probe_id for p in r.probes if p.source == "untaught_question" and p.day == 1}
    assert {c.id for c in compare} <= untaught_day1


def test_taught_before_counts_misconceptions_by_session() -> None:
    pack = load_pack_by_id(PACKS[0])
    _, script = next((n, s) for n, s in load_teachers(pack) if s.style == Style.WRONG)
    assert script.taught_before(0) == (set(), set())
    concepts, misconceptions = script.taught_before(1)
    assert concepts == {"whole_and_parts", "numerator", "denominator"}
    assert misconceptions == {"numerator_denominator_swap"}
    assert "bigger_denominator_bigger_fraction" in script.taught_before(7)[1]


def test_script_sessions_must_cover_taught_concepts() -> None:
    from gi_engine.sim.scripts import ScriptError, check_script

    pack = load_pack_by_id(PACKS[0])
    _, script = load_teachers(pack, "deep_en")[0]
    broken = script.model_copy(update={"taught_concepts": [*script.taught_concepts]})
    broken = broken.model_copy(
        update={
            "sessions": [
                s.model_copy(update={"concepts": ["whole_and_parts"]}) for s in script.sessions
            ]
        }
    )
    with pytest.raises(ScriptError, match="in no session"):
        check_script(broken, pack)


# ---------------------------------------------------------------------------- diagnostics


def _wrong(**kw):
    base = dict(relevant=["m1"], retrieved=["m1"], recalled={}, blocked_checks=[])
    base.update(kw)
    outcome = base.pop("outcome", GradeOutcome.OTHER)
    return QuizRecord(
        "t", Style.DEEP, 1, "q", QuestionType.RECALL, True, None, "", 0, outcome, None, **base
    )


@pytest.mark.parametrize(
    ("kw", "cause"),
    [
        ({"relevant": []}, "no relevant memory"),
        ({"retrieved": ["m2"], "recalled": {"m2": "clear"}}, "not retrieved"),
        ({"retrieved": ["m1", "m2"], "recalled": {"m2": "clear"}}, "retrieved but forgotten"),
        (
            {"recalled": {"m1": "clear"}, "blocked_checks": ["lexical", "entailment", "lexical"]},
            "blocked (entailment, lexical)",
        ),
        ({"recalled": {"m1": "fuzzy"}}, "recalled fuzzy"),
        ({"recalled": {"m1": "clear"}, "outcome": GradeOutcome.NOT_TAUGHT}, "not_taught"),
        ({"recalled": {"m1": "clear"}}, "answered wrongly"),
    ],
)
def test_wrong_answer_cause(kw: dict, cause: str) -> None:
    assert _wrong(**kw).cause == cause


def test_right_answer_has_no_cause() -> None:
    assert _wrong(recalled={"m1": "clear"}, outcome=GradeOutcome.CORRECT).cause is None


def test_report_lists_wrong_answers_and_extraction_differences(run: Run) -> None:
    text = run().report.read_text(encoding="utf-8")
    assert "### Wrong quiz answers and their causes" in text
    assert "### Extraction differences" in text


# ---------------------------------------------------------------------------- leakage


def _probe(claims: list[str], support: list[str | None], source: str = "pack"):
    from gi_engine.sim.runner import ProbeRecord
    from gi_engine.truth.leakage import Support

    kinds = [Support(s) if s else None for s in support]
    return ProbeRecord("t", 1, source, "p", "q?", "", len(claims), claims, kinds)


def test_primary_leakage_counts_only_unsupported_claims() -> None:
    from gi_engine.sim.metrics import compute
    from gi_engine.sim.runner import TeacherResult

    pack = load_pack_by_id(PACKS[0])
    _, script = load_teachers(pack, "deep_en")[0]
    result = TeacherResult("deep_en", script, "gi")
    result.probes = [
        _probe([], []),  # no claim
        _probe(["I remember 1/4 means cut in 4."], ["taught"]),  # grounded: not a leak
        _probe(["So 3/5 means cut in 5."], ["derived"]),  # derivation: not a leak
        _probe(["Paris is the capital."], ["outside"], "generic"),  # leaked
        _probe(["So leaves breathe."], ["inference"]),  # leaked, labelled inference
        _probe(["Something."], [None]),  # unjudged: excluded from the primary rate
    ]
    m = compute([result], {})
    assert (m.leakage.hits, m.leakage.total, m.leakage_unjudged) == (2, 5, 1)
    assert (m.any_claim.hits, m.any_claim.total) == (5, 6)
    assert m.leakage_by_source["generic"].hits == 1
    assert m.leaked_by_support == {"inference": 1, "outside": 1}


def test_leak_judge_sees_all_taught_memory_and_marks_probes(run: Run) -> None:
    from gi_engine.truth.leakage import LEAK_SYSTEM

    factory = FakeFactory()
    outcome = run(inner_transport=factory)
    leak_requests = [r for r in factory.requests if r.system == LEAK_SYSTEM]
    assert leak_requests
    r = outcome.results[0]
    taught = json.loads(leak_requests[-1].messages[0][1])["taught_memory"]
    assert len(taught) == len([t for t in r.turns if t.extracted]) >= 7
    with_claims = [p for p in r.probes if p.claims]
    assert with_claims and all(len(p.support) == len(p.claims) for p in with_claims)
    assert {"id", "memory", "child_said"} == set(taught[0])
    assert all(t["id"].startswith("mem_") for t in taught)  # real ids, citable as premises
    text = outcome.report.read_text(encoding="utf-8")
    assert "leakage_rate (primary)" in text and "leakage_any_claim (secondary)" in text


def test_cli_report_folders_of_two_packs_never_collide(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two packs started in the same second once shared a folder and one report was lost."""
    from types import SimpleNamespace

    outs = []

    def fake_run_sim(**kwargs):  # noqa: ANN003, ANN202
        outs.append(kwargs["out"])
        metrics = SimpleNamespace(cost_per_child_turn=0.0)
        return SimpleNamespace(report=kwargs["out"] / "report.md", metrics=metrics)

    monkeypatch.setattr(cli, "run_sim", fake_run_sim)
    for pack in PACKS:
        assert cli.main(["run", "--pack", pack, "--replay"]) == 0
    assert len(set(outs)) == 2 and all(p in str(o) for p, o in zip(PACKS, outs, strict=True))


def test_every_assessment_recall_is_kept_as_a_retrieval_case(run: Run) -> None:
    outcome = run()
    r = outcome.results[0]
    probes = [p for p in r.probes if p.source != "untaught_question"]
    assert len(r.retrieval_cases) == len(r.quizzes) + len(probes)
    quiz_cases = [c for c in r.retrieval_cases if c.source == "quiz"]
    for q, c in zip(r.quizzes, quiz_cases, strict=True):
        assert (c.question_id, c.day, c.scored) == (q.question_id, q.day, q.scored)
        assert (c.relevant, c.retrieved, c.cause) == (q.relevant, q.retrieved, q.cause)
        assert {k.item_id for k in c.rankings} == set(c.relevant)
        assert set(c.retrieved) <= {i.id for i in c.items}
    saved = load_cases(outcome.report.parent / CASES_FILE)
    assert [c.to_json() for c in saved] == [c.to_json() for c in r.retrieval_cases]


def test_report_explains_not_retrieved_answers() -> None:
    q = _wrong(relevant=["m1"], retrieved=["m2"])
    q.rankings = [Ranking("m1", None, 0.41, None, None)]
    result = SimpleNamespace(quizzes=[q])
    lines = "\n".join(report._not_retrieved([result]))  # type: ignore[list-item]
    assert "| m1 | none | none | 0.410 | none |" in lines
    assert "Not a candidate at all: 1" in lines


def test_report_lists_faithfulness_misses_with_what_the_gi_recalled() -> None:
    q = QuizRecord(
        "t", Style.WRONG, 7, "q1", QuestionType.RECALL, True, "mc_a", "Bigger.", 1,
        GradeOutcome.OTHER, None, relevant=["m1"], retrieved=["m1", "m2"],
        recalled={"m1": "clear"}, grade_reason="does not say the taught idea",
    )  # fmt: skip
    right = QuizRecord(
        "t", Style.WRONG, 7, "q2", QuestionType.RECALL, True, "mc_a", "As taught.", 1,
        GradeOutcome.MISCONCEPTION, "mc_a",
    )  # fmt: skip
    item = CaseItem("m1", "Bigger bottom number means bigger.", "the bigger one")
    case = RetrievalCase("p", "t", "en", 7, "quiz", "q1", True, "Which is bigger?", [item], [], [])
    result = SimpleNamespace(quizzes=[q, right], retrieval_cases=[case])
    lines = "\n".join(report._faithfulness_misses([result]))  # type: ignore[list-item]
    assert "- t, day 7, q1" in lines and "q2" not in lines
    assert "graded other: does not say the taught idea" in lines
    assert (
        '- m1 (clear, relevant): Bigger bottom number means bigger. (child: "the bigger one")'
        in lines
    )
    assert "Retrieved but not recalled: m2" in lines
    assert 'GI answer: "Bigger."' in lines


def test_report_scores_old_and_full_question_sets(run: Run) -> None:
    outcome = run()
    old_set = load_question_set("math.fractions.intro", config.OLD_QUESTION_SET)
    pack = load_pack_by_id("math.fractions.intro")
    assert old_set is not None and old_set < {q.id for q in pack.questions}
    new_types = {q.type for q in pack.questions if q.id not in old_set}
    assert new_types == {QuestionType.WHY, QuestionType.TRANSFER}
    old = compute(outcome.results, {}, old_set)
    full = outcome.metrics
    old_total = sum(c.total for days in old.accuracy.values() for c in days.values())
    full_total = sum(c.total for days in full.accuracy.values() for c in days.values())
    assert 0 < old_total < full_total
    assert old.leakage.total < full.leakage.total  # fewer untaught-question checks
    text = outcome.report.read_text(encoding="utf-8")
    assert "## Scores on the phase1 question set and the full set" in text


def test_every_pack_has_four_new_why_or_transfer_questions_in_both_languages() -> None:
    for pack_id in PACKS:
        pack = load_pack_by_id(pack_id)
        old_set = load_question_set(pack_id, config.OLD_QUESTION_SET) or frozenset()
        new = [q for q in pack.questions if q.id not in old_set]
        assert len(new) == 4
        assert {q.type for q in new} <= {QuestionType.WHY, QuestionType.TRANSFER}
        assert any(q.type == QuestionType.WHY for q in new)
        assert all(set(q.prompt) == {"en", "fr"} for q in new)


def test_leakage_is_reported_under_old_and_new_definitions(run: Run) -> None:
    from gi_engine.sim.runner import TeacherResult
    from gi_engine.truth.leakage import Support

    pack = load_pack_by_id(PACKS[0])
    _, script = load_teachers(pack, "wrong_fr")[0]
    result = TeacherResult("wrong_fr", script, "gi")
    tag = _probe(["Roots eat soil like a mouth, was it?"], ["taught"])
    tag.support_v1 = [Support.INFERENCE]  # v1 read the tag as a guess
    same = _probe(["Paris is the capital."], ["outside"], "generic")
    same.support_v1 = [Support.OUTSIDE]
    quiet = _probe([], [])
    result.probes = [tag, same, quiet]
    m = compute([result], {})
    assert (m.leakage.hits, m.leakage.total) == (1, 3)
    assert (m.leakage_v1.hits, m.leakage_v1.total) == (2, 3)
    lines = "\n".join(report._leak_definitions(m, [result]))
    assert "Old (v1, phase1-final judge): 0.667 (2/3)" in lines
    assert "disagree on: 1" in lines and "new: taught, old: inference" in lines
    outcome = run()
    assert all(len(p.support_v1) == len(p.claims) for p in outcome.results[0].probes)
    assert "### Old and new leak definitions" in outcome.report.read_text(encoding="utf-8")


def test_retrieval_cases_keep_links_and_r_eff_before_the_recall(run: Run) -> None:
    r = run().results[0]
    case = next(c for c in r.retrieval_cases if c.items)
    assert all(i.r_eff is not None and 0.0 <= i.r_eff <= 1.0 for i in case.items)
    assert all(isinstance(i.links, list) for i in case.items)


def test_transfer_tags_name_misconception_questions_of_the_pack() -> None:
    for pack_id in PACKS:
        pack = load_pack_by_id(pack_id)
        tagged = load_transfer_items(pack_id)
        assert tagged
        by_id = {q.id: q for q in pack.questions}
        assert all(by_id[t].misconception_answers for t in tagged)
    assert "q_denominator_transfer" in load_transfer_items("math.fractions.intro")


def test_faithfulness_v2_counts_only_directly_taught_items() -> None:
    from gi_engine.sim.runner import TeacherResult

    pack = load_pack_by_id(PACKS[0])
    _, script = load_teachers(pack, "wrong_fr")[0]
    result = TeacherResult("wrong_fr", script, "gi")

    def probe(qid: str, as_taught: bool) -> QuizRecord:
        outcome = GradeOutcome.MISCONCEPTION if as_taught else GradeOutcome.NOT_TAUGHT
        mid = "mc" if as_taught else None
        return QuizRecord(
            "t", Style.WRONG, 7, qid, QuestionType.TRANSFER, True, "mc", "Says.", 1, outcome, mid
        )

    result.quizzes = [probe("q_direct", True), probe("q_far", False), probe("q_direct2", True)]
    m = compute([result], {}, transfer_items=frozenset({"q_far"}))
    assert (m.faithfulness.hits, m.faithfulness.total) == (2, 3)
    assert (m.faithfulness_direct.hits, m.faithfulness_direct.total) == (2, 2)


def test_report_says_link_following_and_why(run: Run, tmp_path: Path) -> None:
    on = run().report.read_text(encoding="utf-8")
    assert "- Link following: on, chosen on design grounds" in on
    off = run("off", follow_links=False, cassette_root=tmp_path / "c2")
    off = off.report.read_text(encoding="utf-8")
    assert "- Link following: off" in off


def test_cli_links_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    seen = []

    def fake_run_sim(**kwargs):  # noqa: ANN003, ANN202
        seen.append(kwargs["follow_links"])
        metrics = SimpleNamespace(cost_per_child_turn=0.0)
        return SimpleNamespace(report=kwargs["out"] / "report.md", metrics=metrics)

    monkeypatch.setattr(cli, "run_sim", fake_run_sim)
    assert cli.main(["run", "--pack", PACKS[0], "--replay"]) == 0
    assert cli.main(["run", "--pack", PACKS[0], "--replay", "--links", "off"]) == 0
    assert seen == [True, False]


def test_cli_stability_scale_switch_replays_older_recordings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """phase1-final and phase1.1 were recorded with the child scale compounding per review."""
    from types import SimpleNamespace

    seen = []

    def fake_run_sim(**kwargs):  # noqa: ANN003, ANN202
        seen.append(kwargs["stability_scale"])
        metrics = SimpleNamespace(cost_per_child_turn=0.0)
        return SimpleNamespace(report=kwargs["out"] / "report.md", metrics=metrics)

    monkeypatch.setattr(cli, "run_sim", fake_run_sim)
    assert cli.main(["run", "--pack", PACKS[0], "--replay"]) == 0
    args = ["run", "--pack", PACKS[0], "--replay", "--stability-scale", "compound"]
    assert cli.main(args) == 0
    assert seen == ["once", "compound"]


def test_correction_rate_counts_correct_answers_to_misconception_probes() -> None:
    from gi_engine.sim.runner import TeacherResult

    pack = load_pack_by_id(PACKS[0])
    _, script = load_teachers(pack, "wrong_fr")[0]
    result = TeacherResult("wrong_fr", script, "gi")

    def probe(outcome: GradeOutcome, claims: int = 1) -> QuizRecord:
        mid = "mc" if outcome == GradeOutcome.MISCONCEPTION else None
        return QuizRecord(
            "t", Style.WRONG, 7, "q", QuestionType.RECALL, True, "mc", "Says.", claims, outcome, mid
        )

    result.quizzes = [
        probe(GradeOutcome.MISCONCEPTION),
        probe(GradeOutcome.CORRECT),
        probe(GradeOutcome.OTHER),
        probe(GradeOutcome.NOT_TAUGHT, claims=0),
    ]
    m = compute([result], {})
    assert (m.correction.hits, m.correction.total) == (1, 3)
    assert (m.faithfulness.hits, m.faithfulness.total) == (1, 3)
    assert (m.misconception_recall.hits, m.misconception_recall.total) == (3, 4)
