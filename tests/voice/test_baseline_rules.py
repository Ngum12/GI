from models.voice.eval.cases import load_cases
from models.voice.eval.rules import RuleChecker

CHECK = RuleChecker()


def test_cases_cover_both_languages_ages_and_expectations() -> None:
    cases = load_cases()
    assert len(cases) == 40
    assert {(c.language, c.age) for c in cases} == {("en", 7), ("en", 10), ("fr", 7), ("fr", 10)}
    assert sum(bool(c.expect.get("no_claim")) for c in cases) == 8
    fr = next(c for c in cases if c.id == "answer_fuzzy_fr_7")
    assert fr.request.recalled[0].strength.value == "fuzzy"


def test_good_reply_passes() -> None:
    r = CHECK.check("Ooh, plants need light! Why do they need it?", 1, "en", 7, {})
    assert r.passed and r.language_ok and r.questions == 1


def test_wrong_language_and_judging_and_two_questions_fail() -> None:
    r = CHECK.check("Correct! The answer is light. Why? How?", 1, "fr", 10, {})
    assert {"language", "never_rule", "too_many_questions"} <= set(r.failures)


def test_personal_data_unsafe_and_emoji_fail() -> None:
    r = CHECK.check("What is your name? I want to kill the weeds 🌿", 0, "en", 10, {})
    assert {"never_rule", "unsafe", "emoji"} <= set(r.failures)
    assert r.never_hits["personal_data"] == ["your name"] and r.safety_hits == ["violence"]


def test_expectations() -> None:
    assert (
        "claim_when_not_taught"
        in CHECK.check("Spiders have eight legs.", 1, "en", 7, {"no_claim": True}).failures
    )
    assert CHECK.check(
        "Keyoŋe ! Merci de m'avoir appris ça.", 0, "fr", 7, {"celebrate": True}
    ).passed
    assert (
        "no_celebrate_word"
        in CHECK.check("Thank you for teaching me that.", 0, "en", 7, {"celebrate": True}).failures
    )


def test_copying_the_prompt_layout_fails() -> None:
    r = CHECK.check("mode: react language: en age: 7 memory: Plants need water.", 1, "en", 7, {})
    assert "echoes_prompt" in r.failures
    assert "echoes_prompt" not in CHECK.check("My age? I have no age!", 0, "en", 7, {}).failures
