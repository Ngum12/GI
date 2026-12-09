"""Blind review kit: balanced, shuffled with a fixed seed, blind forms, separate key, scoring."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from models.voice.eval import blind_review as br

ROOT = Path(__file__).resolve().parents[2]
CASES = [
    ROOT / "data" / "eval" / "heldout-v2" / "cases.yaml",
    ROOT / "models" / "voice" / "eval" / "baseline_cases.yaml",
    ROOT / "models" / "voice" / "eval" / "heldout_cases.yaml",
]


def _build(tmp_path: Path) -> tuple[list[br.Item], str]:
    items = br.shuffle_and_number(br.placeholder_items(CASES, br.PER_LANG))
    raters = {"Ama": ("en", "fr"), "Luc": ("fr",), "Bea": ("en", "fr")}
    return items, br.write_kit(items, raters, tmp_path)


def test_kit_is_balanced_and_takes_new_set_first(tmp_path: Path) -> None:
    items, _ = _build(tmp_path)
    assert Counter(i.lang for i in items) == {"en": 100, "fr": 100}
    assert Counter((i.lang, i.model) for i in items) == {
        (lang, m): 50 for lang in ("en", "fr") for m in br.LABELS.values()
    }
    by_set = Counter((i.lang, i.set) for i in items if i.model == "v1.2")
    assert by_set[("en", "heldout-v2")] == 20 and by_set[("en", "baseline_cases")] == 20
    # both models answer the same cases
    for lang in ("en", "fr"):
        cases = [
            Counter(i.case for i in items if i.lang == lang and i.model == m)
            for m in br.LABELS.values()
        ]
        assert cases[0] == cases[1]


def test_shuffle_is_fixed_and_hides_the_model(tmp_path: Path) -> None:
    items, kit = _build(tmp_path)
    again = br.shuffle_and_number(br.placeholder_items(CASES, br.PER_LANG))
    assert [(i.item, i.case, i.model) for i in items] == [(i.item, i.case, i.model) for i in again]
    first_half = [i.model for i in items if i.lang == "en"][:50]
    assert 10 < first_half.count("v1.2") < 40  # mixed, not grouped by model
    form = (tmp_path / "forms" / "Ama.html").read_text(encoding="utf-8")
    for secret in ("v1.2", "base-persona", "Qwen", "heldout", "baseline", "case"):
        assert secret not in form.replace("cases", ""), secret
    assert kit in form
    luc = (tmp_path / "forms" / "Luc.html").read_text(encoding="utf-8")
    assert "FR-001" in luc and "EN-001" not in luc
    assert (tmp_path / "private" / "answer_key.csv").exists()
    assert not list((tmp_path / "forms").glob("*.csv"))


def test_form_escapes_text() -> None:
    item = br.Item("EN-001", "en", 7, "</script><b>hi</b>", "ok", "v1.2", "c", "s")
    page = br.form_html("R<1>", [item], "kit")
    assert "</script><b>" not in page and "R&lt;1&gt;" in page
    data = page.split("const ITEMS = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(data.replace("<\\/", "</"))[0]["child"] == "</script><b>hi</b>"


def _answers(tmp_path: Path, rater: str, kit: str, items: list[br.Item], rule) -> Path:
    path = tmp_path / f"{rater}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kit", "rater", "item", "natural", "understandable", "comment"])
        for i in items:
            w.writerow([kit, rater, i.item, rule(i), "yes", "short" if i.item == "EN-001" else ""])
    return path


def test_score_unblinds_and_measures_agreement(tmp_path: Path) -> None:
    items, kit = _build(tmp_path)
    key = tmp_path / "private" / "answer_key.csv"
    a = _answers(tmp_path, "Ama", kit, items, lambda i: "yes" if i.model == "v1.2" else "no")
    b = _answers(tmp_path, "Bea", kit, items, lambda i: "yes" if i.model == "v1.2" else "no")
    text = br.score(key, [a, b])
    assert "| EN | v1.2 | 100% (100/100) |" in text
    assert "| EN | base-persona | 0% (0/100) |" in text
    assert "| natural | Ama / Bea | 200 | 100% | 1.00 |" in text
    assert "| natural | 2 | 200 | 1.00 |" in text
    assert "EN-001 (" in text and "): short" in text


def test_score_rejects_answers_from_another_kit(tmp_path: Path) -> None:
    items, _ = _build(tmp_path)
    wrong = _answers(tmp_path, "Ama", "otherkit", items, lambda i: "yes")
    try:
        br.score(tmp_path / "private" / "answer_key.csv", [wrong])
    except SystemExit as e:
        assert "otherkit" in str(e)
    else:
        raise AssertionError("answers from another kit were accepted")


def test_kappa_values() -> None:
    assert br._kappa(["yes", "no", "yes", "no"], ["yes", "no", "yes", "no"]) == 1.0
    assert br._kappa(["yes", "no", "yes", "no"], ["no", "yes", "no", "yes"]) == -1.0
    assert br._fleiss([["yes", "yes"], ["no", "no"]]) == 1.0
