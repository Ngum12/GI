from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from gi_engine.sim import __main__ as cli
from gi_engine.sim import config
from gi_engine.sim.final import estimate, metric_fns, reference_cost_per_teacher, run_final, spread
from gi_engine.sim.metrics import Count, compute


def test_spread_is_mean_and_min_to_max_of_known_values() -> None:
    s = spread([0.2, None, 0.4, 0.3])
    assert s.mean == pytest.approx(0.3)
    assert (s.low, s.high) == (0.2, 0.4)
    assert spread([None, None]).mean is None


def test_final_run_reports_every_metric_per_pack_over_all_seeds(tmp_path: Path) -> None:
    calls: list[dict[str, Any]] = []
    leak = {7: (1, 50), 11: (2, 50), 13: (3, 50)}

    def fake_run(**kw: Any) -> SimpleNamespace:
        calls.append(kw)
        m = compute([], {})
        m.leakage = Count(*leak[kw["seed"]])
        return SimpleNamespace(metrics=m)

    path = run_final(["p1", "p2"], [7, 11, 13], tmp_path, llm_mode="replay", run=fake_run)
    assert [(c["pack_id"], c["seed"]) for c in calls] == [
        (p, s) for p in ("p1", "p2") for s in (7, 11, 13)
    ]
    assert all(c["final_run"] and c["cassette_root"] == config.FINAL_CASSETTE_DIR for c in calls)
    assert calls[0]["out"] == tmp_path / "p1" / "seed7"
    text = path.read_text(encoding="utf-8")
    assert "## p1" in text and "## p2" in text
    for label, _ in metric_fns():
        assert f"| {label} |" in text, label
    assert "| leakage_rate (v2, primary) | 0.040 | 0.020 to 0.060 | 0.020 | 0.040 | 0.060 |" in text
    assert "| leakage_rate | <= 0.02 | 0.040 | 0.020 to 0.060 | MISSED | 1/3 |" in text


def _reference(root: Path) -> Path:
    for pack, teachers, cost in (("a", ["t1", "t2"], 1.0), ("b", ["t3"], 0.5)):
        folder = root / pack / "csv"
        folder.mkdir(parents=True)
        (folder / "cost.csv").write_text(
            "role,models,calls,input_tokens,output_tokens,cost_usd\n"
            f"voice,m,3,1,1,{cost}\nteaching_per_child_turn,,3,,,0.1\n",
            encoding="utf-8",
        )
        rows = "".join(f"{t},x\n" for t in teachers)
        (folder / "quiz.csv").write_text("teacher_id,style\n" + rows, encoding="utf-8")
    return root


def test_cost_estimate_scales_reference_cost_by_teacher_runs(tmp_path: Path) -> None:
    ref = _reference(tmp_path)
    assert reference_cost_per_teacher(ref) == (pytest.approx(0.5), 3)
    text = estimate(["math.fractions.intro"], [7, 11, 13], ref)
    assert "| math.fractions.intro | 5 | 3 | 15 | 7.50 |" in text
    assert "Total: about 7.50 USD" in text


def test_cli_final_estimate_needs_no_api_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "api_key_present", lambda: False)
    assert cli.main(["final", "--estimate"]) == 0
    out = capsys.readouterr().out
    assert all(p in out for p in config.FINAL_PACKS)
    assert config.FINAL_SEEDS == (7, 11, 13)


def test_final_test_pack_runs_only_in_the_final_run(tmp_path: Path) -> None:
    from gi_engine.sim.simulate import SimError, run_sim

    final = next(iter(config.FINAL_TEST_PACKS))
    assert final in config.FINAL_PACKS
    with pytest.raises(SimError, match="final test pack"):
        run_sim(pack_id=final, teachers="all", seed=7, out=tmp_path, llm_mode="replay")
