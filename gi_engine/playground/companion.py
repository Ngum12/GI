"""Pip, the companion object: its art manifest (design/pip-real/manifest.json), checked before the
page draws anything from it, and the sprout's growth stage from what the child has taught.

The page reads every position from the manifest: the glass screen panel of each image, and for
the sprout stages the pot rim (rows above it are only the plant) and the stem's pivot."""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from gi_engine.playground import config

_IMAGE = re.compile(r"^[a-z0-9_]{1,40}\.png$")
Pixels = Annotated[int, Field(ge=0, le=20_000)]


class ImageSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    size: tuple[Pixels, Pixels]
    panel: tuple[Pixels, Pixels, Pixels, Pixels]  # x, y, width, height of the glass screen
    rim_y: Pixels | None = None  # top edge of the pot rim: rows above it are only the plant
    plant_pivot: tuple[Pixels, Pixels] | None = None  # where the stem enters the soil
    scale_note: str | None = None

    @model_validator(mode="after")
    def _inside(self) -> ImageSpec:
        w, h = self.size
        x, y, pw, ph = self.panel
        if w == 0 or h == 0 or pw == 0 or ph == 0:
            raise ValueError("size and panel must not be empty")
        if x + pw > w or y + ph > h:
            raise ValueError(f"panel {list(self.panel)} is outside the image {list(self.size)}")
        if self.rim_y is not None and self.rim_y >= h:
            raise ValueError(f"rim_y {self.rim_y} is outside the image")
        if self.plant_pivot is not None and (self.plant_pivot[0] >= w or self.plant_pivot[1] >= h):
            raise ValueError(f"plant_pivot {list(self.plant_pivot)} is outside the image")
        return self


class Manifest(BaseModel):
    """Notes (keys starting with "note") are allowed beside the two companions."""

    model_config = ConfigDict(extra="allow")
    sprout: dict[str, ImageSpec]
    cloud: dict[str, ImageSpec]

    @model_validator(mode="after")
    def _complete(self) -> Manifest:
        for key in self.model_extra or {}:
            if not key.startswith("note"):
                raise ValueError(f"unknown manifest key {key!r}")
        for kind in config.COMPANION_KINDS:
            for name in getattr(self, kind):
                if not _IMAGE.match(name):
                    raise ValueError(f"bad image name {kind}/{name}")
        for name in stage_names():
            spec = self.sprout.get(name)
            if spec is None:
                raise ValueError(f"sprout/{name} is missing")
            if spec.rim_y is None or spec.plant_pivot is None:
                raise ValueError(f"sprout/{name} needs rim_y and plant_pivot")
            if spec.plant_pivot[1] < spec.rim_y:
                raise ValueError(f"sprout/{name}: plant_pivot is above the pot rim")
        if not self.cloud:
            raise ValueError("cloud has no image")
        return self


def stage_names() -> list[str]:
    return [f"stage_{n}.png" for n in range(1, config.SPROUT_STAGES + 1)]


def load(art_dir: Path = config.COMPANION_DIR) -> Manifest:
    """The checked manifest; every image it names must exist. Raises ValueError."""
    path = art_dir / config.COMPANION_MANIFEST
    if not path.is_file():
        raise ValueError(f"no manifest at {path.name}")
    manifest = _parse(path, path.stat().st_mtime_ns)
    for kind in config.COMPANION_KINDS:
        for name in getattr(manifest, kind):
            if not (art_dir / kind / name).is_file():
                raise ValueError(f"{kind}/{name} is in the manifest but not on disk")
    return manifest


@cache
def _parse(path: Path, _mtime: int) -> Manifest:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"manifest is not JSON: {e}") from e
    return Manifest.model_validate(data)


def art_file(kind: str, name: str, art_dir: Path = config.COMPANION_DIR) -> Path | None:
    """An image the manifest names (never anything else under the art folder)."""
    if kind not in config.COMPANION_KINDS:
        return None
    if name not in getattr(load(art_dir), kind):
        return None
    return art_dir / kind / name


def stage_for(taught: int) -> int:
    """The sprout's stage (1..SPROUT_STAGES) for a number of active memory items."""
    return sum(1 for n in config.STAGE_MIN_ITEMS if taught >= n)


def growth(brain: list[dict[str, Any]]) -> dict[str, int]:
    """{"taught": active memory items, "stage": the sprout's stage}. Superseded items do not
    count; conflicting ones are still held, so they do."""
    taught = sum(1 for i in brain if i["status"] != "superseded")
    return {"taught": taught, "stage": stage_for(taught)}


def client_settings() -> dict[str, Any]:
    """What the page needs besides the manifest: kinds, moods and the mouth map."""
    return {
        "kinds": list(config.COMPANION_KINDS),
        "default": config.DEFAULT_COMPANION,
        "stages": config.SPROUT_STAGES,
        "stage_min_items": list(config.STAGE_MIN_ITEMS),
        "moods": list(config.MOODS),
        "mouths": list(config.FACE_MOUTHS),
        "mouth_for_viseme": config.MOUTH_FOR_VISEME,
    }
