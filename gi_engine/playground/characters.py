"""Character packs for the body engine: the human characters beside Pip. Each pack is a folder
under design/characters/packs with character.json (name, which art kit, settings) and the rig
editor's rig.json. Pip is not a pack: its kit and rig file are its own (config.PIP_*)."""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from gi_engine.memory.models import Language
from gi_engine.playground import config
from gi_engine.playground import rig as rig_file

PIP_ID = "pip"
PACK_FILE = "character.json"
RIG_FILE = "rig.json"
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_KIT_DIR = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_PART_FILE = re.compile(r"^[A-Za-z0-9_]{1,60}\.png$")
Stiffness = Annotated[float, Field(gt=0, le=1000)]


class Springs(BaseModel):
    """Secondary motion: stiffness and damping of the springs on hair, skirt and torso."""

    model_config = ConfigDict(extra="forbid")
    hair: tuple[Stiffness, Stiffness] = (70.0, 7.0)
    skirt: tuple[Stiffness, Stiffness] = (60.0, 6.0)
    torso: tuple[Stiffness, Stiffness] = (90.0, 14.0)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    voice: dict[Language, str] = Field(default_factory=dict)  # default /tts setting id
    seed: int = 7
    # Blink lid colour ("#rrggbb"); None: the head art's own skin colour.
    skin: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    springs: Springs = Field(default_factory=Springs)


class Pack(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=40)
    kind: Literal["human"] = "human"
    kit: str = Field(pattern=_KIT_DIR.pattern)  # folder under design/characters/kits
    settings: Settings = Field(default_factory=Settings)


def ids(packs_dir: Path = config.CHARACTER_PACKS_DIR) -> list[str]:
    if not packs_dir.is_dir():
        return []
    return sorted(
        d.name for d in packs_dir.iterdir() if _ID.match(d.name) and (d / PACK_FILE).is_file()
    )


def load(cid: str, packs_dir: Path = config.CHARACTER_PACKS_DIR) -> Pack | None:
    if not _ID.match(cid) or cid == PIP_ID:
        return None
    path = packs_dir / cid / PACK_FILE
    if not path.is_file():
        return None
    return _parse(path, path.stat().st_mtime_ns)


@cache
def _parse(path: Path, _mtime: int) -> Pack:
    return Pack.model_validate(json.loads(path.read_text(encoding="utf-8")))


def kit_files(pack: Pack, kit_dir: Path = config.PIP_KIT_DIR) -> dict[str, list[str]]:
    root = kit_dir / pack.kit
    return {
        group: sorted(p.name for p in (root / group).glob("*.png") if _PART_FILE.match(p.name))
        for group in config.CHARACTER_KIT_GROUPS
        if (root / group).is_dir()
    }


def kit_file(pack: Pack, group: str, name: str, kit_dir: Path = config.PIP_KIT_DIR) -> Path | None:
    if group not in config.CHARACTER_KIT_GROUPS or not _PART_FILE.match(name):
        return None
    path = kit_dir / pack.kit / group / name
    return path if path.is_file() else None


def rig_path(cid: str, packs_dir: Path = config.CHARACTER_PACKS_DIR) -> Path:
    return packs_dir / cid / RIG_FILE


def read_rig(cid: str, packs_dir: Path = config.CHARACTER_PACKS_DIR) -> rig_file.Rig | None:
    return rig_file.read(rig_path(cid, packs_dir))


def write_rig(cid: str, rig: rig_file.Rig, packs_dir: Path = config.CHARACTER_PACKS_DIR) -> None:
    rig_file.write(rig, rig_path(cid, packs_dir), config.CHARACTER_RIG_MAX_PARTS)
