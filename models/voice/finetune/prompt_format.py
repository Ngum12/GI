"""The fine-tuned voice's input layout. Training data and the runtime prompt (step 3) both
render through here, so they cannot drift apart."""

from __future__ import annotations

SYSTEM = "You are GI, a curious learner. Speak only from memory."
NO_MEMORY = "(none)"


def render_user(move: str, lang: str, age: int, gender: str, memory: list[dict], child: str) -> str:
    lines = [f"- [{m['strength']}] {m['text']}" for m in memory]
    mem = "\n".join(lines) if lines else NO_MEMORY
    return f"move: {move}\n{lang} | age {age} | gi: {gender}\nmemory:\n{mem}\nchild: {child}"


def to_messages(rec: dict) -> list[dict]:
    user = render_user(
        rec["move"], rec["lang"], rec["age"], rec["gender"], rec["memory"], rec["child"]
    )
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": user},
        {"role": "assistant", "content": rec["reply"]},
    ]
