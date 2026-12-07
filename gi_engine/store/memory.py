from __future__ import annotations

import copy

from gi_engine.store.base import JsonDict, Store


class InMemoryStore(Store):
    def __init__(self) -> None:
        self._collections: dict[str, dict[str, JsonDict]] = {}
        self._events: list[JsonDict] = []

    def put(self, collection: str, record_id: str, data: JsonDict) -> None:
        self._collections.setdefault(collection, {})[record_id] = copy.deepcopy(data)

    def get(self, collection: str, record_id: str) -> JsonDict | None:
        data = self._collections.get(collection, {}).get(record_id)
        return None if data is None else copy.deepcopy(data)

    def list(self, collection: str) -> list[JsonDict]:
        return [copy.deepcopy(d) for d in self._collections.get(collection, {}).values()]

    def append_event(self, data: JsonDict) -> None:
        self._events.append(copy.deepcopy(data))

    def collection_names(self) -> list[str]:
        return sorted(self._collections)

    def events(self) -> list[JsonDict]:
        return copy.deepcopy(self._events)
