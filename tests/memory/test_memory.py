from __future__ import annotations

from datetime import timedelta

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventKind
from gi_engine.memory import (
    LinkKind,
    MemoryEngine,
    MemorySession,
    RecallStrength,
    Status,
    StoreKind,
    TeachAction,
    TeachingQuality,
)
from gi_engine.memory import config as mc
from gi_engine.memory.fsrs_adapter import Grade
from gi_engine.rng import make_rng

from .conftest import AGENT, FixedRng, TeachFn, build_engine, claim, link_to

ALWAYS = 0.0  # a draw that recalls any item with R_eff > 0
NEVER = 0.999999  # a draw that fails any item with R_eff < 1


# --------------------------------------------------------------------------- encoding


def test_teaching_quality_sets_first_grade(engine: MemoryEngine) -> None:
    shallow, adequate, elaborated = engine.teach(
        AGENT,
        [
            claim("plants need water"),
            claim("plants need light because they make food", reason=True),
            claim("roots drink water like a straw", reason=True, example=True),
        ],
    )
    qualities = [
        engine.item(o.item_id).elaboration.quality for o in (shallow, adequate, elaborated)
    ]
    assert qualities == [
        TeachingQuality.SHALLOW,
        TeachingQuality.ADEQUATE,
        TeachingQuality.ELABORATED,
    ]
    grades = [e.payload["first_grade"] for e in engine._events.all(kind=EventKind.ENCODE)]
    assert grades == ["hard", "good", "easy"]
    stabilities = [engine.item(o.item_id).card.stability for o in (shallow, adequate, elaborated)]
    assert stabilities[0] < stabilities[1] < stabilities[2]


def test_new_items_start_fast_active_with_review_day(
    engine: MemoryEngine, clock: FakeClock
) -> None:
    item = engine.item(engine.teach(AGENT, [claim("plants need water")])[0].item_id)
    assert item.store == StoreKind.FAST and item.status == Status.ACTIVE
    assert item.reviewed_days == [clock.now().date()]


def test_child_stability_scale_halves_fsrs_stability(clock: FakeClock) -> None:
    engine = build_engine(clock)
    item = engine.item(engine.teach(AGENT, [claim("plants need water")])[0].item_id)
    raw = engine.fsrs.review(engine.fsrs.new_card(clock.now()), Grade.HARD, clock.now(), 1.0)
    assert item.card.stability == raw.stability * mc.CHILD_STABILITY_SCALE


def _stabilities(clock: FakeClock, minutes: list[int], **options: object) -> list[float]:
    """Encoded (shallow: Hard) at the clock's time, then a clear recall (Good) at each minute."""
    engine = build_engine(FakeClock(clock.now()), **options)
    item = engine.item(engine.teach(AGENT, [claim("4 plus 4 is 7")])[0].item_id)
    out = [item.card.stability]
    for m in minutes:
        item = engine._review(item, Grade.GOOD, clock.now() + timedelta(minutes=m), "test")
        out.append(item.card.stability)
    return [round(s, 4) for s in out]  # type: ignore[arg-type]


def test_successful_same_day_recalls_never_lower_stability(clock: FakeClock) -> None:
    """The playground of 2026-12-12: seven clear recalls within minutes took "4 plus 4 is 7"
    from 0.65 to 0.02 while the child scale compounded. Applied once, FSRS's short-term gain
    (a factor of at least 1 for a successful review) holds."""
    seven = [40 + i for i in range(7)]
    fixed = _stabilities(clock, seven)
    assert all(b >= a for a, b in zip(fixed, fixed[1:], strict=False))
    assert fixed == [0.6465, 0.6679, 0.6886, 0.7084, 0.7275, 0.7458, 0.7632, 0.7799]
    # The old behaviour, kept to replay runs recorded with it: the logged values exactly.
    old = _stabilities(clock, seven, stability_scale="compound")
    assert old == [0.6465, 0.3496, 0.1968, 0.1151, 0.0697, 0.0436, 0.0282, 0.0187]


def test_spaced_recalls_match_the_scale_applied_once(clock: FakeClock) -> None:
    """Days 0, 1, 3, 7: FSRS on the unscaled stability, its result halved once per review."""
    from fsrs import Card, Rating, Scheduler, State

    scheduler = Scheduler(learning_steps=(), relearning_steps=(), enable_fuzzing=False)
    card = Card(card_id=1, state=State.Learning, step=0, due=clock.now())
    expected = []
    for day, rating in ((0, Rating.Hard), (1, Rating.Good), (3, Rating.Good), (7, Rating.Good)):
        card, _ = scheduler.review_card(
            card, rating, review_datetime=clock.now() + timedelta(days=day)
        )
        expected.append(round(card.stability * mc.CHILD_STABILITY_SCALE, 4))
    days = [d * 24 * 60 for d in (1, 3, 7)]
    assert _stabilities(clock, days) == expected == [0.6465, 2.273, 5.2363, 10.5179]
    assert _stabilities(clock, days, stability_scale="compound") == [0.6465, 1.8053, 3.697, 6.8517]


def test_an_unknown_stability_scale_mode_is_an_error(clock: FakeClock) -> None:
    with pytest.raises(ValueError):
        build_engine(clock, stability_scale="twice")


def test_claim_links_are_stored_on_both_items(engine: MemoryEngine) -> None:
    main, reason = engine.teach(
        AGENT,
        [
            claim("plants need light", reason=True, links=[link_to(1)]),
            claim("light helps plants make food"),
        ],
    )
    a, b = engine.item(main.item_id), engine.item(reason.item_id)
    assert [(lk.target_id, lk.kind) for lk in a.links] == [(b.id, LinkKind.BECAUSE)]
    assert [(lk.target_id, lk.kind) for lk in b.links] == [(a.id, LinkKind.BECAUSE)]
    # The because-link is the reason: counted once, as has_reason, not again as a link.
    assert a.elaboration.has_reason and a.elaboration.declared_links == 0
    assert a.elaboration.quality == TeachingQuality.ADEQUATE


def test_wrong_teaching_is_stored_as_taught(engine: MemoryEngine) -> None:
    item = engine.item(engine.teach(AGENT, [claim("1/4 is bigger than 1/2")])[0].item_id)
    assert item.claim == "1/4 is bigger than 1/2"
    assert not any("correct" in f for f in type(item).model_fields)


# --------------------------------------------------------------------------- forgetting


def test_elaborated_beats_shallow_at_day_7_and_14(engine: MemoryEngine, clock: FakeClock) -> None:
    shallow = engine.teach(AGENT, [claim("the bottom number is the pieces")])[0].item_id
    deep = engine.teach(AGENT, [claim("the top number is parts taken", reason=True, example=True)])[
        0
    ].item_id
    start = clock.now()
    for day in (7, 14):
        at = start + timedelta(days=day)
        assert engine.r_eff(deep, at) > engine.r_eff(shallow, at)


def test_retrievability_falls_over_time(
    engine: MemoryEngine, teach_one: TeachFn, clock: FakeClock
) -> None:
    item = teach_one("plants need water")
    r = [engine.r_eff(item, clock.now() + timedelta(days=d)) for d in (0, 1, 3, 7, 14)]
    assert r[0] == 1.0
    assert all(a > b for a, b in zip(r, r[1:], strict=False))


def test_spaced_reviews_beat_massed_reviews(clock: FakeClock) -> None:
    def stability_after(review_days: list[int]) -> float:
        engine = build_engine(FakeClock(clock.now()))
        item = engine.item(engine.teach(AGENT, [claim("roots take water")])[0].item_id)
        start = clock.now()
        for day in review_days:
            item = engine._review(item, Grade.GOOD, start + timedelta(days=day, hours=1), "test")
        assert item.card.stability is not None
        return item.card.stability

    assert stability_after([1, 3, 7]) > stability_after([0, 0, 0])


def test_two_strong_links_raise_r_eff(engine: MemoryEngine, clock: FakeClock) -> None:
    alone = engine.teach(AGENT, [claim("leaves make the food")])[0].item_id
    linked, *_ = engine.teach(
        AGENT,
        [
            claim("leaves make food", links=[link_to(1), link_to(2, LinkKind.EXAMPLE_OF)]),
            claim("light helps make food", reason=True, example=True),
            claim("a bean leaf catches sun", reason=True, example=True),
        ],
    )
    later = clock.now() + timedelta(days=10)
    # Same first grade for both (one declared link counts like a reason: adequate vs shallow
    # would differ), so compare against the raw R of the linked item itself.
    item = engine.item(linked.item_id)
    raw_r = engine.fsrs.retrievability(item.card, later)
    assert engine.r_eff(linked.item_id, later) > raw_r
    assert engine.fsrs.retrievability(engine.item(alone).card, later) == engine.r_eff(alone, later)


def test_links_to_superseded_items_give_no_support(engine: MemoryEngine, clock: FakeClock) -> None:
    main, other = engine.teach(
        AGENT,
        [claim("water goes up the stem", links=[link_to(1)]), claim("roots drink water")],
    )
    later = clock.now() + timedelta(days=5)
    supported = engine.r_eff(main.item_id, later)
    engine._supersede(other.item_id, main.item_id, clock.now(), reason="test")
    assert engine.r_eff(main.item_id, later) < supported


# --------------------------------------------------------------------------- recall


def test_recall_finds_relevant_items_only(engine: MemoryEngine, teach_one: TeachFn) -> None:
    water = teach_one("plants need water to grow")
    teach_one("the bottom number tells the pieces")
    got = engine.recall(AGENT, "what do plants need?", rng=FixedRng([ALWAYS] * 8))
    assert [r.item.id for r in got] == [water]


def test_recall_strength_thresholds(
    engine: MemoryEngine, clock: FakeClock, teach_one: TeachFn
) -> None:
    item = teach_one("plants need water")
    clock.advance(days=0)
    (fresh,) = engine.recall(AGENT, "plants water", rng=FixedRng([ALWAYS]))
    assert fresh.strength == RecallStrength.CLEAR and fresh.r_eff >= mc.CLEAR_THRESHOLD

    clock.advance(days=30)
    r_eff = engine.r_eff(item, clock.now())
    assert r_eff < mc.CLEAR_THRESHOLD
    (old,) = engine.recall(AGENT, "plants water", rng=FixedRng([ALWAYS]))
    assert old.strength == RecallStrength.FUZZY and old.fuzzy

    clock.advance(days=30)
    assert engine.recall(AGENT, "plants water", rng=FixedRng([NEVER])) == []


def test_every_recall_is_a_review(
    engine: MemoryEngine, clock: FakeClock, teach_one: TeachFn
) -> None:
    item = teach_one("plants need water")
    clock.advance(days=2)
    before = engine.item(item).card.stability
    engine.recall(AGENT, "plants water", rng=FixedRng([ALWAYS]))
    after = engine.item(item)
    assert after.card.stability != before
    assert clock.now().date() in after.reviewed_days
    reviews = engine._events.all(kind=EventKind.REVIEW)
    assert reviews[-1].payload["reason"].startswith("recall_")
    (recall_event,) = engine._events.all(kind=EventKind.RECALL)
    assert recall_event.payload["attempts"][0]["outcome"] in {"clear", "fuzzy"}


def test_failed_recall_is_not_a_review(
    engine: MemoryEngine, clock: FakeClock, teach_one: TeachFn
) -> None:
    item = teach_one("plants need water")
    clock.advance(days=40)
    before = engine.item(item).card
    assert engine.recall(AGENT, "plants water", rng=FixedRng([NEVER])) == []
    assert engine.item(item).card == before


def test_reteach_after_failed_recall_reviews_again_without_new_item(
    engine: MemoryEngine, clock: FakeClock, teach_one: TeachFn
) -> None:
    item = teach_one("plants need water to live")
    clock.advance(days=20)
    session = MemorySession(AGENT, "s1")
    engine.recall(AGENT, "plants water", rng=FixedRng([NEVER]), session=session)
    assert item in session.failed

    count = len(engine.items(AGENT))
    (outcome,) = engine.teach(AGENT, [claim("plants need water", reteach_of=item)], session=session)
    assert outcome.action == TeachAction.RETAUGHT and outcome.item_id == item
    assert len(engine.items(AGENT)) == count
    assert engine._events.all(kind=EventKind.REVIEW)[-1].payload["grade"] == "again"
    assert item not in session.failed


def test_reteach_of_an_item_that_did_not_fail_is_a_good_review(
    engine: MemoryEngine, teach_one: TeachFn
) -> None:
    item = teach_one("plants need water to live")
    session = MemorySession(AGENT, "s1")
    (outcome,) = engine.teach(AGENT, [claim("plants need water", reteach_of=item)], session=session)
    assert outcome.action == TeachAction.REPEATED and outcome.item_id == item
    assert engine._events.all(kind=EventKind.REVIEW)[-1].payload["grade"] == "good"


# Pairs whose words overlap (fully, for reversals) but whose meaning is opposite.
OPPOSITES = [
    ("1/4 is bigger than 1/2", "1/2 is bigger than 1/4"),
    ("plants need light", "plants do not need light"),
    ("1/4 est plus grand que 1/2", "1/2 est plus grand que 1/4"),
    ("les plantes ont besoin de lumière", "les plantes n'ont pas besoin de lumière"),
]


@pytest.mark.parametrize(("taught", "opposite"), OPPOSITES)
def test_word_overlap_never_decides_reteach(
    engine: MemoryEngine, clock: FakeClock, teach_one: TeachFn, taught: str, opposite: str
) -> None:
    item = teach_one(taught)
    clock.advance(days=20)
    session = MemorySession(AGENT, "s1")
    engine.recall(AGENT, taught, rng=FixedRng([NEVER] * 8), session=session)
    assert item in session.failed

    # Overlap only nominates the failed item so the extraction model can see it...
    assert [i.id for i in engine.reteach_candidates(opposite, session)] == [item]
    card_before = engine.item(item).card
    # ...but without the model's reteach_of decision, the opposite claim is a new item.
    (outcome,) = engine.teach(AGENT, [claim(opposite)], session=session)
    assert outcome.action == TeachAction.ENCODED and outcome.item_id != item
    assert engine.item(item).card == card_before  # no review of the old item
    assert all(e.payload["reason"] != "retaught" for e in engine._events.all(kind=EventKind.REVIEW))


@pytest.mark.parametrize(("taught", "opposite"), OPPOSITES)
def test_opposite_marked_as_correction_is_a_correction(
    engine: MemoryEngine, clock: FakeClock, teach_one: TeachFn, taught: str, opposite: str
) -> None:
    item = teach_one(taught)
    session = MemorySession(AGENT, "s1")
    engine.recall(AGENT, taught, rng=FixedRng([ALWAYS] * 8), session=session)
    (outcome,) = engine.teach(AGENT, [claim(opposite, correction_of=item)], session=session)
    assert outcome.action == TeachAction.SUPERSEDED and outcome.target_id == item


def test_unrelated_words_are_not_reteach_candidates(
    engine: MemoryEngine, clock: FakeClock, teach_one: TeachFn
) -> None:
    teach_one("plants need water to live")
    clock.advance(days=20)
    session = MemorySession(AGENT, "s1")
    engine.recall(AGENT, "plants water", rng=FixedRng([NEVER]), session=session)
    assert engine.reteach_candidates("leaves are green", session) == []
    (outcome,) = engine.teach(AGENT, [claim("leaves are green")], session=session)
    assert outcome.action == TeachAction.ENCODED


def test_same_seed_and_clock_give_identical_recall_sequences(clock: FakeClock) -> None:
    def run() -> list[tuple[str, str, float]]:
        local = FakeClock(clock.now())
        engine = build_engine(local, seed=11)
        rng = make_rng(11, "recall")
        engine.teach(AGENT, [claim("plants need water"), claim("plants need light", reason=True)])
        engine.teach(AGENT, [claim("plants need air through leaves", example=True)])
        out = []
        for day in (1, 3, 7, 14, 30):
            local.set(clock.now() + timedelta(days=day))
            for r in engine.recall(AGENT, "what do plants need", rng=rng):
                out.append((r.item.claim, r.strength.value, round(r.r_eff, 9)))
        return out

    first, second = run(), run()
    assert first == second and len(first) > 0


# --------------------------------------------------------------------------- consolidation


def test_consolidation_moves_qualifying_items_with_boost_once(
    engine: MemoryEngine, clock: FakeClock, teach_one: TeachFn
) -> None:
    spaced = teach_one("plants need water")
    unspaced = teach_one("leaves are green")
    clock.advance(days=1)
    engine.recall(AGENT, "plants water", rng=FixedRng([ALWAYS]))  # second review day
    before = engine.item(spaced).card.stability
    assert before is not None

    result = engine.consolidate(AGENT)
    assert result.moved_to_slow == [spaced]
    moved = engine.item(spaced)
    assert (
        moved.store == StoreKind.SLOW and moved.card.stability == before * mc.SLOW_STABILITY_BOOST
    )
    assert engine.item(unspaced).store == StoreKind.FAST

    clock.advance(hours=mc.CONSOLIDATION_MIN_GAP_HOURS)
    engine.consolidate(AGENT)
    assert engine.item(spaced).card.stability == before * mc.SLOW_STABILITY_BOOST


def test_linked_items_with_good_r_eff_move_to_slow(engine: MemoryEngine) -> None:
    hub, *_ = engine.teach(
        AGENT,
        [
            claim("plants need light", links=[link_to(1), link_to(2, LinkKind.EXAMPLE_OF)]),
            claim("light makes food"),
            claim("a sunny window"),
        ],
    )
    assert hub.item_id in engine.consolidate(AGENT).moved_to_slow


def test_stale_fast_items_lose_stability_once(
    engine: MemoryEngine, clock: FakeClock, teach_one: TeachFn
) -> None:
    item = teach_one("leaves are green")
    before = engine.item(item).card.stability
    assert before is not None
    clock.advance(days=3)
    assert engine.consolidate(AGENT).decayed == []  # not older than 3 days yet
    clock.advance(hours=1)
    assert engine.consolidate(AGENT).decayed == [item]
    expected = before * (1 - mc.FAST_STALE_STABILITY_LOSS)
    assert engine.item(item).card.stability == expected
    clock.advance(days=2)
    engine.consolidate(AGENT)
    assert engine.item(item).card.stability == expected


def test_consolidation_due_only_after_gap(engine: MemoryEngine, clock: FakeClock) -> None:
    assert engine.consolidate_if_due(AGENT) is not None
    clock.advance(hours=7)
    assert engine.consolidate_if_due(AGENT) is None
    clock.advance(hours=1)
    assert engine.consolidate_if_due(AGENT) is not None
    assert len(engine._events.all(kind=EventKind.CONSOLIDATION)) == 2


# --------------------------------------------------------------------------- reconsolidation


def _recall_into(engine: MemoryEngine, session: MemorySession, cue: str) -> None:
    engine.recall(AGENT, cue, rng=FixedRng([ALWAYS] * 8), session=session)


def test_correction_while_reactivated_supersedes(engine: MemoryEngine, clock: FakeClock) -> None:
    old, other = engine.teach(
        AGENT, [claim("1/4 is bigger than 1/2", links=[link_to(1)]), claim("4 is more than 2")]
    )
    clock.advance(days=1)
    session = MemorySession(AGENT, "s1")
    _recall_into(engine, session, "is 1/4 bigger than 1/2")
    for _ in range(mc.REACTIVATION_WINDOW_TURNS):
        session.next_turn()

    (fix,) = engine.teach(
        AGENT, [claim("1/2 is bigger than 1/4", correction_of=old.item_id)], session=session
    )
    assert fix.action == TeachAction.SUPERSEDED and fix.target_id == old.item_id
    superseded, new = engine.item(old.item_id), engine.item(fix.item_id)
    assert superseded.status == Status.SUPERSEDED and superseded.superseded_by == new.id
    assert new.status == Status.ACTIVE
    assert [lk.target_id for lk in new.links] == [other.item_id]
    encode = engine._events.all(kind=EventKind.ENCODE)[-1].payload
    assert encode["first_grade"] == "good"
    recalled = engine.recall(AGENT, "1/2 1/4 bigger", rng=FixedRng([ALWAYS] * 8))
    assert old.item_id not in [r.item.id for r in recalled]


def test_correction_while_inactive_creates_conflict(engine: MemoryEngine, clock: FakeClock) -> None:
    old = engine.teach(AGENT, [claim("1/4 is bigger than 1/2")])[0].item_id
    session = MemorySession(AGENT, "s1")
    _recall_into(engine, session, "1/4 bigger 1/2")
    for _ in range(mc.REACTIVATION_WINDOW_TURNS + 1):
        session.next_turn()  # outside the window now

    (fix,) = engine.teach(
        AGENT, [claim("1/2 is bigger than 1/4", correction_of=old)], session=session
    )
    assert fix.action == TeachAction.CONFLICT
    a, b = engine.item(old), engine.item(fix.item_id)
    assert a.status == b.status == Status.CONFLICTING
    assert a.conflicts_with == [b.id] and b.conflicts_with == [a.id]
    both = engine.recall(AGENT, "1/2 1/4 bigger", rng=FixedRng([ALWAYS] * 8))
    assert {r.item.id for r in both} == {old, fix.item_id}


def test_correction_without_session_creates_conflict(engine: MemoryEngine) -> None:
    old = engine.teach(AGENT, [claim("plants eat soil")])[0].item_id
    (fix,) = engine.teach(AGENT, [claim("plants make their food", correction_of=old)])
    assert fix.action == TeachAction.CONFLICT


def test_conflict_resolves_when_corrected_again_while_reactivated(
    engine: MemoryEngine, clock: FakeClock
) -> None:
    old = engine.teach(AGENT, [claim("1/4 is bigger than 1/2")])[0].item_id
    first_fix = engine.teach(AGENT, [claim("1/2 is bigger than 1/4", correction_of=old)])[0]
    clock.advance(days=1)
    session = MemorySession(AGENT, "s2")
    _recall_into(engine, session, "1/4 1/2 bigger")
    second_fix = engine.teach(
        AGENT, [claim("a half is bigger than a quarter", correction_of=old)], session=session
    )[0]
    assert second_fix.action == TeachAction.SUPERSEDED
    assert engine.item(old).status == Status.SUPERSEDED
    assert engine.item(first_fix.item_id).status == Status.ACTIVE
    assert engine.item(first_fix.item_id).conflicts_with == []
    assert engine._events.all(kind=EventKind.CONFLICT_RESOLVED)


def _make_conflict(
    engine: MemoryEngine, clock: FakeClock, weak_stability: float
) -> tuple[str, str]:
    old = engine.teach(AGENT, [claim("plants eat soil")])[0].item_id
    weak = engine.item(old)
    weak.card.stability = weak_stability
    engine._items.put(weak)
    clock.advance(days=30)
    fix = engine.teach(
        AGENT,
        [claim("plants make their own food", reason=True, example=True, correction_of=old)],
    )[0].item_id
    return old, fix


def test_conflict_resolves_after_two_sessions_relatively_weaker(
    engine: MemoryEngine, clock: FakeClock
) -> None:
    old, fix = _make_conflict(engine, clock, weak_stability=0.01)
    assert engine.r_eff(old, clock.now()) < mc.CONFLICT_WEAKER_RATIO * engine.r_eff(
        fix, clock.now()
    )
    engine.start_session(AGENT, "s1")
    assert engine.item(old).status == Status.CONFLICTING  # one session is not enough
    assert engine.item(old).weaker_sessions == {fix: 1}

    clock.advance(days=1)
    engine.start_session(AGENT, "s2")
    assert engine.item(old).status == Status.SUPERSEDED
    assert engine.item(old).superseded_by == fix
    assert engine.item(fix).status == Status.ACTIVE
    (resolved,) = engine._events.all(kind=EventKind.CONFLICT_RESOLVED)
    assert resolved.payload["reason"] == "relatively_weaker"
    assert resolved.payload["sessions"] == mc.CONFLICT_WEAKER_SESSIONS


def test_conflict_check_counts_each_session_once(engine: MemoryEngine, clock: FakeClock) -> None:
    old, fix = _make_conflict(engine, clock, weak_stability=0.01)
    engine.start_session(AGENT, "s1")
    engine.check_conflicts(AGENT, "s1", clock.now())
    engine.check_conflicts(AGENT, "s1", clock.now())
    assert engine.item(old).status == Status.CONFLICTING
    assert engine.item(old).weaker_sessions == {fix: 1}


def test_conflict_streak_must_be_consecutive(engine: MemoryEngine, clock: FakeClock) -> None:
    old, fix = _make_conflict(engine, clock, weak_stability=0.01)
    engine.start_session(AGENT, "s1")
    assert engine.item(old).weaker_sessions == {fix: 1}

    # The child reinforces the old idea: it is no longer much weaker at the next session.
    engine.teach(AGENT, [claim("plants eat soil", reteach_of=old)])
    clock.advance(days=1)
    engine.start_session(AGENT, "s2")
    assert engine.item(old).weaker_sessions == {fix: 0}
    assert engine.item(old).status == Status.CONFLICTING


def test_conflict_holds_while_both_sides_comparable(engine: MemoryEngine, clock: FakeClock) -> None:
    old = engine.teach(AGENT, [claim("plants eat soil")])[0].item_id
    fix = engine.teach(AGENT, [claim("plants make food", correction_of=old)])[0].item_id
    for n, days in enumerate((1, 3, 7, 14)):
        clock.advance(days=days)
        engine.start_session(AGENT, f"s{n}")
    assert engine.item(old).status == engine.item(fix).status == Status.CONFLICTING
    assert engine._events.all(kind=EventKind.CONFLICT_RESOLVED) == []


def test_a_repeated_id_stream_never_overwrites_a_memory(clock: FakeClock) -> None:
    """A GI rebuilt on an id stream it already used (child app, 2026-12-12) gave a new memory
    the id of an old one, which replaced it. A new item now never takes an existing id."""
    from gi_engine.events import EventLog
    from gi_engine.memory import BM25Retriever, MemoryEngine
    from gi_engine.rng import IdFactory

    first = build_engine(clock)
    old = first.teach(AGENT, [claim("1 plus 2 is 5")])[0].item_id
    store = first._items._store
    rebuilt = MemoryEngine(
        store,
        EventLog(store, clock, IdFactory(make_rng(7, "event_ids"))),
        IdFactory(make_rng(7, "ids")),  # the same stream again
        clock,
        BM25Retriever(set()),
        set(),
    )
    new = rebuilt.teach(AGENT, [claim("4 plus 4 is 7")])[0].item_id
    assert new != old
    assert first.item(old).claim == "1 plus 2 is 5"
    assert {i.claim for i in rebuilt.items(AGENT)} == {"1 plus 2 is 5", "4 plus 4 is 7"}
