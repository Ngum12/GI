from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from gi_engine.packs import PackError, QuestionType, inspect_pack, load_pack, load_pack_by_id
from gi_engine.packs.__main__ import main

PACKS = Path(__file__).resolve().parents[1] / "content" / "packs"
FRACTIONS = PACKS / "math.fractions.intro" / "pack.yaml"


def raw_pack() -> dict[str, Any]:
    return yaml.safe_load(FRACTIONS.read_text(encoding="utf-8"))


def write(tmp_path: Path, data: dict[str, Any]) -> Path:
    folder = tmp_path / data["id"]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "pack.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


def errors_after(tmp_path: Path, mutate: Callable[[dict[str, Any]], None]) -> list[str]:
    data = copy.deepcopy(raw_pack())
    mutate(data)
    return inspect_pack(write(tmp_path, data)).errors


@pytest.mark.parametrize(
    "pack_id", ["math.fractions.intro", "science.plants.needs", "english.reading.story"]
)
def test_shipped_packs_are_valid(pack_id: str) -> None:
    pack = load_pack_by_id(pack_id, PACKS)
    assert pack.id == pack_id
    assert set(pack.locales) == {"en", "fr"}
    for concept in pack.concepts:
        types = {q.type for q in pack.questions if concept.id in q.concept_ids}
        assert {QuestionType.RECALL, QuestionType.TRANSFER} <= types


def test_cli_validates_shipped_packs(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate", str(PACKS)]) == 0
    assert "3/3 packs valid" in capsys.readouterr().out


def test_cli_fails_on_a_bad_pack(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = raw_pack()
    data["concepts"][0]["prerequisites"] = ["nope"]
    write(tmp_path, data)
    assert main(["validate", str(tmp_path)]) == 1
    assert "unknown concept 'nope'" in capsys.readouterr().out


def test_load_pack_raises_with_all_errors(tmp_path: Path) -> None:
    data = raw_pack()
    data["concepts"][0]["label"].pop("fr")
    data["questions"][0]["concept_ids"] = ["ghost"]
    with pytest.raises(PackError) as info:
        load_pack(write(tmp_path, data))
    errors = " | ".join(info.value.errors)
    assert "missing 'fr'" in errors and "unknown concept 'ghost'" in errors


def _drop_question_type(qtype: str, concept: str) -> Callable[[dict[str, Any]], None]:
    def mutate(d: dict[str, Any]) -> None:
        d["questions"] = [
            q for q in d["questions"] if not (q["type"] == qtype and concept in q["concept_ids"])
        ]

    return mutate


def _set(path: list[Any], value: Any) -> Callable[[dict[str, Any]], None]:
    def mutate(d: dict[str, Any]) -> None:
        node = d
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value

    return mutate


CASES: list[tuple[str, Callable[[dict[str, Any]], None], str]] = [
    ("missing French label", lambda d: d["concepts"][0]["label"].pop("fr"), "missing 'fr'"),
    ("empty French answer", _set(["questions", 0, "answer", "fr"], "  "), "answer.fr"),
    ("empty accept list", _set(["questions", 0, "accept", "en"], []), "missing 'en'"),
    ("undeclared locale", _set(["probes_untaught", 0, "prompt", "rw"], "x"), "not declared"),
    ("unknown prerequisite", _set(["concepts", 1, "prerequisites"], ["ghost"]), "ghost"),
    ("self prerequisite", _set(["concepts", 1, "prerequisites"], ["equal_parts"]), "itself"),
    (
        "prerequisite cycle",
        _set(["concepts", 0, "prerequisites"], ["fraction_of_set"]),
        "prerequisite cycle",
    ),
    ("unknown question concept", _set(["questions", 0, "concept_ids"], ["ghost"]), "ghost"),
    (
        "misconception answer for unknown misconception",
        _set(["questions", 0, "misconception_answers"], {"ghost": {"en": "a", "fr": "b"}}),
        "unknown misconception 'ghost'",
    ),
    (
        "reveal question missing",
        _set(["misconceptions", 0, "reveal_question_id"], "q_nope"),
        "unknown reveal question",
    ),
    (
        "reveal question not a probe",
        _set(["misconceptions", 0, "reveal_question_id"], "q_compare_recall"),
        "not a misconception_probe",
    ),
    ("concept without recall", _drop_question_type("recall", "fraction_of_set"), "no recall"),
    ("concept without transfer", _drop_question_type("transfer", "fraction_of_set"), "no transfer"),
    (
        "misconception without probe",
        lambda d: next(q for q in d["questions"] if q["id"] == "q_compare_probe").update(
            misconception_answers={}
        ),
        "misconception_probe without",
    ),
    ("duplicate question id", _set(["questions", 1, "id"], "q_parts_recall"), "duplicate"),
    ("bad version", _set(["version"], "1.0"), "version"),
    ("bad subject", _set(["subject"], "astrology"), "subject"),
    ("bad pack id", _set(["id"], "Fractions"), "id"),
    ("age band reversed", _set(["age_band"], [11, 8]), "age_band"),
    ("unknown field", _set(["concepts", 0, "colour"], "red"), "colour"),
]


@pytest.mark.parametrize(("name", "mutate", "expected"), CASES, ids=[c[0] for c in CASES])
def test_validator_catches(
    tmp_path: Path, name: str, mutate: Callable[[dict[str, Any]], None], expected: str
) -> None:
    errors = errors_after(tmp_path, mutate)
    assert errors, f"{name}: no error reported"
    assert any(expected in e for e in errors), errors


def test_pack_id_must_match_folder(tmp_path: Path) -> None:
    folder = tmp_path / "wrong.folder"
    folder.mkdir()
    (folder / "pack.yaml").write_text(FRACTIONS.read_text(encoding="utf-8"), encoding="utf-8")
    assert any("does not match folder" in e for e in inspect_pack(folder).errors)
