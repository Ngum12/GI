"""Send paraphrase jobs to a local llama-server and append the answers (standard library only).

Runs on the VPS next to llama-server (Qwen3-1.7B Q4_K_M, --jinja). Resumes: jobs already in
the output file are skipped. Thinking is off through the chat template.
Usage: python3 paraphrase_vps.py jobs.jsonl paraphrases.jsonl [server_url]
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
import zlib
from pathlib import Path

REWRITES = 3
MAX_TOKENS = 200
TEMPERATURE = 0.7
TOP_P = 0.9
TIMEOUT_S = 300
STRIP = " -*0123456789.)\t"


def ask(url: str, job: dict) -> str:
    body = {
        "messages": job["messages"],
        "max_tokens": MAX_TOKENS,
        "temperature": TEMPERATURE,
        "top_p": TOP_P,
        "seed": zlib.crc32(job["id"].encode()),
        "cache_prompt": True,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        url + "/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


def rewrites(text: str) -> list[str]:
    text = text.split("</think>")[-1]
    lines = [ln.strip(STRIP) for ln in text.splitlines() if ln.strip(STRIP)]
    return lines[:REWRITES]


def main() -> None:
    jobs_path, out_path = Path(sys.argv[1]), Path(sys.argv[2])
    url = sys.argv[3] if len(sys.argv) > 3 else "http://127.0.0.1:8090"
    jobs = [json.loads(x) for x in jobs_path.read_text(encoding="utf-8").splitlines()]
    done = set()
    if out_path.exists():
        done = {json.loads(x)["job"] for x in out_path.read_text(encoding="utf-8").splitlines()}
    todo = [j for j in jobs if j["id"] not in done]
    print(f"{len(done)} done, {len(todo)} to go", flush=True)
    start = time.time()
    with out_path.open("a", encoding="utf-8") as out:
        for i, job in enumerate(todo, 1):
            t0 = time.time()
            raw = ask(url, job)
            rec = {"job": job["id"], "rewrites": rewrites(raw), "raw": raw}
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            rate = (time.time() - start) / i
            print(
                f"{i}/{len(todo)} {job['lang']}/{job['move']} {time.time() - t0:.1f}s "
                f"eta {rate * (len(todo) - i) / 3600:.2f}h",
                flush=True,
            )
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
