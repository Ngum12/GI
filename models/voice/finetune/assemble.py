"""Templates + paraphrases + hand-written lines -> offline filter -> balanced fine-tune set.

Usage:
python -m models.voice.finetune.assemble --templates data/finetune/v1/templates.jsonl
  --jobs data/finetune/v1/paraphrase_jobs.jsonl --paraphrases data/finetune/v1/paraphrases.jsonl
  --out-dir data/finetune/v1
v1.3: --extra data/finetune/v1.3/new_items.jsonl adds the v1.3 items (already filtered) on
top of the balanced set; their replies count toward the same-reply cap of the balanced set.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from gi_engine.text import fold
from models.voice.finetune.build import GUARD_SHARE, HARD_MOVES, MOVES, NOT_TAUGHT_SHARE
from models.voice.finetune.filter import PairFilter
from models.voice.finetune.human import load_human_lines
from models.voice.finetune.prompt_format import to_messages

SEED = 11
TOTAL = 3000
VAL_SHARE = 0.05
# The same reply text may appear at most this often, so generic moves do not collapse onto
# one sentence.
MAX_SAME_REPLY = 4
# Variety (review v0): within one (language, move), no opener above 15% and no closing form
# above 20% of the replies.
MAX_OPENER_SHARE = 0.15
MAX_ENDING_SHARE = 0.20
# Review v0.3: no not-taught closing form (tail or, without a tail, the ask) above 12%.
MAX_ENDING_SHARE_BY_MOVE = {"say_not_taught": 0.12}
# "Keep it for you" (review v0.2): at most 10% of all replies. Only five moves may use it, so
# each of those cells takes at most this share of keep replies (about 7% overall).
MAX_KEEP_CELL_SHARE = 0.3
MAX_KEEP_SHARE = 0.10
# v1.2: recall_point now covers one item, a fuzzy item, a fuzzy number, two or three items and
# the back-off, so its cell is this many times the size of the other shared moves.
TARGET_WEIGHT = {"recall_point": 2.0}
# Share of each (language, move) cell taken from paraphrases when there are enough.
PARAPHRASE_SHARE = 0.6
REVIEW_PER_LANG = 50
REVIEW_FIRST = (*HARD_MOVES, "compare", "explain_smaller", "guard_personal")
PARAPHRASE_SOURCE = "paraphrase:Qwen/Qwen3-1.7B"
QUOTES = "\"'«»“”‘’ "
WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


def clean_rewrite(text: str) -> str:
    t = text.strip().strip(QUOTES).strip()
    t = re.sub(r"\s+", " ", t)
    if t and t[-1] not in ".!?":
        t += "."
    return t


def _key(rec: dict) -> tuple:
    return (rec["lang"], rec["move"], fold(rec["child"]), fold(rec["reply"]))


def opener_key(reply: str) -> str:
    """First word; for celebrate, whose first word is always Keyoŋe, the word after it."""
    words = [fold(w) for w in WORD_RE.findall(reply)]
    if words and words[0] in ("keyoŋe", "keyone") and len(words) > 1:
        return words[1]
    return words[0] if words else ""


def ending_key(rec: dict) -> str:
    """The closing form: the last template part, or the last three words of other text."""
    if rec["source"] == "template" and rec.get("ending"):
        return rec["ending"]
    return " ".join(fold(w) for w in WORD_RE.findall(rec["reply"])[-3:])


def _input_key(rec: dict) -> tuple:
    """Language, move, child line and ask kind ("ask.action" in "en.ask_why:ask.action.2")."""
    parts = rec["template"].split(":", 1)[-1].split("+")
    ask = next((".".join(p.split(".")[:2]) for p in parts if p.startswith("ask.")), "")
    return rec["lang"], rec["move"], rec["child"], ask


def load_candidates(
    templates: Path,
    jobs: Path | None,
    paraphrases: Path | None,
    para_base: Path | None = None,
) -> list[dict]:
    """para_base: the templates file the paraphrase jobs were made from, when the templates
    were rebuilt since (template ids are renumbered on every build)."""
    rows = [json.loads(x) for x in templates.read_text(encoding="utf-8").splitlines()]
    base = rows
    if para_base:
        base = [json.loads(x) for x in para_base.read_text(encoding="utf-8").splitlines()]
    by_id = {r["id"]: r for r in base}
    # A paraphrase is used only if the current seeds still make its input and ask kind: a
    # child line removed from the seeds or a fact retyped since the jobs ran drops it.
    current = {_input_key(r) for r in rows}
    out = list(rows)
    if jobs and paraphrases and paraphrases.exists():
        job_ids = {json.loads(x)["id"] for x in jobs.read_text(encoding="utf-8").splitlines()}
        for line in paraphrases.read_text(encoding="utf-8").splitlines():
            p = json.loads(line)
            if p["job"] not in job_ids or p["job"] not in by_id:
                continue
            if _input_key(by_id[p["job"]]) not in current:
                continue
            for k, rw in enumerate(p["rewrites"]):
                reply = clean_rewrite(rw)
                if not reply:
                    continue
                rec = dict(by_id[p["job"]])
                rec.update(id=f"para-{p['job']}-{k}", reply=reply, source=PARAPHRASE_SOURCE)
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
        kept.append({**rec, "keep": pf.has_keep(rec["reply"], rec["lang"])})
    return kept, reasons


def _targets(langs: tuple[str, ...]) -> dict[tuple[str, str], int]:
    per_lang = TOTAL // len(langs)
    fixed = {
        "say_not_taught": round(per_lang * NOT_TAUGHT_SHARE),
        "guard_personal": round(per_lang * GUARD_SHARE),
    }
    others = [m for m in MOVES if m not in fixed]
    rest = per_lang - sum(fixed.values())
    weights = [TARGET_WEIGHT.get(m, 1.0) for m in others]
    sizes = [math.floor(rest * w / sum(weights)) for w in weights]
    for i in range(rest - sum(sizes)):  # hand out what rounding left over
        sizes[i % len(sizes)] += 1
    t = {}
    for lang in langs:
        for m, n in fixed.items():
            t[(lang, m)] = n
        for m, n in zip(others, sizes, strict=True):
            t[(lang, m)] = n
    return t


def balance(
    kept: list[dict],
    rng: random.Random,
    targets: dict | None = None,
    taken: list[dict] | None = None,
) -> tuple[list[dict], dict]:
    """taken: pairs already in the set (the v1.3 items); their replies count toward the cap."""
    cells: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in kept:
        cells[(r["lang"], r["move"])].append(r)
    reply_count: Counter = Counter((r["lang"], fold(r["reply"])) for r in taken or [])
    chosen, shortfall = [], {}
    for cell, n in (targets or _targets(("en", "fr"))).items():
        pool = cells.get(cell, [])
        para = [r for r in pool if r["source"] != "template"]
        tmpl = [r for r in pool if r["source"] == "template"]
        rng.shuffle(para)
        rng.shuffle(tmpl)
        n_para = min(len(para), round(n * PARAPHRASE_SHARE))
        max_opener = max(1, math.floor(n * MAX_OPENER_SHARE))
        max_ending = max(1, math.floor(n * MAX_ENDING_SHARE_BY_MOVE.get(cell[1], MAX_ENDING_SHARE)))
        max_keep = math.floor(n * MAX_KEEP_CELL_SHARE)
        n_keep = 0
        openers: Counter = Counter()
        endings: Counter = Counter()
        picked: list[dict] = []
        picked_ids: set[str] = set()
        for src, want in ((para, n_para), (tmpl, n), (para, n)):
            for r in src:
                if len(picked) >= want:
                    break
                rk = (r["lang"], fold(r["reply"]))
                ok, ek = opener_key(r["reply"]), ending_key(r)
                if (
                    r["id"] in picked_ids
                    or reply_count[rk] >= MAX_SAME_REPLY
                    or openers[ok] >= max_opener
                    or endings[ek] >= max_ending
                    or (r.get("keep") and n_keep >= max_keep)
                ):
                    continue
                picked.append(r)
                picked_ids.add(r["id"])
                reply_count[rk] += 1
                openers[ok] += 1
                endings[ek] += 1
                n_keep += bool(r.get("keep"))
        if len(picked) < n:
            shortfall["/".join(cell)] = n - len(picked)
        chosen += picked
    return chosen, shortfall


def variety(chosen: list[dict]) -> dict[str, dict]:
    """Per language and move: distinct closing forms and the largest opener and ending share."""
    cells: dict[str, list[dict]] = defaultdict(list)
    for r in chosen:
        cells[f"{r['lang']}/{r['move']}"].append(r)
    out = {}
    for cell, rs in sorted(cells.items()):
        o = Counter(opener_key(r["reply"]) for r in rs)
        e = Counter(ending_key(r) for r in rs)
        out[cell] = {
            "n": len(rs),
            "endings": len(e),
            "max_ending_share": round(max(e.values()) / len(rs), 2),
            "max_opener_share": round(max(o.values()) / len(rs), 2),
        }
    return out


def _review_counts(per_lang: int, not_taught: int) -> dict[str, int]:
    others = [m for m in REVIEW_FIRST if m in MOVES]
    others += [m for m in MOVES if m not in others and m != "say_not_taught"]
    base, extra = divmod(per_lang - not_taught, len(others))
    counts = {m: base + (1 if i < extra else 0) for i, m in enumerate(others)}
    counts["say_not_taught"] = not_taught
    return counts


def _spread(pool: list[dict], n: int, rng: random.Random) -> list[dict]:
    """n records, cycling over template ids and skipping repeated replies, so a small sample
    still shows many templates."""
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


def review_markdown(sample: list[dict], title: str, var: dict | None = None) -> str:
    lines = [
        f"# {title}",
        "",
        "Check each reply: natural for a 6-11 year old, keeps the Character Bible, says",
        "nothing the memory or the child did not say. French: gender agreement with `gi`.",
        "Mark problems next to the number. The template line shows the parts used",
        "(lead / ask / tail / keep / playful / backoff) in models/voice/finetune/templates.yaml.",
        "",
    ]
    for i, r in enumerate(sample, 1):
        mem = "; ".join(f"[{m['strength']}] {m['text']}" for m in r["memory"]) or "(none)"
        src = "template" if r["source"] == "template" else r["source"]
        tags = " · back-off" if r.get("back_off") else ""
        lines.append(f"## {i}. {r['lang']} · {r['move']} · age {r['age']} · gi {r['gender']}{tags}")
        lines.append(f"- source: {src} `{r['template']}`")
        lines.append(f"- memory: {mem}")
        lines += [f"- earlier: {e}" for e in r.get("earlier") or []]
        lines += [f"- child: {r['child']}", f"- **GI: {r['reply']}**", ""]
    if var:
        lines += [
            "## Variety in the balanced set (per language and move)",
            "",
            "| cell | replies | closing forms | largest ending share | largest opener share |",
            "|---|---|---|---|---|",
        ]
        lines += [
            f"| {c} | {v['n']} | {v['endings']} | {v['max_ending_share']:.0%} | "
            f"{v['max_opener_share']:.0%} |"
            for c, v in var.items()
        ]
    return "\n".join(lines) + "\n"


def _no_tail_share(chosen: list[dict]) -> dict[str, float]:
    """Ages up to 8 have a two-sentence limit, so a not-taught reply (statement + ask) never
    has room for a tail there; the 40% target applies to ages 9 to 11."""
    nt = [r for r in chosen if r["move"] == "say_not_taught" and r["source"] == "template"]
    out = {}
    for band, rs in (("all", nt), ("age_9_11", [r for r in nt if r["age"] >= 9])):
        out[band] = round(sum("tail." not in r["template"] for r in rs) / max(1, len(rs)), 2)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--templates", type=Path, required=True)
    ap.add_argument("--jobs", type=Path)
    ap.add_argument("--paraphrases", type=Path)
    ap.add_argument("--para-base", type=Path, help="templates the paraphrase jobs came from")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--review-only", action="store_true", help="write review.md and stats only")
    ap.add_argument("--review-per-lang", type=int, default=REVIEW_PER_LANG)
    ap.add_argument("--review-not-taught", type=int, default=REVIEW_PER_LANG // len(MOVES))
    ap.add_argument("--title", default="Fine-tune review sample (v1)")
    ap.add_argument("--extra", type=Path, help="filtered items added on top (v1.3)")
    args = ap.parse_args()
    rng = random.Random(SEED)
    pf = PairFilter()
    cands = load_candidates(args.templates, args.jobs, args.paraphrases, args.para_base)
    kept, reasons = filter_candidates(cands, pf)
    extra = []
    if args.extra:
        extra = [json.loads(x) for x in args.extra.read_text(encoding="utf-8").splitlines()]
        bad = [r["id"] for r in extra if not pf.check(r).passed]
        if bad:
            raise SystemExit(f"extra pairs fail the filter: {bad[:5]}")
        extra_keys = {_key(r) for r in extra}
        kept = [r for r in kept if _key(r) not in extra_keys]
    base, shortfall = balance(kept, rng, taken=extra)
    chosen = base + extra
    human = load_human_lines()
    human_notes = {h["id"]: list(pf.check(h).failures) for h in human}
    var = variety(chosen)
    review = review_sample(chosen, rng, args.review_per_lang, args.review_not_taught)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    md = review_markdown(review, args.title, var)
    (args.out_dir / "review.md").write_text(md, encoding="utf-8", newline="\n")
    stats = {
        "candidates": len(cands),
        "paraphrase_candidates": sum(r["source"] != "template" for r in cands),
        "kept": len(kept),
        "chosen": len(chosen),
        "human_lines": len(human),
        # hand-written lines go in as written; these are the rules they break, for review
        "human_rule_notes": human_notes,
        "by_lang": Counter(r["lang"] for r in chosen),
        "by_move": Counter(r["move"] for r in chosen),
        "by_source": Counter(r["source"] for r in chosen),
        "base": len(base),
        "extra_by_item": Counter(f"{r['item']}/{r['lang']}" for r in extra),
        "not_taught_share": round(
            sum(r["move"] == "say_not_taught" for r in chosen) / max(1, len(chosen)), 3
        ),
        "back_off": sum(bool(r.get("back_off")) for r in chosen),
        "keep_share": round(sum(bool(r.get("keep")) for r in chosen) / max(1, len(chosen)), 3),
        "unique_replies": len({fold(r["reply"]) for r in chosen}),
        # review v0.3: about 40% of not-taught template replies end without a tail
        "not_taught_template_no_tail": _no_tail_share(chosen),
        "shortfall": shortfall,
        "rejections": dict(reasons.most_common()),
        "variety": var,
    }
    if stats["keep_share"] > MAX_KEEP_SHARE:
        raise SystemExit(f"keep-it-for-you share {stats['keep_share']} is over {MAX_KEEP_SHARE}")
    if not args.review_only:
        data = chosen + human
        rng.shuffle(data)
        n_val = round(len(chosen) * VAL_SHARE)
        # hand-written lines always train; validation comes from generated pairs only
        val = [r for r in data if r["source"] != "human:dionne"][:n_val]
        val_ids = {r["id"] for r in val}
        splits = {"val": val, "train": [r for r in data if r["id"] not in val_ids]}
        for name, recs in splits.items():
            with (args.out_dir / f"{name}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
                for r in recs:
                    row = {**r, "messages": to_messages(r)}
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
        stats.update(train=len(splits["train"]), val=len(val))
    (args.out_dir / "stats.json").write_text(
        json.dumps(stats, indent=1), encoding="utf-8", newline="\n"
    )
    print(json.dumps({k: v for k, v in stats.items() if k != "variety"}, indent=1))


if __name__ == "__main__":
    main()
