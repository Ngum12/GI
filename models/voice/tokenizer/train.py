"""Train the bilingual SentencePiece BPE tokenizer and report tokens per word per language.

Usage: python -m models.voice.tokenizer.train --config models/voice/configs/pipeline_test.yaml
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import sentencepiece as spm
import yaml


def _split(path: Path, rng: random.Random, frac: float) -> tuple[list[str], list[str]]:
    train, held = [], []
    with path.open(encoding="utf-8") as f:
        for line in f:
            text = json.loads(line)["text"]
            (held if rng.random() < frac else train).append(text)
    return train, held


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    root = Path.cwd()
    cfg = yaml.safe_load((root / args.config).read_text(encoding="utf-8"))
    t = cfg["tokenizer"]
    work = (root / cfg["work_dir"]).resolve()
    tok_dir = work / "tokenizer"
    tok_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(cfg["seed"])
    held: dict[str, list[str]] = {}
    train_txt = tok_dir / "train.txt"
    with train_txt.open("w", encoding="utf-8") as out:
        for lang in cfg["languages"]:
            tr, held[lang] = _split(work / "clean" / f"{lang}.jsonl", rng, t["heldout_fraction"])
            for text in tr:
                for line in text.splitlines():
                    out.write(line + "\n")
    prefix = tok_dir / f"voice_{t['vocab_size'] // 1000}k"
    spm.SentencePieceTrainer.train(
        input=str(train_txt),
        model_prefix=str(prefix),
        vocab_size=t["vocab_size"],
        model_type=t["model_type"],
        character_coverage=t["character_coverage"],
        normalization_rule_name="identity",
        byte_fallback=True,
        split_digits=True,
        max_sentence_length=t["max_sentence_length"],
        random_seed=cfg["seed"],
        pad_id=0,
        unk_id=1,
        bos_id=2,
        eos_id=3,
        num_threads=4,
    )
    sp = spm.SentencePieceProcessor(model_file=f"{prefix}.model")
    report = {"vocab_size": t["vocab_size"], "model": f"{prefix}.model", "tokens_per_word": {}}
    for lang, texts in held.items():
        n_words = sum(len(x.split()) for x in texts)
        n_tok = sum(len(sp.encode(x)) for x in texts)
        report["tokens_per_word"][lang] = {
            "heldout_passages": len(texts),
            "words": n_words,
            "tokens": n_tok,
            "ratio": round(n_tok / max(n_words, 1), 3),
        }
    (work / "tokenizer_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["tokens_per_word"], indent=2))


if __name__ == "__main__":
    main()
