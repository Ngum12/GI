"""The fine-tuned voice's input layout. Training data and the runtime prompt (step 3) both
render through here, so they cannot drift apart."""

from __future__ import annotations

# The character's name is a variable (review v0.2); the default is Pip, never "GI".
DEFAULT_NAME = "Pip"
SYSTEM = "You are {name}, a curious learner. Speak only from memory."
NO_MEMORY = "(none)"


def render_user(
    move: str,
    lang: str,
    age: int,
    gender: str,
    memory: list[dict],
    child: str,
    earlier: tuple[str, ...] | list[str] = (),
    name: str = DEFAULT_NAME,
) -> str:
    """earlier: the child's previous messages, oldest first (a case for try_it_out, or the
    "I don't know" that makes the voice back off)."""
    lines = [f"- [{m['strength']}] {m['text']}" for m in memory]
    mem = "\n".join(lines) if lines else NO_MEMORY
    head = f"move: {move}\n{lang} | age {age} | name: {name} | gender: {gender}\nmemory:\n{mem}\n"
    before = "".join(f"earlier: {e}\n" for e in earlier)
    return f"{head}{before}child: {child}"


def to_messages(rec: dict) -> list[dict]:
    user = render_user(
        rec["move"],
        rec["lang"],
        rec["age"],
        rec["gender"],
        rec["memory"],
        rec["child"],
        rec.get("earlier") or [],
        rec.get("name") or DEFAULT_NAME,
    )
    return [
        {"role": "system", "content": SYSTEM.format(name=rec.get("name") or DEFAULT_NAME)},
        {"role": "user", "content": user},
        {"role": "assistant", "content": rec["reply"]},
    ]
