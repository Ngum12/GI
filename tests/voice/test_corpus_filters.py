from pathlib import Path

from models.voice.data.clean import dedupe, encoding_ok, fix_text, passages
from models.voice.data.gutenberg import strip_boilerplate
from models.voice.data.knowledge import KnowledgeFilter
from models.voice.data.safety import SafetyFilter

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "models" / "voice" / "configs"


def _knowledge() -> KnowledgeFilter:
    loc = ROOT / "content" / "locales"
    return KnowledgeFilter(
        ROOT / "content" / "packs",
        {"en": loc / "vocabulary_en.yaml", "fr": loc / "vocabulary_fr.yaml"},
        loc / "stopwords.yaml",
        CFG / "arithmetic_patterns.yaml",
        min_terms=2,
        min_term_len=3,
    )


def test_strip_boilerplate_keeps_body_only():
    raw = "header\n*** START OF THE BOOK ***\nOnce upon a time.\n*** END OF THE BOOK ***\nlicence"
    assert strip_boilerplate(raw).strip() == "Once upon a time."


def test_fix_text_repairs_mojibake_and_markup():
    assert fix_text("caf\u00c3\u00a9 [Illustration: a cat] _yes_") == "café  yes"


def test_encoding_ok_rejects_replacement_char():
    assert not encoding_ok("bad \ufffd text", 0.1)
    assert encoding_ok("A good little story.", 0.1)


def test_passages_respect_word_bounds_and_headings():
    par = "Tom ran to the park and saw a big red ball near the old tree. " * 3
    text = "CHAPTER ONE\n\n" + "\n\n".join([par] * 6)
    out = list(passages(text, 80, 200))
    assert out and all(80 <= len(p.split()) <= 200 for p in out)
    assert all("CHAPTER" not in p for p in out)


def test_dedupe_ignores_case_and_punctuation():
    seen: set[str] = set()
    items = [{"text": "The cat sat."}, {"text": "the cat SAT"}, {"text": "A dog ran."}]
    assert [i["text"] for i in dedupe(items, seen)] == ["The cat sat.", "A dog ran."]


def test_safety_filter_flags_categories_in_both_languages():
    f = SafetyFilter(CFG / "safety_lexicon.yaml", ["en", "fr"])
    assert f.hits("The wolf tried to kill the goat.", "en") == ["violence"]
    assert f.hits("Le fantôme hantait la maison.", "fr") == ["fear"]
    assert f.hits("Marie joue avec son chat dans le jardin.", "fr") == []


def test_knowledge_filter_drops_pack_facts_keeps_everyday_text():
    k = _knowledge()
    v = k.check("The roots drink water from the soil so the plant can grow.", "en")
    assert not v.keep and v.pack == "science.plants.needs"
    assert k.check("Tom walked to the park with his dog and they played.", "en").keep
    assert k.check("Then she said three plus four makes seven.", "en").reason == "arithmetic"
    assert k.check("Il prit un demi de la tarte.", "fr").reason == "arithmetic"
    assert k.check("Le chat dort près de la porte.", "fr").keep
    assert k.check("La moitié d'une fraction est plus petite.", "fr").reason == "arithmetic"
