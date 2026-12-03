"""Tests for input validation, JSON schema validation, and semantic rules."""

import copy
import json

import pytest

from src.config import FIXTURES_DIR
from src.rubrics import load_sample_cases
from src.validation import count_words, validate_analysis, validate_inputs

EXAMPLE_RESPONSE = json.loads(
    (FIXTURES_DIR / "example_response_general.json").read_text(encoding="utf-8")
)


def _valid_ielts_response() -> dict:
    return {
        "rubric_type": "ielts_task2",
        "assessment": [
            {"criterion": "Task Response", "score": 6.5, "reason": "Addresses all parts of the prompt."},
            {"criterion": "Coherence & Cohesion", "score": 7.0, "reason": "Clear paragraphing and progression."},
            {"criterion": "Lexical Resource", "score": 6.5, "reason": "Adequate vocabulary with minor slips."},
            {"criterion": "Grammatical Range & Accuracy", "score": 6.0, "reason": "Mix of simple and complex clauses."},
        ],
        "errors": [],
        "suggestions": ["Develop the second body paragraph with a concrete example."],
        "review": {"paragraphs_reviewed": 4, "sentences_reviewed": 12, "review_complete": True},
    }


def test_example_response_general_is_valid():
    validate_analysis(EXAMPLE_RESPONSE, "general", False)


def test_valid_ielts_response_with_half_bands():
    validate_analysis(_valid_ielts_response(), "ielts_task2", True)


@pytest.mark.parametrize("bad_score", [6, -1, 3.5, True])
def test_invalid_general_scores_rejected(bad_score):
    changed = copy.deepcopy(EXAMPLE_RESPONSE)
    changed["assessment"][0]["score"] = bad_score
    with pytest.raises(Exception):
        validate_analysis(changed, "general", False)


@pytest.mark.parametrize("bad_score", [9.5, -1, True])
def test_invalid_ielts_scores_rejected(bad_score):
    changed = _valid_ielts_response()
    changed["assessment"][0]["score"] = bad_score
    with pytest.raises(Exception):
        validate_analysis(changed, "ielts_task2", True)


def test_mismatched_criteria_rejected():
    changed = copy.deepcopy(EXAMPLE_RESPONSE)
    changed["assessment"][0]["criterion"] = "Task Response"
    with pytest.raises(ValueError):
        validate_analysis(changed, "general", False)


def test_duplicate_criteria_rejected():
    changed = copy.deepcopy(EXAMPLE_RESPONSE)
    changed["assessment"][1]["criterion"] = "Grammar"
    with pytest.raises(ValueError):
        validate_analysis(changed, "general", False)


def test_suggestions_off_rejected():
    changed = copy.deepcopy(EXAMPLE_RESPONSE)
    changed["suggestions"] = ["Unexpected suggestion"]
    with pytest.raises(ValueError):
        validate_analysis(changed, "general", False)


def test_inconsistent_operation_fields_rejected():
    changed = copy.deepcopy(EXAMPLE_RESPONSE)
    changed["errors"][0] = {
        "paragraph": 1,
        "sentence": 1,
        "occurrence": 1,
        "operation": "insert",
        "original": "should_be_empty",
        "correction": "are",
        "error_type": "Grammar",
        "explanation": "Missing verb.",
        "anchor_left": "There",
        "anchor_right": "many",
    }
    with pytest.raises(ValueError):
        validate_analysis(changed, "general", False)


def test_insert_without_anchors_rejected():
    changed = copy.deepcopy(EXAMPLE_RESPONSE)
    changed["errors"][0] = {
        "paragraph": 1,
        "sentence": 1,
        "occurrence": 1,
        "operation": "insert",
        "original": "",
        "correction": "are",
        "error_type": "Grammar",
        "explanation": "Missing verb.",
        "anchor_left": "",
        "anchor_right": "",
    }
    with pytest.raises(ValueError):
        validate_analysis(changed, "general", False)


def test_delete_with_correction_rejected():
    changed = copy.deepcopy(EXAMPLE_RESPONSE)
    changed["errors"][0]["operation"] = "delete"
    changed["errors"][0]["correction"] = "nonempty"
    with pytest.raises(ValueError):
        validate_analysis(changed, "general", False)


def test_validate_inputs_empty_and_missing_ielts_prompt():
    empty_res = validate_inputs("   \n\t ", "general", None)
    assert not empty_res.is_valid
    assert "Please enter English writing." in empty_res.blocking_errors

    ielts_missing_prompt = validate_inputs("Valid English essay text here.", "ielts_task2", "  ")
    assert not ielts_missing_prompt.is_valid
    assert "Please provide the IELTS Task 2 writing question." in ielts_missing_prompt.blocking_errors


def test_validate_inputs_long_and_non_english_warnings():
    long_text = " ".join(["word"] * 705)
    long_res = validate_inputs(long_text, "general", None)
    assert long_res.is_valid
    assert long_res.word_count == 705
    assert any("700" in w for w in long_res.warnings)

    thai_text = "สวัสดีครับนี่คือข้อความภาษาไทยที่ใช้ทดสอบระบบการตรวจสอบ"
    thai_res = validate_inputs(thai_text, "general", None)
    assert thai_res.is_valid
    assert any("English" in w for w in thai_res.warnings)


def test_all_12_fixture_cases_validate_inputs():
    cases = load_sample_cases()
    assert len(cases) == 12
    for case in cases:
        res = validate_inputs(
            case["student_writing"],
            case["rubric_type"],
            case["writing_prompt"],
        )
        assert res.is_valid, f"{case['case_id']} should be valid"
        assert res.word_count == count_words(case["student_writing"])

        if case["source_case_id"] == "I05":
            assert any("250" in w for w in res.warnings)
        if case["rubric_type"] == "ielts_task2":
            blocked = validate_inputs(case["student_writing"], "ielts_task2", None)
            assert not blocked.is_valid
