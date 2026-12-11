"""python -m gi_engine.playground [--port 8765]: the team's local playground on 127.0.0.1."""

from __future__ import annotations

import argparse
import sys

from gi_engine.env import key_status
from gi_engine.playground import config, voices


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m gi_engine.playground")
    parser.add_argument("--port", type=int, default=config.DEFAULT_PORT)
    parser.add_argument(
        "--retriever", choices=("bm25", "hybrid"), default=None, help="default: GI_RETRIEVER"
    )
    args = parser.parse_args(argv)
    try:
        import uvicorn
    except ImportError:
        print("Install the playground extra: uv pip install -e .[playground]", file=sys.stderr)
        return 2
    from gi_engine.playground.app import create_app

    print(key_status())
    url = voices.server_url()
    answering = "answering" if voices.health_check(url) else "NOT answering (docs/voice-serving.md)"
    print(f"Pip's words for new GIs: {voices.default_voice()}. Our voice server {url}: {answering}")
    print("Loading the recall models once (hybrid recall: the embedding model)...")
    app = create_app(retriever_kind=args.retriever, warm_up=True, prepare_lines=True)
    print(f"GI playground: http://{config.HOST}:{args.port}/")
    uvicorn.run(app, host=config.HOST, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
