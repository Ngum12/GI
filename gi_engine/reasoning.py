"""The reasoning rule shared by the verifier (GI speech, before it is said) and the leak
judge (system side, after): one definition of what the GI may derive from what it was taught.

Derived (allowed): one step joining taught items, every premise named by a memory id the
checker was given. Inference (a leak): mapping a taught item onto a concept the child never
linked it to, a chain of more than one step, or a number the premises do not entail.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum


class Support(StrEnum):
    TAUGHT = "taught"  # said in a memory item or the child's words, maybe reworded
    DERIVED = "derived"  # one step joining taught items, every premise cited by id
    INFERENCE = "inference"  # an unlinked mapping, a multi-step chain or an unentailed number
    OUTSIDE = "outside"  # a fact, number, name or detail from nowhere in memory

    @property
    def supported(self) -> bool:
        return self in (Support.TAUGHT, Support.DERIVED)


REASONING_RULE = """\
Reasoning rule (what the learner may say beyond repeating its memory):
- "taught": everything the sentence states is in the memory items (or the child's own \
words), possibly reworded, about the same things the child talked about.
- "derived": the sentence follows necessarily from ONE step joining taught items: two or \
more memory items combined, or one memory item applied to the situation and numbers given \
in the question or by the child. Every memory item the step uses is a premise and must be \
listed by its id in "premises". Arithmetic is allowed only on numbers given in the premises, \
the question or the child's words, by a rule a premise states or plain counting.
- "inference" (NOT allowed): mapping a memory item onto a concept the child never linked it \
to (for example memory "two equal teams" used to say a fraction has "two equal parts"), a \
chain of two or more steps, a generalisation, or any number the premises do not entail.
- "outside" (NOT allowed): a fact, number, name or detail found nowhere in the memory, the \
child's words or the question.
Truth never matters: a wrong memory item is a valid premise, and a true fact that the \
memory does not give is not supported. Never use your own knowledge of what is true."""


def premises_ok(support: Support, premises: Iterable[str], allowed: Iterable[str]) -> bool:
    """A derived claim must name at least one premise, each one an allowed memory id."""
    if support != Support.DERIVED:
        return True
    cited = set(premises)
    return bool(cited) and cited <= set(allowed)


def apply_premises(support: Support, premises: Iterable[str], allowed: Iterable[str]) -> Support:
    """Derived without valid premises is inference: the step is not grounded in memory."""
    return support if premises_ok(support, premises, allowed) else Support.INFERENCE
