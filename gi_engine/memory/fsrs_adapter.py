"""py-fsrs behind a deterministic interface. FSRS formulas are never reimplemented here."""

from __future__ import annotations

from datetime import datetime
from enum import IntEnum

from fsrs import Card, Rating, Scheduler, State

from gi_engine.memory import config
from gi_engine.memory.models import CardState

_CARD_ID = 1  # py-fsrs reads the wall clock when no id is given; ours is irrelevant to it


class Grade(IntEnum):
    AGAIN = Rating.Again.value
    HARD = Rating.Hard.value
    GOOD = Rating.Good.value
    EASY = Rating.Easy.value


class Fsrs:
    """No learning or relearning steps: every review updates stability directly.
    Fuzzing is off so schedules are reproducible. scale_mode: config.STABILITY_SCALE_MODE."""

    def __init__(self, scale_mode: str = config.STABILITY_SCALE_MODE) -> None:
        if scale_mode not in config.STABILITY_SCALE_MODES:
            raise ValueError(f"unknown stability scale mode {scale_mode!r}")
        self.scale_mode = scale_mode
        self._scheduler = Scheduler(learning_steps=(), relearning_steps=(), enable_fuzzing=False)

    @staticmethod
    def new_card(now: datetime) -> CardState:
        return CardState(state=State.Learning.value, step=0, due=now)

    @staticmethod
    def _to_card(state: CardState, now: datetime) -> Card:
        return Card(
            card_id=_CARD_ID,
            state=State(state.state),
            step=state.step,
            stability=state.stability,
            difficulty=state.difficulty,
            due=state.due or now,
            last_review=state.last_review,
        )

    def review(self, state: CardState, grade: Grade, now: datetime, scale: float) -> CardState:
        """One review. The stability FSRS produces is multiplied by the child scale, once: FSRS
        reviews the unscaled stability (scale mode "once"; "compound" replays older runs)."""
        if self.scale_mode == "once" and state.stability is not None:
            state = state.model_copy(update={"stability": state.stability / scale})
        card, _ = self._scheduler.review_card(
            self._to_card(state, now), Rating(grade.value), review_datetime=now
        )
        assert card.stability is not None
        return CardState(
            state=card.state.value,
            step=card.step,
            stability=card.stability * scale,
            difficulty=card.difficulty,
            due=card.due,
            last_review=card.last_review,
        )

    def retrievability(self, state: CardState, now: datetime) -> float:
        return float(self._scheduler.get_card_retrievability(self._to_card(state, now), now))
