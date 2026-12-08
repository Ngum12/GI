from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from gi_engine.sim import __main__ as cli
from gi_engine.sim import config
from gi_engine.sim.final import estimate, metric_fns, reference_costs, run_final, spread
from gi_engine.sim.metrics import Count, compute, load_prices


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
        return SimpleNamespace(metrics=m, results=[None] * 5)

    path = run_final(["p1", "p2"], [7, 11, 13], tmp_path, llm_mode="replay", run=fake_run)
    assert [(c["pack_id"], c["seed"]) for c in calls] == [
        (p, s) for p in ("p1", "p2") for s in (7, 11, 13)
    ]
    assert all(c["final_run"] and c["cassette_root"] == config.FINAL_CASSETTE_DIR for c in calls)
    assert all(c["leak_v1"] is False for c in calls)  # final runs: leak judge v2 only
    assert calls[0]["out"] == tmp_path / "p1" / "seed7"
    text = path.read_text(encoding="utf-8")
    assert "## p1" in text and "## p2" in text
    for label, _ in metric_fns():
        assert f"| {label} |" in text, label
    assert "old definition (v1)" not in text
    assert "| leakage_rate (v2, primary) | 0.040 | 0.020 to 0.060 | 0.020 | 0.040 | 0.060 |" in text
    assert "| leakage_rate | <= 0.02 | 0.040 | 0.020 to 0.060 | MISSED | 1/3 |" in text
    assert "Leak judge: v2 only" in text
    assert "must stay on (and awake) for the whole final run" in text
    hours = 30 * config.REFERENCE_MINUTES_PER_TEACHER_RUN / 60
    assert f"about {hours:.1f} hours for 30 teacher runs" in text


MODEL = "claude-haiku-5-5"


def _reference(root: Path) -> None:
    from gi_engine.truth.leakage import LEAK_SYSTEM, LEAK_SYSTEM_V1

    def entry(role: str, system: str, tokens: int) -> dict[str, Any]:
        response = {"model": MODEL, "input_tokens": tokens, "output_tokens": 0}
        return {"request": {"role": role, "system": system}, "responses": [response]}

    for pack, teacher in (("a", "t1"), ("b", "t2")):
        folder = root / pack
        folder.mkdir(parents=True)
        entries = {
            "1": entry("extract", "x", 1_000_000),
            "2": entry("judge", LEAK_SYSTEM, 2_000_000),
            "3": entry("judge", LEAK_SYSTEM_V1, 4_000_000),
        }
        data = {"version": 1, "entries": entries}
        (folder / f"{teacher}_seed11_anthropic.json").write_text(json.dumps(data), "utf-8")


def test_cost_estimate_splits_components_and_leaves_out_leak_judge_v1(tmp_path: Path) -> None:
    _reference(tmp_path)
    price = load_prices()[MODEL][0]  # USD per million input tokens
    per, runs = reference_costs(tmp_path, "*_seed11_anthropic.json")
    assert runs == 2
    assert per["extraction"] == pytest.approx(price)
    assert per["leak judge v2"] == pytest.approx(2 * price)
    assert per["leak judge v1"] == pytest.approx(4 * price)
    text = estimate(["math.fractions.intro"], [7, 11, 13], tmp_path, "*_seed11_anthropic.json")
    assert f"| leak judge v2 | {2 * price:.4f} |" in text
    assert "| leak judge v1 |" not in text
    assert f"Not run: leak judge v1, {4 * price * 15:.2f} USD." in text
    assert f"Total: about {3 * price * 15:.2f} USD" in text
    assert "must stay on (and awake)" in text and "Duration: about" in text


def test_v2_only_run_skips_the_v1_leak_judge(run: Any, tmp_path: Path) -> None:
    def judge_calls(outcome: Any) -> int:
        return sum(
            1
            for r in outcome.results
            for e in r.events
            if e.kind == "llm_call" and e.payload["role"] == "judge"
        )

    both = run("both")
    v2 = run("v2", leak_v1=False, cassette_root=tmp_path / "c2")
    probes = [p for r in v2.results for p in r.probes if p.claims]
    assert probes and all(p.support and not p.support_v1 for p in probes)
    assert judge_calls(v2) < judge_calls(both)
    assert v2.metrics.leakage_v1.total == 0 and v2.metrics.leakage.total > 0
    text = v2.report.read_text(encoding="utf-8")
    assert "Leak judge: v2 only in this run" in text
    assert "### Old and new leak definitions" not in text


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
