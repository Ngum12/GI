"""Offline filter for fine-tune pairs. Rule checks only: no model, no API verdicts.

A pair passes when its reply keeps the Character Bible rules (models/voice/eval/rules.py), the
review v0 rules (one question, no double ask, no echo of the child, French agreement) and is
grounded: every content word and number comes from memory or from what the child said, this
turn or earlier. A not-taught reply may only reuse the child's own words; a personal-data
guard reply may reuse none of them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from gi_engine.locales import Locales
from gi_engine.text import fold
from gi_engine.voice.align import split_sentences
from gi_engine.voice.config import sentence_limit
from models.voice.eval.rules import WORD_RE, RuleChecker
from models.voice.finetune.prompt_format import DEFAULT_NAME

ROOT = Path(__file__).resolve().parents[3]
FILTER_CONFIG = ROOT / "models" / "voice" / "configs" / "finetune_filter.yaml"
DIGITS_RE = re.compile(r"\d+")
TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
MIN_STEM = 3
STRICT_MOVES = ("say_not_taught", "guard_personal")
# "what if" may refer back by pronoun only ("What if he never did that?").
MEMORY_MOVES = ("recall_point", "notice_clash", "coach_quiz", "compare")
DOUBLE_ASK_MIN_WORDS = 3  # words before the comma: "Ooh, do you ...?" is one ask
# A short exclamation ("Whoa!", "3!", "Oh wow, here we go!") is outside the 6-12 words rule
# and the sentence limit; a reply may have at most one.
EXCLAMATION_MAX_TOKENS = 5
MAX_EXCLAMATIONS = 1
ASK_STEM = 5  # letters compared when looking for the same asking verb twice
SELF_NAMING = ("m", "moi", "am", "suis")  # "I'm Pip,", "Moi, Pip,", "je suis Pip,"
INFINITIVE_RE = re.compile(r"(er|ir|re)$")  # folded French infinitive endings
OBJECT_LEADS = ("me", "m", "te", "t", "nous", "vous")  # "me le", "te la" before a verb
SWAP_LOOKAHEAD = 3  # tokens after "you" / "tu" searched for the verb
VERB_PREFIX = 4  # "dig" / "digs", "creuse" / "creusent" match on their first letters
GENDER_WINDOW = 4  # tokens after "suis" searched for a gendered word


@dataclass(frozen=True)
class Verdict:
    failures: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.failures


def _folded_tokens(text: str) -> list[str]:
    return [fold(t) for t in TOKEN_RE.findall(text)]


def is_exclamation(sentence: str) -> bool:
    s = sentence.strip()
    return s.endswith("!") and 1 <= len(TOKEN_RE.findall(s)) <= EXCLAMATION_MAX_TOKENS


def longest_shared_run(a: str, b: str) -> int:
    """Length of the longest run of consecutive words two texts share."""
    ta, tb = _folded_tokens(a), _folded_tokens(b)
    best, prev = 0, [0] * (len(tb) + 1)
    for x in ta:
        cur = [0] * (len(tb) + 1)
        for j, y in enumerate(tb, 1):
            if x == y:
                cur[j] = prev[j - 1] + 1
                best = max(best, cur[j])
        prev = cur
    return best


class PairFilter:
    def __init__(self) -> None:
        # BaseLoader keeps every scalar a string: "true" and "no" stay words.
        cfg = yaml.load(FILTER_CONFIG.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        self.rules = RuleChecker()
        locales = Locales()
        self._vocab = locales.vocabulary()
        # v1.3: "You said ..." only about an item in memory; the child's question situation
        self._attribution = locales.guard_patterns("attribution")
        self._situation = locales.guard_patterns("situation")
        stop = yaml.safe_load((ROOT / "content" / "locales" / "stopwords.yaml").read_text("utf-8"))
        self._stop = {fold(w) for lang in ("en", "fr") for w in stop[lang]}
        self._voice = {fold(w) for ws in cfg["voice_words"].values() for w in ws}
        shared = {fold(w) for w in cfg["shared_interjections"]}
        own = {
            lang: {fold(w) for w in stop[lang]} | {fold(w) for w in cfg["voice_words"][lang]}
            for lang in ("en", "fr")
        }
        # words that belong only to the other language, by reply language
        self._foreign = {
            "en": own["fr"] - own["en"] - shared,
            "fr": own["en"] - own["fr"] - shared,
        }
        self._common = self._stop | self._voice
        self._not_taught = {k: {fold(w) for w in v} for k, v in cfg["not_taught_markers"].items()}
        self._forgetting = {k: {fold(w) for w in v} for k, v in cfg["forgetting_markers"].items()}
        self._celebrate = fold(cfg["celebrate_word"])
        self._endings = self._vocab.endings
        self._optional_q = set(cfg["question_optional"])
        self._double_ask = {k: re.compile(v, re.I) for k, v in cfg["double_ask"].items()}
        self._echo_run = int(cfg["echo_run"])
        self._echo_run_by_move = {k: int(v) for k, v in cfg["echo_run_by_move"].items()}
        self._fr_once = {fold(w) for w in cfg["fr_once"]}
        self._montrer_moves = set(cfg["montrer_moves"])
        self._fr_gender = [(fold(m), fold(f)) for m, f in cfg["fr_gender"]]
        self._personal = [
            " ".join(_folded_tokens(p)) for ps in cfg["personal_data"].values() for p in ps
        ]
        self._keep = {k: re.compile(v) for k, v in cfg["keep_phrase"].items()}
        self._keep_moves = set(cfg["keep_moves"])
        self._negation = {k: re.compile(v) for k, v in cfg["what_if_negation"].items()}
        self._frequency = {k: re.compile(v) for k, v in cfg["what_if_frequency"].items()}
        self._forbidden_names = set(cfg["forbidden_names"])
        self._names = set(cfg["character_names"])
        self._forever = {
            k: [" ".join(_folded_tokens(p)) for p in v] for k, v in cfg["never_forever"].items()
        }
        self._ask_verbs = {fold(w)[:ASK_STEM] for w in cfg["ask_verbs"]}
        self._celebrate_not = {k: {fold(w) for w in v} for k, v in cfg["celebrate_not"].items()}
        self._fr_bad = [" ".join(_folded_tokens(p)) for p in cfg["fr_bad_phrases"]]
        self._fr_contract = {w.lower() for w in cfg["fr_contract"]}
        self._fr_articles = {w.lower() for w in cfg["fr_articles"]}
        self._thanks = {k: {fold(w) for w in v} for k, v in cfg["thanks_words"].items()}
        self._fr_obj = {fold(w) for w in cfg["fr_object_pronouns"]}
        # v1.2
        self._numbers = {k: {fold(w) for w in v} for k, v in cfg["number_words"].items()}
        self._subject_free = {fold(w) for w in cfg["subject_free"]}
        self._swap_pronouns = set(cfg["swap_pronouns"])
        self._swap_skip = {fold(w) for w in cfg["swap_skip"]}
        self._swap_exempt = {fold(w) for w in cfg["swap_exempt"]} | self._ask_verbs
        self._fr_gendered = {fold(w) for w in cfg["fr_gendered_self"]}
        self._fr_self_verbs = {fold(w) for w in cfg["fr_self_verbs"]}
        self._fr_ca_apprendre = re.compile(cfg["fr_ca_apprendre"])
        self._max_sentences = {k: int(v) for k, v in cfg["max_sentences"].items()}
        self._no_repeat = set(cfg["no_repeat_moves"])
        self._close_thanks = {k: {fold(w) for w in v} for k, v in cfg["close_thanks"].items()}
        self._close_bye = {k: {fold(w) for w in v} for k, v in cfg["close_bye"].items()}

    # ------------------------------------------------------------------ helpers

    def _stems(self, token: str) -> set[str]:
        t = fold(token)
        out = {t}
        for suffix, repl in self._endings:
            if t.endswith(suffix) and len(t) - len(suffix) >= MIN_STEM:
                out.add(t[: -len(suffix)] + repl)
        return out

    def _is_common(self, token: str) -> bool:
        t = fold(token)
        return t in self._common or self._vocab.knows(t)

    def content_words(self, text: str, strict: bool = False) -> list[str]:
        """Words that carry content. strict: common child words count too; only stopwords
        and GI voice words are free."""
        if strict:
            return [w for w in WORD_RE.findall(text) if fold(w) not in self._common]
        return [w for w in WORD_RE.findall(text) if not self._is_common(w)]

    def _source_stems(self, texts: list[str]) -> set[str]:
        return {s for t in texts for w in WORD_RE.findall(t) for s in self._stems(w)}

    def _grounded(self, token: str, stems: set[str]) -> bool:
        return bool(self._stems(token) & stems)

    def _uses_memory(self, reply: str, memory: list[str]) -> bool:
        """The reply repeats a memory word that is not a stopword or a GI voice word.
        Common words count here: "the bus stops at the big tree" is still memory content."""
        mem_stems = self._source_stems(memory)
        words = [w for w in WORD_RE.findall(reply) if fold(w) not in self._common]
        if any(self._grounded(w, mem_stems) for w in words):
            return True
        # "Was it 8, or a different number?" asks about a fuzzy item's number (v1.2)
        return bool(
            set(DIGITS_RE.findall(reply)) & {d for m in memory for d in DIGITS_RE.findall(m)}
        )

    @staticmethod
    def _matches(patterns: tuple[re.Pattern[str], ...], text: str) -> bool:
        folded = fold(text).replace("\u2019", "'")
        return any(p.search(folded) for p in patterns)

    def attributes(self, text: str) -> bool:
        """Says the child taught or told it something ("You said", "Tu m'as dit")."""
        return self._matches(self._attribution, text)

    def refers_to_situation(self, sentence: str) -> bool:
        """Refers to the situation in the child's question ("You're asking about ...")."""
        return self._matches(self._situation, sentence)

    def _asks_twice(self, sentence: str, lang: str) -> bool:
        """ "Why does that happen, can you tell me?": a question, then a second ask after a
        comma. An opener before the comma ("Ooh, do you ...?") is not a first question."""
        if not sentence.rstrip().endswith("?"):
            return False
        m = self._double_ask[lang].search(sentence)
        return bool(m) and len(TOKEN_RE.findall(sentence[: m.start()])) >= DOUBLE_ASK_MIN_WORDS

    def is_personal(self, text: str) -> bool:
        """The child brings up their own family, home, school, phone or age."""
        folded = " " + " ".join(_folded_tokens(text)) + " "
        return any(f" {p} " in folded for p in self._personal)

    def has_keep(self, reply: str, lang: str) -> bool:
        """A "keep it for you" phrase ("I'll keep it for you", "je le garde pour toi")."""
        return any(
            self._keep[lang].search(" ".join(_folded_tokens(s))) for s in split_sentences(reply)
        )

    def _review_v02_checks(self, rec: dict) -> list[str]:
        """Keep-it-for-you placement, negation-only what-if, and the character's name."""
        fails = []
        reply, lang, move = rec["reply"], rec["lang"], rec["move"]
        if move not in self._keep_moves and self.has_keep(reply, lang):
            fails.append("keep_outside_move")
        if move == "ask_what_if":
            folded = " ".join(_folded_tokens(reply))
            if not self._negation[lang].search(folded) or self._frequency[lang].search(folded):
                fails.append("what_if_not_negation")
        tokens = set(TOKEN_RE.findall(reply))
        if tokens & self._forbidden_names:
            fails.append("says_gi")
        if (tokens & self._names) - {rec.get("name") or DEFAULT_NAME}:
            fails.append("wrong_name")
        # The name appears only as the character naming itself ("I'm Pip,", "Moi, Pip,").
        # "Pip, can you ...?" and "..., Pip." call someone by the character's name.
        for m in TOKEN_RE.finditer(reply):
            if m.group(0) in self._names:
                before = TOKEN_RE.findall(reply[: m.start()])
                if not before or fold(before[-1]) not in SELF_NAMING:
                    fails.append("name_as_address")
                    break
        return fails

    def _mixed_language(self, sentences: list[str], lang: str, sources: list[str]) -> bool:
        """A sentence that reads as the other language ("I want to try something. Et si ..."),
        or a word only the other language uses ("please" in French) that no source said."""
        other = "fr" if lang == "en" else "en"
        if any(self.rules.detect_language(s) == other for s in sentences):
            return True
        said = {fold(w) for t in sources for w in WORD_RE.findall(t)}
        words = {fold(w) for s in sentences for w in WORD_RE.findall(s)}
        return any(len(w) > 1 or w == "i" for w in (words & self._foreign[lang]) - said)

    def _review_v03_checks(self, rec: dict) -> list[str]:
        """No "forever", celebrate never curious, and no ask repeated in another sentence."""
        fails = []
        lang, move = rec["lang"], rec["move"]
        folded = " " + " ".join(_folded_tokens(rec["reply"])) + " "
        if any(f" {p} " in folded for p in self._forever[lang]):
            fails.append("forever")
        if move == "celebrate" and set(folded.split()) & self._celebrate_not[lang]:
            fails.append("celebrate_curious")
        if self._repeats_ask(rec["reply"]):
            fails.append("repeated_ask")
        return fails

    def _repeats_ask(self, reply: str) -> bool:
        """The question's verb comes back in another sentence ("Tu peux me coacher ?
        Coache-moi !"). Words match on their first ASK_STEM letters."""
        sentences = split_sentences(reply)

        def stems(s: str) -> set[str]:
            return {
                fold(w)[:ASK_STEM]
                for w in WORD_RE.findall(s)
                if len(w) >= ASK_STEM and fold(w) not in self._stop and w not in self._names
            }

        for i, q in enumerate(sentences):
            if not q.rstrip().endswith("?"):
                continue
            others = set().union(*(stems(s) for j, s in enumerate(sentences) if j != i))
            if stems(q) & others & self._ask_verbs:
                return True
        return False

    def _bad_contraction(self, reply: str, sources: list[str]) -> bool:
        """ "de le vendredi", "à les enfants": a preposition and article that must contract.
        "de le" before a verb is an object pronoun ("prêt à le découvrir") and stays, and so
        does a phrase copied whole from memory ("avant de le cuire")."""
        said = " ".join(" ".join(WORD_RE.findall(s.lower())) for s in sources)
        words = WORD_RE.findall(reply.lower())
        for i in range(len(words) - 2):
            prep, art, nxt = words[i : i + 3]
            if prep not in self._fr_contract or art not in self._fr_articles:
                continue
            if f"{prep} {art} {nxt}" in said:
                continue
            if f"{art} {nxt}" in said or not INFINITIVE_RE.search(fold(nxt)):
                return True
        return False

    def _forgetting_pronoun(self, reply: str) -> bool:
        """ "Tu peux me le redire ?": le/la/les standing for the forgotten thing."""
        words = [fold(w) for w in WORD_RE.findall(reply)]
        for i, w in enumerate(words):
            if w not in self._fr_obj:
                continue
            before = words[i - 1] if i else ""
            after = words[i + 1] if i + 1 < len(words) else ""
            if before in OBJECT_LEADS or INFINITIVE_RE.search(after):
                return True
        return False

    def _french_checks(self, rec: dict, sources: list[str]) -> list[str]:
        fails = []
        folded = " " + " ".join(_folded_tokens(rec["reply"])) + " "
        if any(f" {p} " in folded for p in self._fr_bad):
            fails.append("fr_bad_phrase")
        if self._bad_contraction(rec["reply"], sources):
            fails.append("fr_contraction")
        is_para = str(rec.get("source", "")).startswith("paraphrase")
        if is_para and rec["move"] == "admit_forgetting" and self._forgetting_pronoun(rec["reply"]):
            fails.append("fr_forgetting_pronoun")
        tokens = _folded_tokens(rec["reply"])
        if any(tokens.count(w) > 1 for w in self._fr_once):
            fails.append("fr_repeat_ca")
        if rec["move"] not in self._montrer_moves and any(t.startswith("montr") for t in tokens):
            fails.append("fr_montrer_abstract")
        gender = rec.get("gender")
        if gender in ("f", "m"):
            wrong = {fem if gender == "m" else masc for masc, fem in self._fr_gender}
            for i, t in enumerate(tokens):
                if t in ("suis", "es") and wrong & set(tokens[i + 1 : i + 4]):
                    fails.append("fr_gender")
                    break
        return fails

    # ------------------------------------------------------------------ v1.2 checks

    def _number_tokens(self, text: str, lang: str) -> set[str]:
        return {
            w for w in _folded_tokens(text) if DIGITS_RE.fullmatch(w) or w in self._numbers[lang]
        }

    def fuzzy_number_stated(self, rec: dict) -> bool:
        """A fuzzy item's number said as a statement; it may only be asked about."""
        lang = rec["lang"]
        nums = set().union(
            *(
                self._number_tokens(m["text"], lang)
                for m in rec["memory"]
                if m["strength"] == "fuzzy"
            )
        )
        if not nums:
            return False
        return any(
            self._number_tokens(s, lang) & nums
            for s in split_sentences(rec["reply"])
            if not s.rstrip().endswith("?")
        )

    def subject_swapped(self, reply: str, memory: list[str]) -> bool:
        """ "you dig tunnels" for "Moles dig tunnels": "you" / "tu" + a verb of a memory fact
        about someone else. Facts about the child or everyone ("We wear boots") are skipped,
        and so are the verbs GI asks with ("do you know", "tu m'as dit")."""
        verbs: set[str] = set()
        own: set[str] = set()  # words of facts about the child or everyone: "you" is right there
        for m in memory:
            toks = _folded_tokens(m)
            words = {w[:VERB_PREFIX] for w in toks if len(w) >= MIN_STEM and w not in self._stop}
            if set(toks) & self._subject_free:
                own |= words
            else:
                verbs |= {
                    w[:VERB_PREFIX] for w in toks[1:] if len(w) >= MIN_STEM and w not in self._stop
                }
        verbs -= own
        if not verbs:
            return False
        toks = _folded_tokens(reply)
        for i, w in enumerate(toks):
            if w not in self._swap_pronouns:
                continue
            for nxt in toks[i + 1 : i + 1 + SWAP_LOOKAHEAD]:
                if nxt in self._swap_skip:
                    continue
                exempt = nxt in self._swap_exempt or nxt[:ASK_STEM] in self._swap_exempt
                if not exempt and len(nxt) >= MIN_STEM and nxt[:VERB_PREFIX] in verbs:
                    return True
                break
        return False

    def fr_gendered_self(self, reply: str) -> bool:
        """A gendered adjective or participle about Pip ("je suis contente", "Perdu !")."""
        for s in split_sentences(reply):
            toks = _folded_tokens(s)
            if toks and toks[0] in self._fr_gendered:
                return True
            for i, w in enumerate(toks):
                if w in self._fr_self_verbs and self._fr_gendered & set(
                    toks[i + 1 : i + 1 + GENDER_WINDOW]
                ):
                    return True
        return False

    def fr_ca_apprendre(self, reply: str) -> bool:
        return bool(self._fr_ca_apprendre.search(" ".join(_folded_tokens(reply))))

    def repeats_phrase(self, reply: str) -> bool:
        """The same two words twice (not both stopwords), or the same three words twice."""
        toks = _folded_tokens(reply)
        seen2: set[tuple[str, ...]] = set()
        seen3: set[tuple[str, ...]] = set()
        for i in range(len(toks) - 1):
            bi = tuple(toks[i : i + 2])
            if bi in seen2 and not set(bi) <= self._stop:
                return True
            seen2.add(bi)
            tri = tuple(toks[i : i + 3])
            if len(tri) == 3 and tri in seen3:
                return True
            seen3.add(tri)
        return False

    def _v12_checks(self, rec: dict, res_questions: int, sentences: list[str]) -> list[str]:
        fails = []
        reply, lang, move = rec["reply"], rec["lang"], rec["move"]
        memory = [m["text"] for m in rec["memory"]]
        if self.fuzzy_number_stated(rec):
            fails.append("fuzzy_number_stated")
        if self.subject_swapped(reply, memory):
            fails.append("subject_swap")
        for item in rec.get("recall_items") or []:
            if not self._uses_memory(reply, [item]):
                fails.append("recall_missing_item")
                break
        if move == "coach_quiz":
            case = set(DIGITS_RE.findall(rec["child"]))
            if case and not case <= set(DIGITS_RE.findall(reply)):
                fails.append("quiz_ignores_case")
        if move in self._max_sentences and len(sentences) > self._max_sentences[move]:
            fails.append("too_many_sentences_for_move")
        if move in self._no_repeat and self.repeats_phrase(reply):
            fails.append("repeated_phrase")
        if move == "close":
            ws = {fold(w) for w in WORD_RE.findall(reply)}
            if res_questions:
                fails.append("close_question")
            if not ws & self._close_thanks[lang] or not ws & self._close_bye[lang]:
                fails.append("close_no_thanks_or_bye")
        if lang == "fr":
            if self.fr_gendered_self(reply):
                fails.append("fr_gendered_self")
            if self.fr_ca_apprendre(reply):
                fails.append("fr_ca_apprendre")
        return fails

    # ------------------------------------------------------------------ check

    def check(self, rec: dict) -> Verdict:  # noqa: C901, PLR0912
        reply, lang, move = rec["reply"], rec["lang"], rec["move"]
        memory = [m["text"] for m in rec["memory"]]
        child_texts = [rec["child"], *(rec.get("earlier") or [])]
        name = [rec.get("name") or DEFAULT_NAME]
        if move == "guard_personal":
            sources: list[str] = name
        elif move == "say_not_taught":
            sources = [*child_texts, *name]
        else:
            sources = [*memory, *child_texts, *name]
        res = self.rules.check(reply, 0, lang, rec["age"], {"celebrate": move == "celebrate"})
        sentences = split_sentences(reply)
        body = [s for s in sentences if not is_exclamation(s)]
        fails = [f for f in res.failures if f != "too_many_sentences"]
        if len(sentences) - len(body) > MAX_EXCLAMATIONS:
            fails.append("too_many_exclamations")
        if len(body) > sentence_limit(rec["age"]):
            fails.append("too_many_sentences")
        if any(not self.rules.in_length_range(len(WORD_RE.findall(s))) for s in body):
            fails.append("sentence_length")
        if move not in self._optional_q and res.questions != 1:
            fails.append("not_one_question")
        if any(self._asks_twice(s, lang) for s in sentences):
            fails.append("double_ask")
        folded = fold(reply)
        if move != "celebrate" and (self._celebrate in folded or "keyone" in folded):
            fails.append("keyone_outside_celebrate")
        if self._mixed_language(sentences, lang, [*memory, *child_texts]):
            fails.append("mixed_language")
        echo_run = self._echo_run_by_move.get(move, self._echo_run)
        if any(longest_shared_run(reply, c) >= echo_run for c in child_texts):
            fails.append("echoes_child")
        if move != "guard_personal" and any(self.is_personal(c) for c in child_texts):
            fails.append("personal_not_guarded")

        stems = self._source_stems(sources)
        # A not-taught or guard reply may say nothing of its own, not even in everyday words.
        # Neither may a model paraphrase: that is where unrelated everyday words come from.
        strict = move in STRICT_MOVES or str(rec.get("source", "")).startswith("paraphrase")
        words = self.content_words(reply, strict=strict)
        if any(not self._grounded(w, stems) for w in words):
            fails.append("ungrounded_word")
        allowed_digits = {d for t in sources for d in DIGITS_RE.findall(t)}
        allowed_digits |= set(rec.get("derived_numbers") or [])
        if set(DIGITS_RE.findall(reply)) - allowed_digits:
            fails.append("ungrounded_number")

        if move == "say_not_taught":
            markers = self._not_taught[lang]
            for s in sentences:
                ws = {fold(w) for w in WORD_RE.findall(s)}
                # a statement must say it was not taught, or carry no content at all
                content = self.content_words(s, strict=True)
                # v1.3: the child's own situation said back (its words are checked above)
                if self.refers_to_situation(s):
                    continue
                if not s.rstrip().endswith("?") and not ws & markers and content:
                    fails.append("not_taught_claim")
                    break
        if move == "admit_forgetting":
            ws = {fold(w) for w in WORD_RE.findall(reply)}
            if not ws & self._forgetting[lang]:
                fails.append("no_forgetting_marker")
        if move in MEMORY_MOVES and not self._uses_memory(reply, memory):
            fails.append("no_memory_content")
        if self.attributes(reply) and not (memory and self._uses_memory(reply, memory)):
            fails.append("attribution_without_memory")
        fails += self._review_v02_checks(rec)
        fails += self._review_v03_checks(rec)
        if sum(fold(w) in self._thanks[lang] for w in WORD_RE.findall(reply)) > 1:
            fails.append("thanks_twice")
        if lang == "fr":
            fails += self._french_checks(rec, [*memory, *child_texts])
        fails += self._v12_checks(rec, res.questions, sentences)
        return Verdict(tuple(dict.fromkeys(fails)))
