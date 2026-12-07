from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel

JsonDict = dict[str, Any]


class Store(ABC):
    """Storage for records (by collection and id) and an append-only event stream.

    Records can be replaced; events can only be appended. Phase 3 adds a Postgres
    implementation behind this same interface.
    """

    @abstractmethod
    def put(self, collection: str, record_id: str, data: JsonDict) -> None: ...

    @abstractmethod
    def get(self, collection: str, record_id: str) -> JsonDict | None: ...

    @abstractmethod
    def list(self, collection: str) -> list[JsonDict]:
        """All records of a collection in first-insertion order."""

    @abstractmethod
    def append_event(self, data: JsonDict) -> None: ...

    @abstractmethod
    def events(self) -> list[JsonDict]:
        """All events in append order."""


class Collection[T: BaseModel]:
    """Typed view of one store collection."""

    def __init__(self, store: Store, name: str, model: type[T], id_field: str = "id") -> None:
        self._store = store
        self.name = name
        self._model = model
        self._id_field = id_field

    def put(self, record: T) -> T:
        self._store.put(self.name, getattr(record, self._id_field), record.model_dump(mode="json"))
        return record

    def get(self, record_id: str) -> T | None:
        data = self._store.get(self.name, record_id)
        return None if data is None else self._model.model_validate(data)

    def require(self, record_id: str) -> T:
        record = self.get(record_id)
        if record is None:
            raise KeyError(f"{self.name}: no record {record_id!r}")
        return record

    def all(self) -> list[T]:
        return [self._model.model_validate(d) for d in self._store.list(self.name)]
