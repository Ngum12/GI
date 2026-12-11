"""Reactions: Pip's small light symbols, and the child's reaction buttons under Pip.

Pip's reaction to a turn comes from the same results as its mood (playground/pip.py): it forgot,
it was not taught, it grew, it stored a new claim, it thanks the child, it is happy. Never from
whether what the child taught is right: no input here says so (the truth annotations and the
grade are not read), and no symbol could show it.

Every child reaction and every Pip reaction the page shows (or holds back, and why) is logged
for research: into the GI's own event log when a GI is loaded, otherwise into an append-only log
under data_dir/companion with the page's own session.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from gi_engine.events import EventKind, EventLog
from gi_engine.playground import config, pip
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.jsonfile import JsonFileStore

_PAGE_SESSION = r"^[A-Za-z0-9_-]{1,64}$"


def for_turn(entry: dict[str, Any], pose: dict[str, Any], grew: bool) -> dict[str, Any] | None:
    """The one reaction of a turn (or none): {"name", "symbols", "why"}."""
    mood, why = pose["mood"], pose["why"]
    stored = [x["item_id"] for x in entry.get("extracted") or [] if x.get("item_id")]
    if mood == "forgetting":
        name, because = "fog", "Pip forgot"
    elif mood == "confused":
        name, because = "question", "Pip is confused"
    elif grew:
        name, because = "grow", "the sprout grew a stage"
    elif stored:
        name, because = "bulb", f"a new claim stored ({', '.join(stored)})"
    elif why.startswith(pip.THANKS):
        name, because = "hearts", "Pip thanks the child"
    elif mood in ("happy", "celebrating"):
        name, because = "note", f"Pip is {mood}"
    else:
        return None
    return {"name": name, "symbols": list(config.REACTION_SYMBOLS[name]), "why": because}


def client_settings() -> dict[str, Any]:
    """The reactions' part of /api/companion."""
    return {
        "symbols": {k: list(v) for k, v in config.REACTION_SYMBOLS.items()},
        "for_mood": config.REACTION_FOR_MOOD,
        "per_turn": config.REACTION_PER_TURN,
        "quiet_after_mood_s": config.REACTION_QUIET_AFTER_MOOD_S,
        "wait_s": config.REACTION_WAIT_S,
        "life_s": config.REACTION_LIFE_S,
        "zz": config.REACTION_ZZ,
        "child": list(config.CHILD_REACTIONS),
        "child_face": config.CHILD_REACTION_FACE,
        "child_answer": config.CHILD_REACTION_ANSWER,
        "child_gap_s": config.CHILD_REACTION_GAP_S,
        "child_default": config.CHILD_REACTIONS_DEFAULT,
    }


class ReactionIn(BaseModel):
    """A reaction the page shows (or held back): the child's, or Pip's."""

    model_config = ConfigDict(extra="forbid")
    who: Literal["child", "pip"]
    name: str
    page_session: str = Field(pattern=_PAGE_SESSION)
    turn: int | None = Field(default=None, ge=0)  # the page's own turn count (no GI loaded)
    kind: Literal["turn", "state", "answer", "child"] = "turn"
    shown: bool = True
    reason: str | None = Field(default=None, max_length=80)  # why it was held back

    @model_validator(mode="after")
    def _known(self) -> ReactionIn:
        names = config.CHILD_REACTIONS if self.who == "child" else config.REACTION_SYMBOLS
        if self.name not in names:
            raise ValueError(f"unknown {self.who} reaction {self.name!r}")
        if (self.who == "child") != (self.kind == "child"):
            raise ValueError("child reactions have kind 'child', Pip's never")
        return self


class _WallClock:
    def __init__(self, now: Callable[[], datetime]) -> None:
        self.now = now


class ReactionLog:
    """Logs reactions and holds the child's rate limit (one per CHILD_REACTION_GAP_S, less a
    little slack for the network; taps in between are ignored, not logged and not queued)."""

    def __init__(self, data_dir: Path, clock: Callable[[], datetime]) -> None:
        self.dir = data_dir / config.REACTION_LOG_DIR
        self.clock = clock
        self._last_child: dict[str, datetime] = {}
        self._own: EventLog | None = None
        self._lock = threading.Lock()

    def _own_log(self) -> EventLog:
        """The log for reactions with no GI loaded: its ids from a stream named by the start
        time, so restarts never repeat an id."""
        if self._own is None:
            ids = IdFactory(make_rng(config.DEFAULT_SEED, f"reactions:{self.clock().isoformat()}"))
            self._own = EventLog(JsonFileStore(self.dir), _WallClock(self.clock), ids)
        return self._own

    def record(self, body: ReactionIn, gi: Any = None) -> dict[str, Any]:  # noqa: ANN401
        """gi: the loaded PlaygroundGI, or None. Returns {"accepted", ...}."""
        with self._lock:
            now = self.clock()
            if body.who == "child":
                on = gi.meta.settings.child_reactions if gi else config.CHILD_REACTIONS_DEFAULT
                if not on:
                    return {"accepted": False, "reason": "child reactions are off"}
                key = gi.agent_id if gi else body.page_session
                last = self._last_child.get(key)
                gap = config.CHILD_REACTION_GAP_S - config.CHILD_REACTION_SLACK_S
                if last is not None and (now - last).total_seconds() < gap:
                    return {"accepted": False, "reason": "too soon"}
                self._last_child[key] = now
            payload: dict[str, Any] = {
                "who": body.who,
                "name": body.name,
                "kind": body.kind,
                "shown": body.shown,
                "reason": body.reason,
                "wall_ts": now.isoformat(),
                "page_session": body.page_session,
            }
            if body.who == "pip":
                payload["symbols"] = list(config.REACTION_SYMBOLS[body.name])
            if gi is not None:
                payload["turn"] = gi.session.turn
                event = gi.events.append(
                    EventKind.REACTION,
                    payload,
                    agent_id=gi.agent_id,
                    session_id=gi.session.session_id,
                )
                gi.save()
            else:
                payload["turn"] = body.turn
                event = self._own_log().append(
                    EventKind.REACTION, payload, session_id=body.page_session
                )
            return {"accepted": True, "event_id": event.id}
