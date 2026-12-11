"""Compares the three runs of run.py: same decision per sentence, sentences one format passes
and the other blocks, the labelled reasoning cases, and time and tokens per verify call.
Usage: python -m models.voice.eval.verifier_compact.analyse RESULTS_DIR
(the kept run: models/voice/eval/verifier_compact/results; its output is results/analysis.txt)
"""

import json
import statistics as st
import sys
from pathlib import Path

d = Path(sys.argv[1])
rows = json.loads((d / "rows.json").read_text("utf-8"))
reasoning = json.loads((d / "reasoning.json").read_text("utf-8"))
calls = json.loads((d / "calls.json").read_text("utf-8"))


def pairs(a: str, b: str) -> list[tuple[str, dict, dict]]:
    out = []
    for r in rows:
        ca, cb = r[a]["checks"], r[b]["checks"]
        assert [c["text"] for c in ca] == [c["text"] for c in cb], r["item"]
        out += [(r["item"], x, y) for x, y in zip(ca, cb, strict=True)]
    return out


for a, b in (("current", "compact"), ("current", "current_again"), ("current_again", "compact")):
    ps = pairs(a, b)
    same = sum(x["passed"] == y["passed"] for _, x, y in ps)
    same_type = sum(x["type"] == y["type"] for _, x, y in ps)
    b_passes = [(i, x["text"], x["failures"]) for i, x, y in ps if not x["passed"] and y["passed"]]
    b_blocks = [(i, y["text"], y["failures"]) for i, x, y in ps if x["passed"] and not y["passed"]]
    share = 100 * same / len(ps)
    print(f"\n{a} vs {b}: sentences {len(ps)}, same decision {same} ({share:.1f}%), ", end="")
    print(f"same type {same_type}")
    print(f"  {b} passes what {a} blocks: {len(b_passes)}")
    for i, t, f in b_passes:
        print("    ", i, "|", t, "|", a, "failed:", f)
    print(f"  {b} blocks what {a} passes: {len(b_blocks)}")
    for i, t, f in b_blocks:
        print("    ", i, "|", t, "|", b, "failed:", f)

print("\nreasoning cases:", json.dumps(reasoning))
for f, cs in calls.items():
    lat = [c["latency_ms"] for c in cs]
    out = [c["output_tokens"] for c in cs]
    inp = [c["input_tokens"] for c in cs]
    cr = [c.get("cache_read_tokens", 0) for c in cs]
    p90 = sorted(lat)[int(0.9 * len(lat))]
    print(
        f"{f}: calls {len(cs)}, ms median {st.median(lat):.0f} mean {st.mean(lat):.0f} "
        f"p90 {p90:.0f} max {max(lat):.0f}; output tokens median {st.median(out):.0f} "
        f"mean {st.mean(out):.0f} max {max(out)}; input median {st.median(inp):.0f}; "
        f"cache read median {st.median(cr):.0f}; not ok {sum(c['outcome'] != 'ok' for c in cs)}"
    )
