"""The writing-first entry page. Successful submissions open Assessment."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import streamlit as st
import src.analyzer as analyzer
from src.config import DEFAULT_MODEL
from src.rubrics import load_sample_cases, read_rubric
from src.session import get_setting, hydrate, save_draft, use_task, clear_draft, change_mode
from src.tasks import load_tasks, draw_task
from src.validation import validate_inputs


def load_sample(cases):
    case_id = st.session_state["sample_selector"].split(" — ", 1)[0]
    case = cases[case_id]
    if st.session_state["writing_input"].strip() or st.session_state["ielts_prompt_input"].strip():
        st.session_state["pending_sample"] = case
    else:
        apply_sample(case)


def apply_sample(case):
    st.session_state.setdefault("tasks_by_mode", {})[st.session_state["rubric_mode"]] = dict(
        prompt=st.session_state["ielts_prompt_input"], source=st.session_state["task_source"],
        task_id=st.session_state["task_id"])
    st.session_state["rubric_mode"] = case["rubric_type"]
    st.session_state["writing_input"] = case["student_writing"]
    use_task(case.get("writing_prompt") or "", "sample", case["case_id"])
    st.session_state.pop("pending_sample", None)


@st.dialog("Replace writing with sample?", dismissible=False)
def confirm_sample():
    case = st.session_state.get("pending_sample")
    if case is None:
        st.rerun()
    st.warning("Loading this sample will replace your writing, task and assessment mode.")
    st.write(case["title"])
    replace, cancel = st.columns(2)
    with replace:
        if st.button("Replace", type="primary", on_click=apply_sample, args=(case,), width="stretch"):
            st.rerun()
    with cancel:
        if st.button("Cancel", width="stretch"):
            st.session_state.pop("pending_sample", None)
            st.rerun()


def accept_task():
    candidate = st.session_state["task_candidate"]
    use_task(candidate["prompt"], "bank", candidate["task_id"])
    st.session_state.pop("task_candidate", None)


def render_samples():
    with st.popover("Load sample", width="stretch"):
        try:
            cases = load_sample_cases(include_levelled=True)
        except (OSError, ValueError, KeyError):
            st.error("Sample files could not be loaded.")
            return
        mode = st.segmented_control("Sample type", ["general", "ielts_task2"],
            format_func=lambda x: "General" if x == "general" else "IELTS",
            default="general", required=True, key="sample_mode")
        visible = sorted((c for c in cases if c["rubric_type"] == mode),
                         key=lambda c: (*c["expected_score_range"], c["case_id"]))
        st.caption("Expected score · low to high")
        options = []
        for c in visible:
            low, high = c["expected_score_range"]
            score = f"{low:g}–{high:g}/20" if mode == "general" else f"Band {low:g}–{high:g}"
            options.append(f"{c['case_id']} — {c['title']} ({score})")
        if st.session_state.get("sample_selector") not in options:
            st.session_state["sample_selector"] = options[0]
        selected = st.selectbox("Sample case", options, key="sample_selector", label_visibility="collapsed")
        case = next(c for c in visible if selected.startswith(c["case_id"] + " — "))
        st.caption(selected)
        st.caption(case["score_rationale"])
        st.caption("Expected ranges are editorial estimates for practice.")
        st.button("Load sample", on_click=load_sample,
                  args=({c["case_id"]: c for c in cases},), width="stretch")


def request_random(mode):
    try:
        tasks = load_tasks()[mode]
        remaining = st.session_state.setdefault("task_deck_" + mode, [])
        candidate = draw_task(tasks, remaining)
    except (OSError, ValueError, KeyError):
        st.session_state["task_error"] = "The question bank is unavailable. You can enter a task yourself."
        return
    st.session_state.pop("task_error", None)
    st.session_state["task_candidate"] = candidate
    occupied = st.session_state["writing_input"].strip() or st.session_state["ielts_prompt_input"].strip()
    if not occupied:
        accept_task()


def cancel_random():
    st.session_state.pop("task_candidate", None)


@st.dialog("Replace current task?", dismissible=False)
def confirm_random():
    candidate = st.session_state.get("task_candidate")
    if candidate is None:
        st.rerun()
    st.warning("A task or writing already exists. Replace the task with this random question?")
    st.write(candidate["prompt"])
    st.caption("Your writing will be kept.")
    replace, cancel = st.columns(2)
    with replace:
        if st.button("Replace", type="primary", on_click=accept_task, width="stretch"):
            st.rerun()
    with cancel:
        if st.button("Cancel", on_click=cancel_random, width="stretch"):
            st.rerun()


def render_random(mode):
    st.button("Random", on_click=request_random, args=(mode,), width="stretch")
    if st.session_state.get("task_error"):
        st.error(st.session_state["task_error"])
    if st.session_state.get("task_candidate"):
        confirm_random()


def render():
    st.title("Writing Space")
    focus_controls, counter_column = st.columns([4, 1], vertical_alignment="center")
    with focus_controls:
        focus = st.toggle("Focus mode", key="focus_mode")
    with counter_column:
        writing_counter = st.empty()
    if focus:
        st.markdown('<span class="focus-active" aria-hidden="true"></span>', unsafe_allow_html=True)
    if st.session_state.get("analysis") and not focus:
        if st.button("View previous assessment"):
            st.switch_page(st.session_state["_assessment_page"])
    if st.session_state.get("analysis_error"):
        message = st.session_state.get("analysis_error_message") or "Assessment could not be completed. Your draft is saved. Please try again."
        st.error(message)
        with st.expander("Service details"):
            st.text(st.session_state["analysis_error"])
    # Widget keys may be cleaned up on Assessment. Rehydrate them from durable state.
    hydrate()
    mode = st.session_state["rubric_mode"]
    if not focus:
        mode_col, random_col, sample_col = st.columns([3, 1, 1], vertical_alignment="bottom")
        with mode_col:
            mode = st.radio("Assessment mode", ["general", "ielts_task2"],
                            format_func=lambda x: "General Writing" if x == "general" else "IELTS Task 2",
                            key="_mode", horizontal=True, on_change=change_mode)
        with random_col:
            render_random(mode)
        with sample_col:
            render_samples()
        if st.session_state.get("pending_sample"):
            confirm_sample()
        st.session_state["_task"] = st.session_state["ielts_prompt_input"]
        label = "Writing task (optional)" if mode == "general" else "IELTS Task 2 writing question"
        task = st.text_area(label, key="_task", height=100, on_change=save_draft,
                            placeholder="Enter a task, or select Random.")
    else:
        task = st.session_state["ielts_prompt_input"]
        if task:
            with st.expander("View writing task"):
                st.write(task)
    st.session_state["_text"] = st.session_state["writing_input"]
    text = st.text_area("Your writing", key="_text", height=680 if focus else 540,
                        on_change=save_draft, placeholder="Start writing here. Your paragraph breaks will be preserved.")
    validated = validate_inputs(text, mode, task)
    paragraph_count = len([p for p in text.split("\n\n") if p.strip()])
    word_label = "word" if validated.word_count == 1 else "words"
    paragraph_label = "paragraph" if paragraph_count == 1 else "paragraphs"
    writing_counter.markdown(
        f'<div class="writing-counter" role="status" aria-label="Writing statistics">'
        f'<strong>{validated.word_count} {word_label}</strong>'
        f'<span>{paragraph_count} {paragraph_label}</span></div>',
        unsafe_allow_html=True,
    )
    if not focus:
        st.checkbox("Include improvement recommendations", key="_suggestions", on_change=save_draft)
    for warning in validated.warnings:
        st.warning(warning)
    if text.strip() and validated.blocking_errors:
        st.info(" ".join(validated.blocking_errors))
    primary, secondary = st.columns([4, 1])
    with secondary:
        if not focus:
            with st.popover("Clear draft", width="stretch"):
                st.write("Clear the writing and task? Your previous assessment stays available.")
                st.button("Confirm clear", on_click=clear_draft, width="stretch")
    with primary:
        clicked = st.button("Check writing", type="primary", width="stretch",
                            disabled=not validated.is_valid)
    if clicked:
        save_draft()
        key = get_setting("GEMINI_API_KEY")
        if not key or key == "REPLACE_WITH_YOUR_API_KEY":
            st.session_state["analysis_error"] = "Configure GEMINI_API_KEY in Streamlit Secrets."
            st.rerun()
        try:
            with st.spinner("Assessing your writing…"):
                result = analyzer.analyze(text=text, rubric_type=mode, writing_prompt=task.strip() or None,
                    suggestions_enabled=st.session_state["include_suggestions"], api_key=key,
                    model=get_setting("GEMINI_MODEL", DEFAULT_MODEL))
            st.session_state["analysis"] = dict(
                data=result.data, writing=text, writing_prompt=task.strip() or None, mode=mode,
                word_count=validated.word_count, include_suggestions=st.session_state["include_suggestions"],
                task_source=st.session_state["task_source"], task_id=st.session_state["task_id"],
                model=result.model, rubric_version="2.0", report_id=uuid4().hex[:12],
                analyzed_at=datetime.now(timezone(timedelta(hours=7))).strftime("%d %b %Y, %H:%M ICT"),
                latency_s=result.latency_s, usage=result.usage, finish_reason=result.finish_reason,
                truncated=result.truncated, attempts=result.attempts)
            st.session_state.pop("analysis_error", None)
        except Exception as exc:
            st.session_state["analysis_error"] = f"{type(exc).__name__}: {exc}"
            if getattr(exc, "code", None) == 503 or "503" in str(exc):
                st.session_state["analysis_error_message"] = "Gemini is busy at the moment. Your draft is saved. Wait a little, then select Check writing again."
            else:
                st.session_state.pop("analysis_error_message", None)
            st.rerun()
        st.switch_page(st.session_state["_assessment_page"])
    if not focus:
        with st.expander("Assessment criteria"):
            st.markdown(read_rubric(mode))
