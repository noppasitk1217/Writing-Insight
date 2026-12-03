"""Tests for deterministic mechanical error detection and span-safe merging."""

import json

from src.config import FIXTURES_DIR
from src.mechanical_checker import detect_mechanical_errors, merge_resolved_errors
from src.rubrics import load_sample_cases


def test_clean_baseline_fixtures_have_zero_mechanical_false_positives():
    cases_by_id = {c["source_case_id"]: c for c in load_sample_cases()}
    for case_id in ("G01", "G05", "I01", "I05"):
        errors = detect_mechanical_errors(cases_by_id[case_id]["student_writing"])
        assert errors == [], f"Unexpected mechanical false positives in {case_id}: {errors}"

    example_text = json.loads(
        (FIXTURES_DIR / "example_input_general.json").read_text(encoding="utf-8")
    )["student_writing"]
    assert detect_mechanical_errors(example_text) == []


def test_g04_detects_all_planted_mechanical_issues():
    cases_by_id = {c["source_case_id"]: c for c in load_sample_cases()}
    text = cases_by_id["G04"]["student_writing"]
    errors = detect_mechanical_errors(text)

    originals = [e["original"] for e in errors]
    for expected in ("last", "saturday", "i", "s ,", "I I", "closed..", "f ,"):
        assert expected in originals, f"Expected '{expected}' in {originals}"

    for err in errors:
        assert text[err["start"] : err["end"]] == err["original"]
        assert err["resolution_status"] == "matched"


def test_allowed_repetitions_ellipsis_and_ambiguous_months_not_flagged():
    text = "Wait... She had had enough, and they may march together in May."
    assert detect_mechanical_errors(text) == []


def test_merge_resolved_errors_avoids_overlapping_duplicates():
    text = "last saturday, i went home."
    llm_resolved = [
        {
            "error_id": 1,
            "paragraph": 1,
            "sentence": 1,
            "occurrence": 1,
            "operation": "replace",
            "original": "last saturday",
            "correction": "Last Saturday",
            "error_type": "Capitalization",
            "explanation": "Capitalize sentence start and day of week.",
            "anchor_left": "",
            "anchor_right": "",
            "start": 0,
            "end": 13,
            "resolution_status": "matched",
        }
    ]
    mech_errors = detect_mechanical_errors(text)
    merged = merge_resolved_errors(llm_resolved, mech_errors)

    # 'last' and 'saturday' overlap LLM span [0, 13], while 'i' at [15, 16] is added
    assert len(merged) == 2
    assert [m["original"] for m in merged] == ["last saturday", "i"]
    assert [m["error_id"] for m in merged] == [1, 2]
