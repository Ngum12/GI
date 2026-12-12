"""Run every chosen teacher of one pack, then write the report."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from gi_engine.llm import (
    AnthropicTransport,
    Cassette,
    ExtendTransport,
    RecordingTransport,
    ReplayTransport,
    Role,
    Transport,
    models_from_env,
    with_local_voice,
)
from gi_engine.locales import Locales
from gi_engine.memory import config as memory_config
from gi_engine.memory.retrieval import Embedder, build_retriever
from gi_engine.packs import load_pack_by_id
from gi_engine.sim import config
from gi_engine.sim.metrics import Metrics, compute, load_prices
from gi_engine.sim.report import RunInfo, write_report
from gi_engine.sim.runner import TeacherResult, TeacherRun
from gi_engine.sim.scripts import (
    load_generic_probes,
    load_question_set,
    load_teachers,
    load_transfer_items,
)
from gi_engine.voice import LocalModelNotReady

LLM_MODES = ("record", "replay", "live", "extend")
# extend: replay recordings; only system-side judge calls they lack go live (a changed judge
# re-run on recorded GI behaviour). A teacher with no recording yet is recorded.
EXTEND_LIVE_ROLES = frozenset({Role.JUDGE})


class SimError(RuntimeError):
    pass


@dataclass(frozen=True)
class SimOutcome:
    report: Path
    metrics: Metrics
    results: list[TeacherResult]


def cassette_path(root: Path, pack_id: str, name: str, seed: int, voice_backend: str) -> Path:
    return root / pack_id / f"{name}_seed{seed}_{voice_backend}.json"


def build_sim_transport(
    mode: str,
    path: Path,
    *,
    rerecord: bool = False,
    inner: Callable[[], Transport] = AnthropicTransport,
) -> Transport:
    """record: live calls saved to a new recording; replay: recorded responses only;
    live: live calls, nothing saved; extend: see EXTEND_LIVE_ROLES."""
    if mode == "live":
        return inner()
    if mode == "extend":
        if not path.exists():
            return RecordingTransport(inner(), Cassette(path))
        return ExtendTransport(inner(), Cassette(path), EXTEND_LIVE_ROLES)
    if mode == "record":
        if path.exists():
            if not rerecord:
                raise SimError(f"{path} exists: rerun with --replay, or --rerecord to replace it")
            path.unlink()
        return RecordingTransport(inner(), Cassette(path))
    if mode == "replay":
        if not path.exists():
            raise SimError(f"no recording at {path}: run once in record mode first")
        return ReplayTransport(Cassette(path))
    raise SimError(f"unknown LLM mode {mode!r}; use one of {', '.join(LLM_MODES)}")


def run_sim(
    *,
    pack_id: str,
    teachers: str,
    seed: int,
    out: Path,
    llm_mode: str = "record",
    voice_backend: str = "anthropic",
    compare_voices: bool = False,
    rerecord: bool = False,
    packs_root: Path | str = config.PROJECT_ROOT / "content" / "packs",
    sim_root: Path = config.SIM_DIR,
    cassette_root: Path = config.CASSETTE_DIR,
    inner_transport: Callable[[], Transport] = AnthropicTransport,
    timer: Callable[[], float] | None = None,
    started_at: str | None = None,
    retriever: str = "bm25",
    embedder: Embedder | None = None,
    follow_links: bool = memory_config.RECALL_FOLLOW_LINKS,
    stability_scale: str = memory_config.STABILITY_SCALE_MODE,
    final_run: bool = False,
    leak_v1: bool = True,
) -> SimOutcome:
    if pack_id in config.FINAL_TEST_PACKS and not final_run:
        raise SimError(
            f"{pack_id} is a final test pack: it runs only in the final run "
            "(python -m gi_engine.sim final)"
        )
    pack = load_pack_by_id(pack_id, packs_root)
    scripts = load_teachers(pack, teachers, sim_root)
    probes = load_generic_probes(sim_root / config.GENERIC_PROBES_FILE.name)
    models = models_from_env()
    locales = Locales()
    notes: list[str] = []
    if final_run:
        seeds = ", ".join(map(str, config.FINAL_SEEDS))
        notes.append(f"Part of a final run (seeds {seeds}); see final.md two folders up.")
    # One retriever for all teachers: its embedding cache is keyed by text only.
    search = build_retriever(locales.stopwords(), retriever, embedder, locales.query_framing())

    def run_all(backend: str) -> tuple[list[TeacherResult], list[str]]:
        results, cassettes = [], []
        for name, script in scripts:
            path = cassette_path(cassette_root, pack.id, name, seed, backend)
            inner = (
                (lambda: with_local_voice(inner_transport()))
                if backend == "local"
                else inner_transport
            )
            transport = build_sim_transport(llm_mode, path, rerecord=rerecord, inner=inner)
            if llm_mode != "live":
                cassettes.append(_display(path))
            run = TeacherRun(
                name=name,
                script=script,
                pack=pack,
                generic_probes=probes,
                seed=seed,
                transport=transport,
                models=models,
                voice_backend=backend,
                store_dir=out / backend / "teachers" / name,
                locales=locales,
                timer=timer,
                retriever=search,
                follow_links=follow_links,
                leak_v1=leak_v1,
                stability_scale=stability_scale,
            )
            results.append(run.run())
            if isinstance(transport, ExtendTransport):
                notes.append(
                    f"{name}: replayed; {transport.live_calls} judge calls missing from the "
                    "recording were made live and appended."
                )
            elif llm_mode == "extend":
                notes.append(f"{name}: no recording yet, recorded live.")
        return results, cassettes

    try:
        results, cassettes = run_all(voice_backend)
    except LocalModelNotReady as e:
        raise SimError(f"voice backend {voice_backend!r} is not available: {e}") from e
    if compare_voices:
        other = "local" if voice_backend == "anthropic" else "anthropic"
        try:
            run_all(other)
        except LocalModelNotReady as e:
            notes.append(f"Voice comparison: the {other} voice is not available yet ({e}).")

    prices = load_prices()
    transfer = load_transfer_items(pack.id)
    metrics = compute(results, prices, transfer_items=transfer, leak_v1=leak_v1)
    # Scores on the old question set too, when the pack has gained questions since.
    old_set = load_question_set(pack.id, config.OLD_QUESTION_SET)
    old = (
        compute(results, prices, old_set, transfer, leak_v1)
        if old_set and old_set != {q.id for q in pack.questions}
        else None
    )
    info = RunInfo(
        pack_id=pack.id,
        pack_version=pack.version,
        teachers=[s.teacher_id for _, s in scripts],
        seed=seed,
        llm_mode=llm_mode,
        voice_backend=voice_backend,
        retriever=retriever,
        follow_links=follow_links,
        stability_scale=stability_scale,
        leak_v1=leak_v1,
        models={r.value: m for r, m in models.items()},
        started_at=started_at or datetime.now(UTC).isoformat(timespec="seconds"),
        cassettes=cassettes,
        notes=notes,
    )
    return SimOutcome(write_report(out, info, metrics, results, old), metrics, results)


def _display(path: Path) -> str:
    try:
        return path.resolve().relative_to(config.PROJECT_ROOT).as_posix()
    except ValueError:
        return path.as_posix()
