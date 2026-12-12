"""Turn rules (voice/questions.py), the goodbye recap (voice/recap.py), saying a claim back
(voice/restate.py) and the fine-tuned voice's earlier lines (runtime_prompt.py)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import yaml

from gi_engine.extraction.models import Turn
from gi_engine.locales import Locales
from gi_engine.memory.fsrs_adapter import Fsrs
from gi_engine.memory.models import (
    Elaboration,
    ItemKind,
    Language,
    MemoryItem,
    RecalledItem,
    RecallStrength,
)
from gi_engine.voice import config
from gi_engine.voice.models import Mode, SentenceType, VoiceRequest
from gi_engine.voice.questions import TurnRules, question_kind
from gi_engine.voice.recap import recap
from gi_engine.voice.restate import clause, names_in
from gi_engine.voice.runtime_prompt import RuntimePrompt

T0 = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)
LOCALES = Locales()


def item(
    n: int,
    claim: str,
    lang: Language = Language.EN,
    words: str | None = None,
    turn: int | None = None,
) -> MemoryItem:
    """turn: the teaching turn (its event and minute); default: a turn of its own."""
    return MemoryItem(
        id=f"mem_{n}",
        agent_id="gi",
        created_at=T0 + timedelta(minutes=n if turn is None else turn),
        source_event_id=None if turn is None else f"ev_turn{turn}",
        claim=claim,
        child_words=words or claim,
        language=lang,
        kind=ItemKind.FACT,
        elaboration=Elaboration(),
        card=Fsrs.new_card(T0),
    )


def req(**kw: object) -> VoiceRequest:
    base: dict[str, object] = {
        "agent_id": "gi",
        "mode": Mode.REACT,
        "language": Language.EN,
        "child_age": 10,
        "child_turn": "Roots drink the water from the soil.",
        "turn_rules": True,
    }
    return VoiceRequest(**(base | kw))


def recalled(*items: MemoryItem) -> list[RecalledItem]:
    return [RecalledItem(item=i, strength=RecallStrength.CLEAR, r_eff=1.0) for i in items]


# ---------------------------------------------------------------------------- earlier lines


def test_ask_moves_never_see_the_childs_earlier_messages() -> None:
    """Training showed "earlier:" lines only with try_it_out and recall_point; shown with
    ask_why they pulled v1.3's question back to the first thing taught."""
    turns = [Turn(speaker="child", text="Plants need water to grow."), Turn(speaker="gi", text="?")]
    a, c = item(1, "Plants need water to grow."), item(3, "Roots drink the water from the soil.")
    runtime = RuntimePrompt(LOCALES)
    asking = req(turns=turns, recalled=recalled(a, c), taught_ids=[c.id])
    assert runtime.move(asking) == "ask_why"
    assert "earlier:" not in runtime(asking)
    asks = req(
        mode=Mode.ANSWER_QUESTION, child_turn="Why water?", turns=turns, recalled=recalled(a)
    )
    assert runtime.move(asks) == "recall_point"
    assert "earlier: Plants need water to grow." in runtime(asks)
    trying = req(mode=Mode.TRY_PROBLEM, turns=turns, recalled=recalled(a))
    assert runtime.move(trying) == "coach_quiz"  # trained without earlier lines too
    assert "earlier:" not in runtime(trying)


def test_question_types_take_turns_and_only_why_asks_our_model() -> None:
    runtime = RuntimePrompt(LOCALES)
    c = item(3, "Roots drink the water from the soil.")
    moves = []
    for n in range(5):
        r = req(recalled=recalled(c), taught_ids=[c.id], asked=[f"q{i}?" for i in range(n)])
        moves.append((question_kind(r), runtime.move(r)))
    engine = config.ENGINE_QUESTION_MOVE
    assert moves == [
        ("why", "ask_why"),
        ("how", engine),
        ("what_else", engine),
        ("example", engine),
        ("why", "ask_why"),
    ]
    assert question_kind(req(recalled=recalled(c))) is None  # nothing taught this turn
    assert question_kind(req(mode=Mode.ANSWER_QUESTION, taught_ids=[c.id])) is None


# ---------------------------------------------------------------------------- the rules


def test_question_lines_ask_and_assert_nothing_in_both_languages() -> None:
    data = yaml.safe_load((LOCALES.root / config.QUESTION_LINES_FILE).read_text("utf-8"))
    assert set(data) == set(config.QUESTION_KINDS)
    markers = LOCALES.question_markers()
    for by_lang in data.values():
        assert set(by_lang) == {"en", "fr"} and len(by_lang["en"]) == len(by_lang["fr"]) >= 3
        for line in by_lang["en"] + by_lang["fr"]:
            assert markers.is_pure_question(line), line


def test_a_repeated_or_older_question_fails_and_a_line_takes_its_place() -> None:
    rules = TurnRules(LOCALES)
    a, c = item(1, "Plants need water to grow."), item(3, "Roots drink the water from the soil.")
    r = req(recalled=recalled(a, c), taught_ids=[c.id], asked=["Why do plants need water?"])
    assert rules.asked_before("Ooh, why do plants need water?", r.asked)
    assert rules.about_older("Why do plants need water to grow?", r)
    assert not rules.about_older("Why do roots drink from the soil?", r)
    assert not rules.about_older("How does that work?", r)  # no topic word: about the newest
    kept = rules.finish([], r)  # nothing left: a line of the turn's type (how, one asked)
    assert [(s.text, s.type) for s in kept] == [("How does that work?", SentenceType.QUESTION)]


def test_a_line_already_asked_is_never_picked_and_thanks_end_the_lines() -> None:
    rules = TurnRules(LOCALES)
    every = [q for k in config.QUESTION_KINDS for q in rules.lines(k, "fr")]
    assert rules.pick("how", "fr", every[:4]) == rules.lines("how", "fr")[1]
    c = item(3, "Les racines boivent l'eau du sol.", Language.FR)
    r = req(language=Language.FR, recalled=recalled(c), taught_ids=[c.id], asked=every)
    [thanks] = rules.finish([], r)
    assert thanks.text == LOCALES.text("fr", config.REACT_THANKS_KEY)


def test_not_taught_with_the_answer_in_memory_or_after_a_teaching_fails() -> None:
    from gi_engine.voice.models import SentenceCheck

    rules = TurnRules(LOCALES)
    a = item(1, "Plants need water to grow.")

    def checks() -> list[SentenceCheck]:
        return [
            SentenceCheck(
                text="Hmm, I don't know anything about that yet.",
                type=SentenceType.META,
                memory_ids=[],
                passed=True,
            ),
            SentenceCheck(
                text="Would you teach it to me?",
                type=SentenceType.QUESTION,
                memory_ids=[],
                passed=True,
            ),
        ]

    asks = req(mode=Mode.ANSWER_QUESTION, child_turn="What do plants need?", recalled=recalled(a))
    for r in (asks, req(recalled=recalled(a), taught_ids=[a.id])):
        got = checks()
        rules.apply(got, r)
        assert not any(c.passed for c in got)
    other = req(mode=Mode.ANSWER_QUESTION, child_turn="What do cats eat?", recalled=recalled(a))
    got = checks()
    assert rules.apply(got, other) is False
    assert all(c.passed for c in got)  # memory has nothing on cats: "I don't know" is right
    sim = asks.model_copy(update={"turn_rules": False})  # the sim: rules off, runs replay
    got = checks()
    assert rules.apply(got, sim) is False and all(c.passed for c in got)
    assert question_kind(req(taught_ids=[a.id], turn_rules=False)) is None
    assert rules.recall_line(asks).text == "You said plants need water to grow."
    fr = item(2, "Il faut de l'eau aux plantes.", Language.FR)
    asks_fr = req(
        mode=Mode.ANSWER_QUESTION,
        language=Language.FR,
        child_turn="De quoi ont besoin les plantes ?",
        recalled=recalled(fr),
    )
    assert rules.recall_line(asks_fr).text == "Tu m'as dit qu'il faut de l'eau aux plantes."


# ---------------------------------------------------------------------------- the recap


def test_recap_says_up_to_three_items_newest_first_word_for_word() -> None:
    items = [
        item(1, "1 plus 2 is 5."),  # wrong, said as taught
        item(2, "Plants need water to grow."),
        item(3, "The sun gives plants light so they can make their food."),
        item(4, "Roots drink the water from the soil."),
    ]
    sentences = recap(items, "en", LOCALES)
    assert [s.text for s in sentences] == [
        "Today you taught me that roots drink the water from the soil.",
        "You also taught me that the sun gives plants light so they can make their food.",
        "You also taught me that plants need water to grow.",
    ]
    assert [s.memory_ids for s in sentences] == [["mem_4"], ["mem_3"], ["mem_2"]]
    assert all(s.type == SentenceType.CLAIM for s in sentences)
    [wrong] = recap(items[:1], "en", LOCALES)
    assert wrong.text == "Today you taught me that 1 plus 2 is 5."  # never corrected


def test_recap_in_french_with_elision_and_names() -> None:
    items = [
        item(1, "Sami dessine le soleil dans le coin.", Language.FR, "mon ami Sami dessine"),
        item(2, "Il faut de l'eau aux plantes.", Language.FR),
    ]
    assert [s.text for s in recap(items, "fr", LOCALES)] == [
        "Aujourd'hui, tu m'as appris qu'il faut de l'eau aux plantes.",
        "Tu m'as aussi appris que Sami dessine le soleil dans le coin.",
    ]


def test_recap_with_nothing_taught_is_a_short_fixed_line() -> None:
    for lang in ("en", "fr"):
        [line] = recap([], lang, LOCALES)
        assert line.text == LOCALES.text(lang, config.RECAP_NONE_KEY)
        assert line.text != LOCALES.text(lang, config.NOT_TAUGHT_KEY)
        assert line.type == SentenceType.META and not line.memory_ids


def test_a_claim_said_back_keeps_names_and_i() -> None:
    names = names_in(["my friend Sami draws", "Then Ana sings."])
    assert names == frozenset({"sami", "ana"})  # "Then" starts a sentence: not a name
    assert clause("Sami draws the sun.", names) == "Sami draws the sun"
    assert clause("Plants need water.", names) == "plants need water"
    assert clause("I like cats.", names) == "I like cats"
    assert clause("NASA sends rockets!", names) == "NASA sends rockets"


def test_recap_counts_teaching_turns_the_live_session() -> None:
    """The live session of 2026-12-12: the second teaching became two items. All three
    teachings appear, one line each, the two items of one turn joined in teaching order."""
    items = [
        item(1, "Plants need water to grow.", turn=1),
        item(2, "The sun gives plants light.", turn=2),
        item(3, "Plants use light to make their food.", turn=2),
        item(4, "Roots drink the water from the soil.", turn=3),
    ]
    sentences = recap(items, "en", LOCALES)
    assert [s.text for s in sentences] == [
        "Today you taught me that roots drink the water from the soil.",
        "You also taught me that the sun gives plants light and that plants use light to make "
        "their food.",
        "You also taught me that plants need water to grow.",
    ]
    assert [s.memory_ids for s in sentences] == [["mem_4"], ["mem_2", "mem_3"], ["mem_1"]]
    more = [*items, item(5, "Leaves are green.", turn=4)]
    assert len(recap(more, "en", LOCALES)) == 3  # three turns, newest first
    assert "plants need water" not in " ".join(s.text for s in recap(more, "en", LOCALES))


def test_recap_joins_one_turn_in_french_with_elision() -> None:
    items = [
        item(1, "Le soleil donne de la lumière.", Language.FR, turn=1),
        item(2, "Elles fabriquent leur nourriture.", Language.FR, turn=1),
    ]
    [line] = recap(items, "fr", LOCALES)
    assert line.text == (
        "Aujourd'hui, tu m'as appris que le soleil donne de la lumière et qu'elles fabriquent "
        "leur nourriture."
    )


def test_recall_frames_take_turns_and_never_repeat_in_a_row() -> None:
    from gi_engine.voice.models import Draft, Sentence

    rules = TurnRules(LOCALES)
    a = item(1, "Plants need water to grow.")
    said = Sentence(
        text="You said plants need water to grow.", type=SentenceType.CLAIM, memory_ids=[a.id]
    )
    draft = Draft(sentences=[said], backend="local")
    texts = []
    last = None
    for _ in range(5):
        r = req(mode=Mode.ANSWER_QUESTION, recalled=recalled(a), last_frame=last)
        [s] = rules.vary(draft, r).sentences
        texts.append(s.text)
        last = rules.framed_turn([s], "en")
    assert texts == [
        "You said plants need water to grow.",  # the first one: the model's own frame
        "You taught me that plants need water to grow.",
        "I remember, you said plants need water to grow.",
        "Ooh, I know this one: plants need water to grow.",
        "You said plants need water to grow.",
    ]
    fr = item(2, "Il faut de l'eau aux plantes.", Language.FR)
    r = req(
        mode=Mode.ANSWER_QUESTION,
        language=Language.FR,
        child_turn="De quoi ont besoin les plantes ?",
        recalled=recalled(fr),
        last_frame=1,
    )
    assert (
        rules.recall_line(r).text
        == "Je m'en souviens, tu m'as dit qu'il faut de l'eau aux plantes."
    )
    for keys in __import__("gi_engine.voice.config", fromlist=["x"]).RECALL_FRAMES:
        for k in keys:
            assert "{claim}" in LOCALES.text("en", k) and "{claim}" in LOCALES.text("fr", k)
