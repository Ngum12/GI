from __future__ import annotations

from pathlib import Path

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.locales import Locales, MissingLocaleString
from gi_engine.memory import BM25Retriever, ItemKind, Language, MemoryEngine, NewClaim
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store import JsonFileStore
from gi_engine.text import content_tokens, fold, jaccard, stem, words


def test_fold_and_words_keep_fractions_and_strip_accents() -> None:
    assert fold("Lumière") == "lumiere"
    assert words("Euh, 3/4 c'est plus que 1/2!") == ["euh", "3/4", "c", "est", "plus", "que", "1/2"]
    assert words("0,5 and 2.5") == ["0,5", "and", "2.5"]


def test_stem_strips_simple_plurals_in_both_languages() -> None:
    assert [stem(w) for w in ["plants", "feuilles", "eaux", "glass", "is", "racines"]] == [
        "plant",
        "feuille",
        "eau",
        "glass",
        "is",
        "racine",
    ]


def test_content_tokens_and_jaccard() -> None:
    stop = Locales().stopwords()
    assert content_tokens("the plants need the water", stop) == ["plant", "need", "water"]
    assert content_tokens("les plantes ont besoin d'eau", stop) == ["plante", "besoin", "eau"]
    assert jaccard(["a", "b"], ["b", "c"]) == pytest.approx(1 / 3)
    assert jaccard([], []) == 0.0


def test_stopwords_are_strings_and_keep_meaningful_words() -> None:
    stop = Locales().stopwords()
    assert all(isinstance(w, str) for w in stop)
    assert {"yes", "on", "off", "the", "les"} <= stop
    assert not {"no", "not", "pas", "one", "more", "same", "plus", "True", "False"} & stop


def test_stopwords_file_covers_english_and_french() -> None:
    import yaml

    from gi_engine.locales import DEFAULT_LOCALES_DIR, STOPWORDS_FILE

    data = yaml.safe_load((DEFAULT_LOCALES_DIR / STOPWORDS_FILE).read_text(encoding="utf-8"))
    assert set(data) == {"en", "fr"}
    for lang, entries in data.items():
        assert len(entries) >= 100, lang
        assert all(isinstance(w, str) and w == w.lower() for w in entries), lang
    stop = Locales().stopwords()
    assert {"the", "and", "because"} - stop == {"because"}  # "because" marks a reason
    assert {"les", "et", "est", "euh"} <= stop


def test_locale_strings_both_languages() -> None:
    locales = Locales()
    for lang in ("en", "fr"):
        assert "Keyoŋe" in locales.text(lang, "celebrate")
        assert locales.text(lang, "not_taught")
    with pytest.raises(MissingLocaleString):
        locales.text("en", "no_such_key")


def test_memory_engine_on_json_file_store(tmp_path: Path) -> None:
    clock = FakeClock()

    def engine() -> MemoryEngine:
        store = JsonFileStore(tmp_path)
        events = EventLog(store, clock, IdFactory(make_rng(3, "ev")))
        return MemoryEngine(
            store,
            events,
            IdFactory(make_rng(3, "ids")),
            clock,
            BM25Retriever(Locales().stopwords()),
        )

    claim = NewClaim(
        claim="plantes ont besoin de lumière",
        child_words="les plantes ont besoin de lumière",
        language=Language.FR,
        kind=ItemKind.FACT,
    )
    item_id = engine().teach("gi_fr", [claim])[0].item_id
    reloaded = engine().item(item_id)
    assert reloaded.claim == "plantes ont besoin de lumière"
    assert reloaded.card.stability is not None
    got = engine().recall("gi_fr", "la lumiere", rng=make_rng(1))
    assert [r.item.id for r in got] == [item_id]
