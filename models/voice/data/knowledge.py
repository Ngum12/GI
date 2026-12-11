"""Knowledge-poor filter: drop passages that state facts our content packs teach.

The block lexicon is built from the packs themselves (every en/fr string: labels, descriptions,
answers, misconceptions, probes), so this module holds no subject knowledge. A topic term is a
pack word that is neither a common child word (locale vocabulary) nor a stopword. A sentence
states a pack fact when it holds at least `min_terms` distinct topic terms of the same pack.
Using packs here only removes knowledge from the voice; pack text never becomes a training target.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from models.voice.data.text import Stemmer, sentences, strip_accents, words


def _lang_strings(node, lang: str):
    """Every string under a `lang` key anywhere in a pack."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == lang and isinstance(v, str):
                yield v
            elif k == lang and isinstance(v, list):
                yield from (x for x in v if isinstance(x, str))
            else:
                yield from _lang_strings(v, lang)
    elif isinstance(node, list):
        for x in node:
            yield from _lang_strings(x, lang)


@dataclass
class Verdict:
    keep: bool
    reason: str = ""
    pack: str = ""
    sentence: str = ""
    terms: list[str] = field(default_factory=list)


class KnowledgeFilter:
    def __init__(
        self,
        packs_dir: Path,
        vocabulary: dict[str, Path],
        stopwords: Path,
        arithmetic: Path,
        min_terms: int,
        min_term_len: int,
    ):
        stop = yaml.safe_load(stopwords.read_text(encoding="utf-8"))
        arith = yaml.safe_load(arithmetic.read_text(encoding="utf-8"))
        self.min_terms = min_terms
        self.stemmers: dict[str, Stemmer] = {}
        self.common: dict[str, set[str]] = {}
        self.arith: dict[str, list[re.Pattern]] = {}
        self.terms: dict[str, dict[str, set[str]]] = {}  # lang -> pack id -> topic term bases
        packs = {
            p.parent.name: yaml.safe_load(p.read_text(encoding="utf-8"))
            for p in sorted(packs_dir.glob("*/pack.yaml"))
        }
        for lang, vpath in vocabulary.items():
            voc = yaml.safe_load(vpath.read_text(encoding="utf-8"))
            stem = Stemmer(voc.get("endings", []))
            self.stemmers[lang] = stem
            common = {strip_accents(str(w).casefold()) for w in voc["words"]}
            common |= {strip_accents(str(w).casefold()) for w in stop.get(lang, [])}
            self.common[lang] = common
            self.arith[lang] = [
                re.compile(p, re.IGNORECASE) for p in arith.get("all", []) + arith.get(lang, [])
            ]
            self.terms[lang] = {}
            for pid, pack in packs.items():
                bases = set()
                for s in _lang_strings(pack, lang):
                    for w in words(s):
                        if len(w) >= min_term_len and not self._is_common(w, lang):
                            bases.add(stem.base(w))
                self.terms[lang][pid] = bases

    def _is_common(self, w: str, lang: str) -> bool:
        return bool(self.stemmers[lang].variants(w) & self.common[lang])

    def check(self, text: str, lang: str) -> Verdict:
        flat = strip_accents(text.casefold())
        for pat in self.arith[lang]:
            m = pat.search(flat)
            if m:
                return Verdict(False, "arithmetic", sentence=m.group(0))
        stem = self.stemmers[lang]
        for sent in sentences(text):
            bases = {stem.base(w) for w in words(sent) if not self._is_common(w, lang)}
            for pid, terms in self.terms[lang].items():
                hit = sorted(bases & terms)
                if len(hit) >= self.min_terms:
                    return Verdict(False, "pack_fact", pack=pid, sentence=sent, terms=hit)
        return Verdict(True)
