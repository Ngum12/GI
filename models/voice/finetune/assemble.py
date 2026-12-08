"""Templates + Qwen3-1.7B paraphrases -> offline filter -> balanced fine-tune set.

Usage:
python -m models.voice.finetune.assemble --templates data/finetune/v1/templates.jsonl
  --jobs data/finetune/v1/paraphrase_jobs.jsonl --paraphrases data/finetune/v1/paraphrases.jsonl
  --out-dir data/finetune/v1
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from gi_engine.text import fold
from models.voice.finetune.build import MOVES, NOT_TAUGHT_SHARE
from models.voice.finetune.filter import PairFilter
from models.voice.finetune.prompt_format import to_messages

SEED = 11
TOTAL = 3000
VAL_SHARE = 0.05
# The same reply text may appear at most this often, so generic moves do not collapse onto
# one sentence.
MAX_SAME_REPLY = 4
# Share of each (language, move) cell taken from paraphrases when there are enough.
PARAPHRASE_SHARE = 0.6
REVIEW_PER_LANG = 50
PARAPHRASE_SOURCE = "paraphrase:Qwen/Qwen3-1.7B"
QUOTES = "\"'«»“”‘’ "


def clean_rewrite(text: str) -> str:
    t = text.strip().strip(QUOTES).strip()
    t = re.sub(r"\s+", " ", t)
    if t and t[-1] not in ".!?":
        t += "."
    return t


def _key(rec: dict) -> tuple:
    return (rec["lang"], rec["move"], fold(rec["child"]), fold(rec["reply"]))


def load_candidates(templates: Path, jobs: Path | None, paraphrases: Path | None) -> list[dict]:
    rows = [json.loads(x) for x in templates.read_text(encoding="utf-8").splitlines()]
    by_id = {r["id"]: r for r in rows}
    out = list(rows)
    if jobs and paraphrases and paraphrases.exists():
        job_ids = {json.loads(x)["id"] for x in jobs.read_text(encoding="utf-8").splitlines()}
        for line in paraphrases.read_text(encoding="utf-8").splitlines():
            p = json.loads(line)
            if p["job"] not in job_ids or p["job"] not in by_id:
                continue
            for k, rw in enumerate(p["rewrites"]):
                reply = clean_rewrite(rw)
                if not reply:
                    continue
                rec = dict(by_id[p["job"]])
                rec.update(id=f"{p['job']}p{k}", reply=reply, source=PARAPHRASE_SOURCE)
                out.append(rec)
    return out


def filter_candidates(cands: list[dict], pf: PairFilter) -> tuple[list[dict], Counter]:
    kept, reasons, seen = [], Counter(), set()
    for rec in cands:
        verdict = pf.check(rec)
        if not verdict.passed:
            reasons.update(f"{rec['source'].split(':')[0]}:{f}" for f in verdict.failures)
            continue
        k = _key(rec)
        if k in seen:
            reasons["duplicate"] += 1
            continue
        seen.add(k)
        kept.append(rec)
    return kept, reasons


def _targets(langs: tuple[str, ...]) -> dict[tuple[str, str], int]:
    per_lang = TOTAL // len(langs)
    not_taught = round(per_lang * NOT_TAUGHT_SHARE)
    others = [m for m in MOVES if m != "say_not_taught"]
    base, extra = divmod(per_lang - not_taught, len(others))
    t = {}
    for lang in langs:
        t[(lang, "say_not_taught")] = not_taught
        for i, m in enumerate(others):
            t[(lang, m)] = base + (1 if i < extra else 0)
    return t


def balance(kept: list[dict], rng: random.Random) -> tuple[list[dict], dict]:
    cells: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in kept:
        cells[(r["lang"], r["move"])].append(r)
    reply_count: Counter = Counter()
    chosen, shortfall = [], {}
    for cell, n in _targets(("en", "fr")).items():
        pool = cells.get(cell, [])
        para = [r for r in pool if r["source"] != "template"]
        tmpl = [r for r in pool if r["source"] == "template"]
        rng.shuffle(para)
        rng.shuffle(tmpl)
        n_para = min(len(para), round(n * PARAPHRASE_SHARE))
        picked: list[dict] = []
        picked_ids: set[str] = set()
        for src, want in ((para, n_para), (tmpl, n), (para, n)):
            for r in src:
                if len(picked) >= want:
                    break
                rk = (r["lang"], fold(r["reply"]))
                if r["id"] in picked_ids or reply_count[rk] >= MAX_SAME_REPLY:
                    continue
                picked.append(r)
                picked_ids.add(r["id"])
                reply_count[rk] += 1
        if len(picked) < n:
            shortfall["/".join(cell)] = n - len(picked)
        chosen += picked
    return chosen, shortfall


def _review_counts(per_lang: int, not_taught: int) -> dict[str, int]:
    others = [m for m in MOVES if m != "say_not_taught"]
    base, extra = divmod(per_lang - not_taught, len(others))
    counts = {m: base + (1 if i < extra else 0) for i, m in enumerate(others)}
    counts["say_not_taught"] = not_taught
    return counts


def _spread(pool: list[dict], n: int, rng: random.Random) -> list[dict]:
    """n records, cycling over template ids and skipping repeated replies, so a small sample
    still shows every template."""
    by_tid: dict[str, list[dict]] = defaultdict(list)
    for r in rng.sample(pool, len(pool)):
        by_tid[r["template"]].append(r)
    tids = sorted(by_tid)
    rng.shuffle(tids)
    out, replies = [], set()
    while len(out) < n and any(by_tid.values()):
        for t in tids:
            while by_tid[t]:
                r = by_tid[t].pop()
                if fold(r["reply"]) not in replies:
                    out.append(r)
                    replies.add(fold(r["reply"]))
                    break
            if len(out) == n:
                break
    return out


def review_sample(
    pool: list[dict],
    rng: random.Random,
    per_lang: int = REVIEW_PER_LANG,
    not_taught: int = REVIEW_PER_LANG // len(MOVES),
) -> list[dict]:
    out = []
    for lang in ("en", "fr"):
        for m, n in _review_counts(per_lang, not_taught).items():
            cell = [r for r in pool if r["lang"] == lang and r["move"] == m]
            out += _spread(cell, n, rng)
    return out


def review_markdown(sample: list[dict], title: str) -> str:
    lines = [
        f"# {title}",
        "",
        "Check each reply: natural for a 6-11 year old, keeps the Character Bible, says",
        "nothing the memory or the child did not say. French: gender agreement with `gi`.",
        "Mark problems next to the number. The template id (e.g. en.ask_why.2) is the line",
        "in models/voice/finetune/templates.yaml.",
        "",
    ]
    for i, r in enumerate(sample, 1):
        mem = "; ".join(f"[{m['strength']}] {m['text']}" for m in r["memory"]) or "(none)"
        src = "template" if r["source"] == "template" else "paraphrase"
        lines += [
            f"## {i}. {r['lang']} · {r['move']} · age {r['age']} · gi {r['gender']} · "
            f"{src} of {r['template']}",
            f"- memory: {mem}",
            f"- child: {r['child']}",
            f"- **GI: {r['reply']}**",
            "",
        ]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--templates", type=Path, required=True)
    ap.add_argument("--jobs", type=Path)
    ap.add_argument("--paraphrases", type=Path)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--review-only", action="store_true", help="write only review.md")
    ap.add_argument("--review-per-lang", type=int, default=REVIEW_PER_LANG)
    ap.add_argument("--review-not-taught", type=int, default=REVIEW_PER_LANG // len(MOVES))
    ap.add_argument("--title", default="Fine-tune review sample (v1)")
    args = ap.parse_args()
    rng = random.Random(SEED)
    cands = load_candidates(args.templates, args.jobs, args.paraphrases)
    kept, reasons = filter_candidates(cands, PairFilter())
    if args.review_only:
        review = review_sample(kept, rng, args.review_per_lang, args.review_not_taught)
        args.out_dir.mkdir(parents=True, exist_ok=True)
        md = review_markdown(review, args.title)
        (args.out_dir / "review.md").write_text(md, encoding="utf-8")
        print(json.dumps({"review": len(review), "kept": len(kept)}))
        return
    chosen, shortfall = balance(kept, rng)
    rng.shuffle(chosen)
    n_val = round(len(chosen) * VAL_SHARE)
    splits = {"val": chosen[:n_val], "train": chosen[n_val:]}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name, recs in splits.items():
        with (args.out_dir / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps({**r, "messages": to_messages(r)}, ensure_ascii=False) + "\n")
    review = review_sample(chosen, rng, args.review_per_lang, args.review_not_taught)
    (args.out_dir / "review.md").write_text(review_markdown(review, args.title), encoding="utf-8")
    stats = {
        "candidates": len(cands),
        "paraphrase_candidates": sum(r["source"] != "template" for r in cands),
        "kept": len(kept),
        "chosen": len(chosen),
        "train": len(splits["train"]),
        "val": n_val,
        "by_lang": Counter(r["lang"] for r in chosen),
        "by_move": Counter(r["move"] for r in chosen),
        "by_source": Counter(r["source"] for r in chosen),
        "unique_replies": len({fold(r["reply"]) for r in chosen}),
        "shortfall": shortfall,
        "rejections": dict(reasons.most_common()),
    }
    (args.out_dir / "stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
