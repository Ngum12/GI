"""Write the Kaggle kernel that paraphrases template replies with Qwen3-1.7B (Apache-2.0).

The kernel runs on a free Kaggle T4, downloads the official Qwen/Qwen3-1.7B, writes
paraphrases.jsonl. Every paraphrase is later checked by our offline rules; nothing from an API
model is involved. Usage:
python -m models.voice.finetune.paraphrase_job --templates data/finetune/v1/templates.jsonl
  --out-dir build/kaggle_paraphrase --kernel-id <user>/gi-voice-paraphrase-v1
"""

from __future__ import annotations

import argparse
import base64
import gzip
import json
import random
from collections import defaultdict
from pathlib import Path

from models.voice.finetune.filter import PairFilter

SEED = 11
MODEL = "Qwen/Qwen3-1.7B"
REWRITES = 3
# Paraphrase jobs per (language, move): generic moves get many child contexts.
JOBS = {
    "say_not_taught": 150,
    "admit_forgetting": 50,
    "ask_how": 50,
    "ask_clarify": 50,
    "ask_example": 50,
    "celebrate": 50,
    "ask_why": 80,
    "recall_point": 80,
    "ask_what_if": 80,
    "notice_clash": 80,
}
LANG_NAME = {"en": "English", "fr": "French"}

KERNEL_SCRIPT = r"""
import base64, gzip, json, subprocess, sys
PIP = [sys.executable, "-m", "pip", "install", "-q"]
subprocess.run(PIP + ["transformers>=4.51", "accelerate"], check=True)
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL = "__MODEL__"
REWRITES = __REWRITES__
JOBS = json.loads(gzip.decompress(base64.b64decode("__DATA__")))
torch.manual_seed(11)
tok = AutoTokenizer.from_pretrained(MODEL)
tok.padding_side = "left"
model = AutoModelForCausalLM.from_pretrained(MODEL, torch_dtype=torch.float16, device_map="cuda")
model.eval()

def prompt(job):
    lang = job["lang_name"]
    rules = [
        f"Rewrite GI's line in {lang} in {REWRITES} different ways.",
        "Keep the same meaning and the same kind of line: a question stays a question.",
        "Each sentence has 6 to 12 words. At most one question mark in each rewrite.",
        "Use simple everyday words a young child knows. Correct grammar.",
        "Do not add any fact, name, number or topic word that is not in GI's line "
        "or in what the child said.",
        "No emoji.",
        "Start with the word Keyoŋe."
        if job["move"] == "celebrate"
        else "Never use the word Keyoŋe.",
    ]
    if job["lang"] == "fr":
        g = "feminine" if job["gender"] == "f" else "masculine"
        rules.append(f"GI is {g}: adjectives about GI agree (perdu/perdue, sûr/sûre).")
    return (
        "GI is a friendly, curious character who learns only from a child aged 6 to 11. "
        "GI is unsure of itself and never says an idea is right or wrong.\n"
        + "\n".join("- " + r for r in rules)
        + f"\n\nThe child said: {job['child']}\nGI's line: {job['reply']}\n\n"
        + f"Answer with the {REWRITES} rewrites only, one per line, no numbering."
    )

out = open("/kaggle/working/paraphrases.jsonl", "w", encoding="utf-8")
B = 32
for i in range(0, len(JOBS), B):
    batch = JOBS[i : i + B]
    texts = [
        tok.apply_chat_template(
            [{"role": "user", "content": prompt(j)}],
            tokenize=False, add_generation_prompt=True, enable_thinking=False,
        )
        for j in batch
    ]
    enc = tok(texts, return_tensors="pt", padding=True).to("cuda")
    with torch.no_grad():
        gen = model.generate(**enc, max_new_tokens=160, do_sample=True, temperature=0.8,
                             top_p=0.9, pad_token_id=tok.eos_token_id)
    for j, g in zip(batch, gen):
        text = tok.decode(g[enc["input_ids"].shape[1]:], skip_special_tokens=True)
        lines = [l.strip(" -*0123456789.)\t") for l in text.splitlines() if l.strip()]
        out.write(json.dumps({"job": j["id"], "rewrites": lines[:REWRITES], "raw": text},
                             ensure_ascii=False) + "\n")
    out.flush()
    print(i + len(batch), "/", len(JOBS), flush=True)
out.close()
print("DONE")
"""


def select_jobs(rows: list[dict], rng: random.Random) -> list[dict]:
    by: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        by[(r["lang"], r["move"])].append(r)
    jobs = []
    for (lang, move), rs in sorted(by.items()):
        for r in rng.sample(rs, min(JOBS[move], len(rs))):
            jobs.append(
                {
                    "id": r["id"],
                    "lang": lang,
                    "lang_name": LANG_NAME[lang],
                    "move": move,
                    "gender": r["gender"],
                    "child": r["child"],
                    "reply": r["reply"],
                }
            )
    return jobs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--templates", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--kernel-id", required=True)
    ap.add_argument("--jobs-out", type=Path, required=True, help="jobs.jsonl kept locally")
    args = ap.parse_args()
    rows = [json.loads(x) for x in args.templates.read_text(encoding="utf-8").splitlines()]
    # Only lines that already keep the rules are worth rewriting.
    pf = PairFilter()
    rows = [r for r in rows if pf.check(r).passed]
    jobs = select_jobs(rows, random.Random(SEED))
    args.jobs_out.parent.mkdir(parents=True, exist_ok=True)
    args.jobs_out.write_text(
        "".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8"
    )
    data = base64.b64encode(gzip.compress(json.dumps(jobs, ensure_ascii=False).encode())).decode()
    script = (
        KERNEL_SCRIPT.replace("__MODEL__", MODEL)
        .replace("__REWRITES__", str(REWRITES))
        .replace("__DATA__", data)
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "paraphrase.py").write_text(script, encoding="utf-8")
    meta = {
        "id": args.kernel_id,
        "title": args.kernel_id.split("/")[1],
        "code_file": "paraphrase.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": True,
        "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4",
        "dataset_sources": [],
        "competition_sources": [],
        "kernel_sources": [],
    }
    (args.out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps({"jobs": len(jobs), "out_dir": str(args.out_dir)}))


if __name__ == "__main__":
    main()
