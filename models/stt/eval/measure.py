"""Speed and accuracy of speech to text (whisper.cpp base on our server) on read sentences.

usage: python -m models.stt.eval.measure FOLDER [--out DIR] [--name RUN]

FOLDER holds one recording per sentence of sentences.yaml, named <id>.<ext>. Each one is
converted to 16 kHz mono WAV in memory (ffmpeg, through a pipe: no file written), sent to the
whisper-server on loopback, and compared with the sentence. Only text and timings are written.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import statistics
import subprocess
import unicodedata
import wave
from pathlib import Path

import yaml

from gi_engine.playground import config, listen

HERE = Path(__file__).parent
SENTENCES = HERE / "sentences.yaml"
RESULTS = HERE / "results"
AUDIO_EXTS = (".wav", ".m4a", ".mp3", ".ogg", ".flac", ".webm", ".aac", ".opus")
_PUNCT = re.compile(r"[^\w\s']")


def words(text: str) -> list[str]:
    """Lower case, no punctuation; apostrophes split words (d'eau -> d eau)."""
    text = unicodedata.normalize("NFC", text).lower().replace("’", "'")
    return _PUNCT.sub(" ", text).replace("'", " ").split()


def edits(ref: list[str], hyp: list[str]) -> int:
    """Word-level Levenshtein distance (substitutions, deletions, insertions)."""
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1]


def to_wav(path: Path) -> bytes:
    """Raw 16-bit PCM from ffmpeg (a WAV header written to a pipe has no length), wrapped here."""
    run = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(config.STT_SAMPLE_RATE)]
        + ["-f", "s16le", "-"],
        capture_output=True,
        check=True,
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(config.STT_SAMPLE_RATE)
        w.writeframes(run.stdout)
    return buf.getvalue()


def find(folder: Path, sid: str) -> Path | None:
    for ext in AUDIO_EXTS:
        if (folder / f"{sid}{ext}").is_file():
            return folder / f"{sid}{ext}"
    return None


def summarise(rows: list[dict]) -> dict:
    out: dict = {}
    for lang in sorted({r["lang"] for r in rows}):
        rs = [r for r in rows if r["lang"] == lang]
        lat = sorted(r["latency_ms"] for r in rs)
        out[lang] = {
            "sentences": len(rs),
            "wer": round(sum(r["errors"] for r in rs) / sum(r["ref_words"] for r in rs), 3),
            "exact": sum(r["errors"] == 0 for r in rs),
            "latency_ms_median": round(statistics.median(lat)),
            "latency_ms_max": round(lat[-1]),
            "audio_s_median": round(statistics.median(r["seconds"] for r in rs), 2),
            "real_time_factor_median": round(statistics.median(r["rtf"] for r in rs), 2),
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--out", type=Path, default=RESULTS)
    ap.add_argument("--name", default="run")
    args = ap.parse_args()
    sentences = yaml.safe_load(SENTENCES.read_text(encoding="utf-8"))
    rows, missing = [], []
    for lang, items in sentences.items():
        for sid, ref in items.items():
            path = find(args.folder, sid)
            if path is None:
                missing.append(sid)
                continue
            heard = listen.transcribe(to_wav(path), lang)
            ref_w, hyp_w = words(ref), words(heard.text)
            rows.append(
                {
                    "id": sid,
                    "lang": lang,
                    "ref": ref,
                    "heard": heard.text,
                    "errors": edits(ref_w, hyp_w),
                    "ref_words": len(ref_w),
                    "seconds": round(heard.seconds, 2),
                    "latency_ms": round(heard.latency_ms),
                    "rtf": round(heard.latency_ms / 1000 / heard.seconds, 3),
                }
            )
            print(
                f"{sid} {rows[-1]['errors']}/{len(ref_w)} {heard.latency_ms:.0f} ms | {heard.text}"
            )
    if not rows:
        raise SystemExit(f"no recordings found in {args.folder}")
    summary = {"model": config.STT_MODEL, "missing": missing, "by_language": summarise(rows)}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{args.name}-rows.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    (args.out / f"{args.name}-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
