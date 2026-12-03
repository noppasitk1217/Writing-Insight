"""Regression checks for corrections that read differently when combined."""

from src.formatting import apply_matched_corrections, build_errors_dataframe
from src.location_matcher import resolve_errors
from src.mechanical_checker import detect_mechanical_errors, merge_resolved_errors


def edit(original, correction, sentence=1, left="", right=""):
    return dict(paragraph=1, sentence=sentence, occurrence=1, original=original,
                correction=correction, operation="replace" if original else "insert",
                anchor_left=left, anchor_right=right, error_type="Grammar", explanation="")


def report(text, proposed):
    rows = merge_resolved_errors(resolve_errors(text, proposed), detect_mechanical_errors(text))
    return build_errors_dataframe(rows), apply_matched_corrections(text, rows)


def test_age_endings_are_not_reported_twice_even_with_invalid_anchors():
    feedback, revised = report("I 16 year old. He 12.", [
        edit("", "am", left="I", right="16"), edit("year", "years"),
        edit("", "old", left="years", right="."),
        edit("", "is", 2, "He", "12"), edit("", "years old", 2, "12", "."),
    ])
    assert revised == "I am 16 years old. He is 12."
    assert list(feedback["Correction"]) == ["am", "years", "is"]


def test_initial_article_does_not_create_capitalized_common_noun():
    feedback, revised = report("Food is yummy.", [edit("", "The", right="Food")])
    assert revised == "Food is yummy."
    assert list(feedback["Status"]) == ["Review capitalization"]
    _, revised = report("Bus arrived.", [edit("Bus", "The bus")])
    assert revised == "The bus arrived."


def test_competing_edits_are_withheld_but_independent_edit_survives():
    feedback, revised = report("She go home. We happy.", [
        edit("go", "goes"), edit("go home", "went home"), edit("", "are", 2, "We", "happy"),
    ])
    assert revised == "She go home. We are happy."
    assert list(feedback["Status"]) == ["Review overlapping edits"] * 2 + ["Location verified"]


def test_wrong_sentence_index_does_not_guess_between_repeated_words():
    feedback, revised = report("They run. I run.", [edit("run", "runs", 3)])
    assert revised == "They run. I run."
    assert list(feedback["Status"]) == ["Needs verification"]


def test_missed_linking_verb_is_flagged_without_guessing_narrative_tense():
    text = "He naughty. They quite nervous. She is happy. Are you hungry?"
    table, revised = report(text, [])
    assert list(table["Correction"]) == ["He is naughty", "They are quite nervous"]
    assert set(table["Status"]) == {"Check intended tense"}
    assert revised == text
    table, revised = report("He naughty.", [edit("", "was", left="He", right="naughty")])
    assert len(table) == 1
    assert revised == "He was naughty."


def test_punctuation_repairs_preserve_comma_and_interword_space():
    text = "We bought apples , bread. I called the staff , and they answered."
    comma = edit(" ,", "")
    comma["operation"] = "delete"
    space = edit(" ", "", 2)
    space["operation"] = "delete"
    table, revised = report(text, [comma, space])
    assert revised == "We bought apples, bread. I called the staff, and they answered."
    assert "Review punctuation removal" in set(table["Status"])


def test_connector_rewrite_requires_writer_review():
    text = "Working from home always improves teamwork."
    correction = edit("always", "rarely")
    correction["error_type"] = "Connector"
    table, revised = report(text, [correction])
    assert revised == text
    assert table.iloc[0]["Status"] == "Review intended meaning"
