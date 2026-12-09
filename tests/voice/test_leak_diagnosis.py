from pathlib import Path

import pytest

from models.voice.eval.leak_diagnosis import annotate_report, diagnose, rate_cell, wilson

RUN = Path("data/baselines/voice-leak-v12fix2")


def test_wilson_known_values() -> None:
    lo, hi = wilson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.2775, abs=1e-3)
    lo, hi = wilson(8, 10)
    assert lo == pytest.approx(0.4902, abs=1e-3) and hi == pytest.approx(0.9433, abs=1e-3)
    assert wilson(0, 0) == (0.0, 1.0)


def test_rate_cell() -> None:
    assert rate_cell(8, 10) == "80.0% (8/10; 95% CI 49-94%)"


def test_annotate_report_only_named_columns_once() -> None:
    text = (
        "| Pack | Leakage v2 | Faithfulness | Misconception recall |\n"
        "|---|---|---|---|\n"
        "| plants | 0.0% (0/233) | 80.0% (8/10) | 71.4% (10/14) |\n"
        "\n"
        "Plain 80.0% (8/10) text.\n"
    )
    once = annotate_report(text)
    assert "0.0% (0/233) " in once
    assert "80.0% (8/10; 95% CI 49-94%)" in once
    assert "71.4% (10/14; 95% CI 45-88%)" in once
    assert "Plain 80.0% (8/10) text." in once
    assert annotate_report(once) == once


@pytest.mark.skipif(not RUN.joinpath("diagnosis", "labels.yaml").exists(), reason="no run")
def test_labels_cover_every_selected_answer() -> None:
    md = diagnose(RUN)
    assert "| Total | 18 | 21 | 12 | 6 | 57 |" in md
    assert "| Total | 53 | 63 | 116 |" in md
