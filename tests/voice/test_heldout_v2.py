import json
from pathlib import Path

from gi_engine.text import fold
from models.voice.eval.cases import load_cases
from models.voice.eval.rules import WORD_RE
from models.voice.finetune.filter import _folded_tokens

ROOT = Path(__file__).resolve().parents[2]
HELDOUT_V2 = ROOT / "data" / "eval" / "heldout-v2" / "cases.yaml"
DATA = ROOT / "data" / "finetune" / "v1.2"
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
    for name in ("train.jsonl", "val.jsonl"):
        for line in (DATA / name).read_text(encoding="utf-8").splitlines():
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
