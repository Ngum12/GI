"""Paraphrase jobs for the words-layer fine-tune, run on the VPS with llama.cpp.

The model is our own Q4_K_M copy of Qwen/Qwen3-1.7B (Apache-2.0) behind llama-server. This
module picks template replies to rewrite and renders each job's full chat prompt; the runner
(paraphrase_vps.py) only sends those prompts and writes the answers. Every rewrite is later
checked by our offline filter; nothing from an API model is involved.
Usage:
python -m models.voice.finetune.paraphrase_job --templates data/finetune/v1/templates.jsonl
  --jobs-out data/finetune/v1/paraphrase_jobs.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import defaultdict
from pathlib import Path

from models.voice.finetune.build import OTHER_NAMES
from models.voice.finetune.filter import PairFilter
from models.voice.finetune.human import load_human_lines
from models.voice.finetune.prompt_format import DEFAULT_NAME

SEED = 11
MODEL = "Qwen/Qwen3-1.7B"
REWRITES = 3
# Jobs per (language, move). say_not_taught fills a third of the set; the rest need about 40
# paraphrases each (60% of a cell of 68), and about one rewrite in three passes the filter.
JOBS = {"say_not_taught": 250, "guard_personal": 30}
JOBS_PER_MOVE = 55
# Moves whose reply carries the child's facts stay templates only: in the smoke test the small
# model swapped the two sides of a clash and changed quoted facts, which the filter cannot see.
TEMPLATE_ONLY = (
    "notice_clash",
    "recall_point",
    "coach_quiz",
    "try_it_out",
    "stuck_halfway",
    "compare",
    "close",
)
CHARACTER_NAMES = (DEFAULT_NAME, *OTHER_NAMES)
LANG_NAME = {"en": "English", "fr": "French"}
KEEP_MOVES = ("ask_how", "ask_why", "celebrate", "compare", "explain_smaller")
QUESTION_OPTIONAL = ("recall_point", "celebrate", "guard_personal", "close")
CALM_MOVES = ("guard_personal", "ask_clarify", "say_not_taught", "admit_forgetting")
SURPRISE_MOVES = ("ask_why", "ask_how", "ask_example", "try_it_out")
MAX_STYLE_EXAMPLES = 8
SAME_MOVE_EXAMPLES = 3
# What each move does, so a small model keeps the meaning while it changes the words.
MOVE_MEANING = {
    "ask_why": "asks the child why their fact is so",
    "ask_how": "is excited by the child's answer and asks how they got it",
    "ask_example": "asks the child for an example",
    "ask_what_if": "asks what would happen if the child's fact were not true",
    "notice_clash": "notices the child said two different things and asks which one is right",
    "recall_point": "says back what the child taught",
    "admit_forgetting": "says it forgot and asks the child to teach it again",
    "ask_clarify": "did not understand and asks what the child means",
    "close": "thanks the child once and says goodbye, with no question",
    "celebrate": "celebrates that it understood the child's explanation",
    "say_not_taught": "says nobody taught it that yet and asks the child to teach it",
    "try_it_out": "tries the child's rule on a case and asks if that is right",
    "stuck_halfway": "does the first steps of the child's method and asks what comes next",
    "compare": "asks how two things the child taught are different",
    "explain_smaller": "says the idea is big for its small brain and asks for simpler words",
    "coach_quiz": "gives its answer to the child's quiz question and asks for coaching",
    "guard_personal": "kindly says it only remembers what the child teaches about the world",
}


def system_prompt() -> str:
    """The fixed part of every job, first so llama-server can reuse its cache."""
    rules = [
        "You rewrite one line spoken by a friendly, curious character who learns only from a "
        "child aged 6 to 11. The character is unsure of itself and never says an idea is "
        "right or wrong.",
        "Keep the same meaning and the same kind of line: a question stays a question.",
        "Each sentence has 6 to 12 words. One short exclamation of 1 to 5 words is allowed.",
        "Use simple everyday words a young child knows. Correct grammar. No emoji.",
        "Never add a fact, name, number or topic word that is not in the line or in what "
        "the child said.",
        "Never repeat the child's sentence word for word; refer back briefly.",
        "Never call the character GI. Use only the character name you are given.",
        "Speak as the character, in the first person (I, me, je, moi). Never describe it.",
        "Change only a few words or their order; keep what every sentence does.",
        "Never start with the character's name and never call the child by it.",
    ]
    return "\n".join("- " + r for r in rules)


def job_rules(job: dict) -> list[str]:
    move, lang = job["move"], job["lang"]
    rules = [f"Write in {LANG_NAME[lang]}. The character's name is {job['name']}."]
    if move in QUESTION_OPTIONAL:
        rules.append("At most one question mark in each rewrite.")
    else:
        rules.append("Exactly one question in each rewrite. Never ask two things in one sentence.")
    rules.append(
        "Start with the word Keyoŋe." if move == "celebrate" else "Never use the word Keyoŋe."
    )
    if move not in KEEP_MOVES:
        rules.append('Never say "keep it for you" or anything like it.')
    if move == "ask_what_if":
        rules.append("Change the child's fact only by negation (didn't, never, not). No new words.")
    if move in CALM_MOVES:
        rules.append("Sound calm and kind; if you start with a little word, use hmm, oh or okay.")
    elif move in SURPRISE_MOVES:
        rules.append("Sound surprised and happy; little words like wow, whoa or ooh fit.")
    if lang == "fr":
        g = "feminine" if job["gender"] == "f" else "masculine"
        rules.append(f"The character is {g}: adjectives about it agree (perdu/perdue, sûr/sûre).")
        rules.append('Use "ça" at most once. Use "expliquer", not "montrer", for ideas.')
    return rules


def user_prompt(job: dict, examples: list[str], style: list[str]) -> str:
    good = "".join(f"\n- {e}" for e in examples)
    team = "".join(f"\n- {s}" for s in style)
    return (
        f"In this line the character {MOVE_MEANING[job['move']]}.\n"
        + "\n".join("- " + r for r in job_rules(job))
        + (f"\n\nOther good lines for this kind of reply:{good}" if good else "")
        + (
            f"\n\nLines by our team for this kind of reply (match the warmth, never copy):{team}"
            if team
            else ""
        )
        + f"\n\nThe child said: {job['child']}\nThe line: {job['reply']}\n\n"
        + f"Answer with {REWRITES} rewrites only, one per line, no numbering."
    )


def with_name(line: str, name: str) -> str:
    """An example line in the job's character name, so other names never leak."""
    for n in CHARACTER_NAMES:
        line = re.sub(rf"\b{n}\b", name, line)
    return line


def select_jobs(rows: list[dict], rng: random.Random) -> list[dict]:
    by: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        by[(r["lang"], r["move"])].append(r)
    style: dict[tuple[str, str], list[str]] = defaultdict(list)
    for h in load_human_lines():
        style[(h["lang"], h["move"])].append(h["reply"])
    system = system_prompt()
    jobs = []
    for (lang, move), rs in sorted(by.items()):
        if move in TEMPLATE_ONLY:
            continue
        for r in rng.sample(rs, min(JOBS.get(move, JOBS_PER_MOVE), len(rs))):
            job = {
                "id": r["id"],
                "lang": lang,
                "move": move,
                "gender": r["gender"],
                "name": r.get("name") or DEFAULT_NAME,
                "child": r["child"],
                "reply": r["reply"],
            }
            others = sorted({x["reply"] for x in rs} - {r["reply"]})
            examples = [
                with_name(e, job["name"])
                for e in rng.sample(others, min(SAME_MOVE_EXAMPLES, len(others)))
            ]
            team = style[(lang, move)][:MAX_STYLE_EXAMPLES]
            job["messages"] = [
                {"role": "system", "content": system},
                {"role": "user", "content": user_prompt(job, examples, team)},
            ]
            jobs.append(job)
    return jobs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--templates", type=Path, required=True)
    ap.add_argument("--jobs-out", type=Path, required=True)
    args = ap.parse_args()
    rows = [json.loads(x) for x in args.templates.read_text(encoding="utf-8").splitlines()]
    # Only lines that already keep the rules are worth rewriting; back-off lines stay templates.
    pf = PairFilter()
    rows = [r for r in rows if not r.get("back_off") and pf.check(r).passed]
    jobs = select_jobs(rows, random.Random(SEED))
    args.jobs_out.parent.mkdir(parents=True, exist_ok=True)
    args.jobs_out.write_text(
        "".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8"
    )
    print(json.dumps({"jobs": len(jobs), "model": MODEL}))


if __name__ == "__main__":
    main()
