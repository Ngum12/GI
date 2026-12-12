"""Child profiles: a nickname, a colour and an animal (no full names, no photos), the child's
language and age band, the consent record and the study conditions. Stored in one JSON file
on this machine. A nickname is shown and spoken on this device only: it never goes to a model."""

from __future__ import annotations

import json
import re
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from gi_engine.childapp import config
from gi_engine.fileio import atomic_write
from gi_engine.memory.models import Language
from gi_engine.playground import config as pg_config
from gi_engine.playground import voices

_ID = re.compile(r"^p[0-9]+$")


class Consent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    by: str = Field(min_length=1, max_length=80)
    date: date


class Conditions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    notebook: bool = config.NOTEBOOK_DEFAULT
    child_reactions: bool = pg_config.CHILD_REACTIONS_DEFAULT
    voice: str = pg_config.DEFAULT_VOICE
    # The child may talk to Pip (speech to text on our server). Needs a consent record.
    speech_input: bool = config.SPEECH_INPUT_DEFAULT
    # A short neutral sound ("Hmm,") the moment the child sends, while Pip's reply is made.
    thinking_sounds: bool = config.THINKING_SOUNDS_DEFAULT

    @field_validator("voice")
    @classmethod
    def _voice(cls, v: str) -> str:
        if v not in pg_config.VOICES:
            raise ValueError(f"unknown voice {v!r}")
        return v


class ProfileIn(BaseModel):
    """What a grown-up sets. Every field is optional on an edit."""

    model_config = ConfigDict(extra="forbid")
    nickname: str | None = Field(default=None, min_length=1, max_length=config.NICKNAME_MAX)
    colour: str | None = None
    animal: str | None = None
    language: Language | None = None
    age_band: str | None = None
    consent: Consent | None = None
    clear_consent: bool = False
    conditions: Conditions | None = None

    @field_validator("nickname")
    @classmethod
    def _nickname(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = " ".join(v.split())
        if not v:
            raise ValueError("a nickname is needed")
        return v

    @field_validator("colour")
    @classmethod
    def _colour(cls, v: str | None) -> str | None:
        if v is not None and v not in config.COLOURS:
            raise ValueError(f"unknown colour {v!r}")
        return v

    @field_validator("animal")
    @classmethod
    def _animal(cls, v: str | None) -> str | None:
        if v is not None and v not in config.ANIMALS:
            raise ValueError(f"unknown animal {v!r}")
        return v

    @field_validator("age_band")
    @classmethod
    def _age(cls, v: str | None) -> str | None:
        if v is not None and v not in pg_config.AGE_BANDS:
            raise ValueError(f"unknown age band {v!r}")
        return v


class Profile(BaseModel):
    id: str
    nickname: str
    colour: str
    animal: str
    language: Language
    age_band: str = pg_config.DEFAULT_AGE_BAND
    created_at: datetime
    gi_id: str
    met: bool = False  # the first meeting (Pip asleep, woken, introduced) has happened
    consent: Consent | None = None
    conditions: Conditions = Field(default_factory=Conditions)

    def public(self) -> dict[str, Any]:
        """What the child's screens need: no consent record, no study conditions."""
        return {
            "id": self.id,
            "nickname": self.nickname,
            "colour": self.colour,
            "animal": self.animal,
            "language": self.language.value,
            "met": self.met,
        }


class ProfileError(ValueError):
    pass


NEEDS_CONSENT = "speech input needs a consent record first"


def _consented(profile: dict[str, Any], asked: bool) -> dict[str, Any]:
    """Speech input only with a consent record: asking for it without one is refused, and
    clearing the consent turns it off."""
    if profile.get("consent") is None and profile["conditions"].get("speech_input"):
        if asked:
            raise ProfileError(NEEDS_CONSENT)
        profile = {**profile, "conditions": {**profile["conditions"], "speech_input": False}}
    return profile


class Profiles:
    """The profiles file. Ids are p1, p2, ... in creation order and never reused."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.path = root / config.PROFILES_FILE
        self._lock = threading.Lock()

    def _read(self) -> dict[str, Any]:
        if not self.path.is_file():
            return {"next": 1, "profiles": []}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, data: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        atomic_write(self.path, json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))

    def all(self) -> list[Profile]:
        with self._lock:
            return [Profile.model_validate(p) for p in self._read()["profiles"]]

    def get(self, profile_id: str) -> Profile:
        for p in self.all():
            if p.id == profile_id:
                return p
        raise ProfileError(f"no profile {profile_id!r}")

    def create(self, body: ProfileIn, now: datetime) -> Profile:
        if body.conditions is not None and body.conditions.speech_input and body.consent is None:
            raise ProfileError(NEEDS_CONSENT)
        missing = [
            f for f in ("nickname", "colour", "animal", "language") if getattr(body, f) is None
        ]
        if missing:
            raise ProfileError(f"missing: {', '.join(missing)}")
        with self._lock:
            data = self._read()
            pid = f"p{data['next']}"
            profile = Profile(
                id=pid,
                nickname=body.nickname or "",
                colour=body.colour or "",
                animal=body.animal or "",
                language=body.language or Language.EN,
                age_band=body.age_band or pg_config.DEFAULT_AGE_BAND,
                created_at=now,
                gi_id=f"{config.GI_PREFIX}{pid}",
                consent=body.consent,
                conditions=body.conditions or Conditions(voice=voices.default_voice()),
            )
            data["next"] += 1
            data["profiles"].append(profile.model_dump(mode="json"))
            self._write(data)
            return profile

    def update(self, profile_id: str, body: ProfileIn | None = None, **fields: Any) -> Profile:
        changes = (
            {} if body is None else body.model_dump(exclude_none=True, exclude={"clear_consent"})
        )
        changes.update(fields)
        with self._lock:
            data = self._read()
            for i, raw in enumerate(data["profiles"]):
                if raw["id"] == profile_id:
                    merged = {
                        **raw,
                        **Profile.model_validate({**raw, **changes}).model_dump(mode="json"),
                    }
                    if body is not None and body.clear_consent:
                        merged["consent"] = None
                    asked = bool(body and body.conditions and body.conditions.speech_input)
                    merged = _consented(merged, asked)
                    data["profiles"][i] = merged
                    self._write(data)
                    return Profile.model_validate(merged)
        raise ProfileError(f"no profile {profile_id!r}")

    def delete(self, profile_id: str) -> Profile:
        with self._lock:
            data = self._read()
            for i, raw in enumerate(data["profiles"]):
                if raw["id"] == profile_id:
                    del data["profiles"][i]
                    self._write(data)
                    return Profile.model_validate(raw)
        raise ProfileError(f"no profile {profile_id!r}")

    @staticmethod
    def valid_id(profile_id: str) -> bool:
        return bool(_ID.match(profile_id))
