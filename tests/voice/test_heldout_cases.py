import json
from pathlib import Path

from gi_engine.text import fold
from models.voice.eval.cases import load_cases
from models.voice.eval.rules import WORD_RE
from models.voice.finetune.filter import longest_shared_run
from models.voice.finetune.runtime_prompt import RuntimePrompt

ROOT = Path(__file__).resolve().parents[2]
HELDOUT = ROOT / "models" / "voice" / "eval" / "heldout_cases.yaml"
DATA = ROOT / "data" / "finetune" / "v1"
# The topic word of each held-out scenario, folded: none may appear anywhere in training.
TOPICS = (
    "snail", "escargot", "owl", "hibou", "mole", "taupe", "tricycle", "planet", "planete",
    "pyramid", "grape", "raisin", "goat", "chevre", "kite", "cerf", "sunscreen", "solaire",
)  # fmt: skip
MAX_SHARED_RUN = 3  # words in a row a held-out line may share with any training text


def _training_texts() -> list[str]:
    out = []
    for name in ("train.jsonl", "val.jsonl"):
        for line in (DATA / name).read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            out += [r["child"], r["reply"], *r.get("earlier", [])]
            out += [m["text"] for m in r["memory"]]
    return out


def test_twenty_conversations_with_new_words() -> None:
    cases = load_cases(HELDOUT)
    assert len(cases) == 20
    texts = _training_texts()
    words = {fold(w) for t in texts for w in WORD_RE.findall(t)}
    for topic in TOPICS:
        assert not {topic, topic + "s", topic + "x"} & words, topic
    for c in cases:
        lines = [c.request.child_turn, *(r.item.claim for r in c.request.recalled)]
        for line in lines:
            run = max(longest_shared_run(line, t) for t in texts)
            assert run <= MAX_SHARED_RUN, (c.id, line, run)


def test_runtime_moves_for_heldout() -> None:
    rp = RuntimePrompt()
    moves = {c.scenario: rp.move(c.request) for c in load_cases(HELDOUT) if c.language == "en"}
    assert moves == {
        "react_chatty": "ask_why",
        "ask_your_turn": "ask_why",
        "answer_remember": "recall_point",
        "answer_fuzzy_wheels": "recall_point",
        "untaught_planet": "say_not_taught",
        "untaught_distractor": "say_not_taught",
        "try_grapes": "coach_quiz",
        "clash_goat": "notice_clash",
        "celebrate_kite": "celebrate",
        "answer_why_sunscreen": "recall_point",
    }


class _Echo:
    model_name = "gi-voice-test"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate_text(self, prompt: str, **_ids: str | None) -> str:
        self.prompts.append(prompt)
        return "Hmm, nobody has taught me that yet."


def test_backend_renders_the_training_layout() -> None:
    from gi_engine.locales import Locales
    from gi_engine.voice import LocalVoiceBackend

    case = next(c for c in load_cases(HELDOUT) if c.id == "untaught_planet_en_11")
    gen, rp = _Echo(), RuntimePrompt()
    backend = LocalVoiceBackend(gen, Locales().stopwords(), [], prompt=rp)
    backend.generate(case.request)
    assert gen.prompts == [
        "move: say_not_taught\nen | age 11 | name: Pip | gender: "
        f"{rp.gender(case.request)}\nmemory:\n(none)\nchild: which planet is the biggest one?"
    ]
    assert rp.system == "You are Pip, a curious learner. Speak only from memory."
