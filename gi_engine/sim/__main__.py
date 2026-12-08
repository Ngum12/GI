"""python -m gi_engine.sim run --pack <id> --teachers all --seed 7 [--out reports/<ts>/]"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from gi_engine.env import api_key_present, key_status
from gi_engine.memory.config import DEFAULT_RETRIEVER, RECALL_FOLLOW_LINKS, RETRIEVER_ENV
from gi_engine.sim import config
from gi_engine.sim.simulate import SimError, run_sim
from gi_engine.voice import backend_name


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m gi_engine.sim")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="simulate teachers of one pack and write a report")
    run.add_argument("--pack", required=True)
    run.add_argument("--teachers", default="all", help="all, or a comma list (deep_en,...)")
    run.add_argument("--seed", type=int, default=7)
    run.add_argument("--out", type=Path, default=None)
    mode = run.add_mutually_exclusive_group()
    mode.add_argument("--replay", action="store_true", help="use recorded responses only")
    mode.add_argument("--no-record", action="store_true", help="live calls, nothing saved")
    mode.add_argument(
        "--extend",
        action="store_true",
        help="replay recordings; judge calls they lack go live and are appended; "
        "teachers without a recording are recorded",
    )
    run.add_argument("--rerecord", action="store_true", help="replace an existing recording")
    run.add_argument("--voice-backend", choices=("anthropic", "local"), default=None)
    run.add_argument("--compare-voices", action="store_true")
    run.add_argument(
        "--retriever",
        choices=("bm25", "hybrid"),
        default=None,
        help="recall search (default: GI_RETRIEVER env var, else hybrid)",
    )
    run.add_argument(
        "--links",
        choices=("on", "off"),
        default="on" if RECALL_FOLLOW_LINKS else "off",
        help="link-following recall (off replays recordings made before Phase 1.3)",
    )
    args = parser.parse_args(argv)

    llm_mode = (
        "replay"
        if args.replay
        else "live"
        if args.no_record
        else "extend"
        if args.extend
        else "record"
    )
    if llm_mode != "replay" and not api_key_present():
        print(key_status(), file=sys.stderr)
        print("Set ANTHROPIC_API_KEY in .env, or use --replay.", file=sys.stderr)
        return 2
    started = datetime.now(UTC)
    # The pack id is in the folder name: runs of two packs started in the same second
    # must not share a report folder.
    stamp = started.strftime("%Y%m%d-%H%M%S")
    out = args.out or config.REPORTS_DIR / f"{stamp}-{args.pack}"
    try:
        outcome = run_sim(
            pack_id=args.pack,
            teachers=args.teachers,
            seed=args.seed,
            out=out,
            llm_mode=llm_mode,
            voice_backend=args.voice_backend or backend_name(),
            compare_voices=args.compare_voices,
            rerecord=args.rerecord,
            retriever=args.retriever or os.environ.get(RETRIEVER_ENV, DEFAULT_RETRIEVER),
            started_at=started.isoformat(timespec="seconds"),
            follow_links=args.links == "on",
        )
    except SimError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"report: {outcome.report}")
    m = outcome.metrics
    print(f"cost per child turn: {m.cost_per_child_turn}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
