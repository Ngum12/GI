"""Rig files (design/characters/pip-rig.json, and each character pack's rig.json): what the rig
editor saves and the body engine reads. Only its shape is checked here; the part names live in
the page's engine."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from gi_engine.playground import config


def _finite(v: float) -> float:
    if not math.isfinite(v):
        raise ValueError("must be a finite number")
    return v


Num = Annotated[float, AfterValidator(_finite)]
Point = tuple[Num, Num]


class PartRig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pivot: Point  # the dot: where the part bends or attaches, in its own image pixels
    pos: Point = (0.0, 0.0)  # where the pivot sits in the parent's frame (parent pixels)
    rot: Num = 0.0  # rest rotation, radians
    scale: Num = Field(default=1.0, gt=0, le=20)
    tip: Point | None = None  # hands: fingertip or pencil tip, in image pixels
    set_by_hand: bool = False  # False: still the automatic guess


class Rig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = 1
    parts: dict[Annotated[str, Field(pattern=r"^[A-Za-z0-9_]{1,40}$")], PartRig]


def read(path: Path = config.PIP_RIG_FILE) -> Rig | None:
    if not path.is_file():
        return None
    return Rig.model_validate_json(path.read_text(encoding="utf-8"))


def write(
    rig: Rig, path: Path = config.PIP_RIG_FILE, max_parts: int = config.PIP_RIG_MAX_PARTS
) -> None:
    if len(rig.parts) > max_parts:
        raise ValueError("too many parts")
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(rig.model_dump(mode="json"), indent=1, ensure_ascii=False) + "\n"
    path.write_bytes(text.encode("utf-8"))
