from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import ValidationError

from gi_engine.packs.schema import Pack
from gi_engine.packs.validate import check_pack

PACK_FILE = "pack.yaml"


class PackError(ValueError):
    def __init__(self, path: Path, errors: list[str]) -> None:
        self.path = path
        self.errors = errors
        super().__init__(f"{path}: " + "; ".join(errors))


@dataclass
class PackReport:
    path: Path
    pack: Pack | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.pack is not None and not self.errors


def inspect_pack(path: str | Path) -> PackReport:
    """Parse and check one pack file without raising."""
    path = Path(path)
    if path.is_dir():
        path = path / PACK_FILE
    report = PackReport(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        report.errors.append(f"cannot read: {e}")
        return report
    try:
        report.pack = Pack.model_validate(raw)
    except ValidationError as e:
        report.errors += [
            f"{'.'.join(str(p) for p in err['loc']) or '<root>'}: {err['msg']}"
            for err in e.errors()
        ]
        return report
    report.errors += check_pack(report.pack)
    folder = path.parent.name
    if folder != report.pack.id:
        report.errors.append(f"pack id {report.pack.id!r} does not match folder {folder!r}")
    return report


def load_pack(path: str | Path) -> Pack:
    report = inspect_pack(path)
    if not report.ok:
        raise PackError(report.path, report.errors)
    assert report.pack is not None
    return report.pack


def find_pack_files(root: str | Path) -> list[Path]:
    root = Path(root)
    if root.is_file():
        return [root]
    if (root / PACK_FILE).exists():
        return [root / PACK_FILE]
    return sorted(root.glob(f"*/{PACK_FILE}"))


def load_pack_by_id(pack_id: str, root: str | Path = "content/packs") -> Pack:
    return load_pack(Path(root) / pack_id / PACK_FILE)
