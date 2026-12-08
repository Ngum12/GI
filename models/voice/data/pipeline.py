"""Corpus pipeline: fetch -> clean -> dedupe -> safety filter -> knowledge-poor filter.

Streams passages one book at a time and writes JSONL, so memory stays small.
Usage: python -m models.voice.data.pipeline --config models/voice/configs/pipeline_test.yaml
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path

import yaml

from models.voice.data import gutenberg
from models.voice.data.clean import dedupe, encoding_ok, fix_text, passages
from models.voice.data.knowledge import KnowledgeFilter
from models.voice.data.safety import SafetyFilter
from models.voice.data.text import word_count

TOKENS_PER_WORD_ESTIMATE = {
    "en": 1.3,
    "fr": 1.5,
}  # rough GPT-style estimate before our tokenizer exists


def run(cfg: dict, root: Path) -> dict:
    work = (root / cfg["work_dir"]).resolve()
    raw_dir, out_dir = work / "raw", work / "clean"
    out_dir.mkdir(parents=True, exist_ok=True)
    langs = cfg["languages"]
    safety = SafetyFilter(root / cfg["safety_lexicon"], langs)
    k = cfg["knowledge"]
    knowledge = KnowledgeFilter(
        root / k["packs_dir"],
        {lang: root / p for lang, p in k["vocabulary"].items()},
        root / k["stopwords"],
        root / k["arithmetic"],
        k["min_terms_per_sentence"],
        k["min_term_length"],
    )
    g, p = cfg["gutenberg"], cfg["passage"]
    report: dict = {"languages": {}}
    for lang in langs:
        books = gutenberg.list_books(g["api"], lang, g["topic"], g["books_per_language"])
        rows = gutenberg.download(books, raw_dir / lang, g["delay_seconds"])
        stats: Counter = Counter()
        drops: dict[str, Counter] = {"safety": Counter(), "knowledge_pack": Counter()}
        examples: list[dict] = []
        seen: set[str] = set()
        kept_words = 0
        with (
            (out_dir / f"{lang}.jsonl").open("w", encoding="utf-8") as kept_f,
            (out_dir / f"{lang}.dropped.jsonl").open("w", encoding="utf-8") as drop_f,
        ):
            for row in rows:
                text = fix_text((raw_dir / lang / row["file"]).read_text(encoding="utf-8"))
                items = (
                    {"source": f"gutenberg:{row['id']}", "text": t}
                    for t in passages(text, p["min_words"], p["max_words"])
                )
                for item in items:
                    stats["passages"] += 1
                    if not encoding_ok(item["text"], p["max_non_letter_ratio"]):
                        stats["drop_encoding"] += 1
                        continue
                    before = len(seen)
                    if not list(dedupe([item], seen)) or len(seen) == before:
                        stats["drop_duplicate"] += 1
                        continue
                    cats = safety.hits(item["text"], lang)
                    if cats:
                        stats["drop_safety"] += 1
                        drops["safety"].update(cats)
                        continue
                    v = knowledge.check(item["text"], lang)
                    if not v.keep:
                        stats["drop_knowledge"] += 1
                        drops["knowledge_pack"][v.pack or v.reason] += 1
                        drop_f.write(
                            json.dumps(
                                {
                                    **item,
                                    "reason": v.reason,
                                    "pack": v.pack,
                                    "sentence": v.sentence,
                                    "terms": v.terms,
                                },
                                ensure_ascii=False,
                            )
                            + "\n"
                        )
                        if len(examples) < 10:
                            examples.append(
                                {
                                    "reason": v.reason,
                                    "pack": v.pack,
                                    "sentence": v.sentence,
                                    "terms": v.terms,
                                }
                            )
                        continue
                    stats["kept"] += 1
                    kept_words += word_count(item["text"])
                    kept_f.write(json.dumps({**item, "lang": lang}, ensure_ascii=False) + "\n")
        report["languages"][lang] = {
            "books": rows,
            "counts": dict(stats),
            "safety_categories": dict(drops["safety"]),
            "knowledge_drops_by_pack": dict(drops["knowledge_pack"]),
            "knowledge_drop_examples": examples,
            "kept_words": kept_words,
            "token_estimate": round(kept_words * TOKENS_PER_WORD_ESTIMATE[lang]),
        }
    report["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (work / "pipeline_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    root = Path.cwd()
    cfg = yaml.safe_load((root / args.config).read_text(encoding="utf-8"))
    report = run(cfg, root)
    for lang, r in report["languages"].items():
        print(
            lang, r["counts"], "kept_words", r["kept_words"], "token_estimate", r["token_estimate"]
        )


if __name__ == "__main__":
    main()
