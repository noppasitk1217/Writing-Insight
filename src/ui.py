"""Presentation helpers for the academic writing workspace."""

import html
from pathlib import Path

import streamlit as st


def apply_styles() -> None:
    css = Path(__file__).with_name("workspace.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def render_document(text: str) -> None:
    """Render untrusted prose without interpreting HTML or Markdown."""
    st.markdown(
        f'<div class="writing-document">{html.escape(text)}</div>',
        unsafe_allow_html=True,
    )


def inputs_changed(record: dict, text: str, mode: str, prompt: str | None, suggestions: bool) -> bool:
    return (
        record['writing'] != text
        or record['mode'] != mode
        or (record.get('writing_prompt') or '') != (prompt or '').strip()
        or record['include_suggestions'] != suggestions
    )
