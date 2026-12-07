from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from gi_engine.store import Collection, InMemoryStore, JsonFileStore, Store


class Thing(BaseModel):
    id: str
    name: str
    tags: list[str] = []


@pytest.fixture(params=["memory", "jsonfile"])
def any_store(request: pytest.FixtureRequest, tmp_path: Path) -> Store:
    return InMemoryStore() if request.param == "memory" else JsonFileStore(tmp_path / "store")


def test_put_get_list_replace(any_store: Store) -> None:
    any_store.put("things", "a", {"id": "a", "n": 1})
    any_store.put("things", "b", {"id": "b", "n": 2})
    any_store.put("things", "a", {"id": "a", "n": 3})
    assert any_store.get("things", "a") == {"id": "a", "n": 3}
    assert any_store.get("things", "missing") is None
    assert any_store.get("other", "a") is None
    assert [d["id"] for d in any_store.list("things")] == ["a", "b"]
    assert any_store.list("empty") == []


def test_returned_records_are_copies(any_store: Store) -> None:
    any_store.put("things", "a", {"id": "a", "tags": ["x"]})
    any_store.get("things", "a")["tags"].append("y")  # type: ignore[index]
    assert any_store.get("things", "a") == {"id": "a", "tags": ["x"]}


def test_events_append_in_order(any_store: Store) -> None:
    assert any_store.events() == []
    any_store.append_event({"id": "e1", "text": "ŋ é"})
    any_store.append_event({"id": "e2"})
    assert [e["id"] for e in any_store.events()] == ["e1", "e2"]
    assert any_store.events()[0]["text"] == "ŋ é"


def test_typed_collection(any_store: Store) -> None:
    things = Collection(any_store, "things", Thing)
    things.put(Thing(id="a", name="cake", tags=["food"]))
    assert things.require("a") == Thing(id="a", name="cake", tags=["food"])
    assert things.get("zz") is None
    with pytest.raises(KeyError):
        things.require("zz")
    assert [t.id for t in things.all()] == ["a"]


def test_json_file_store_persists_across_instances(tmp_path: Path) -> None:
    first = JsonFileStore(tmp_path)
    first.put("things", "a", {"id": "a", "label": "moitié"})
    first.append_event({"id": "e1"})

    second = JsonFileStore(tmp_path)
    assert second.get("things", "a") == {"id": "a", "label": "moitié"}
    assert second.events() == [{"id": "e1"}]
    raw = (tmp_path / "things.json").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf") and "moitié".encode() in raw


def test_json_file_store_rejects_unsafe_collection_names(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        JsonFileStore(tmp_path).put("../escape", "a", {})
