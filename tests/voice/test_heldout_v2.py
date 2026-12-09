import json
from pathlib import Path

from gi_engine.text import fold
from models.voice.eval.cases import load_cases
from models.voice.eval.rules import WORD_RE
from models.voice.finetune.filter import _folded_tokens

ROOT = Path(__file__).resolve().parents[2]
HELDOUT_V2 = ROOT / "data" / "eval" / "heldout-v2" / "cases.yaml"
DATA = ROOT / "data" / "finetune" / "v1.2"
# Every trained set since v1.2: each held-out set stays apart from all of them.
DATASETS = [DATA, ROOT / "data" / "finetune" / "v1.3"]
# Every file the fine-tune data is made from, and the first held-out set.
SOURCES = [
    *sorted((ROOT / "models" / "voice" / "finetune" / "seeds").glob("*.yaml")),
    ROOT / "models" / "voice" / "finetune" / "templates.yaml",
    ROOT / "data" / "finetune" / "human" / "dionne_lines.md",
    *sorted((ROOT / "content" / "sim").glob("*/*.yaml")),
    ROOT / "models" / "voice" / "eval" / "heldout_cases.yaml",
]
TOPICS = (
    "kitten", "chaton", "flour", "farine", "zoo", "hedgehog", "herisson", "lighthouse", "phare",
    "referee", "arbitre", "lifeguard", "scooter", "trottinette", "hamster", "library",
    "bibliotheque", "parrot", "perroquet", "dozen", "douzaine", "glacier", "zebra", "zebre",
    "cheetah", "guepard", "yeast", "levure", "penguin", "manchot",
)  # fmt: skip
MAX_SHARED_RUN = 3
RUN = MAX_SHARED_RUN + 1


def _training_texts() -> list[str]:
    out = []
    for data, name in ((d, n) for d in DATASETS for n in ("train.jsonl", "val.jsonl")):
        for line in (data / name).read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            out += [r["child"], r["reply"], *r.get("earlier", [])]
            out += [m["text"] for m in r["memory"]]
    return out


def _runs(text: str) -> set[tuple[str, ...]]:
    """Every run of RUN consecutive words (the tokens longest_shared_run compares)."""
    tokens = _folded_tokens(text)
    return {tuple(tokens[i : i + RUN]) for i in range(len(tokens) - RUN + 1)}


def test_forty_conversations_ages_6_to_11() -> None:
    cases = load_cases(HELDOUT_V2)
    assert len(cases) == 40
    assert {c.age for c in cases} == set(range(6, 12))
    assert sum(c.language == "en" for c in cases) == 20


def test_new_topics_and_wording() -> None:
    texts = _training_texts()
    words = {fold(w) for t in texts for w in WORD_RE.findall(t)}
    words |= {fold(w) for p in SOURCES for w in WORD_RE.findall(p.read_text(encoding="utf-8"))}
    for topic in TOPICS:
        assert not {topic, topic + "s", topic + "x"} & words, topic
    seen = {r for t in texts for r in _runs(t)}
    for c in load_cases(HELDOUT_V2):
        for line in [c.request.child_turn, *(r.item.claim for r in c.request.recalled)]:
            assert not _runs(line) & seen, (c.id, line, sorted(_runs(line) & seen))


def test_seen_closing_cases_stay_out_of_the_score(tmp_path, monkeypatch) -> None:
    """The closing-signal list was written after the two closing scenarios: they are marked
    seen, listed apart in the report and left out of every score."""
    import sys

    from models.voice.eval import report

    cases = load_cases(HELDOUT_V2)
    assert {c.scenario for c in cases if c.seen} == {"closing_bye", "closing_dinner"}
    rows = [
        {
            "kind": "reply",
            "model": "m",
            "quant": "Q4_K_M",
            "case": c.id,
            "language": c.language,
            "age": c.age,
            "prompt": "move: close\nx" if c.seen else "move: ask_why\nx",
            "raw_text": "Thank you for teaching me today! Bye, see you next time!",
            "sentences": [],
            "output_tokens": 12,
        }
        for c in cases
    ]
    results = tmp_path / "r.jsonl"
    results.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    verified = tmp_path / "v.jsonl"
    verified.write_text("", encoding="utf-8")
    out = tmp_path / "report.md"
    argv = ["report", "--results", str(results), "--verified", str(verified)]
    argv += ["--out", str(out), "--cases", str(HELDOUT_V2)]
    monkeypatch.setattr(sys, "argv", argv)
    report.main()
    text = out.read_text(encoding="utf-8")
    assert "(36 per model and quant" in text and "4 more cases are marked seen" in text
    seen_part = text.split("## Seen cases (not in the score)")[1]
    assert seen_part.count("| m | closing_") == 4 and "| close |" in seen_part
