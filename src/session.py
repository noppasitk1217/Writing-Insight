"""Durable draft state shared by the Writing and Assessment pages."""

import os
import streamlit as st

FIELDS = {
    "_mode": "rubric_mode", "_text": "writing_input",
    "_task": "ielts_prompt_input", "_suggestions": "include_suggestions",
}


def initialize():
    for key, value in dict(rubric_mode="general", writing_input="", ielts_prompt_input="",
                           include_suggestions=True, task_source="custom", task_id=None).items():
        st.session_state.setdefault(key, value)


def save_draft():
    for widget, durable in FIELDS.items():
        if widget in st.session_state:
            st.session_state[durable] = st.session_state[widget]
    if st.session_state.get("ielts_prompt_input") != st.session_state.get("_active_task_text"):
        st.session_state["task_source"] = "custom"
        st.session_state["task_id"] = None


def hydrate():
    for widget, durable in FIELDS.items():
        st.session_state[widget] = st.session_state[durable]


def change_mode():
    previous_mode = st.session_state["rubric_mode"]
    previous_task = dict(
        prompt=st.session_state["ielts_prompt_input"],
        source=st.session_state["task_source"], task_id=st.session_state["task_id"])
    tasks = st.session_state.setdefault("tasks_by_mode", {})
    tasks[previous_mode] = previous_task
    save_draft()
    restored = tasks.get(st.session_state["rubric_mode"], {})
    use_task(restored.get("prompt", ""), restored.get("source", "custom"), restored.get("task_id"))
    st.session_state.pop("task_candidate", None)
    st.session_state.pop("pending_sample", None)


def use_task(prompt, source="custom", task_id=None):
    st.session_state["ielts_prompt_input"] = prompt
    st.session_state["_task"] = prompt
    st.session_state["_active_task_text"] = prompt
    st.session_state["task_source"] = source
    st.session_state["task_id"] = task_id


def clear_draft():
    st.session_state["writing_input"] = ""
    st.session_state["_text"] = ""
    use_task("")
    st.session_state.get("tasks_by_mode", {}).pop(st.session_state["rubric_mode"], None)
    st.session_state.pop("analysis_error", None)
    st.session_state.pop("analysis_error_message", None)


def get_setting(key, default=None):
    try:
        value = st.secrets.get(key)
    except Exception:
        value = None
    return str(value).strip() if value else os.environ.get(key, default)
