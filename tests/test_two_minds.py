"""Rule 1, two minds: GI-side modules never import the system mind (packs, truth)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[1] / "gi_engine"
GI_SIDE = ["memory", "extraction", "voice"]
SYSTEM_MIND = ("gi_engine.packs", "gi_engine.truth")


def imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


@pytest.mark.parametrize("package", GI_SIDE)
def test_gi_side_never_imports_the_system_mind(package: str) -> None:
    folder = ENGINE / package
    if not folder.exists():
        pytest.skip(f"gi_engine/{package} not built yet")
    for path in folder.rglob("*.py"):
        bad = {m for m in imports(path) if m.startswith(SYSTEM_MIND)}
        assert bad == set(), f"{path.relative_to(ENGINE)} imports {bad}"
