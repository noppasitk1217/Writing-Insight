"""Assessment page for an immutable submitted writing snapshot."""

from typing import Any

import json
import streamlit as st

from src.config import (
    GENERAL_CRITERIA,
    IELTS_CRITERIA,
    IELTS_DESCRIPTORS_URL,
    IELTS_MIN_WORDS,
)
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
from src.location_matcher import resolve_errors
from src.mechanical_checker import detect_mechanical_errors, merge_resolved_errors
from src.ui import render_document, inputs_changed
from src.session import initialize
from src.feedback_view import show_feedback, copy_revision

def _render_results_panel(record: dict[str, Any]) -> None:
    """Render compact summary metrics and 3-tab error, preview, and score panels."""
    data = record["data"]
    text = record["writing"]
    mode = record["mode"]
    word_count = record["word_count"]

    llm_resolved = resolve_errors(text, data["errors"])
    mech_errors = detect_mechanical_errors(text)
    resolved_errors = merge_resolved_errors(llm_resolved, mech_errors)

    if mode == "general":
        total_score = compute_general_total(data["assessment"])
        score_label = "General Score"
        score_value = f"{total_score}/20"
    else:
        band = compute_ielts_overall_band(data["assessment"])
        score_label = "AI-Estimated Band"
        score_value = f"{band:.1f} / 9.0"

    st.title("Assessment")
    st.caption(f"Report {record.get('report_id', 'previous')} · Version {record.get('rubric_version', 'previous')}")
    if record.get("writing_prompt"):
        with st.expander("Writing task", expanded=True):
            st.write(record["writing_prompt"])
    mode_label = "General Writing" if mode == "general" else "IELTS Writing Task 2"
    st.caption(f"{mode_label} · {record.get('analyzed_at', 'Previous analysis')} · AI-assisted assessment")
    col_words, col_score, col_errors = st.columns(3)
    col_words.metric("Words", word_count)
    col_score.metric(score_label, score_value)
    col_errors.metric("Detected issues", len(resolved_errors))

    if mode == "ielts_task2":
        if word_count < IELTS_MIN_WORDS:
            st.warning(
                f"AI-estimated IELTS Writing Task 2 band — not an official IELTS score. "
                f"Underlength ({word_count} words, below {IELTS_MIN_WORDS}): estimate reliability is reduced."
            )
        else:
            st.warning(
                "AI-estimated IELTS Writing Task 2 band — not an official IELTS score."
            )

    review_info = data.get("review", {})
    if record.get("truncated") or not review_info.get("review_complete", True):
        st.warning(
            "Incomplete review warning: the model reported an incomplete or truncated "
            "review. Some errors in the submission may be missing."
        )

    ordered = GENERAL_CRITERIA if mode == "general" else IELTS_CRITERIA
    by_name = {item["criterion"]: item for item in data["assessment"]}
    for col, name in zip(st.columns(4), ordered):
        entry = by_name[name]
        with col:
            with st.container(border=True):
                st.caption(name)
                st.markdown(f"### {entry['score']:g}")
                st.progress(float(entry["score"]) / (5 if mode == "general" else 9))
    tab_errors, tab_annotated, tab_rubric = st.tabs(
        [
            f"Language Feedback ({len(resolved_errors)})",
            "Annotated Text",
            "Assessment & Recommendations",
        ]
    )

    export_df = build_errors_dataframe(resolved_errors)
    display_df = build_display_errors_dataframe(resolved_errors)

    with tab_errors:
        unresolved_count = sum(err.get("resolution_status") == "needs_location_review" for err in resolved_errors)
        if unresolved_count:
            st.warning(f"{unresolved_count} issue(s) need location verification. These are listed below but excluded from the suggested revision.")
        edit_reviews = sum(err.get("resolution_status") in {"conflicting_edits", "review_capitalization", "review_tense", "review_edit", "review_meaning"} for err in resolved_errors)
        if edit_reviews:
            st.warning(f"{edit_reviews} proposed edit(s) need review. See Status in the table for the reason. These edits were withheld from the suggested revision.")
        st.caption("Review each suggestion in context. Location uses paragraph (P) and sentence (S) numbers.")
        category_counts = count_error_categories(resolved_errors)
        pill_col, dl_col = st.columns([1.6, 1.0], vertical_alignment="bottom")
        selected_categories: list[str] = []
        with pill_col:
            if category_counts:
                selected_categories = (
                    st.pills(
                        "Filter by category",
                        options=list(category_counts.keys()),
                        selection_mode="multi",
                        format_func=lambda cat: f"{cat} ({category_counts[cat]})",
                        label_visibility="collapsed",
                    )
                    or []
                )
        with dl_col:
            st.download_button(
                label="Download feedback CSV",
                data=dataframe_to_csv_bytes(export_df),
                file_name="writing_errors.csv",
                mime="text/csv",
                width="stretch",
                help="Download all detected errors as CSV",
            )

        if selected_categories and not display_df.empty:
            filtered_display_df = display_df[display_df["Category"].isin(selected_categories)]
        else:
            filtered_display_df = display_df

        if resolved_errors:
            table_height = min(38 * max(len(filtered_display_df), 1) + 42, 380)
            st.dataframe(
                filtered_display_df,
                width="stretch",
                hide_index=True,
                height=table_height,
                column_config={
                    "No.": st.column_config.NumberColumn("No.", width="small"),
                    "Location": st.column_config.TextColumn("Location", width="small"),
                    "Original": st.column_config.TextColumn("Original", width="medium"),
                    "Correction": st.column_config.TextColumn("Suggested correction", width="medium"),
                    "Status": st.column_config.TextColumn("Status", width="small"),
                    "Category": st.column_config.TextColumn("Category", width="small"),
                    "Explanation": st.column_config.TextColumn("Explanation", width="large"),
                },
            )
        else:
            st.success("No definite language errors were detected in this submission.")

    with tab_annotated:
        st.caption("Select a highlight or a feedback entry to read its explanation. [+text] indicates a proposed insertion.")
        show_feedback(text, resolved_errors, record.get("report_id", "previous"))
        with st.expander("Annotated original — text fallback"):
            st.markdown(
                render_highlighted_text_html(text, resolved_errors, max_height_px=320),
                unsafe_allow_html=True,
            )
        st.markdown("**Suggested revision**")
        st.caption("Includes only corrections with verified text locations. Review before use.")
        revised = apply_matched_corrections(text, resolved_errors)
        render_document(revised)
        copy_revision(revised, record.get("report_id", "previous"))
        st.download_button("Download revised text", data=revised, file_name="suggested_revision.txt", mime="text/plain")

    with tab_rubric:
        ordered_criteria = GENERAL_CRITERIA if mode == "general" else IELTS_CRITERIA
        assessment_by_name = {item["criterion"]: item for item in data["assessment"]}
        max_score = 5.0 if mode == "general" else 9.0

        for row_start in range(0, len(ordered_criteria), 2):
            grid_cols = st.columns(2)
            for offset, col in enumerate(grid_cols):
                idx = row_start + offset
                if idx >= len(ordered_criteria):
                    continue
                criterion_name = ordered_criteria[idx]
                entry = assessment_by_name.get(criterion_name, {})
                raw_score = entry.get("score", 0)
                formatted_score = f"{raw_score}/5" if mode == "general" else f"{raw_score} / 9.0"
                with col:
                    with st.container(border=True):
                        st.markdown(f"**{criterion_name}** — `{formatted_score}`")
                        if isinstance(raw_score, (int, float)) and not isinstance(raw_score, bool):
                            st.progress(min(max(float(raw_score) / max_score, 0.0), 1.0))
                        st.write(entry.get("reason", ""))

        if record.get("include_suggestions"):
            with st.container(border=True):
                st.markdown("### Improvement recommendations")
                suggestions = data.get("suggestions", [])
                if suggestions:
                    for tip in suggestions:
                        st.markdown(f"- {tip}")
                else:
                    st.caption("No additional recommendations were returned.")

        if mode == "ielts_task2":
            st.caption(
                f"Reference: [Official IELTS Writing Task 2 Band Descriptors (PDF)]({IELTS_DESCRIPTORS_URL}). "
                "App word count uses whitespace splitting."
            )

        rubric_df = build_rubric_dataframe(data["assessment"], rubric_type=mode)
        dl_rubric_col, diag_col = st.columns([1.2, 2.5], vertical_alignment="top")
        with dl_rubric_col:
            st.download_button(
                label="Download assessment CSV",
                data=dataframe_to_csv_bytes(rubric_df),
                file_name="writing_rubric.csv",
                mime="text/csv",
                width="stretch",
            )
        with diag_col:
            with st.expander("Usage & Diagnostics", expanded=False):
                usage = record.get("usage", {})
                d1, d2 = st.columns(2)
                with d1:
                    st.write(f"**Model:** `{record.get('model', '')}`")
                    st.write(f"**Latency:** `{record.get('latency_s', 0)}s`")
                    st.write(f"**Attempts:** `{record.get('attempts', 1)}`")
                    st.write(f"**Finish:** `{record.get('finish_reason') or 'N/A'}`")
                with d2:
                    st.write(f"**Input tokens:** `{usage.get('prompt_token_count')}`")
                    st.write(f"**Output tokens:** `{usage.get('candidates_token_count')}`")
                    st.write(f"**Total tokens:** `{usage.get('total_token_count')}`")
                    st.write(
                        "**Review:** "
                        f"{review_info.get('paragraphs_reviewed', 0)}P / "
                        f"{review_info.get('sentences_reviewed', 0)}S "
                        f"(complete=`{review_info.get('review_complete')}`)"
                    )


def render():
    initialize()
    if not st.session_state.get("analysis"):
        st.info("Write a response and select Check writing to create an assessment.")
        if st.button("Go to Writing Space", type="primary"):
            st.switch_page(st.session_state["_writing_page"])
        return
    if st.button("Back to writing"):
        st.switch_page(st.session_state["_writing_page"])
    record = st.session_state["analysis"]
    if inputs_changed(record, st.session_state["writing_input"], st.session_state["rubric_mode"],
                      st.session_state["ielts_prompt_input"], st.session_state["include_suggestions"]):
        st.warning("Your draft has changed. This report belongs to the previous submitted version.")
    _render_results_panel(record)
    st.download_button("Download full report",
        data=json.dumps(record, ensure_ascii=False, indent=2),
        file_name=f"assessment_{record.get('report_id', 'previous')}.json",
        mime="application/json")
