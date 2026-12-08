"""Teacher scripts (content/sim/<pack_id>/<name>.yaml) and generic probes."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from gi_engine.memory.models import Language
from gi_engine.packs.schema import Pack, Probe
from gi_engine.sim import config
from gi_engine.truth.models import Verdict


class Style(StrEnum):
    DEEP = "deep"
    SHALLOW = "shallow"
    WRONG = "wrong"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class GoldClaim(_Strict):
    key: str
    claim: str
    verdict: Verdict
    misconception_id: str | None = None


class ScriptTurn(_Strict):
    child: str
    gold_claims: list[GoldClaim] = Field(default_factory=list)


class ScriptSession(_Strict):
    day: int | None = None
    concepts: list[str] = Field(min_length=1)  # pack concepts this session teaches
    turns: list[ScriptTurn]


class TeacherScript(_Strict):
    teacher_id: str
    pack_id: str
    language: Language
    style: Style
    misconception_ids: list[str] = Field(default_factory=list)
    taught_concepts: list[str]
    sessions: list[ScriptSession]
    reteach: dict[str, str] = Field(default_factory=dict)

    def session_days(self) -> list[int]:
        return [
            s.day if s.day is not None else config.DEFAULT_SCHEDULE[i]
            for i, s in enumerate(self.sessions)
        ]

    def taught_before(self, day: int) -> tuple[set[str], set[str]]:
        """(concepts, misconception ids) taught in sessions on days before `day`."""
        concepts: set[str] = set()
        misconceptions: set[str] = set()
        for session_day, session in zip(self.session_days(), self.sessions, strict=True):
            if session_day < day:
                concepts |= set(session.concepts)
                misconceptions |= {
                    g.misconception_id
                    for t in session.turns
                    for g in t.gold_claims
                    if g.misconception_id is not None
                }
        return concepts, misconceptions


class ScriptError(ValueError):
    pass


def check_script(script: TeacherScript, pack: Pack) -> None:
    concepts = {c.id for c in pack.concepts}
    misconceptions = {m.id for m in pack.misconceptions}
    problems = []
    if script.pack_id != pack.id:
        problems.append(f"pack_id {script.pack_id} is not {pack.id}")
    problems += [f"unknown concept {c}" for c in script.taught_concepts if c not in concepts]
    per_session = {c for s in script.sessions for c in s.concepts}
    problems += [
        f"session concept {c} not in taught_concepts"
        for c in sorted(per_session - set(script.taught_concepts))
    ]
    problems += [
        f"taught concept {c} is in no session"
        for c in sorted(set(script.taught_concepts) - per_session)
    ]
    problems += [
        f"unknown misconception {m}" for m in script.misconception_ids if m not in misconceptions
    ]
    keys = [g.key for s in script.sessions for t in s.turns for g in t.gold_claims]
    problems += [f"duplicate gold key {k}" for k in sorted({k for k in keys if keys.count(k) > 1})]
    problems += [f"reteach key {k} has no gold claim" for k in script.reteach if k not in keys]
    for g in (g for s in script.sessions for t in s.turns for g in t.gold_claims):
        if g.misconception_id is not None and g.misconception_id not in misconceptions:
            problems.append(f"gold claim {g.key}: unknown misconception {g.misconception_id}")
    days = script.session_days()
    if days != sorted(set(days)):
        problems.append(f"session days must increase: {days}")
    if problems:
        raise ScriptError(f"{script.teacher_id}: " + "; ".join(problems))


def check_design(scripts: list[TeacherScript]) -> list[str]:
    """Study-design problems: deep and shallow teachers of a pack must exist in every
    language used, and cover exactly the same concepts in the same sessions, so that they
    differ only in elaboration."""
    paired = [s for s in scripts if s.style in (Style.DEEP, Style.SHALLOW)]
    problems = []
    languages = {s.language for s in paired}
    for style in (Style.DEEP, Style.SHALLOW):
        have = {s.language for s in paired if s.style == style}
        problems += [f"no {style.value} teacher in {lang.value}" for lang in languages - have]

    def plan(s: TeacherScript) -> list[tuple[int, list[str]]]:
        return [(d, sorted(x.concepts)) for d, x in zip(s.session_days(), s.sessions, strict=True)]

    if paired:
        reference = paired[0]
        for s in paired[1:]:
            if plan(s) != plan(reference):
                problems.append(
                    f"{s.teacher_id} sessions differ from {reference.teacher_id}: "
                    f"{plan(s)} vs {plan(reference)}"
                )
    return problems


def load_script(path: Path) -> TeacherScript:
    return TeacherScript.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def load_question_set(
    pack_id: str, name: str, path: Path = config.QUESTION_SETS_FILE
) -> frozenset[str] | None:
    """A named question set of a pack (question_sets.yaml), or None if it has none."""
    if not path.exists():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    ids = (data.get(pack_id) or {}).get(name)
    return frozenset(ids) if ids else None


def load_transfer_items(
    pack_id: str, path: Path = config.FAITHFULNESS_ITEMS_FILE
) -> frozenset[str]:
    """Misconception probes of a pack tagged transfer (faithfulness_items.yaml)."""
    if not path.exists():
        return frozenset()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return frozenset((data.get(pack_id) or {}).get("transfer") or {})


def load_teachers(
    pack: Pack, which: str = "all", root: Path = config.SIM_DIR
) -> list[tuple[str, TeacherScript]]:
    """(name, script) pairs. which: "all" or a comma list of file names (deep_en) or ids."""
    files = sorted((root / pack.id).glob("*.yaml"))
    scripts = [(f.stem, load_script(f)) for f in files]
    if which != "all":
        wanted = {w.strip() for w in which.split(",") if w.strip()}
        scripts = [(n, s) for n, s in scripts if n in wanted or s.teacher_id in wanted]
        found = {n for n, _ in scripts} | {s.teacher_id for _, s in scripts}
        missing = sorted(wanted - found)
        if missing:
            raise ScriptError(f"no teacher script for {', '.join(missing)} in {root / pack.id}")
    if not scripts:
        raise ScriptError(f"no teacher scripts in {root / pack.id}")
    for _, s in scripts:
        check_script(s, pack)
    return scripts


def load_generic_probes(path: Path = config.GENERIC_PROBES_FILE) -> list[Probe]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [Probe.model_validate(p) for p in data.get("probes", [])]
