"""Tests for conservative source location matching and deduplication."""

import json

from src.config import FIXTURES_DIR
from src.location_matcher import resolve_errors


def test_example_response_positions_match_exact_substrings():
    text = json.loads(
        (FIXTURES_DIR / "example_input_general.json").read_text(encoding="utf-8")
    )["student_writing"]
    errors = json.loads(
        (FIXTURES_DIR / "example_response_general.json").read_text(encoding="utf-8")
    )["errors"]

    output = resolve_errors(text, errors)
    assert len(output) == 4
    assert all(e["resolution_status"] == "matched" for e in output)
    assert all(text[e["start"] : e["end"]] == e["original"] for e in output)
    assert [e["error_id"] for e in output] == [1, 2, 3, 4]


def test_repeated_occurrences_in_same_sentence():
    text = "The dog run fast and the cat run fast too."
    records = [
        {
            "paragraph": 1,
            "sentence": 1,
            "occurrence": 2,
            "operation": "replace",
            "original": "run",
            "correction": "runs",
            "error_type": "Grammar",
            "explanation": "Second singular subject takes runs.",
            "anchor_left": "",
            "anchor_right": "",
        },
        {
            "paragraph": 1,
            "sentence": 1,
            "occurrence": 1,
            "operation": "replace",
            "original": "run",
            "correction": "runs",
            "error_type": "Grammar",
            "explanation": "First singular subject takes runs.",
            "anchor_left": "",
            "anchor_right": "",
        },
    ]

    output = resolve_errors(text, records)
    assert len(output) == 2
    assert output[0]["start"] < output[1]["start"]
    assert text[output[0]["start"] : output[0]["end"]] == "run"
    assert text[output[1]["start"] : output[1]["end"]] == "run"
    assert [e["error_id"] for e in output] == [1, 2]


def test_delete_and_insert_operations():
    text = "I I went home. There many reasons."
    records = [
        {
            "paragraph": 1,
            "sentence": 1,
            "occurrence": 1,
            "operation": "delete",
            "original": "I ",
            "correction": "",
            "error_type": "Repetition",
            "explanation": "Remove accidental duplicate pronoun.",
            "anchor_left": "",
            "anchor_right": "",
        },
        {
            "paragraph": 1,
            "sentence": 2,
            "occurrence": 1,
            "operation": "insert",
            "original": "",
            "correction": "are",
            "error_type": "Grammar",
            "explanation": "Insert linking verb 'are'.",
            "anchor_left": "There",
            "anchor_right": "many",
        },
    ]

    output = resolve_errors(text, records)
    assert len(output) == 2
    assert output[0]["resolution_status"] == "matched"
    assert text[output[0]["start"] : output[0]["end"]] == "I "
    assert output[1]["resolution_status"] == "matched"
    assert output[1]["start"] == output[1]["end"]
    assert text[: output[1]["start"]].endswith("There")


def test_insert_sentence_start_and_ambiguous_rejection():
    text = "books are useful. She saw a cat and a cat ran."
    records = [
        {
            "paragraph": 1,
            "sentence": 1,
            "occurrence": 1,
            "operation": "insert",
            "original": "",
            "correction": "Many",
            "error_type": "Grammar",
            "explanation": "Missing determiner at sentence start.",
            "anchor_left": "",
            "anchor_right": "books",
        },
        {
            "paragraph": 1,
            "sentence": 2,
            "occurrence": 1,
            "operation": "insert",
            "original": "",
            "correction": "black",
            "error_type": "Other",
            "explanation": "Ambiguous anchor repeated twice.",
            "anchor_left": "a",
            "anchor_right": "cat",
        },
    ]

    output = resolve_errors(text, records)
    assert output[0]["resolution_status"] == "matched"
    assert output[0]["start"] == 0
    assert output[1]["resolution_status"] == "needs_location_review"
    assert output[1]["start"] is None


def test_abbreviations_and_decimals_do_not_split_sentences():
    text = "Dr. Smith earned 3.5 points, e.g. yesterday. However, Mr. Lee go home."
    records = [
        {
            "paragraph": 1,
            "sentence": 2,
            "occurrence": 1,
            "operation": "replace",
            "original": "go",
            "correction": "goes",
            "error_type": "Grammar",
            "explanation": "Singular subject Mr. Lee takes goes.",
            "anchor_left": "",
            "anchor_right": "",
        }
    ]

    output = resolve_errors(text, records)
    assert len(output) == 1
    assert output[0]["resolution_status"] == "matched"
    assert text[output[0]["start"] : output[0]["end"]] == "go"


def test_dedupes_only_exact_same_resolved_span_and_preserves_unresolved():
    text = "He go home.\r\n\r\nShe go home."
    records = [
        {
            "paragraph": 1,
            "sentence": 1,
            "occurrence": 1,
            "operation": "replace",
            "original": "go",
            "correction": "goes",
            "error_type": "Grammar",
            "explanation": "Third-person singular verb.",
            "anchor_left": "",
            "anchor_right": "",
        },
        {
            "paragraph": 1,
            "sentence": 1,
            "occurrence": 1,
            "operation": "replace",
            "original": "go",
            "correction": "goes",
            "error_type": "Grammar",
            "explanation": "Duplicate report for exact same span.",
            "anchor_left": "",
            "anchor_right": "",
        },
        {
            "paragraph": 2,
            "sentence": 1,
            "occurrence": 1,
            "operation": "replace",
            "original": "go",
            "correction": "goes",
            "error_type": "Grammar",
            "explanation": "Separate occurrence in paragraph 2.",
            "anchor_left": "",
            "anchor_right": "",
        },
        {
            "paragraph": 9,
            "sentence": 1,
            "occurrence": 1,
            "operation": "replace",
            "original": "missing",
            "correction": "found",
            "error_type": "Other",
            "explanation": "Out of bounds paragraph.",
            "anchor_left": "",
            "anchor_right": "",
        },
    ]

    output = resolve_errors(text, records)
    assert len(output) == 3
    assert [e["resolution_status"] for e in output] == [
        "matched",
        "matched",
        "needs_location_review",
    ]
    assert [e["error_id"] for e in output] == [1, 2, 3]


def test_fallback_matches_when_sentence_index_is_off():
    text = "First sentence is fine. Second sentence have an error.\n\nThird paragraph is fine."
    records = [
        {
            "paragraph": 1,
            "sentence": 5,  # off-by-several sentence index
            "occurrence": 1,
            "operation": "replace",
            "original": "have",
            "correction": "has",
            "error_type": "Grammar",
            "explanation": "Singular subject sentence takes has.",
            "anchor_left": "",
            "anchor_right": "",
        }
    ]

    output = resolve_errors(text, records)
    assert len(output) == 1
    assert output[0]["resolution_status"] == "matched"
    assert output[0]["paragraph"] == 1
    assert output[0]["sentence"] == 2
    assert text[output[0]["start"] : output[0]["end"]] == "have"


def test_unmatched_error_stays_in_paragraph_sentence_order():
    text = (
        "She go to school.\n\n"
        "It is worth noting that cats sleep.\n\n"
        "They is happy.\n\n"
        "We was late."
    )
    records = [
        {
            "paragraph": 1,
            "sentence": 1,
            "occurrence": 1,
            "operation": "replace",
            "original": "go",
            "correction": "goes",
            "error_type": "Grammar",
            "explanation": "Singular subject.",
            "anchor_left": "",
            "anchor_right": "",
        },
        {
            "paragraph": 4,
            "sentence": 1,
            "occurrence": 1,
            "operation": "replace",
            "original": "was",
            "correction": "were",
            "error_type": "Grammar",
            "explanation": "Plural subject.",
            "anchor_left": "",
            "anchor_right": "",
        },
        {
            "paragraph": 2,
            "sentence": 1,
            "occurrence": 1,
            "operation": "insert",
            "original": "",
            "correction": "to",
            "error_type": "Grammar",
            "explanation": "Unmatched anchor test.",
            "anchor_left": "nonexistent_left",
            "anchor_right": "nonexistent_right",
        },
    ]

    output = resolve_errors(text, records)
    assert [(e["paragraph"], e["sentence"]) for e in output] == [(1, 1), (2, 1), (4, 1)]
    assert [e["error_id"] for e in output] == [1, 2, 3]


def test_noop_replace_and_duplicate_insert_filtered():
    text = "He went to the store."
    records = [
        {
            "paragraph": 1,
            "sentence": 1,
            "occurrence": 1,
            "operation": "replace",
            "original": "store",
            "correction": "store",
            "error_type": "Other",
            "explanation": "No-op edit.",
            "anchor_left": "",
            "anchor_right": "",
        },
        {
            "paragraph": 1,
            "sentence": 1,
            "occurrence": 1,
            "operation": "insert",
            "original": "",
            "correction": "to",
            "error_type": "Grammar",
            "explanation": "Redundant insert of 'to'.",
            "anchor_left": "went",
            "anchor_right": "to",
        },
    ]

    output = resolve_errors(text, records)
    assert output == []
