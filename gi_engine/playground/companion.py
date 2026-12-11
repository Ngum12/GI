"""Pip, the companion object: its art manifest (design/pip-real/manifest.json, version 2), checked
before any page draws from it, and the sprout's growth stage from what the child has taught.

The pages read every position from the manifest: each image's glass screen panel; for the sprout
stages the pot rim (rows above it are only the plant), the stem's pivot and the pot's width; for
the desk scene the spot Pip stands on, how wide the pot looks there and where the light is."""

from __future__ import annotations

import json
import math
import re
from functools import cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from gi_engine.playground import config

_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,59}\.(png|jpg|jpeg)$")
Pixels = Annotated[int, Field(ge=0, le=20_000)]
MEDIA_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def _check_size(size: tuple[int, int]) -> None:
    if size[0] == 0 or size[1] == 0:
        raise ValueError("size must not be empty")


class ImageSpec(BaseModel):
    """A companion image: the sprout's stages and the cloud."""

    model_config = ConfigDict(extra="forbid")
    size: tuple[Pixels, Pixels]
    panel: tuple[Pixels, Pixels, Pixels, Pixels]  # x, y, width, height of the glass screen
    rim_y: Pixels | None = None  # top edge of the pot rim: rows above it are only the plant
    plant_pivot: tuple[Pixels, Pixels] | None = None  # where the stem enters the soil
    pot_x: tuple[Pixels, Pixels] | None = None  # the pot's left and right edges
    note: str | None = None

    @model_validator(mode="after")
    def _inside(self) -> ImageSpec:
        _check_size(self.size)
        w, h = self.size
        x, y, pw, ph = self.panel
        if pw == 0 or ph == 0:
            raise ValueError("panel must not be empty")
        if x + pw > w or y + ph > h:
            raise ValueError(f"panel {list(self.panel)} is outside the image {list(self.size)}")
        if self.rim_y is not None and self.rim_y >= h:
            raise ValueError(f"rim_y {self.rim_y} is outside the image")
        if self.plant_pivot is not None and (self.plant_pivot[0] >= w or self.plant_pivot[1] >= h):
            raise ValueError(f"plant_pivot {list(self.plant_pivot)} is outside the image")
        if self.pot_x is not None and not self.pot_x[0] < self.pot_x[1] <= w:
            raise ValueError(f"pot_x {list(self.pot_x)} is not a span inside the image")
        return self


class Sprout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = None
    stages: dict[str, ImageSpec]


class SceneSpec(BaseModel):
    """A stage background. stand: where the bottom centre of Pip's feet touches the table;
    pot_width: how wide the sprout's pot looks there (so Pip has a real object's size);
    light_from: the side the light comes from (the contact shadow falls the other way)."""

    model_config = ConfigDict(extra="forbid")
    size: tuple[Pixels, Pixels]
    stand: tuple[Pixels, Pixels]
    pot_width: Annotated[int, Field(gt=0, le=20_000)]
    light_from: Literal["left", "right"]
    note: str | None = None

    @model_validator(mode="after")
    def _inside(self) -> SceneSpec:
        _check_size(self.size)
        if self.stand[0] >= self.size[0] or self.stand[1] >= self.size[1]:
            raise ValueError(f"stand {list(self.stand)} is outside the scene")
        if self.pot_width >= self.size[0]:
            raise ValueError("pot_width is wider than the scene")
        return self


class Picture(BaseModel):
    """Art the pages do not use yet (the notebook, topic pictures): checked and kept."""

    model_config = ConfigDict(extra="forbid")
    size: tuple[Pixels, Pixels]
    transparent: bool | None = None
    note: str | None = None


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[2]
    note: str | None = None
    sprout: Sprout
    cloud: dict[str, ImageSpec]
    scene: dict[str, SceneSpec]
    notebook: dict[str, Picture] = {}
    topics: dict[str, Picture] = {}
    icon: dict[str, str] = {}  # image name -> what it is for

    @model_validator(mode="after")
    def _complete(self) -> Manifest:
        for section, names in self.images().items():
            for name in names:
                if not _NAME.match(name):
                    raise ValueError(f"bad image name {section}/{name}")
        for name in stage_names():
            spec = self.sprout.stages.get(name)
            if spec is None:
                raise ValueError(f"sprout/{name} is missing")
            if spec.rim_y is None or spec.plant_pivot is None or spec.pot_x is None:
                raise ValueError(f"sprout/{name} needs rim_y, plant_pivot and pot_x")
            if spec.plant_pivot[1] < spec.rim_y:
                raise ValueError(f"sprout/{name}: plant_pivot is above the pot rim")
        if not self.cloud:
            raise ValueError("cloud has no image")
        for name in config.COMPANION_SCENES:
            if name not in self.scene:
                raise ValueError(f"scene/{name} is missing")
        for name in (config.APP_ICON, config.APP_ICON_ANDROID):
            if name not in self.icon:
                raise ValueError(f"icon/{name} is missing")
        return self

    def images(self) -> dict[str, list[str]]:
        """Every image the manifest names, by section (= its folder)."""
        return {
            "sprout": list(self.sprout.stages),
            "cloud": list(self.cloud),
            "scene": list(self.scene),
            "notebook": list(self.notebook),
            "topics": list(self.topics),
            "icon": list(self.icon),
        }


def stage_names() -> list[str]:
    return [f"stage_{n}.png" for n in range(1, config.SPROUT_STAGES + 1)]


def load(art_dir: Path = config.COMPANION_DIR) -> Manifest:
    """The checked manifest; every image it names must exist. Raises ValueError."""
    path = art_dir / config.COMPANION_MANIFEST
    if not path.is_file():
        raise ValueError(f"no manifest at {path.name}")
    manifest = _parse(path, path.stat().st_mtime_ns)
    for section, names in manifest.images().items():
        for name in names:
            if not (art_dir / section / name).is_file():
                raise ValueError(f"{section}/{name} is in the manifest but not on disk")
    return manifest


@cache
def _parse(path: Path, _mtime: int) -> Manifest:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"manifest is not JSON: {e}") from e
    return Manifest.model_validate(data)


def art_file(section: str, name: str, art_dir: Path = config.COMPANION_DIR) -> Path | None:
    """An image the pages may load and the manifest names (never anything else)."""
    if section not in config.COMPANION_SERVED:
        return None
    if name not in load(art_dir).images()[section]:
        return None
    return art_dir / section / name


def page_art(manifest: Manifest) -> dict[str, Any]:
    """What the pages draw from: the sprout's stages, the cloud and the desk scenes."""
    dump = manifest.model_dump(mode="json", exclude_none=True)
    return {
        "sprout": dump["sprout"]["stages"],
        "cloud": dump["cloud"],
        "scenes": [{"name": n, **dump["scene"][n]} for n in config.COMPANION_SCENES],
    }


def scene_for(scenes: list[dict[str, Any]], width: float, height: float) -> str:
    """The scene whose shape best fits a screen of width x height (compared as log aspect
    ratios, so twice too wide counts the same as twice too tall). The page does the same."""

    def misfit(scene: dict[str, Any]) -> float:
        w, h = scene["size"]
        return abs(math.log((w / h) / (width / height)))

    return min(scenes, key=misfit)["name"]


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


def png_size(path: Path) -> tuple[int, int]:
    """A PNG's width and height, from its header."""
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path.name} is not a PNG")
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def web_manifest(art_dir: Path = config.COMPANION_DIR) -> dict[str, Any]:
    """The web app manifest: the app's name and icons (for installing on a phone or tablet)."""

    def icon(name: str, purpose: str) -> dict[str, str]:
        w, h = png_size(art_dir / "icon" / name)
        return {
            "src": f"/companion-art/icon/{name}",
            "sizes": f"{w}x{h}",
            "type": "image/png",
            "purpose": purpose,
        }

    load(art_dir)
    return {
        "name": config.APP_NAME,
        "short_name": config.APP_NAME,
        "start_url": "/companion",
        "display": "standalone",
        "background_color": config.APP_BACKGROUND,
        "theme_color": config.APP_BACKGROUND,
        "icons": [icon(config.APP_ICON, "any"), icon(config.APP_ICON_ANDROID, "maskable")],
    }
