from __future__ import annotations

import json
import os
import re
from pathlib import Path

from gi_engine.store.base import JsonDict, Store

EVENTS_FILE = "events.jsonl"
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


class JsonFileStore(Store):
    """One JSON file per collection, plus an append-only JSON-lines event file.

    Collection files are rewritten atomically on every put. Fine for phase 1
    simulation volumes; Postgres replaces this in phase 3.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, dict[str, JsonDict]] = {}

    def _path(self, collection: str) -> Path:
        if not _SAFE_NAME.match(collection):
            raise ValueError(f"invalid collection name {collection!r}")
        return self.root / f"{collection}.json"

    def _load(self, collection: str) -> dict[str, JsonDict]:
        if collection not in self._cache:
            path = self._path(collection)
            self._cache[collection] = (
                json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            )
        return self._cache[collection]

    def put(self, collection: str, record_id: str, data: JsonDict) -> None:
        records = self._load(collection)
        records[record_id] = json.loads(json.dumps(data))
        path = self._path(collection)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)

    def get(self, collection: str, record_id: str) -> JsonDict | None:
        data = self._load(collection).get(record_id)
        return None if data is None else json.loads(json.dumps(data))

    def list(self, collection: str) -> list[JsonDict]:
        return [json.loads(json.dumps(d)) for d in self._load(collection).values()]

    def append_event(self, data: JsonDict) -> None:
        line = json.dumps(data, ensure_ascii=False)
        with (self.root / EVENTS_FILE).open("a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")

    def events(self) -> list[JsonDict]:
        path = self.root / EVENTS_FILE
        if not path.exists():
            return []
        with path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
