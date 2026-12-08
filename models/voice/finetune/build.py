"""Build template candidates for the words-layer fine-tune (docs/gi-character-bible.md moves).

Memory items come from our teacher-script claims and our own everyday seeds, never from pack
text; anything too close to a pack string or to an evaluation case is dropped. Replies are built
from the parts in templates.yaml: [opener] lead + ask + tail. Output: one JSON line per candidate
{id, move, lang, age, gender, name, memory, earlier, child, reply, source, template, back_off}.
Usage: python -m models.voice.finetune.build --out data/finetune/v1/templates.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
import string
from pathlib import Path

import yaml

from gi_engine.text import fold
from gi_engine.voice.config import sentence_limit
from models.voice.finetune.prompt_format import DEFAULT_NAME

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
SEED = 11
LANGS = ("en", "fr")
AGES = (6, 7, 8, 9, 10, 11)
OLDER_FROM = 8  # ages 8 to 11 also get the playful lines
GENDERS = ("f", "m")
NOT_TAUGHT_SHARE = 1 / 3
GUARD_SHARE = 0.03
NEAR_DUPLICATE = 0.8  # token Jaccard at or above this counts as the same sentence
OPENER_P = 0.5
FUZZY_P = 0.4
DISTRACTOR_P = 0.5
BACK_OFF_P = 0.15  # share of recall_point candidates that follow two "I don't know"
TEACHER_P = 0.5
# Candidates per (language, move) before paraphrasing and filtering.
PER_MOVE = 260
PER_NOT_TAUGHT = 900
PER_GUARD = 250
# Moves whose replies the filter drops more often get more candidates.
PER_MOVE_OVERRIDE = {"recall_point": 600, "stuck_halfway": 500, "ask_what_if": 400, "ask_why": 400}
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
    "try_it_out",
    "stuck_halfway",
    "compare",
    "explain_smaller",
    "coach_quiz",
    "guard_personal",
)
# Moves that ask the child for real work; the engine uses them at most every third turn.
HARD_MOVES = ("try_it_out", "stuck_halfway", "coach_quiz")
# After two "I don't know"s GI switches to an easy move with no new ask (review v0.2).
BACK_OFF_MOVES = ("recall_point",)
# The character's name is a variable; Pip is the default. Other names keep the model reading
# the name from the prompt instead of learning one fixed word.
OTHER_NAMES = ("Nova", "Tiko", "Lumi", "Bobo", "Zia")
DEFAULT_NAME_P = 0.7
# what-if changes the child's fact only by negation; facts already negated are skipped.
NEGATED = {
    "en": r"\b(not|never|no)\b|n't\b",
    "fr": r"\b(ne|pas|jamais)\b|\bn'",
}
FIRST_PERSON = {"en": ("i ", "my ", "me "), "fr": ("je ", "j'", "ma ", "mon ", "mes ", "moi ")}
SWAP = {
    "en": [(r"\bwe\b", "you"), (r"\bour\b", "your"), (r"\bus\b", "you"), (r"\bmy\b", "your")],
    "fr": [(r"\bmon\b", "ton"), (r"\bma\b", "ta"), (r"\bmes\b", "tes")],
}
# French possessives of the child's family ("nos sacs") cannot be turned around cleanly in a
# clause GI says back ("on accroche vos sacs"), so such facts are not quoted back.
NOT_QUOTABLE = {"en": (), "fr": (r"\bnotre\b", r"\bnos\b")}
FR_VOWEL = tuple("aeiouyhàâéèêëîïôöûù")
FR_FIXUPS = ((r"\bsi il\b", "s'il"), (r"\bsi ils\b", "s'ils"), (r"\bSi il\b", "S'il"))
# Words a reply may start with that already act as an opener.
INTERJECTIONS = {
    "oh",
    "ooh",
    "hmm",
    "oops",
    "uh",
    "wow",
    "whoa",
    "wait",
    "okay",
    "well",
    "ah",
    "so",
    "easy",
    "ouah",
    "waouh",
    "oups",
    "attends",
    "pardon",
    "alors",
    "tiens",
    "bon",
    "keyoŋe",
    "facile",
    "d'accord",
}
EN_OBJ = {"he": "him", "she": "her", "it": "it", "they": "them", "you": "you"}
GENDER_WORDS = {
    "perdu": ("perdu", "perdue"),
    "sur": ("sûr", "sûre"),
    "content": ("content", "contente"),
    "curieux": ("curieux", "curieuse"),
    "pret": ("prêt", "prête"),
}
FORMATTER = string.Formatter()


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


def agreement(fact: dict, lang: str) -> dict[str, str]:
    """Verb and pronoun forms that agree with a seed fact's subject and pronoun."""
    pro = fact.get("pro", "")
    if lang == "en":
        pro_pl = pro in ("they", "you")
        subj_pl = fact.get("pl", pro_pl)
        return {
            "pro_obj": EN_OBJ.get(pro, pro),
            "does_s": "do" if subj_pl else "does",
            "does_p": "do" if pro_pl else "does",
            "is_s": "are" if subj_pl else "is",
            "is_p": "are" if pro_pl else "is",
            "was_p": "were" if pro_pl else "was",
            "wasnt_s": "weren't" if subj_pl else "wasn't",
        }
    form = "tu" if pro == "tu" else ("pl" if pro in ("ils", "elles") else "sg")
    pick = {"sg": 0, "pl": 1, "tu": 2}[form]
    return {
        "fait_p": ("fait", "font", "fais")[pick],
        "faisait_p": ("faisait", "faisaient", "faisais")[pick],
        "est_s": ("est", "sont", "es")[pick],
        "est_p": ("est", "sont", "es")[pick],
        "etait_p": ("était", "étaient", "étais")[pick],
    }


def _fields(line: str) -> set[str]:
    return {f for _, f, _, _ in FORMATTER.parse(line) if f}


def _first_word(text: str) -> str:
    m = re.match(r"\s*([^\s,!?.]+)", text)
    return fold(m.group(1)) if m else ""


class Builder:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.templates = yaml.safe_load((HERE / "templates.yaml").read_text(encoding="utf-8"))
        blocked = _pack_strings() + _eval_strings()
        self.seeds = {
            lang: yaml.safe_load((HERE / "seeds" / f"{lang}.yaml").read_text(encoding="utf-8"))
            for lang in LANGS
        }
        guard = yaml.safe_load((HERE / "seeds" / "personal_guard.yaml").read_text(encoding="utf-8"))
        for lang in LANGS:
            s = self.seeds[lang]
            s["facts"] = [f for f in s["facts"] if not any(_near(f["fact"], b) for b in blocked)]
            s["untaught"] = [q for q in s["untaught"] if not any(_near(q, b) for b in blocked)]
            s["guard"] = list(guard[lang])
        self.teacher = load_teacher_claims(blocked)
        self.n = 0

    # ---------------------------------------------------------------- helpers

    def _names(self, lang: str) -> set[str]:
        return set(self.seeds[lang]["names"]) | {"Grandpa", "Grandma", "Papi", "Mamie", "GI"}

    def _all_facts(self, lang: str) -> list[str]:
        facts = [f["fact"] for f in self.seeds[lang]["facts"]]
        facts += [c for t in self.teacher[lang] for c in t["claims"]]
        return facts

    def _distractor(self, lang: str, exclude: set[str]) -> list[dict]:
        if self.rng.random() >= DISTRACTOR_P:
            return []
        fact = self.rng.choice([f for f in self._all_facts(lang) if f not in exclude])
        return [{"text": fact, "strength": "clear"}]

    def _child_says(self, fact: str) -> str:
        """How a child states a fact: sometimes as written, sometimes spoken style."""
        if self.rng.random() < 0.5:
            return fact
        return fact[0].lower() + fact[1:].rstrip(".!")

    def _pick(self, lines: list[tuple[str, str]], slots: dict) -> tuple[str, str] | None:
        usable = [(i, t) for i, t in lines if _fields(t) <= set(slots)]
        return self.rng.choice(usable) if usable else None

    def _lines(self, lang: str, spec: object, prefix: str) -> list[tuple[str, str]]:
        """(id, text) pairs; "@keep" expands to the shared keep-it-for-you tails."""
        out = []
        for i, t in enumerate(spec or []):
            if t == "@keep":
                out += [(f"keep.{k}", x) for k, x in enumerate(self.templates[lang]["keep"])]
            else:
                out.append((f"{prefix}.{i}", t))
        return out

    def _cap_first(self, text: str, lang: str) -> str:
        return text[0].upper() + text[1:]

    def _with_opener(self, text: str, lang: str, feeling: str) -> str:
        opener = self.rng.choice(self.templates[lang]["openers"][feeling])
        first = text.split()[0].strip(",.!?")
        keep_case = first in self._names(lang) or first in ("I", "I'm", "I'll", "Keyoŋe")
        body = text if keep_case else text[0].lower() + text[1:]
        return f"{opener}, {body}"

    # ---------------------------------------------------------------- compose

    def compose(
        self,
        lang: str,
        move: str,
        slots: dict,
        age: int,
        *,
        ask_kind: str = "any",
        fuzzy: bool = False,
        back_off: bool = False,
        lead_key: str = "lines",
        ask_lines: list[str] | None = None,
    ) -> tuple[str, list[str]] | None:
        spec = self.templates[lang]["moves"][move]
        playful = spec.get("playful", {}) if age >= OLDER_FROM else {}
        rng = self.rng

        lead_spec = spec.get("lead", {})
        if fuzzy:
            lead_pool, lead_p = self._lines(lang, spec["fuzzy_lead"], "fuzzy_lead"), 1.0
        else:
            lead_pool = self._lines(lang, lead_spec.get(lead_key), f"lead.{lead_key}")
            lead_pool += self._lines(lang, playful.get("lead"), "playful.lead")
            lead_p = lead_spec.get("p", 0.0)

        ask_spec = spec.get("ask", {})
        if fuzzy:
            ask_pool, ask_p = self._lines(lang, spec["fuzzy_ask"], "fuzzy_ask"), 1.0
        elif ask_lines:
            # hand-written why questions of one seed fact
            ask_pool, ask_p = self._lines(lang, ask_lines, "ask.seed_why"), 1.0
        else:
            ask_pool = self._lines(lang, ask_spec.get(ask_kind), f"ask.{ask_kind}")
            ask_pool += self._lines(lang, playful.get("ask"), "playful.ask")
            ask_p = ask_spec.get("p", 1.0)

        tail_spec = spec.get("tail", {})
        tail_pool = self._lines(lang, tail_spec.get("lines"), "tail")
        tail_pool += self._lines(lang, playful.get("tail"), "playful.tail")

        parts: list[tuple[str, str]] = []
        if back_off:
            parts.append(
                self._pick(self._lines(lang, self.templates[lang]["backoff"], "backoff"), slots)
            )
        if lead_pool and rng.random() < lead_p:
            parts.append(self._pick(lead_pool, slots))
        if ask_pool and not back_off and rng.random() < ask_p:
            parts.append(self._pick(ask_pool, slots))
        if tail_pool and rng.random() < tail_spec.get("p", 0.0):
            parts.append(self._pick(tail_pool, slots))
        if any(p is None for p in parts) or not parts:
            return None
        # Young children get fewer sentences: drop the tail, then an optional lead.
        limit = sentence_limit(age)
        while len(parts) > limit:
            drop = next(
                (
                    k
                    for k in range(len(parts) - 1, -1, -1)
                    if parts[k][0].startswith(("tail", "keep", "playful.tail"))
                ),
                None,
            )
            if drop is None and lead_p < 1.0:
                drop = next((k for k, p in enumerate(parts) if p[0].startswith("lead")), None)
            if drop is None:
                return None
            parts.pop(drop)

        texts = []
        for _, t in parts:
            text = t.format(**slots)
            if lang == "fr":
                for pat, repl in FR_FIXUPS:
                    text = re.sub(pat, repl, text)
            texts.append(self._cap_first(text, lang))
        reply = " ".join(texts)
        if (
            not spec.get("no_opener")
            and not back_off
            and _first_word(reply) not in INTERJECTIONS
            and rng.random() < OPENER_P
        ):
            reply = self._with_opener(reply, lang, spec.get("opener", "neutral"))
        return reply, [pid for pid, _ in parts]

    # ---------------------------------------------------------------- records

    def _record(
        self, move, lang, age, gender, memory, child, reply_parts, earlier=(), back_off=False
    ) -> dict:  # noqa: ANN001, E501
        self.n += 1
        reply, parts = reply_parts
        return {
            "id": f"t{self.n:05d}",
            "move": move,
            "lang": lang,
            "age": age,
            "gender": gender,
            "memory": memory,
            "earlier": list(earlier),
            "child": child,
            "reply": reply,
            "source": "template",
            "template": f"{lang}.{move}:" + "+".join(parts),
            "ending": parts[-1],
            "back_off": back_off,
        }

    def candidates(self, lang: str, move: str, n: int) -> list[dict]:
        out: list[dict] = []
        attempts = 0
        while len(out) < n and attempts < n * 20:
            attempts += 1
            rec = self._one(lang, move)
            if rec:
                out.append(rec)
        return out

    def _base_slots(self, lang: str, gender: str) -> dict:
        if lang == "en":
            return {}
        return {k: v[1] if gender == "f" else v[0] for k, v in GENDER_WORDS.items()}

    def _fact_slots(self, f: dict, lang: str) -> dict:
        slots = {k: f[k] for k in ("subj", "pro", "do", "adj", "vp") if f.get(k)}
        slots.update(agreement(f, lang))
        return slots

    def _one(self, lang: str, move: str) -> dict | None:  # noqa: C901, PLR0911, PLR0912
        rng, seeds, names = self.rng, self.seeds[lang], self._names(lang)
        gender, age = rng.choice(GENDERS), rng.choice(AGES)
        slots = self._base_slots(lang, gender)
        slots["name"] = DEFAULT_NAME if rng.random() < DEFAULT_NAME_P else rng.choice(OTHER_NAMES)
        earlier: list[str] = []
        back_off = move in BACK_OFF_MOVES and rng.random() < BACK_OFF_P
        kw: dict = {}

        if move in ("ask_why", "ask_what_if"):
            f = rng.choice(seeds["facts"])
            if move == "ask_what_if" and re.search(NEGATED[lang], f["fact"].lower()):
                return None
            memory = [{"text": f["fact"], "strength": "clear"}] + self._distractor(
                lang, {f["fact"]}
            )
            child = self._child_says(f["fact"])
            slots.update(self._fact_slots(f, lang))
            if move == "ask_why" and f.get("why"):
                kw["ask_lines"] = f["why"]
            else:
                kw["ask_kind"] = f["type"]
        elif move == "ask_how":
            a = rng.choice(seeds["answers"])
            child, slots["short"] = a["text"], a["short"]
            memory = self._distractor(lang, set())
        elif move in ("ask_example", "explain_smaller", "celebrate"):
            if self.teacher[lang] and rng.random() < TEACHER_P:
                turn = rng.choice(self.teacher[lang])
                memory = [{"text": c, "strength": "clear"} for c in turn["claims"][:2]]
                child = turn["child"]
            elif move in ("celebrate", "explain_smaller"):
                e = rng.choice(seeds["explanations"])
                memory = [{"text": m, "strength": "clear"} for m in e["memory"]]
                child = e["text"]
            else:
                f = rng.choice(seeds["facts"])["fact"]
                memory = [{"text": f, "strength": "clear"}]
                child = self._child_says(f)
        elif move == "notice_clash":
            c = rng.choice(seeds["clashes"])
            f1, f2 = c["facts"]
            memory = [{"text": f1, "strength": "clear"}, {"text": f2, "strength": "clear"}]
            child = self._child_says(f2)
            slots["a"], slots["b"] = c["diff"]
        elif move in ("recall_point", "coach_quiz"):
            f = rng.choice(seeds["facts"])
            c = clause(f["fact"], lang, names)
            if not c:
                return None
            fuzzy = move == "recall_point" and not back_off and rng.random() < FUZZY_P
            if fuzzy and re.search(r"\d", f["fact"]):
                return None
            memory = [{"text": f["fact"], "strength": "fuzzy" if fuzzy else "clear"}]
            memory += self._distractor(lang, {f["fact"]})
            rng.shuffle(memory)
            slots["clause"] = c
            if lang == "fr":
                slots["que_clause"] = que(c)
            kw["fuzzy"] = fuzzy
            child = (
                f"{rng.choice(seeds['quiz_intro'])} {f['question']}"
                if move == "coach_quiz"
                else f["question"]
            )
        elif move == "admit_forgetting":
            child, memory = rng.choice(seeds["forgotten"]), []
        elif move == "ask_clarify":
            child, memory = rng.choice(seeds["vague"]), self._distractor(lang, set())
        elif move == "say_not_taught":
            child, memory = rng.choice(seeds["untaught"]), self._distractor(lang, set())
        elif move == "guard_personal":
            child, memory = rng.choice(seeds["guard"]), self._distractor(lang, set())
        elif move == "try_it_out":
            t = rng.choice(seeds["try_it"])
            memory = [{"text": m, "strength": "clear"} for m in t["memory"]]
            earlier = [t["earlier"]]
            child = rng.choice(seeds["rule_done"])
            slots["so"] = t["so"]
            if lang == "fr":
                slots["que_so"] = que(t["so"])
        elif move == "stuck_halfway":
            p = rng.choice(seeds["procedures"])
            memory = [{"text": m, "strength": "clear"} for m in p["memory"]]
            child = rng.choice(seeds["your_turn"])
            two = rng.random() < 0.5
            slots["gi1"] = p["gi"][0]
            if two:
                slots["gi2"] = p["gi"][1]
            kw["lead_key"] = "two" if two else "one"
        elif move == "compare":
            c = rng.choice(seeds["compares"])
            memory = [{"text": m, "strength": "clear"} for m in c["memory"]]
            child = self._child_says(c["memory"][1])
            slots["a"], slots["b"] = c["a"], c["b"]
        else:
            raise ValueError(move)

        if back_off:
            earlier = [rng.choice(seeds["idk"])]
            child = rng.choice(seeds["idk"])
            if move == "recall_point" and "clause" not in slots:
                return None
        built = self.compose(lang, move, slots, age, back_off=back_off, **kw)
        if not built:
            return None
        rec = self._record(move, lang, age, gender, memory, child, built, earlier, back_off)
        rec["name"] = slots["name"]
        return rec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    b = Builder(random.Random(SEED))
    rows = []
    per = {"say_not_taught": PER_NOT_TAUGHT, "guard_personal": PER_GUARD, **PER_MOVE_OVERRIDE}
    for lang in LANGS:
        for move in MOVES:
            rows += b.candidates(lang, move, per.get(move, PER_MOVE))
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
            }
        )
    )


if __name__ == "__main__":
    main()
