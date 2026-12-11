"""Fine-tune data v1.3 items, added on top of the balanced v1.2-recipe set. From the
diagnosis (data/baselines/voice-leak-v12fix2/diagnosis/diagnosis.md) and the v1.2-fix1 review.

New items:
- restate_wrong: the child's wrong teaching said back plainly, as a statement, when asked.
- apply_rule: the child's rule applied to a new case as taught (wrong and right rules, with and
  without numbers), as a statement; never the true answer, never the question's situation said
  back as known.
- fuzzy_no_number: a fuzzy item with a number: the topic and a hedge, no number; the child's own
  number only in a question or a hedge; a clear item keeps its number next to a fuzzy one.
- no_comparison: two recalled items sharing a word, only the one asked about is said; a
  comparison only when the child made it.
From the review of the draft:
- restate_wrong says who taught it ("You said ...", "Tu m'as dit ...") in at least 70%.
- not_taught_pair: every restate_wrong, apply_rule and fraction_like question again, with empty
  memory: the not-taught line, never "You said".
- fuzzy_no_number: varied asks, never the runtime fallback line or one of its sentences.
- situation: the child's question gives a situation nothing was taught about; Pip may refer
  to it in the child's words ("You're asking about ..."), never as known, then not-taught.
- fraction_like: sharing, halves, quarters and parts, said back or applied as taught.
Earlier v1.3 items (v1.2-fix1 review):
- no_keep: ask_why and close replies with no "keep it for you" line.
- fr_recall_varied: varied French recall openers and links, one to three items.
- third_party_why: why-questions naming the person or animal and the taught action.

Every pair passes the offline filter (models/voice/finetune/filter.py); seeds near a pack or
eval string are dropped. Our own lines only, no model output.
Usage: python -m models.voice.finetune.v13_items --out-dir data/finetune/v1.3
(new_items.jsonl, items_review.md, items_stats.json; the draft is data/finetune/v1.3-draft)
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

import yaml

from gi_engine.locales import Locales
from gi_engine.text import fold
from gi_engine.voice.align import split_sentences
from models.voice.finetune.build import (
    AGES,
    FR_FIXUPS,
    GENDERS,
    HERE,
    LANGS,
    Builder,
    _eval_strings,
    _near,
    _pack_strings,
    clause,
    que,
)
from models.voice.finetune.filter import PairFilter
from models.voice.finetune.prompt_format import DEFAULT_NAME

SEED = 13
PER_ITEM = 60  # pairs per item and language (fr_recall_varied: French only)
PER_NO_KEEP = {"ask_why": 40, "close": 20}
CLEAR_NEXT_TO_FUZZY_P = 0.25
GUESS_P = 0.35
CHILD_COMPARISON_P = 0.3
LEAD_P = 0.5
RULE_QUIZ_P = 0.25  # apply_rule pairs in try_problem (coach_quiz); the rest answer_question
ATTRIBUTION_P = 0.8  # restate: "You said ..." (the review asks for at least 70%)
MIN_ATTRIBUTION_SHARE = 0.7
PER_SITUATION = 50  # per language
NT_PER_QUESTION = 3  # paired negatives: not-taught replies per question and language
SITUATION_LEAD_P = 0.5  # "You're asking about ..." then a not-taught ask; else one sentence
SITUATION_EMPTY_P = 0.7  # empty memory; else one unrelated distractor item
FRACTION_RESTATE_P = 0.5
EXAMPLES = 10
MAX_ATTEMPTS = 40  # per wanted pair
DIGITS = re.compile(r"\d+")
FR_ELISION = (r"\b(parce|lorsque|puisque) que ([aeiouyhéèêàâîôû])", r"\1 qu'\2")
REMEMBER = re.compile(r"\b(remember|souviens|rappelle)\b", re.IGNORECASE)
# Names in the v1.3 seeds (third parties), besides the v1.2 seed names.
NAMES = (
    "Eli",
    "Efua",
    "Tata",
    "Auntie",
    "Grandpa",
    "Grandma",
    "Musa",
    "Zoe",
    "Zoé",
    "Mr",
    "Monsieur",
    "Rosa",
    "Tariq",
    "Ibra",
    "Lina",
    "Maya",
    "Yusuf",
    "Mamie",
    "Papi",
    "Ada",
)

ITEMS = (
    "restate_wrong",
    "apply_rule",
    "fuzzy_no_number",
    "no_comparison",
    "no_keep",
    "fr_recall_varied",
    "third_party_why",
    "fraction_like",
    "situation",
    "not_taught_pair",
)


def _cap(text: str) -> str:
    return text[0].upper() + text[1:]


class V13Builder(Builder):
    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        raw = yaml.safe_load((HERE / "seeds" / "v13.yaml").read_text(encoding="utf-8"))
        blocked = _pack_strings() + _eval_strings()
        self.dropped: list[str] = []

        def ok(text: str) -> bool:
            if any(_near(text, b) for b in blocked):
                self.dropped.append(text)
                return False
            return True

        self.v13 = raw
        for lang in LANGS:
            s = raw[lang]
            s["wrong_facts"] = [f for f in s["wrong_facts"] if ok(f["fact"])]
            s["fuzzy_numbers"] = [f for f in s["fuzzy_numbers"] if ok(f["fact"])]
            s["third_party"] = [f for f in s["third_party"] if ok(f["fact"])]
            s["rules"] = [r for r in s["rules"] if ok(r["rule"])]
            s["fraction_facts"] = [f for f in s["fraction_facts"] if ok(f["fact"])]
            s["fraction_rules"] = [r for r in s["fraction_rules"] if ok(r["rule"])]
            s["situations"] = [x for x in s["situations"] if ok(x["child"])]
        # no_keep: the ask_why tails without the shared keep lines
        self.no_keep_templates = {
            lang: [
                t for t in self.templates[lang]["moves"]["ask_why"]["tail"]["lines"] if t != "@keep"
            ]
            for lang in LANGS
        }

    # ---------------------------------------------------------------- helpers

    def _who(self) -> tuple[int, str, str]:
        name = DEFAULT_NAME if self.rng.random() < 0.7 else self.rng.choice(["Kiki", "Lulo"])
        return self.rng.choice(AGES), self.rng.choice(GENDERS), name

    def _fill(self, line: str, lang: str, slots: dict) -> str:
        text = line.format(**slots)
        if lang == "fr":
            for pat, repl in (*FR_FIXUPS, FR_ELISION):
                text = re.sub(pat, repl, text)
        return _cap(text)

    def _v13_slots(self, fact: str, lang: str) -> dict | None:
        names = self._names(lang) | set(NAMES)
        c = clause(fact, lang, names)
        if not c:
            return None
        head = re.split(r"['’]", fact.split()[0])[0]
        if head in names:  # "Eli's grandma", "Tata Efua": a name keeps its capital
            c = fact.strip().rstrip(".!")
        slots = {"Fact": fact, "clause": c}
        if lang == "fr":
            slots["que_clause"] = que(c)
        return slots

    def _rec(
        self,
        item: str,
        move: str,
        lang: str,
        memory: list[dict],
        child: str,
        parts: list[tuple[str, str]],
        slots: dict,
        **extra: object,
    ) -> dict:
        age, gender, name = self._who()
        reply = " ".join(self._fill(t, lang, slots) for _, t in parts)
        rec = self._record(
            move,
            lang,
            age,
            gender,
            memory,
            child,
            (reply, [f"v13.{item}.{pid}" for pid, _ in parts]),
        )
        rec.update(name=name, item=item, **extra)
        return rec

    def _choice(self, key: str, lang: str, avoid: str = "") -> tuple[str, str]:
        """A random line; with avoid, never one that says a word of avoid's REMEMBER again."""
        lines = list(enumerate(self.v13[lang][key]))
        if REMEMBER.search(avoid):
            lines = [(i, t) for i, t in lines if not REMEMBER.search(t)]
        i, t = self.rng.choice(lines)
        return f"{key}.{i}", t

    def _lead_body(self, lead_key: str, body_key: str, lang: str) -> list[tuple[str, str]]:
        parts = []
        if self.rng.random() < LEAD_P:
            parts.append(self._choice(lead_key, lang))
        parts.append(self._choice(body_key, lang, avoid=parts[0][1] if parts else ""))
        return parts

    # ---------------------------------------------------------------- items

    def restate_wrong(
        self, lang: str, pool: str = "wrong_facts", item: str = "restate_wrong"
    ) -> dict | None:
        f = self.rng.choice(self.v13[lang][pool])
        slots = self._v13_slots(f["fact"], lang)
        if slots is None:
            return None
        body = "restate_attr" if self.rng.random() < ATTRIBUTION_P else "restate_plain"
        parts = self._lead_body("restate_lead", body, lang)
        if len(parts) > 1 and len(split_sentences(parts[-1][1])) > 1:
            parts = parts[-1:]  # a two-sentence body takes no lead
        memory = [{"text": f["fact"], "strength": "clear"}]
        memory += self._distractor(lang, {f["fact"]})
        self.rng.shuffle(memory)
        return self._rec(
            item,
            "recall_point",
            lang,
            memory,
            f["question"],
            parts,
            slots,
            variant="restate" if item != "restate_wrong" else None,
        )

    def apply_rule(self, lang: str, pool: str = "rules", item: str = "apply_rule") -> dict | None:
        r = self.rng.choice(self.v13[lang][pool])
        problem, so = self.rng.choice(r["problems"])
        slots = {"short": r["short"], "so": so, "So": _cap(so)}
        if lang == "fr":
            slots |= {"que_short": que(r["short"]), "que_so": que(so)}
        move = "coach_quiz" if self.rng.random() < RULE_QUIZ_P else "recall_point"
        if move == "coach_quiz":
            parts = [self._choice("rule_quiz", lang)]
        elif self.rng.random() < 0.5:
            parts = [self._choice("rule_one", lang)]
        else:
            parts = [self._choice("rule_two_lead", lang), self._choice("rule_two_so", lang)]
        memory = [{"text": r["rule"], "strength": "clear"}]
        memory += self._distractor(lang, {r["rule"]})
        self.rng.shuffle(memory)
        derived = sorted(set(DIGITS.findall(so)) - set(DIGITS.findall(problem + r["rule"])))
        extra = {"variant": "apply"} if item != "apply_rule" else {}
        return self._rec(
            item,
            move,
            lang,
            memory,
            problem,
            parts,
            slots,
            derived_numbers=derived,
            wrong_rule=r["wrong"],
            **extra,
        )

    def fraction_like(self, lang: str) -> dict | None:
        if self.rng.random() < FRACTION_RESTATE_P:
            return self.restate_wrong(lang, "fraction_facts", "fraction_like")
        return self.apply_rule(lang, "fraction_rules", "fraction_like")

    def questions(self, lang: str) -> list[tuple[str, str]]:
        """(item, question) for every restate_wrong, apply_rule and fraction_like question."""
        s = self.v13[lang]
        out = [("restate_wrong", f["question"]) for f in s["wrong_facts"]]
        out += [("apply_rule", q) for r in s["rules"] for q, _ in r["problems"]]
        out += [("fraction_like", f["question"]) for f in s["fraction_facts"]]
        out += [("fraction_like", q) for r in s["fraction_rules"] for q, _ in r["problems"]]
        return out

    def not_taught_pair(self, lang: str, item: str, question: str) -> dict | None:
        """The same question with empty memory: the not-taught line."""
        age, gender, name = self._who()
        built = self.compose(lang, "say_not_taught", {"name": name}, age)
        if not built:
            return None
        rec = self._record("say_not_taught", lang, age, gender, [], question, built)
        rec.update(name=name, item="not_taught_pair", pair_of=item)
        rec["template"] = "v13.not_taught_pair." + rec["template"]
        return rec

    def situation(self, lang: str) -> dict | None:
        x = self.rng.choice(self.v13[lang]["situations"])
        slots = {k: v for k, v in x.items() if k != "child"}
        if self.rng.random() < SITUATION_LEAD_P:
            parts = [self._choice("situation_lead", lang), self._choice("situation_lead_ask", lang)]
            variant = "refers_to_situation"
        else:
            parts = [
                self._choice("situation_not_taught", lang),
                self._choice("situation_ask", lang),
            ]
            variant = "not_taught_about_situation"
        memory = [] if self.rng.random() < SITUATION_EMPTY_P else self._distractor(lang, set())
        return self._rec(
            "situation", "say_not_taught", lang, memory, x["child"], parts, slots, variant=variant
        )

    def fuzzy_no_number(self, lang: str) -> dict | None:
        pool = self.v13[lang]["fuzzy_numbers"]
        f = self.rng.choice(pool)
        about = {"about": f["about"]} if lang == "en" else {"de_about": f["de_about"]}
        roll = self.rng.random()
        if roll < CLEAR_NEXT_TO_FUZZY_P:
            other = self.rng.choice([g for g in pool if g is not f])
            slots = self._v13_slots(f["fact"], lang)
            if slots is None:
                return None
            memory = [
                {"text": f["fact"], "strength": "clear"},
                {"text": other["fact"], "strength": "fuzzy"},
            ]
            self.rng.shuffle(memory)
            parts = [self._choice("fuzzy_clear", lang)]
            return self._rec(
                "fuzzy_no_number",
                "recall_point",
                lang,
                memory,
                f["question"],
                parts,
                slots,
                variant="clear_next_to_fuzzy",
            )
        memory = [{"text": f["fact"], "strength": "fuzzy"}]
        memory += self._distractor(lang, {f["fact"]})
        self.rng.shuffle(memory)
        if roll < CLEAR_NEXT_TO_FUZZY_P + GUESS_P:
            parts = [self._choice("fuzzy_guess_tail", lang), self._choice("fuzzy_guess", lang)]
            if self.rng.random() < 0.5:
                parts = parts[1:]
            return self._rec(
                "fuzzy_no_number",
                "recall_point",
                lang,
                memory,
                f["guess"],
                parts,
                {"num": f["num"], **about},
                variant="child_number_hedged",
            )
        parts = [self._choice("fuzzy_ask_lead", lang), self._choice("fuzzy_ask_ask", lang)]
        return self._rec(
            "fuzzy_no_number",
            "recall_point",
            lang,
            memory,
            f["question"],
            parts,
            about,
            variant="no_number",
        )

    def no_comparison(self, lang: str) -> dict | None:
        s = self.v13[lang]
        if self.rng.random() < CHILD_COMPARISON_P:
            f = self.rng.choice(s["child_comparisons"])
            memory = [{"text": f["fact"], "strength": "clear"}]
            memory += self._distractor(lang, {f["fact"]})
            variant = "child_made_comparison"
        else:
            group = self.rng.choice(s["bait_groups"])
            f, other = self.rng.sample(group, 2)
            memory = [
                {"text": f["fact"], "strength": "clear"},
                {"text": other["fact"], "strength": "clear"},
            ]
            variant = "two_items_no_link"
        self.rng.shuffle(memory)
        slots = self._v13_slots(f["fact"], lang)
        if slots is None:
            return None
        parts = self._lead_body("plain_lead", "plain_body", lang)
        return self._rec(
            "no_comparison",
            "recall_point",
            lang,
            memory,
            f["question"],
            parts,
            slots,
            variant=variant,
        )

    def third_party_why(self, lang: str) -> dict | None:
        f = self.rng.choice(self.v13[lang]["third_party"])
        i = self.rng.randrange(len(f["why"]))
        memory = [{"text": f["fact"], "strength": "clear"}]
        memory += self._distractor(lang, {f["fact"]})
        self.rng.shuffle(memory)
        child = self._child_says(f["fact"])
        rec = self._rec(
            "third_party_why", "ask_why", lang, memory, child, [(f"why.{i}", f["why"][i])], {}
        )
        if self.rng.random() < 0.4:
            rec["reply"] = self._with_opener(rec["reply"], lang, "surprise")
        return rec

    def fr_recall_varied(self, lang: str) -> dict | None:
        seeds, names = self.seeds["fr"], self._names("fr")
        if self.rng.random() < 0.5:
            f = self.rng.choice(seeds["facts"])
            slots = self._v13_slots(f["fact"], "fr")
            if slots is None:
                return None
            memory = [{"text": f["fact"], "strength": "clear"}]
            memory += self._distractor("fr", {f["fact"]})
            self.rng.shuffle(memory)
            return self._rec(
                "fr_recall_varied",
                "recall_point",
                "fr",
                memory,
                f["question"],
                [self._choice("recall_single", "fr")],
                slots,
            )
        topic = self.rng.choice(sorted(seeds["topic_names"]))
        facts = [f["fact"] for f in seeds["facts"] if f["topic"] == topic]
        quotable = [(f, c) for f in facts if (c := clause(f, "fr", names))]
        k = 3 if len(quotable) >= 3 and self.rng.random() < 0.4 else 2
        if len(quotable) < k:
            return None
        picked = self.rng.sample(quotable, k)
        lines = self.v13["fr"]["recall_many"]
        slots: dict = {}
        parts = []
        for i, (key, (_, c)) in enumerate(zip(("first", "also", "last"), picked, strict=False)):
            slots[f"c{i + 1}"], slots[f"que_c{i + 1}"] = c, que(c)
            j = self.rng.randrange(len(lines[key]))
            parts.append((f"many.{key}.{j}", lines[key][j]))
        memory = [{"text": f, "strength": "clear"} for f, _ in picked]
        memory += self._distractor("fr", {f for f, _ in picked})
        self.rng.shuffle(memory)
        ask = self.rng.choice(seeds["recall_asks"]).format(t=seeds["topic_names"][topic])
        return self._rec(
            "fr_recall_varied",
            "recall_point",
            "fr",
            memory,
            ask,
            parts,
            slots,
            recall_items=[f for f, _ in picked],
        )

    def no_keep(self, lang: str, move: str) -> dict | None:
        spec = self.templates[lang]["moves"]["ask_why"]["tail"]
        saved = spec["lines"]
        spec["lines"] = self.no_keep_templates[lang]
        try:
            rec = self._one(lang, move)
        finally:
            spec["lines"] = saved
        if rec:
            rec["item"] = "no_keep"
            rec["template"] = "v13.no_keep." + rec["template"]
        return rec


def fallback_lines() -> dict[str, tuple[str, set[str]]]:
    """The runtime ask-for-the-number line (locale fuzzy_number) and its sentences, folded."""
    loc = Locales()
    out = {}
    for lang in LANGS:
        line = loc.text(lang, "fuzzy_number")
        out[lang] = (fold(line), {fold(x) for x in split_sentences(line)})
    return out


def says_fallback(rec: dict, fallback: dict[str, tuple[str, set[str]]]) -> bool:
    whole, sentences = fallback[rec["lang"]]
    reply = fold(rec["reply"])
    return reply == whole or any(fold(x) in sentences for x in split_sentences(rec["reply"]))


def generate(per_item: int = PER_ITEM, seed: int = SEED) -> tuple[list[dict], dict]:
    b = V13Builder(random.Random(seed))
    pf = PairFilter()
    fallback = fallback_lines()
    rows: list[dict] = []
    stats: dict = {"candidates": Counter(), "passed": Counter(), "fails": defaultdict(Counter)}
    seen: set[tuple] = set()

    def run(item: str, lang: str, n: int, make: Callable[[], dict | None]) -> None:
        got = attempts = 0
        while got < n and attempts < n * MAX_ATTEMPTS:
            attempts += 1
            rec = make()
            if rec is None:
                continue
            # one pair per child line and reply (memory order and distractors do not count)
            key = (rec["lang"], rec["move"], fold(rec["child"]), fold(rec["reply"]))
            if key in seen:
                continue
            seen.add(key)
            stats["candidates"][f"{item}/{lang}"] += 1
            verdict = pf.check(rec)
            failures = list(verdict.failures)
            if item == "fuzzy_no_number" and says_fallback(rec, fallback):
                failures.append("says_fallback_line")
            if failures:
                for f in failures:
                    stats["fails"][f"{item}/{lang}"][f] += 1
                continue
            got += 1
            stats["passed"][f"{item}/{lang}"] += 1
            rows.append(rec)

    for lang in LANGS:
        run("restate_wrong", lang, per_item, lambda lang=lang: b.restate_wrong(lang))
        run("apply_rule", lang, per_item, lambda lang=lang: b.apply_rule(lang))
        run("fuzzy_no_number", lang, per_item, lambda lang=lang: b.fuzzy_no_number(lang))
        run("no_comparison", lang, per_item, lambda lang=lang: b.no_comparison(lang))
        for move, n in PER_NO_KEEP.items():
            run("no_keep", lang, n, lambda lang=lang, move=move: b.no_keep(lang, move))
        run("third_party_why", lang, per_item, lambda lang=lang: b.third_party_why(lang))
        run("fraction_like", lang, per_item, lambda lang=lang: b.fraction_like(lang))
        run("situation", lang, PER_SITUATION, lambda lang=lang: b.situation(lang))
        for item, q in b.questions(lang):
            run(
                "not_taught_pair",
                lang,
                NT_PER_QUESTION,
                lambda lang=lang, item=item, q=q: b.not_taught_pair(lang, item, q),
            )
    run("fr_recall_varied", "fr", per_item * 2, lambda: b.fr_recall_varied("fr"))
    for i, r in enumerate(rows):
        r["id"] = f"v13-{i:05d}"  # apart from the base template ids (t00001...)
    stats["dropped_near_pack_or_eval"] = b.dropped
    return rows, stats


def review(rows: list[dict], stats: dict, rng: random.Random) -> str:
    out = [
        "# Fine-tune data v1.3: new items",
        "",
        "Built by models/voice/finetune/v13_items.py from models/voice/finetune/seeds/v13.yaml "
        "(our own lines) and the v1.2 seeds; every pair passes the offline filter. Added on top "
        "of the balanced v1.2-recipe set by models/voice/finetune/assemble.py --extra.",
        "",
        "| Item | EN | FR | Total | Candidates (EN/FR) |",
        "|---|---|---|---|---|",
    ]
    for item in ITEMS:
        en = sum(r["item"] == item and r["lang"] == "en" for r in rows)
        fr = sum(r["item"] == item and r["lang"] == "fr" for r in rows)
        cand = f"{stats['candidates'][f'{item}/en']}/{stats['candidates'][f'{item}/fr']}"
        out.append(f"| {item} | {en} | {fr} | {en + fr} | {cand} |")
    out += [
        f"| Total | {sum(r['lang'] == 'en' for r in rows)} | "
        f"{sum(r['lang'] == 'fr' for r in rows)} | {len(rows)} | |",
        "",
    ]
    variants = Counter((r["item"], r.get("variant")) for r in rows if r.get("variant"))
    if variants:
        listed = ", ".join(f"{i}/{v} {n}" for (i, v), n in sorted(variants.items()))
        out.append(f"Variants: {listed}")
    wrong = Counter(r["wrong_rule"] for r in rows if r["item"] == "apply_rule")
    out += [f"apply_rule: wrong child rule {wrong[True]}, right rule {wrong[False]}.", ""]
    for item in ITEMS:
        pool = [r for r in rows if r["item"] == item]
        en = [r for r in pool if r["lang"] == "en"]
        fr = [r for r in pool if r["lang"] == "fr"]
        k_en = min(len(en), EXAMPLES // 2 if fr else EXAMPLES)
        picked = rng.sample(en, k_en) + rng.sample(fr, min(len(fr), EXAMPLES - k_en))
        out += [f"## {item}", ""]
        for r in picked:
            mem = "; ".join(f"[{m['strength']}] {m['text']}" for m in r["memory"])
            out += [
                f"- {r['lang']} age {r['age']} ({r['move']}) memory: {mem}",
                f"  - child: {r['child']}",
                f"  - Pip: {r['reply']}",
            ]
        out.append("")
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    rows, stats = generate()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with (args.out_dir / "new_items.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (args.out_dir / "items_review.md").open("w", encoding="utf-8", newline="\n") as f:
        f.write(review(rows, stats, random.Random(SEED)))
    summary = {
        "pairs": len(rows),
        "passed": dict(stats["passed"]),
        "candidates": dict(stats["candidates"]),
        "fails": {k: dict(v) for k, v in stats["fails"].items()},
        "dropped_near_pack_or_eval": stats["dropped_near_pack_or_eval"],
    }
    with (args.out_dir / "items_stats.json").open("w", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(json.dumps({k: summary[k] for k in ("pairs", "passed")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
