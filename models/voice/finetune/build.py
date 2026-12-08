"""Build template candidates for the words-layer fine-tune (docs/gi-character-bible.md moves).

Memory items come from our teacher-script claims and our own everyday seeds, never from pack
text; anything too close to a pack string or to an evaluation case is dropped. Output: one
JSON line per candidate {id, move, lang, age, gender, memory, child, reply, source}.
Usage: python -m models.voice.finetune.build --out data/finetune/v1/templates.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

import yaml

from gi_engine.text import fold

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
SEED = 11
LANGS = ("en", "fr")
AGES = (7, 10)
GENDERS = ("f", "m")
NOT_TAUGHT_SHARE = 1 / 3
NEAR_DUPLICATE = 0.8  # token Jaccard at or above this counts as the same sentence
# Candidates per (language, move) before paraphrasing and filtering.
PER_MOVE = 260
PER_NOT_TAUGHT = 900
MOVES = (
    "ask_why",
    "ask_how",
    "ask_example",
    "ask_what_if",
    "notice_clash",
    "recall_point",
    "admit_forgetting",
    "ask_clarify",
    "celebrate",
    "say_not_taught",
)
FIRST_PERSON = {"en": ("i ", "my ", "me "), "fr": ("je ", "j'", "ma ", "mon ", "mes ", "moi ")}
SWAP = {
    "en": [(r"\bwe\b", "you"), (r"\bour\b", "your"), (r"\bus\b", "you")],
    "fr": [],
}
# French possessives of the child's family ("nos sacs") cannot be turned around cleanly in a
# clause GI says back ("on accroche vos sacs"), so such facts are not quoted back.
NOT_QUOTABLE = {"en": (), "fr": (r"\bnotre\b", r"\bnos\b")}
FR_VOWEL = tuple("aeiouyhàâéèêëîïôöûù")


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]+|\d+", fold(text)))


def _near(a: str, b: str) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    return bool(ta and tb) and len(ta & tb) / len(ta | tb) >= NEAR_DUPLICATE


def _pack_strings() -> list[str]:
    out: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in LANGS and isinstance(v, str):
                    out.append(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for x in node:
                walk(x)

    for p in sorted((ROOT / "content" / "packs").glob("*/pack.yaml")):
        walk(yaml.safe_load(p.read_text(encoding="utf-8")))
    return out


def _eval_strings() -> list[str]:
    data = yaml.safe_load(
        (ROOT / "models" / "voice" / "eval" / "baseline_cases.yaml").read_text(encoding="utf-8")
    )
    out = []
    for sc in data["scenarios"]:
        for lang in LANGS:
            out.append(sc[lang]["child"])
            out += [m["claim"] for m in sc[lang]["memory"]]
    return out


def clause(fact: str, lang: str, names: set[str]) -> str | None:
    """The fact as a clause GI can say back to the child; None if it is first person."""
    text = fact.strip().rstrip(".!")
    low = text.lower()
    if low.startswith(FIRST_PERSON[lang]) or any(re.search(p, low) for p in NOT_QUOTABLE[lang]):
        return None
    first = text.split()[0].strip(",")
    if first not in names:
        text = text[0].lower() + text[1:]
    for pattern, repl in SWAP[lang]:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    return text


def que(c: str) -> str:
    return ("qu'" + c) if c[0].lower() in FR_VOWEL else ("que " + c)


def load_teacher_claims(blocked: list[str]) -> dict[str, list[dict]]:
    """Teacher-script turns: {lang: [{child, claims}]}, without pack or eval near-duplicates."""
    out: dict[str, list[dict]] = {lang: [] for lang in LANGS}
    for p in sorted((ROOT / "content" / "sim").glob("*/*.yaml")):
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "sessions" not in data:
            continue
        for session in data["sessions"]:
            for turn in session.get("turns", []):
                claims = [
                    g["claim"]
                    for g in turn.get("gold_claims", [])
                    if not any(_near(g["claim"], b) for b in blocked)
                ]
                if claims and not any(_near(turn["child"], b) for b in blocked):
                    out[data["language"]].append({"child": turn["child"], "claims": claims})
    return out


class Builder:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.templates = yaml.safe_load((HERE / "templates.yaml").read_text(encoding="utf-8"))
        blocked = _pack_strings() + _eval_strings()
        self.seeds = {
            lang: yaml.safe_load((HERE / "seeds" / f"{lang}.yaml").read_text(encoding="utf-8"))
            for lang in LANGS
        }
        for lang in LANGS:
            s = self.seeds[lang]
            s["facts"] = [f for f in s["facts"] if not any(_near(f["fact"], b) for b in blocked)]
            s["untaught"] = [q for q in s["untaught"] if not any(_near(q, b) for b in blocked)]
        self.teacher = load_teacher_claims(blocked)
        self.dropped_overlap = 0
        self.n = 0

    # ---------------------------------------------------------------- helpers

    def _names(self, lang: str) -> set[str]:
        return set(self.seeds[lang]["names"]) | {"Grandpa", "Grandma", "Papi", "Mamie"}

    def _all_facts(self, lang: str) -> list[str]:
        facts = [f["fact"] for f in self.seeds[lang]["facts"]]
        facts += [c for t in self.teacher[lang] for c in t["claims"]]
        return facts

    def _fill(self, template: str, lang: str, gender: str, **slots: str) -> str:
        if lang == "fr":
            slots["perdu"] = "perdue" if gender == "f" else "perdu"
            slots["sur"] = "sûre" if gender == "f" else "sûr"
            for k in ("clause", "c1", "c2"):
                if slots.get(k):
                    slots[f"que_{k}"] = que(slots[k])
        return template.format(**slots)

    def _record(self, move, lang, memory, child, reply, template_id) -> dict:  # noqa: ANN001
        self.n += 1
        return {
            "id": f"t{self.n:05d}",
            "move": move,
            "lang": lang,
            "age": self.rng.choice(AGES),
            "gender": self.rng.choice(GENDERS),
            "memory": memory,
            "child": child,
            "reply": reply,
            "source": "template",
            "template": template_id,
        }

    def _distractor(self, lang: str, exclude: set[str]) -> list[dict]:
        if self.rng.random() < 0.5:
            return []
        fact = self.rng.choice([f for f in self._all_facts(lang) if f not in exclude])
        return [{"text": fact, "strength": "clear"}]

    def _child_says(self, fact: str) -> str:
        """How a child states a fact: sometimes as written, sometimes spoken style."""
        if self.rng.random() < 0.5:
            return fact
        return fact[0].lower() + fact[1:].rstrip(".!")

    # ---------------------------------------------------------------- moves

    def candidates(self, lang: str, move: str, n: int) -> list[dict]:
        out: list[dict] = []
        attempts = 0
        while len(out) < n and attempts < n * 20:
            attempts += 1
            rec = self._one(lang, move)
            if rec:
                out.append(rec)
        return out

    def _one(self, lang: str, move: str) -> dict | None:
        rng, seeds, names = self.rng, self.seeds[lang], self._names(lang)
        gender = rng.choice(GENDERS)
        key = "recall_fuzzy" if move == "recall_point" and rng.random() < 0.4 else move
        t_idx = rng.randrange(len(self.templates[lang][key]))
        template = self.templates[lang][key][t_idx]
        tid = f"{lang}.{key}.{t_idx}"

        if move in ("ask_why", "ask_example", "celebrate"):
            if rng.random() < 0.5 and self.teacher[lang]:
                turn = rng.choice(self.teacher[lang])
                facts, child = turn["claims"][:2], turn["child"]
            else:
                f = rng.choice(seeds["facts"])["fact"]
                facts = [f]
                child = (
                    rng.choice(seeds["explanations"])
                    if move == "celebrate"
                    else self._child_says(f)
                )
            c = clause(facts[0], lang, names)
            if c is None and "{" in template:
                return None
            memory = [{"text": f, "strength": "clear"} for f in facts]
            reply = self._fill(template, lang, gender, clause=c or "")
        elif move == "ask_how":
            child = rng.choice(seeds["answers"])
            memory = self._distractor(lang, set())
            reply = self._fill(template, lang, gender)
        elif move == "ask_what_if":
            topic = rng.choice(sorted({f["topic"] for f in seeds["facts"]}))
            pool = [f["fact"] for f in seeds["facts"] if f["topic"] == topic]
            if len(pool) < 2:
                return None
            f1, f2 = rng.sample(pool, 2)
            c1, c2 = clause(f1, lang, names), clause(f2, lang, names)
            if not c1 or not c2:
                return None
            memory = [{"text": f1, "strength": "clear"}, {"text": f2, "strength": "clear"}]
            child = self._child_says(f2)
            reply = self._fill(template, lang, gender, c1=c1, c2=c2)
        elif move == "notice_clash":
            f1, f2 = rng.choice(seeds["clashes"])
            c1, c2 = clause(f1, lang, names), clause(f2, lang, names)
            if not c1 or not c2:
                return None
            memory = [{"text": f1, "strength": "clear"}, {"text": f2, "strength": "clear"}]
            child = self._child_says(f2)
            reply = self._fill(template, lang, gender, c1=c1, c2=c2)
        elif move == "recall_point":
            f = rng.choice(seeds["facts"])
            c = clause(f["fact"], lang, names)
            if not c:
                return None
            strength = "fuzzy" if key == "recall_fuzzy" else "clear"
            memory = [{"text": f["fact"], "strength": strength}] + self._distractor(
                lang, {f["fact"]}
            )
            rng.shuffle(memory)
            child = f["question"]
            reply = self._fill(template, lang, gender, clause=c)
        elif move == "admit_forgetting":
            child = rng.choice(seeds["forgotten"])
            memory = []
            reply = self._fill(template, lang, gender)
        elif move == "ask_clarify":
            child = rng.choice(seeds["vague"])
            memory = self._distractor(lang, set())
            reply = self._fill(template, lang, gender)
        else:  # say_not_taught
            child = rng.choice(seeds["untaught"])
            memory = self._distractor(lang, set())
            reply = self._fill(template, lang, gender)
        rec = self._record(move, lang, memory, child, reply, tid)
        rec["gender"] = gender
        return rec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    b = Builder(random.Random(SEED))
    rows = []
    for lang in LANGS:
        for move in MOVES:
            n = PER_NOT_TAUGHT if move == "say_not_taught" else PER_MOVE
            rows += b.candidates(lang, move, n)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(
        json.dumps(
            {
                "candidates": len(rows),
                "seed_facts": {lang: len(b.seeds[lang]["facts"]) for lang in LANGS},
                "teacher_turns": {lang: len(b.teacher[lang]) for lang in LANGS},
                "untaught": {lang: len(b.seeds[lang]["untaught"]) for lang in LANGS},
            }
        )
    )


if __name__ == "__main__":
    main()
