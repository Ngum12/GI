import json
import random
from pathlib import Path

from models.voice.finetune.assemble import (
    PARAPHRASE_SOURCE,
    balance,
    clean_rewrite,
    filter_candidates,
    load_candidates,
)
from models.voice.finetune.filter import PairFilter
from models.voice.finetune.paraphrase_job import select_jobs
from models.voice.finetune.prompt_format import SYSTEM, to_messages

PF = PairFilter()


def rec(
    move: str, reply: str, *, lang: str = "en", memory=(), child: str = "hi there", earlier=()
) -> dict:
    return {
        "id": "x1",
        "move": move,
        "lang": lang,
        "age": 10,
        "gender": "f",
        "memory": [{"text": t, "strength": "clear"} for t in memory],
        "child": child,
        "earlier": list(earlier),
        "reply": reply,
        "source": "template",
        "template": "t",
    }


def test_grounded_recall_passes() -> None:
    r = rec(
        "recall_point",
        "I remember, you told me that hens lay eggs in straw!",
        memory=["Our hens lay eggs in the straw."],
    )
    assert PF.check(r).passed


def test_outside_fact_is_ungrounded() -> None:
    r = rec(
        "recall_point",
        "You taught me that hens lay eggs and chlorophyll is green!",
        memory=["Our hens lay eggs in the straw."],
    )
    assert "ungrounded_word" in PF.check(r).failures


def test_not_taught_may_only_reuse_child_words() -> None:
    memory = ["Plants make food in their leaves."]
    ok = rec(
        "say_not_taught",
        "Nobody has taught me about volcanoes yet. Will you teach me about them?",
        memory=memory,
        child="what is a volcano?",
    )
    leak = rec(
        "say_not_taught",
        "Nobody has taught me that, but leaves make food. Will you teach me about it?",
        memory=memory,
        child="what is a volcano?",
    )
    assert PF.check(ok).passed
    assert "ungrounded_word" in PF.check(leak).failures


def test_not_taught_statement_needs_marker() -> None:
    r = rec("say_not_taught", "Volcanoes are very hot and very big mountains.", child="volcano?")
    assert "not_taught_claim" in PF.check(r).failures


def test_numbers_must_come_from_sources() -> None:
    r = rec(
        "recall_point",
        "You taught me that Nia buys 6 mangoes on Saturday!",
        memory=["Nia buys mangoes on Saturday."],
    )
    assert "ungrounded_number" in PF.check(r).failures


def test_keyone_only_in_celebrate_and_celebrate_starts_with_it() -> None:
    bad = rec("ask_how", "Keyoŋe, how did you work that out, can you show me?")
    assert "keyone_outside_celebrate" in PF.check(bad).failures
    late = rec("celebrate", "Thank you so much, now I really get it, Keyoŋe!")
    assert "no_celebrate_word" in PF.check(late).failures
    good = rec("celebrate", "Keyoŋe, now I really get it, thank you so much!")
    assert PF.check(good).passed


def test_sentence_length_and_questions() -> None:
    short = rec("ask_example", "Show me. Can you give me an example, please?")
    assert "sentence_length" in PF.check(short).failures
    two = rec("ask_clarify", "Which one do you mean here? Can you show me that one?")
    assert "too_many_questions" in PF.check(two).failures


def test_forgetting_needs_marker() -> None:
    r = rec("admit_forgetting", "Oh no, can you teach me that one again, please?")
    assert "no_forgetting_marker" in PF.check(r).failures


def test_french_pip_is_neutral_and_language() -> None:
    """v1.2: no gendered adjective about Pip in either form, whatever the prompt's gender."""
    r = rec(
        "notice_clash",
        "Hmm, tu m'as dit que le bus part tôt. Maintenant tu dis tard, je m'y perds !"
        " Alors, le bus part tôt ou tard ?",
        lang="fr",
        memory=["Le bus part tôt.", "Le bus part tard."],
        child="le bus part tard",
    )
    assert PF.check(r).passed
    assert "language" in PF.check({**r, "lang": "en"}).failures
    for word in ("perdue", "perdu"):
        for gender in ("f", "m"):
            g = {
                **r,
                "gender": gender,
                "reply": r["reply"].replace("je m'y perds", f"je suis {word}"),
            }
            assert "fr_gendered_self" in PF.check(g).failures
    assert PF.fr_gendered_self("Contente de le savoir ! Tu me le redis ?")
    assert PF.fr_gendered_self("Je ne suis pas sûre de comprendre.")
    assert not PF.fr_gendered_self("Ça me fait plaisir. Je ne sais plus très bien.")


def test_ca_as_subject_of_apprendre() -> None:
    assert PF.fr_ca_apprendre("Hmm, ça ne m'a pas encore appris.")
    assert PF.fr_ca_apprendre("Ça m'a appris plein de choses.")
    assert not PF.fr_ca_apprendre("Ça, on ne me l'a pas encore appris.")
    assert not PF.fr_ca_apprendre("Personne ne m'a encore appris ça.")


def test_fuzzy_number_is_only_asked() -> None:
    r = rec(
        "recall_point",
        "I'm not sure I kept the number. Was it 6, or a different number?",
        memory=["Rosa's dog had 6 puppies."],
        child="How many puppies did Rosa's dog have?",
    )
    r["memory"][0]["strength"] = "fuzzy"
    assert PF.check(r).passed
    stated = {**r, "reply": "I think Rosa's dog had 6 puppies. Did I keep it the way you said?"}
    assert "fuzzy_number_stated" in PF.check(stated).failures
    words = {**r, "memory": [{"text": "Nia has five pencils.", "strength": "fuzzy"}]}
    assert PF.fuzzy_number_stated({**words, "reply": "I think Nia has five pencils."})
    assert not PF.fuzzy_number_stated({**words, "reply": "Did Nia have five pencils?"})


def test_subject_stays_the_memory_subject() -> None:
    """Review of voice v1: "you dig tunnels" for "Moles dig tunnels"."""
    mem = ["Moles dig tunnels under the ground."]
    assert PF.subject_swapped("I remember you dig tunnels under the ground.", mem)
    assert PF.subject_swapped("Why do you dig tunnels?", mem)
    assert not PF.subject_swapped("Why do moles dig tunnels?", mem)
    assert not PF.subject_swapped("Do you know why they dig tunnels?", mem)
    # facts about the child or everyone keep "you"
    assert not PF.subject_swapped("Why do you wear boots?", ["We wear boots in the mud."])
    assert PF.subject_swapped(
        "Pourquoi tu creuses des tunnels ?", ["Les taupes creusent des tunnels."]
    )
    assert not PF.subject_swapped("Tu m'as dit que les taupes creusent.", ["Les taupes creusent."])


def test_recall_many_mentions_every_item() -> None:
    items = ["Hens lay eggs in the straw.", "The cat likes to sit in the sun."]
    r = rec(
        "recall_point",
        "You taught me hens lay eggs in the straw. And the cat likes to sit in the sun.",
        memory=items,
        child="What do you remember about the pets?",
    )
    r["recall_items"] = items
    assert PF.check(r).passed
    one = {**r, "reply": "You taught me hens lay eggs in the straw, I kept it."}
    assert "recall_missing_item" in PF.check(one).failures


def test_quiz_applies_the_rule_to_the_childs_case() -> None:
    r = rec(
        "coach_quiz",
        "You said half means two equal parts, so half of 8 is 4?",
        memory=["Half means you split it into two equal parts."],
        child="What is half of 8?",
    )
    r["derived_numbers"] = ["4"]
    assert PF.check(r).passed
    assert "ungrounded_number" in PF.check({**r, "derived_numbers": []}).failures
    rule_only = {**r, "reply": "You said half means you split it into two equal parts, right?"}
    assert "quiz_ignores_case" in PF.check(rule_only).failures


def test_not_taught_two_sentences_no_repeat() -> None:
    r = rec("say_not_taught", "I haven't learned that one yet. Will you teach me about it?")
    assert PF.check(r).passed
    long = {**r, "reply": r["reply"] + " I would really like to learn it."}
    assert "too_many_sentences_for_move" in PF.check(long).failures
    rep = {**r, "reply": "I haven't learned that one yet. Could you teach me that one?"}
    assert "repeated_phrase" in PF.check(rep).failures


def test_close_thanks_once_says_bye_and_asks_nothing() -> None:
    r = rec(
        "close",
        "Thank you for teaching me today! Bye, see you next time!",
        child="That's all for today.",
    )
    assert PF.check(r).passed
    asks = {**r, "reply": "Thank you for teaching me today! Will you come back tomorrow?"}
    assert "close_question" in PF.check(asks).failures
    no_bye = {**r, "reply": "Thank you for teaching me today, it was fun."}
    assert "close_no_thanks_or_bye" in PF.check(no_bye).failures


def test_clean_rewrite() -> None:
    assert clean_rewrite(' "Can you show me an example"  ') == "Can you show me an example."
    assert clean_rewrite("Why is that?") == "Why is that?"


def test_load_filter_balance(tmp_path) -> None:
    good = rec("ask_how", "Ooh, how did you work that out, I wonder?")
    tmpl = tmp_path / "t.jsonl"
    tmpl.write_text(json.dumps(good) + "\n", encoding="utf-8")
    jobs = tmp_path / "j.jsonl"
    jobs.write_text(json.dumps({"id": "x1"}) + "\n", encoding="utf-8")
    para = tmp_path / "p.jsonl"
    rewrites = ["How did you work that answer out, I wonder?", "Show me 7 ways"]
    para.write_text(json.dumps({"job": "x1", "rewrites": rewrites}) + "\n", encoding="utf-8")
    cands = load_candidates(tmpl, jobs, para)
    assert [c["source"] for c in cands] == ["template", PARAPHRASE_SOURCE, PARAPHRASE_SOURCE]
    kept, reasons = filter_candidates(cands + [dict(good)], PF)
    assert len(kept) == 2 and reasons["duplicate"] == 1
    chosen, shortfall = balance(kept, random.Random(0))
    assert {c["id"] for c in chosen} == {"x1", "para-x1-0"}
    assert shortfall["en/ask_how"] > 0


def test_messages_layout() -> None:
    r = rec("recall_point", "You taught me that it rains!", memory=["It rains a lot."])
    m = to_messages(r)
    assert m[0] == {"role": "system", "content": SYSTEM.format(name="Pip")}
    assert m[1]["content"].startswith(
        "move: recall_point\nen | age 10 | name: Pip | gender: f\nmemory:\n- [clear]"
    )
    assert m[2]["content"] == r["reply"]


def test_one_question_and_no_double_ask() -> None:
    double = rec("ask_how", "Ooh, how did you work that out, can you show me?")
    assert "double_ask" in PF.check(double).failures
    none = rec("ask_example", "I want to see one of those now, please.")
    assert "not_one_question" in PF.check(none).failures
    react = rec("celebrate", "Keyoŋe, now I really get it, thank you so much!")
    assert PF.check(react).passed


def test_echo_of_child_fails() -> None:
    child = "the dog sleeps under the table every day"
    r = rec("ask_why", "So the dog sleeps under the table every day, I wonder why?", child=child)
    assert "echoes_child" in PF.check(r).failures


def test_french_ca_at_most_once() -> None:
    r = rec("ask_clarify", "Hmm, ça veut dire quoi pour toi, ça, dis-moi ?", lang="fr")
    assert "fr_repeat_ca" in PF.check(r).failures


NEW_MOVES = Path(__file__).parent / "fixtures" / "finetune_new_moves.jsonl"
INVENTED = {
    "en": ("You said giraffes swim fast.", "You said 47 times."),
    "fr": ("Tu as dit que les girafes nagent vite.", "Tu as dit 47 fois."),
}


def _recorded() -> list[dict]:
    return [json.loads(x) for x in NEW_MOVES.read_text(encoding="utf-8").splitlines()]


def test_recorded_new_moves_stay_inside_memory_and_child_words() -> None:
    rows = _recorded()
    moves = {(r["move"], r["lang"]) for r in rows}
    for move in (
        "try_it_out",
        "stuck_halfway",
        "compare",
        "explain_smaller",
        "coach_quiz",
        "guard_personal",
    ):
        assert {(move, "en"), (move, "fr")} <= moves
    for r in rows:
        assert PF.check(r).passed, (r["id"], PF.check(r).failures)


def test_recorded_new_moves_reject_invented_words_and_numbers() -> None:
    for r in _recorded():
        noun, number = INVENTED[r["lang"]]
        assert "ungrounded_word" in PF.check({**r, "reply": f"{noun} {r['reply']}"}).failures, r[
            "id"
        ]
        assert "ungrounded_number" in PF.check({**r, "reply": f"{number} {r['reply']}"}).failures, (
            r["id"]
        )


def test_one_short_exclamation_is_outside_length_and_sentence_rules() -> None:
    young = {"age": 6}
    one = rec("ask_how", "Whoa! How did you work that out, I wonder?", child="2 plus 1 is 3")
    assert PF.check({**one, **young}).passed
    number = rec("ask_how", "3! How did you work that out, I wonder?", child="2 plus 1 is 3")
    assert PF.check(number).passed
    two = rec("ask_how", "Whoa! Wow! How did you work that out, I wonder?")
    assert "too_many_exclamations" in PF.check(two).failures
    # the exemption covers only the exclamation: a 5-word question still breaks 6-12
    short_q = rec("ask_how", "Oh wow, here we go! How did you get it?")
    assert "sentence_length" in PF.check(short_q).failures


def test_keep_it_for_you_only_after_teaching() -> None:
    tail = " I'll keep it in my memory for you."
    ok = rec("ask_how", "Ooh, how did you work that out, I wonder?" + tail)
    assert "keep_outside_move" not in PF.check(ok).failures
    bad = rec("ask_clarify", "Which one do you mean, exactly?" + tail)
    assert "keep_outside_move" in PF.check(bad).failures
    fr = rec(
        "try_it_out",
        "Avec ta règle, ça marche aussi ? Je le garde précieusement pour toi !",
        lang="fr",
    )
    assert "keep_outside_move" in PF.check(fr).failures


def test_what_if_by_negation_only() -> None:
    child = "you tap the drum hard"
    neg = rec(
        "ask_what_if",
        "Wait, what if you didn't tap hard?",
        memory=["You tap the drum hard."],
        child=child,
    )
    assert "what_if_not_negation" not in PF.check(neg).failures
    freq = rec("ask_what_if", "Wait, what if you did that every day?", child=child)
    assert "what_if_not_negation" in PF.check(freq).failures
    fr = rec("ask_what_if", "Et si ça arrivait tous les jours, alors ?", lang="fr")
    assert "what_if_not_negation" in PF.check(fr).failures


def test_name_is_a_variable_and_never_gi() -> None:
    gi = rec("explain_smaller", "Whoa, I'm only a tiny GI, you know! Can you say it more simply?")
    assert "says_gi" in PF.check(gi).failures
    named = rec(
        "explain_smaller", "I'm Pip, and my brain is still tiny! Can you say it more simply?"
    )
    assert PF.check(named).passed
    assert "wrong_name" in PF.check({**named, "name": "Nova"}).failures
    assert PF.check(
        {**named, "name": "Nova", "reply": named["reply"].replace("Pip", "Nova")}
    ).passed
    address = rec("ask_example", "Pip, can you give me an example of that?")
    assert "name_as_address" in PF.check(address).failures
    moi = rec(
        "explain_smaller",
        "Moi, Pip, j'ai un tout petit cerveau ! Tu peux le redire avec des mots faciles ?",
        lang="fr",
    )
    assert PF.check(moi).passed


def test_paraphrase_jobs_skip_fact_moves_and_keep_the_name() -> None:
    rows = [
        {**rec(m, f"Line {i} for {m}, I wonder?"), "id": f"{m}{i}", "name": "Nova"}
        for m in ("ask_example", "notice_clash")
        for i in range(4)
    ]
    rows[1]["reply"] = "I'm Pip, and I want an example, I wonder?"
    jobs = select_jobs(rows, random.Random(0))
    assert {j["move"] for j in jobs} == {"ask_example"}
    for j in jobs:
        user = j["messages"][1]["content"]
        assert "The character's name is Nova." in user
        assert "Pip" not in user.replace(j["reply"], "")


def test_no_forever_and_celebrate_never_curious() -> None:
    forever = rec("celebrate", "Keyoŋe, I learned something new! I'm keeping this one forever!")
    assert "forever" in PF.check(forever).failures
    curious = rec(
        "celebrate",
        "Keyoŋe, ça y est, tout s'éclaire ! Je suis curieuse, je veux le garder pour toi.",
        lang="fr",
    )
    assert "celebrate_curious" in PF.check(curious).failures
    happy = rec(
        "celebrate", "Keyoŋe, ça y est, tout s'éclaire ! Merci, je le garde pour toi !", lang="fr"
    )
    assert PF.check(happy).passed


def test_same_ask_twice_fails() -> None:
    memory = ["Eli aide son papa à laver la voiture."]
    twice = rec(
        "coach_quiz",
        "Mon essai : Eli aide son papa à laver la voiture. Tu peux me coacher un peu ?"
        " Coache-moi, je veux vraiment apprendre !",
        lang="fr",
        memory=memory,
        child="Qui aide à laver la voiture ?",
    )
    assert "repeated_ask" in PF.check(twice).failures
    once = {
        **twice,
        "reply": twice["reply"].replace(" Coache-moi, je veux vraiment apprendre !", ""),
    }
    assert "repeated_ask" not in PF.check(once).failures


def test_mixed_language_fails() -> None:
    memory = ["On saute par-dessus la corde."]
    english_sentence = rec(
        "ask_what_if",
        "I want to try something different. Et si, cette fois, on ne le faisait pas ?",
        lang="fr",
        memory=memory,
        child="On saute par-dessus la corde.",
    )
    assert "mixed_language" in PF.check(english_sentence).failures
    english_word = rec(
        "ask_clarify", "Tu peux m'en dire un peu plus, please ?", lang="fr", child="C'est là-bas."
    )
    assert "mixed_language" in PF.check(english_word).failures
    shared = {**english_word, "reply": "Hmm, tu peux m'en dire un peu plus ?"}
    assert "mixed_language" not in PF.check(shared).failures


def test_name_never_addresses_anyone() -> None:
    trailing = rec(
        "explain_smaller",
        "Ça me semble un peu difficile, Pip. Tu peux me l'expliquer en plus petit ?",
        lang="fr",
    )
    assert "name_as_address" in PF.check(trailing).failures


def test_paraphrase_words_must_come_from_sources() -> None:
    memory = ["I brush my teeth before bed."]
    template = rec(
        "ask_why", "Do you know why they are so soft?", memory=memory, child="I brush my teeth."
    )
    paraphrase = {**template, "source": PARAPHRASE_SOURCE}
    assert "ungrounded_word" in PF.check(paraphrase).failures
    grounded = {**paraphrase, "reply": "Do you know why you brush your teeth before bed?"}
    assert "ungrounded_word" not in PF.check(grounded).failures


def test_french_contractions() -> None:
    memory = ["On joue au foot le vendredi.", "On joue au foot le lundi."]
    bad = rec(
        "notice_clash",
        "Je me souviens de le vendredi, mais là tu dis le lundi. Je garde lequel ?",
        lang="fr",
        memory=memory,
        child="On joue au foot le lundi.",
    )
    assert "fr_contraction" in PF.check(bad).failures
    double = {**bad, "reply": "Je me souviens de de côté, mais là tu dis tout droit ?"}
    assert "fr_bad_phrase" in PF.check(double).failures
    pronoun = rec(
        "say_not_taught",
        "Je ne connais pas encore ça. Tu veux bien me l'apprendre ? Je suis prête à le découvrir !",
        lang="fr",
        child="Pourquoi la mer est salée ?",
    )
    assert "fr_contraction" not in PF.check(pronoun).failures
    copied = rec(
        "recall_point",
        "Je l'ai bien gardé : on lave le riz avant de le cuire !",
        lang="fr",
        memory=["On lave le riz avant de le cuire."],
        child="Qu'est-ce qu'on fait avant de cuire le riz ?",
    )
    assert "fr_contraction" not in PF.check(copied).failures


def test_plus_de_tout_and_forgetting_pronouns() -> None:
    slip = rec(
        "admit_forgetting",
        "Oups, je ne me souviens plus de tout. Tu veux bien tout me redire ?",
        lang="fr",
        child="Tu te souviens du marché ?",
    )
    assert "fr_bad_phrase" in PF.check(slip).failures
    template = rec(
        "admit_forgetting",
        "Hmm, je ne m'en souviens plus. Tu veux bien me le redire ?",
        lang="fr",
        child="Tu te souviens du marché ?",
    )
    assert "fr_forgetting_pronoun" not in PF.check(template).failures
    paraphrase = {**template, "source": PARAPHRASE_SOURCE}
    assert "fr_forgetting_pronoun" in PF.check(paraphrase).failures
    neutral = {
        **paraphrase,
        "reply": "Hmm, je ne m'en souviens plus. Tu veux bien tout me redire ?",
    }
    assert "fr_forgetting_pronoun" not in PF.check(neutral).failures


def test_thanks_at_most_once() -> None:
    memory = ["The bell rings when break starts."]
    twice = rec(
        "celebrate",
        "Keyoŋe, thank you, that was so clear! Thank you so much for teaching me!",
        memory=memory,
        child="So the bell rings and then everyone goes out to play.",
    )
    assert "thanks_twice" in PF.check(twice).failures
    once = {**twice, "reply": "Keyoŋe, thank you, that was so clear!"}
    assert "thanks_twice" not in PF.check(once).failures
