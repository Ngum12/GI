"""python -m gi_engine.packs validate <dir-or-pack> [...]"""

from __future__ import annotations

import argparse
import sys

from gi_engine.packs.loader import find_pack_files, inspect_pack


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m gi_engine.packs")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="validate content packs")
    validate.add_argument("paths", nargs="+", help="a packs folder, a pack folder or a pack.yaml")
    args = parser.parse_args(argv)

    files = [f for p in args.paths for f in find_pack_files(p)]
    if not files:
        print("no pack.yaml found", file=sys.stderr)
        return 1
    failed = 0
    for path in files:
        report = inspect_pack(path)
        if report.ok:
            assert report.pack is not None
            pack = report.pack
            print(
                f"OK    {pack.id} {pack.version}: {len(pack.concepts)} concepts, "
                f"{len(pack.misconceptions)} misconceptions, {len(pack.questions)} questions, "
                f"{len(pack.probes_untaught)} untaught probes"
            )
        else:
            failed += 1
            print(f"FAIL  {path}")
            for error in report.errors:
                print(f"      - {error}")
    print(f"{len(files) - failed}/{len(files)} packs valid")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
