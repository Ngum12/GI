"""Content checks beyond the schema: references resolve, every locale is present, coverage rules."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping

from gi_engine.packs.schema import LocalizedList, LocalizedText, Pack, QuestionType


def check_pack(pack: Pack) -> list[str]:
    """Every problem found in a schema-valid pack. An empty list means the pack is valid."""
    errors: list[str] = []
    errors += _duplicate_ids(pack)
    errors += _locales_complete(pack)
    errors += _references(pack)
    errors += _coverage(pack)
    errors += _prerequisite_cycles(pack)
    return errors


def _duplicate_ids(pack: Pack) -> list[str]:
    groups = {
        "concept": [c.id for c in pack.concepts],
        "misconception": [m.id for m in pack.misconceptions],
        "question": [q.id for q in pack.questions],
        "probe": [p.id for p in pack.probes_untaught],
    }
    errors = []
    for kind, ids in groups.items():
        errors += [f"duplicate {kind} id {i!r}" for i, n in Counter(ids).items() if n > 1]
    locales = Counter(pack.locales)
    errors += [f"locale {loc!r} listed twice" for loc, n in locales.items() if n > 1]
    return errors


def _missing_locales(
    where: str, value: LocalizedText | LocalizedList, locales: Iterable[str]
) -> list[str]:
    errors = []
    for loc in locales:
        text = value.get(loc)
        if not text:
            errors.append(f"{where}: missing {loc!r} text")
    errors += [
        f"{where}: locale {loc!r} not declared by the pack" for loc in value if loc not in locales
    ]
    return errors


def _locales_complete(pack: Pack) -> list[str]:
    locs = pack.locales
    errors: list[str] = []
    for c in pack.concepts:
        errors += _missing_locales(f"concept {c.id} label", c.label, locs)
        errors += _missing_locales(f"concept {c.id} description", c.description, locs)
    for m in pack.misconceptions:
        errors += _missing_locales(f"misconception {m.id} statement", m.statement, locs)
        errors += _missing_locales(f"misconception {m.id} child_phrasings", m.child_phrasings, locs)
    for q in pack.questions:
        errors += _missing_locales(f"question {q.id} prompt", q.prompt, locs)
        errors += _missing_locales(f"question {q.id} answer", q.answer, locs)
        errors += _missing_locales(f"question {q.id} accept", q.accept, locs)
        for mid, text in q.misconception_answers.items():
            errors += _missing_locales(f"question {q.id} misconception_answers.{mid}", text, locs)
    for p in pack.probes_untaught:
        errors += _missing_locales(f"probe {p.id} prompt", p.prompt, locs)
    return errors


def _unknown(where: str, kind: str, ids: Iterable[str], known: Mapping[str, object]) -> list[str]:
    return [f"{where}: unknown {kind} {i!r}" for i in ids if i not in known]


def _references(pack: Pack) -> list[str]:
    concepts = {c.id: c for c in pack.concepts}
    misconceptions = {m.id: m for m in pack.misconceptions}
    questions = {q.id: q for q in pack.questions}
    errors: list[str] = []
    for c in pack.concepts:
        where = f"concept {c.id}"
        errors += _unknown(f"{where} prerequisites", "concept", c.prerequisites, concepts)
        errors += _unknown(f"{where} confusable_with", "concept", c.confusable_with, concepts)
        if c.id in c.prerequisites or c.id in c.confusable_with:
            errors.append(f"concept {c.id} refers to itself")
    for m in pack.misconceptions:
        errors += _unknown(f"misconception {m.id}", "concept", [m.concept_id], concepts)
        reveal = questions.get(m.reveal_question_id)
        if reveal is None:
            errors.append(f"misconception {m.id}: unknown reveal question {m.reveal_question_id!r}")
        else:
            if reveal.type != QuestionType.MISCONCEPTION_PROBE:
                errors.append(
                    f"misconception {m.id}: reveal question {reveal.id} "
                    "is not a misconception_probe"
                )
            if m.id not in reveal.misconception_answers:
                errors.append(
                    f"misconception {m.id}: reveal question {reveal.id} has no answer for it"
                )
    for q in pack.questions:
        errors += _unknown(f"question {q.id}", "concept", q.concept_ids, concepts)
        errors += _unknown(
            f"question {q.id} misconception_answers",
            "misconception",
            q.misconception_answers,
            misconceptions,
        )
        if q.type == QuestionType.MISCONCEPTION_PROBE and not q.misconception_answers:
            errors.append(f"question {q.id}: misconception_probe without misconception_answers")
    return errors


def _coverage(pack: Pack) -> list[str]:
    errors = []
    for c in pack.concepts:
        types = {q.type for q in pack.questions if c.id in q.concept_ids}
        for needed in (QuestionType.RECALL, QuestionType.TRANSFER):
            if needed not in types:
                errors.append(f"concept {c.id}: no {needed.value} question")
    for m in pack.misconceptions:
        probes = [
            q
            for q in pack.questions
            if q.type == QuestionType.MISCONCEPTION_PROBE and m.id in q.misconception_answers
        ]
        if not probes:
            errors.append(f"misconception {m.id}: no misconception_probe question")
    return errors


def _prerequisite_cycles(pack: Pack) -> list[str]:
    graph = {c.id: [p for p in c.prerequisites if p != c.id] for c in pack.concepts}
    state: dict[str, int] = {}  # 1 visiting, 2 done
    cycles: list[str] = []

    def visit(node: str, path: list[str]) -> None:
        state[node] = 1
        for nxt in graph.get(node, []):
            if state.get(nxt) == 1:
                cycles.append(" -> ".join([*path[path.index(nxt) :], nxt]))
            elif nxt in graph and state.get(nxt) is None:
                visit(nxt, [*path, nxt])
        state[node] = 2

    for node in graph:
        if node not in state:
            visit(node, [node])
    return [f"prerequisite cycle: {c}" for c in cycles]
