"""Tests for scoring math, Pandas DataFrames, CSV export, and HTML rendering."""

from src.config import ERROR_CSV_COLUMNS, RUBRIC_CSV_COLUMNS
from src.formatting import (
    apply_matched_corrections,
    build_display_errors_dataframe,
    build_errors_dataframe,
    build_rubric_dataframe,
    compute_general_total,
    compute_ielts_overall_band,
    count_error_categories,
    dataframe_to_csv_bytes,
    render_highlighted_text_html,
)


def test_compute_general_total():
    assessment = [
        {"criterion": "Grammar", "score": 3, "reason": "ok"},
        {"criterion": "Lexical Resource", "score": 4, "reason": "ok"},
        {"criterion": "Coherence & Cohesion", "score": 4, "reason": "ok"},
        {"criterion": "Content & Idea Development", "score": 3, "reason": "ok"},
    ]
    assert compute_general_total(assessment) == 14


def test_compute_ielts_overall_band_half_up_rounding():
    def _make(scores):
        return [{"criterion": f"C{i}", "score": s, "reason": "ok"} for i, s in enumerate(scores)]

    assert compute_ielts_overall_band(_make([6.5, 6.5, 6.0, 6.0])) == 6.5  # avg 6.25 -> 6.5
    assert compute_ielts_overall_band(_make([7.0, 7.0, 6.5, 6.5])) == 7.0  # avg 6.75 -> 7.0
    assert compute_ielts_overall_band(_make([6.0, 6.0, 6.0, 6.5])) == 6.0  # avg 6.125 -> 6.0
    assert compute_ielts_overall_band(_make([6.5, 6.5, 6.5, 6.0])) == 6.5  # avg 6.375 -> 6.5


def test_build_errors_dataframe_column_order_populated_and_empty():
    empty_df = build_errors_dataframe([])
    assert list(empty_df.columns) == list(ERROR_CSV_COLUMNS)
    assert len(empty_df) == 0

    rows = [
        {
            "error_id": 1,
            "paragraph": 1,
            "sentence": 1,
            "original": "go",
            "correction": "goes",
            "error_type": "Grammar",
            "explanation": "Singular subject requires goes.",
            "operation": "replace",
            "start": 11,
            "end": 13,
            "resolution_status": "matched",
        }
    ]
    df = build_errors_dataframe(rows)
    assert list(df.columns) == list(ERROR_CSV_COLUMNS)
    assert list(df.columns) == ["No.", "Location", "Original", "Correction", "Category", "Explanation", "Status"]
    csv_text = dataframe_to_csv_bytes(df).decode("utf-8-sig")
    assert csv_text.splitlines()[0] == ",".join(ERROR_CSV_COLUMNS)

    display_df = build_display_errors_dataframe(rows)
    assert list(display_df.columns) == list(ERROR_CSV_COLUMNS)
    assert display_df.iloc[0]["Location"] == "P1 S1"
    assert display_df.iloc[0]["No."] == 1


def test_build_rubric_dataframe_orders_criteria():
    assessment = [
        {"criterion": "Content & Idea Development", "score": 3, "reason": "d"},
        {"criterion": "Grammar", "score": 4, "reason": "a"},
    ]
    df = build_rubric_dataframe(assessment, rubric_type="general")
    assert list(df.columns) == list(RUBRIC_CSV_COLUMNS)
    assert list(df["Criterion"]) == ["Grammar", "Content & Idea Development"]


def test_render_highlighted_text_html_escapes_html_and_skips_unresolved():
    text = "<script>alert(1)</script> He go home."
    resolved = [
        {
            "error_id": 1,
            "operation": "replace",
            "original": "go",
            "correction": "goes",
            "error_type": "Grammar",
            "explanation": "Third-person singular.",
            "start": 29,
            "end": 31,
            "resolution_status": "matched",
        },
        {
            "error_id": 2,
            "operation": "insert",
            "original": "",
            "correction": "to",
            "error_type": "Grammar",
            "explanation": "Insert badge test.",
            "start": 31,
            "end": 31,
            "resolution_status": "matched",
        },
        {
            "error_id": 3,
            "operation": "replace",
            "original": "alert",
            "correction": "ignore",
            "error_type": "Other",
            "explanation": "Unresolved should be skipped.",
            "start": None,
            "end": None,
            "resolution_status": "needs_location_review",
        },
    ]

    rendered = render_highlighted_text_html(text, resolved)
    assert "<script>" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "<mark " in rendered and ">go</mark>" in rendered
    assert "[+to]" in rendered
    assert "Unresolved should be skipped" not in rendered


def test_count_error_categories_orders_by_frequency_then_name():
    errors = [
        {"error_type": "Word Choice"},
        {"error_type": "Grammar"},
        {"error_type": "Collocation"},
        {"error_type": "Grammar"},
        {"error_type": "Collocation"},
    ]
    counts = count_error_categories(errors)
    assert list(counts.items()) == [
        ("Collocation", 2),
        ("Grammar", 2),
        ("Word Choice", 1),
    ]


def test_apply_matched_corrections_handles_replace_delete_and_insert():
    text = "There many reason to really go."
    resolved = [
        {
            "error_id": 1,
            "operation": "insert",
            "original": "",
            "correction": "are",
            "start": 5,
            "end": 5,
            "resolution_status": "matched",
        },
        {
            "error_id": 2,
            "operation": "replace",
            "original": "reason",
            "correction": "reasons",
            "start": 11,
            "end": 17,
            "resolution_status": "matched",
        },
        {
            "error_id": 3,
            "operation": "delete",
            "original": "really",
            "correction": "",
            "start": 21,
            "end": 27,
            "resolution_status": "matched",
        },
        {
            "error_id": 4,
            "operation": "replace",
            "original": "go",
            "correction": "SKIP_ME",
            "start": None,
            "end": None,
            "resolution_status": "needs_location_review",
        },
    ]

    preview = apply_matched_corrections(text, resolved)
    assert preview == "There are many reasons to go."
