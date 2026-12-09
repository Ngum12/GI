"""Blind team review of the voice: two models' replies to the same cases, shuffled and unlabelled.

build: per language, take cases in the order of the given sets (first set first) that have a
  reply from both models, up to --per-lang cases, so each language gets 2 x per-lang items,
  numbered after a shuffle with a fixed seed. Each rater gets an own order from an own fixed seed
  (recorded in the key): the two replies of a case are at least MIN_CASE_GAP items apart, and
  REPEATS items are shown a second time, at least REPEAT_GAP items after the first showing, to
  measure self-agreement. Forms number items by position only; which model wrote each, and
  which items are repeats, goes only to the answer key (private/answer_key.csv, one row per
  rater and position). One offline HTML form per rater (forms/<rater>.html) shows child age,
  child line and the reply; the rater answers Natural? and Understandable for a 6-11 year old?
  (yes/no) with an optional comment, and saves a CSV.
  --placeholder builds the kit from the case files alone, with placeholder replies.
score: unblinds the returned CSVs with the key: yes % per model and language for each question,
  agreement between raters (percent agreement, Cohen's kappa per pair, Fleiss' kappa) and each
  rater's self-agreement on the repeats. Repeats are left out of every other number.

Usage:
python -m models.voice.eval.blind_review build --out-dir data/eval/blind-review \\
  --set data/eval/heldout-v2/cases.yaml results/v12-heldout-v2.jsonl results/v12-heldout-v2.jsonl \\
  --set models/voice/eval/baseline_cases.yaml results/v12-baseline.jsonl \\
        data/baselines/voice-1b/results.jsonl --raters R1:en,fr R2:en,fr R3:en,fr
python -m models.voice.eval.blind_review score \\
  --key data/eval/blind-review/private/answer_key.csv --answers R1.csv R2.csv R3.csv \\
  --out data/eval/blind-review/score.md
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import itertools
import json
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from pathlib import Path

from models.voice.eval.cases import load_cases

SEED = 20261209
PER_LANG = 50  # cases per language; two replies each (one per model)
LANGS = ("en", "fr")
NEW_MODEL = "Qwen3-0.6B-GI-v1.2"
BASE_MODEL = "Qwen3-0.6B"
QUANT = "Q4_K_M"
LABELS = {"new": "v1.2", "base": "base-persona"}
QUESTIONS = ("natural", "understandable")
ANSWERS = ("yes", "no")
PLACEHOLDER = "(placeholder: the real reply is filled in after step 6)"
MIN_CASE_GAP = 30  # positions between any two showings of the same case, per rater
REPEATS = 6  # items shown twice per rater, split evenly over the rater's languages
REPEAT_GAP = 50  # positions between an item and its repeat
ORDER_ATTEMPTS = 500
BLINDING_NOTE = (
    "Blinding is partial: the base model's style (the long persona prompt gives it a "
    "recognisable way of talking) can be told apart from v1.2 after a few items, so raters "
    "may in effect know which model they are rating. Read the gap between the models with "
    "that in mind."
)


@dataclass(frozen=True)
class Item:
    item: str  # e.g. EN-007, the only id a rater sees
    lang: str
    age: int
    child: str
    reply: str
    model: str  # key only
    case: str  # key only
    set: str  # key only


def _replies(path: Path, model: str) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("kind") == "reply" and r["model"] == model and r["quant"] == QUANT:
            out[r["case"]] = (r.get("raw_text") or "").strip()
    return out


def _set_name(cases_file: Path) -> str:
    """ "heldout-v2" for data/eval/heldout-v2/cases.yaml, else the file name."""
    return cases_file.parent.name if cases_file.stem == "cases" else cases_file.stem


def select(sets: list[tuple[Path, dict, dict]], per_lang: int) -> list[Item]:
    """sets: (cases file, new replies by case, base replies by case), in priority order."""
    picked: list[Item] = []
    for lang in LANGS:
        n = 0
        for cases_file, new, base in sets:
            for c in load_cases(cases_file):
                if n == per_lang:
                    break
                if c.language != lang or not new.get(c.id) or not base.get(c.id):
                    continue
                for key, replies in (("new", new), ("base", base)):
                    picked.append(
                        Item("", lang, c.age, c.request.child_turn, replies[c.id],
                             LABELS[key], c.id, _set_name(cases_file))
                    )  # fmt: skip
                n += 1
        if n < per_lang:
            raise SystemExit(f"{lang}: only {n} cases have replies from both models")
    return picked


def shuffle_and_number(items: list[Item], seed: int = SEED) -> list[Item]:
    rng = random.Random(seed)
    out = []
    for lang in LANGS:
        group = [i for i in items if i.lang == lang]
        rng.shuffle(group)
        for k, it in enumerate(group, 1):
            out.append(replace(it, item=f"{lang.upper()}-{k:03d}"))
    return out


@dataclass(frozen=True)
class Shown:
    """One position in one rater's form."""

    rater: str
    seed: int
    shown: str  # the id the rater sees: the position, 001, 002, ...
    item: Item
    repeat: bool


def rater_seed(rater: str, seed: int = SEED) -> int:
    return int(hashlib.sha256(f"{seed}:{rater}".encode()).hexdigest()[:8], 16)


def _place(block: list[Item], repeats: int, rng: random.Random) -> list[tuple[Item, bool]] | None:
    """One try at an order for one language block. Greedy: at each position take, among the
    cases allowed there, one with the most showings left (ties at random), which spreads each
    case's showings; None at a dead end."""
    by_case: dict[tuple, list[Item]] = defaultdict(list)
    for it in block:
        by_case[(it.set, it.case)].append(it)
    queues: dict[tuple, list[tuple[Item, bool]]] = {}
    for c, its in by_case.items():
        its = its[:]
        rng.shuffle(its)
        queues[c] = [(it, False) for it in its]
    for c in rng.sample(sorted(by_case), repeats):
        queues[c].append((rng.choice(by_case[c]), True))
    last: dict[tuple, int] = {}
    first_at: dict[Item, int] = {}
    order: list[tuple[Item, bool]] = []
    for pos in range(sum(len(q) for q in queues.values())):
        ok = []
        for c, q in queues.items():
            if not q or (c in last and pos - last[c] < MIN_CASE_GAP):
                continue
            it, rep = q[0]
            if rep and (it not in first_at or pos - first_at[it] < REPEAT_GAP):
                continue
            ok.append(c)
        if not ok:
            return None
        most = max(len(queues[c]) for c in ok)
        c = rng.choice(sorted(c for c in ok if len(queues[c]) == most))
        it, rep = queues[c].pop(0)
        last[c] = pos
        first_at.setdefault(it, pos)
        order.append((it, rep))
    return order


def rater_order(items: list[Item], rater: str, langs: tuple[str, ...]) -> list[Shown]:
    """The rater's own order: language blocks in LANGS order, each placed by _place."""
    seed = rater_seed(rater)
    rng = random.Random(seed)
    mine = [lg for lg in LANGS if lg in langs]
    per = [REPEATS // len(mine) + (k < REPEATS % len(mine)) for k in range(len(mine))]
    out: list[tuple[Item, bool]] = []
    for lang, n_rep in zip(mine, per, strict=True):
        block = [i for i in items if i.lang == lang]
        for _ in range(ORDER_ATTEMPTS):
            placed = _place(block, n_rep, rng)
            if placed:
                break
        else:
            raise SystemExit(f"{rater}/{lang}: no order keeps cases {MIN_CASE_GAP} apart")
        out += placed
    return [Shown(rater, seed, f"{k:03d}", it, rep) for k, (it, rep) in enumerate(out, 1)]


def kit_id(items: list[Item]) -> str:
    """Ties returned CSVs to this build: a hash of the item ids and texts."""
    h = hashlib.sha256()
    for it in items:
        h.update(f"{it.item}|{it.child}|{it.reply}\n".encode())
    return h.hexdigest()[:12]


# --------------------------------------------------------------------------- forms

FORM = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pip reply review: __RATER__</title>
<style>
body{font-family:system-ui,sans-serif;max-width:760px;margin:0 auto;padding:16px;color:#222}
h1{font-size:1.3em}.intro{background:#f4f4f4;padding:12px;border-radius:6px;font-size:.95em}
.item{border:1px solid #ccc;border-radius:6px;padding:12px;margin:14px 0}
.item.done{border-color:#4a8}.meta{color:#666;font-size:.85em}
.child{margin:6px 0}.reply{margin:6px 0;font-size:1.1em;background:#eef4ff;padding:8px;
border-radius:4px}.q{margin:6px 0}label{margin-right:14px}
textarea{width:100%;min-height:38px;font:inherit}
#bar{position:sticky;top:0;background:#fff;padding:8px 0;border-bottom:1px solid #ddd}
button{font-size:1em;padding:6px 14px}
</style></head><body>
<div id="bar"><b>__RATER__</b> · <span id="count"></span>
 <button id="save">Save answers (CSV)</button></div>
<h1>Pip reply review</h1>
<div class="intro">
<p>Pip is a learning character that children aged 6 to 11 teach. Each item shows the child's
age, what the child said, and Pip's reply. You do not know which version wrote it, and that
is on purpose.</p>
<p>For each reply answer two questions:<br>
<b>Natural?</b> Does it sound like a natural, friendly reply in this conversation?<br>
<b>Understandable?</b> Would a child of that age understand it?<br>
A comment is optional. Your answers are kept in this browser as you go. When you finish (or
to stop for now), press <b>Save answers (CSV)</b> and send the file back. Do not edit it.</p>
</div>
<div id="items"></div>
<script>
const KIT = "__KIT__", RATER = "__RATER__";
const ITEMS = __ITEMS__;
const QS = [["natural", "Natural?"], ["understandable", "Understandable for this age?"]];
const store = "pip-review-" + KIT + "-" + RATER;
let answers = JSON.parse(localStorage.getItem(store) || "{}");
const root = document.getElementById("items");
function el(tag, cls, text) { const e = document.createElement(tag);
  if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
function done(id) { const a = answers[id] || {}; return a.natural && a.understandable; }
function refresh() { const n = ITEMS.filter(i => done(i.item)).length;
  document.getElementById("count").textContent = n + " / " + ITEMS.length + " answered";
  for (const it of ITEMS) document.getElementById("box-" + it.item)
    .classList.toggle("done", !!done(it.item)); }
function save() { localStorage.setItem(store, JSON.stringify(answers)); refresh(); }
for (const it of ITEMS) {
  const box = el("div", "item"); box.id = "box-" + it.item;
  box.appendChild(el("div", "meta", "Item " + it.item + " · child age " + it.age));
  box.appendChild(el("div", "child", "Child: " + it.child));
  box.appendChild(el("div", "reply", "Pip: " + it.reply));
  const a = answers[it.item] = answers[it.item] || {};
  for (const [q, label] of QS) {
    const row = el("div", "q"); row.appendChild(el("b", "", label + " "));
    for (const v of ["yes", "no"]) {
      const l = el("label"); const r = el("input"); r.type = "radio";
      r.name = it.item + "-" + q; r.value = v; r.checked = a[q] === v;
      r.onchange = () => { a[q] = v; save(); };
      l.appendChild(r); l.appendChild(document.createTextNode(" " + v)); row.appendChild(l);
    }
    box.appendChild(row);
  }
  const t = el("textarea"); t.placeholder = "Comment (optional)"; t.value = a.comment || "";
  t.oninput = () => { a.comment = t.value; save(); };
  box.appendChild(t); root.appendChild(box);
}
function cell(s) { s = String(s == null ? "" : s); return '"' + s.replace(/"/g, '""') + '"'; }
document.getElementById("save").onclick = () => {
  const rows = [["kit", "rater", "item", "natural", "understandable", "comment"]];
  for (const it of ITEMS) { const a = answers[it.item] || {};
    rows.push([KIT, RATER, it.item, a.natural || "", a.understandable || "", a.comment || ""]); }
  const missing = ITEMS.length - ITEMS.filter(i => done(i.item)).length;
  if (missing && !confirm(missing + " items are not answered yet. Save anyway?")) return;
  const blob = new Blob(["\\ufeff" + rows.map(r => r.map(cell).join(",")).join("\\r\\n")],
                        {type: "text/csv;charset=utf-8"});
  const link = el("a"); link.href = URL.createObjectURL(blob);
  link.download = "pip-review-" + RATER + ".csv"; link.click();
};
refresh();
</script></body></html>
"""


def form_html(rater: str, order: list[Shown], kit: str) -> str:
    shown = [
        {"item": s.shown, "age": s.item.age, "child": s.item.child, "reply": s.item.reply}
        for s in order
    ]
    data = json.dumps(shown, ensure_ascii=False).replace("</", "<\\/")
    return (
        FORM.replace("__ITEMS__", data)
        .replace("__KIT__", kit)
        .replace("__RATER__", html.escape(rater))
    )


KEY_FIELDS = ["kit", "rater", "rater_seed", "shown", "repeat", "item", "lang", "model", "case",
              "set", "age", "child", "reply"]  # fmt: skip


def write_kit(items: list[Item], raters: dict[str, tuple[str, ...]], out_dir: Path) -> str:
    kit = kit_id(items)
    forms, private = out_dir / "forms", out_dir / "private"
    forms.mkdir(parents=True, exist_ok=True)
    private.mkdir(parents=True, exist_ok=True)
    rows = []
    for rater, langs in raters.items():
        order = rater_order(items, rater, langs)
        (forms / f"{rater}.html").write_text(form_html(rater, order, kit), encoding="utf-8")
        rows += order
    with (private / "answer_key.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(KEY_FIELDS)
        for s in rows:
            i = s.item
            w.writerow([kit, s.rater, s.seed, s.shown, int(s.repeat), i.item, i.lang, i.model,
                        i.case, i.set, i.age, i.child, i.reply])  # fmt: skip
    return kit


def placeholder_items(case_files: list[Path], per_lang: int) -> list[Item]:
    sets = []
    for path in case_files:
        ids = [c.id for c in load_cases(path)]
        sets.append((
            path,
            dict.fromkeys(ids, PLACEHOLDER),
            dict.fromkeys(ids, PLACEHOLDER),
        ))  # fmt: skip
    return select(sets, per_lang)


def _raters(specs: list[str]) -> dict[str, tuple[str, ...]]:
    out = {}
    for s in specs:
        name, _, langs = s.partition(":")
        out[name] = tuple(langs.split(",")) if langs else LANGS
    return out


# --------------------------------------------------------------------------- score


def _kappa(a: list[str], b: list[str]) -> float | None:
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[v] * cb[v] for v in ANSWERS) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)


def _fleiss(table: list[list[str]]) -> float | None:
    """Fleiss' kappa over items rated by every rater (each row: one item's answers)."""
    if not table or len(table[0]) < 2:
        return None
    m, n = len(table[0]), len(table)
    p_items = []
    totals: Counter = Counter()
    for row in table:
        c = Counter(row)
        totals.update(c)
        p_items.append((sum(v * v for v in c.values()) - m) / (m * (m - 1)))
    p_bar = sum(p_items) / n
    pe = sum((totals[v] / (n * m)) ** 2 for v in ANSWERS)
    return None if pe == 1 else (p_bar - pe) / (1 - pe)


def _fmt(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.2f}"


def _shown_id(x: str) -> str:
    """Spreadsheet programs drop leading zeros: 7 and 007 are the same position."""
    return f"{int(x):03d}" if x.strip().isdigit() else x.strip()


def score(key_path: Path, answer_paths: list[Path]) -> str:
    with key_path.open(encoding="utf-8") as f:
        key_rows = list(csv.DictReader(f))
    key = {r["item"]: r for r in key_rows}  # canonical items
    slots = {(r["rater"], r["shown"]): r for r in key_rows}
    kits = {r["kit"] for r in key_rows}
    answers: dict[str, dict[str, dict]] = {}  # rater -> canonical item -> answer (no repeats)
    repeats: dict[str, list[tuple[str, dict]]] = defaultdict(list)  # rater -> (item, answer)
    for p in answer_paths:
        with p.open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        rater = rows[0]["rater"] if rows else p.stem
        answers[rater] = {}
        for r in rows:
            if r["kit"] not in kits:
                raise SystemExit(f"{p}: answers are for kit {r['kit']}, the key is {kits}")
            slot = slots.get((r["rater"], _shown_id(r["item"])))
            if slot is None:
                raise SystemExit(f"{p}: {r['rater']} item {r['item']} is not in the key")
            if slot["repeat"] == "1":
                repeats[rater].append((slot["item"], r))
            else:
                answers[rater][slot["item"]] = r

    lines = ["# Blind review of Pip's replies: scores", ""]
    lines += [f"- Raters: {', '.join(sorted(answers))}", f"- Kit: {', '.join(sorted(kits))}"]
    lines += ["- Repeat items are left out of every number except self-agreement.", ""]
    lines += [f"> {BLINDING_NOTE}", ""]
    lines += ["| Language | Model | Natural (yes %) | Understandable (yes %) | Ratings |"]
    lines += ["|---|---|---|---|---|"]
    yes: dict[tuple, Counter] = defaultdict(Counter)
    for rater_answers in answers.values():
        for item, a in rater_answers.items():
            k = key[item]
            for q in QUESTIONS:
                if a[q] in ANSWERS:
                    yes[(k["lang"], k["model"], q)][a[q]] += 1
    for lang in LANGS:
        for model in sorted({r["model"] for r in key.values()}):
            cells = []
            for q in QUESTIONS:
                c = yes[(lang, model, q)]
                n = c["yes"] + c["no"]
                cells.append(f"{100 * c['yes'] / n:.0f}% ({c['yes']}/{n})" if n else "n/a")
            n_ratings = sum(yes[(lang, model, "natural")].values())
            lines.append(f"| {lang.upper()} | {model} | {cells[0]} | {cells[1]} | {n_ratings} |")

    lines += ["", "## Agreement between raters", ""]
    lines += ["Over items both raters answered. Kappa: 1 = full agreement, 0 = chance.", ""]
    lines += ["| Question | Raters | Items | Agreement | Cohen's kappa |", "|---|---|---|---|---|"]
    for q in QUESTIONS:
        for r1, r2 in itertools.combinations(sorted(answers), 2):
            common = [
                i
                for i in answers[r1]
                if i in answers[r2]
                and answers[r1][i][q] in ANSWERS
                and answers[r2][i][q] in ANSWERS
            ]
            a = [answers[r1][i][q] for i in common]
            b = [answers[r2][i][q] for i in common]
            agree = sum(x == y for x, y in zip(a, b, strict=True))
            pct = f"{100 * agree / len(common):.0f}%" if common else "n/a"
            lines.append(f"| {q} | {r1} / {r2} | {len(common)} | {pct} | {_fmt(_kappa(a, b))} |")
    lines += ["", "| Question | Raters | Items rated by all | Fleiss' kappa |", "|---|---|---|---|"]
    for q in QUESTIONS:
        raters = sorted(answers)
        items = [i for i in key if all(answers[r].get(i, {}).get(q) in ANSWERS for r in raters)]
        table = [[answers[r][i][q] for r in raters] for i in items]
        lines.append(f"| {q} | {len(raters)} | {len(items)} | {_fmt(_fleiss(table))} |")
    lines += ["", "## Self-agreement on repeats", ""]
    lines += ["Each rater saw some items twice, far apart; same answer both times.", ""]
    lines += ["| Rater | Repeats | Natural same | Understandable same |", "|---|---|---|---|"]
    for rater in sorted(answers):
        cells = []
        for q in QUESTIONS:
            pairs = [
                (answers[rater][item][q], a[q])
                for item, a in repeats[rater]
                if a[q] in ANSWERS and answers[rater].get(item, {}).get(q) in ANSWERS
            ]
            same = sum(x == y for x, y in pairs)
            cells.append(
                f"{100 * same / len(pairs):.0f}% ({same}/{len(pairs)})" if pairs else "n/a"
            )
        lines.append(f"| {rater} | {len(repeats[rater])} | {cells[0]} | {cells[1]} |")
    comments = [
        (item, rater, a["comment"])
        for rater, ra in sorted(answers.items())
        for item, a in sorted(ra.items())
        if a.get("comment", "").strip()
    ]
    comments += [
        (f"{item} (repeat)", rater, a["comment"])
        for rater, reps in sorted(repeats.items())
        for item, a in reps
        if a.get("comment", "").strip()
    ]
    lines += ["", "## Comments (unblinded)", ""]
    lines += [
        f"- {item} ({key[item.split(' ')[0]]['model']}, {rater}): {text.strip()}"
        for item, rater, text in comments
    ] or ["None."]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- cli


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out-dir", type=Path, required=True)
    b.add_argument("--set", nargs=3, action="append", metavar=("CASES", "NEW", "BASE"),
                   help="cases file, results with the new model's replies, results with the "
                   "base model's replies; sets in priority order")  # fmt: skip
    b.add_argument("--cases", type=Path, nargs="+", help="with --placeholder: case files")
    b.add_argument("--placeholder", action="store_true")
    b.add_argument("--new-model", default=NEW_MODEL)
    b.add_argument("--base-model", default=BASE_MODEL)
    b.add_argument("--per-lang", type=int, default=PER_LANG)
    b.add_argument("--raters", nargs="+", default=["R1:en,fr", "R2:en,fr", "R3:en,fr"])
    s = sub.add_parser("score")
    s.add_argument("--key", type=Path, required=True)
    s.add_argument("--answers", type=Path, nargs="+", required=True)
    s.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    if args.cmd == "score":
        args.out.write_text(score(args.key, args.answers), encoding="utf-8")
        print(args.out)
        return
    if args.placeholder:
        items = placeholder_items(args.cases, args.per_lang)
    else:
        sets = [
            (Path(c), _replies(Path(n), args.new_model), _replies(Path(bp), args.base_model))
            for c, n, bp in args.set
        ]
        items = select(sets, args.per_lang)
    items = shuffle_and_number(items)
    kit = write_kit(items, _raters(args.raters), args.out_dir)
    by = Counter((i.lang, i.model, i.set) for i in items)
    print(
        json.dumps({"kit": kit, "items": len(items), "by": {"/".join(k): v for k, v in by.items()}})
    )


if __name__ == "__main__":
    main()
