"""Blind review kit: balanced, per-rater orders with spacing and repeats, key, scoring."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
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
    for secret in ("v1.2", "base-persona", "Qwen", "heldout", "baseline", "case", "repeat"):
        assert secret not in form.replace("cases", ""), secret
    for canonical in ("EN-001", "FR-001"):
        assert canonical not in form  # forms number by position only
    assert kit in form
    assert (tmp_path / "private" / "answer_key.csv").exists()
    assert not list((tmp_path / "forms").glob("*.csv"))


def test_form_escapes_text() -> None:
    item = br.Item("EN-001", "en", 7, "</script><b>hi</b>", "ok", "v1.2", "c", "s")
    page = br.form_html("R<1>", [br.Shown("R<1>", 1, "001", item, False)], "kit")
    assert "</script><b>" not in page and "R&lt;1&gt;" in page
    data = page.split("const ITEMS = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(data.replace("<\\/", "</"))[0]["child"] == "</script><b>hi</b>"


def _key(tmp_path: Path) -> list[dict]:
    with (tmp_path / "private" / "answer_key.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _answers(tmp_path: Path, rater: str, kit: str, rule) -> Path:
    """rule(key row) -> natural answer; every position of the rater's form answered."""
    path = tmp_path / f"{rater}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kit", "rater", "item", "natural", "understandable", "comment"])
        for r in _key(tmp_path):
            if r["rater"] == rater:
                note = "short" if r["item"] == "EN-001" and r["repeat"] == "0" else ""
                w.writerow([kit, rater, r["shown"].lstrip("0"), rule(r), "yes", note])
    return path


def test_each_rater_has_an_own_order_with_spacing_and_repeats(tmp_path: Path) -> None:
    items, _ = _build(tmp_path)
    rows = _key(tmp_path)
    by_rater: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_rater[r["rater"]].append(r)
    assert {len(v) for k, v in by_rater.items() if k != "Luc"} == {206}
    assert len(by_rater["Luc"]) == 106 and {r["lang"] for r in by_rater["Luc"]} == {"fr"}
    orders = {k: [r["item"] for r in v] for k, v in by_rater.items()}
    assert orders["Ama"] != orders["Bea"]
    for rater, rs in by_rater.items():
        assert {r["rater_seed"] for r in rs} == {str(br.rater_seed(rater))}
        assert [r["shown"] for r in rs] == [f"{k:03d}" for k in range(1, len(rs) + 1)]
        reps = [r for r in rs if r["repeat"] == "1"]
        assert len(reps) == br.REPEATS
        assert Counter(r["item"] for r in rs if r["repeat"] == "0") == Counter(
            i.item for i in items if i.lang in {r["lang"] for r in rs}
        )  # every item once, plus the repeats
        seen_at: dict[tuple, list[int]] = defaultdict(list)
        first: dict[str, int] = {}
        for k, r in enumerate(rs):
            seen_at[(r["set"], r["case"])].append(k)
            if r["repeat"] == "1":
                assert k - first[r["item"]] >= br.REPEAT_GAP
            else:
                first[r["item"]] = k
        for at in seen_at.values():
            assert all(b - a >= br.MIN_CASE_GAP for a, b in zip(at, at[1:], strict=False))
    # fixed: the same build gives the same orders
    again = tmp_path / "again"
    br.write_kit(items, {"Ama": ("en", "fr"), "Luc": ("fr",), "Bea": ("en", "fr")}, again)
    assert _key(again) == rows


def test_score_unblinds_and_measures_agreement(tmp_path: Path) -> None:
    items, kit = _build(tmp_path)
    key = tmp_path / "private" / "answer_key.csv"
    by_model = lambda r: "yes" if r["model"] == "v1.2" else "no"  # noqa: E731
    a = _answers(tmp_path, "Ama", kit, by_model)
    # Bea gives the other natural answer on every repeat
    flip = lambda r: by_model(r) if r["repeat"] == "0" else "no" if by_model(r) == "yes" else "yes"  # noqa: E731, E501
    b = _answers(tmp_path, "Bea", kit, flip)
    text = br.score(key, [a, b])
    # repeats are not counted: 50 cases x 2 raters per model and language
    assert "| EN | v1.2 | 100% (100/100) |" in text
    assert "| EN | base-persona | 0% (0/100) |" in text
    assert "| natural | Ama / Bea | 200 | 100% | 1.00 |" in text
    assert "| natural | 2 | 200 | 1.00 |" in text
    assert "| Ama | 6 | 100% (6/6) | 100% (6/6) |" in text
    assert "| Bea | 6 | 0% (0/6) | 100% (6/6) |" in text
    assert "Blinding is partial" in text
    assert "EN-001 (" in text and "): short" in text


def test_score_rejects_answers_from_another_kit(tmp_path: Path) -> None:
    _build(tmp_path)
    wrong = _answers(tmp_path, "Ama", "otherkit", lambda r: "yes")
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
