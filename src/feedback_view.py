"""HTML/CSS/JS feedback viewer with a validated component event bridge."""

from pathlib import Path
import hashlib
import streamlit as st

ASSETS = Path(__file__).resolve().parents[1] / "components" / "feedback_viewer"
def build_viewer():
    # Read assets on rendering so theme edits do not require a Python restart.
    css = (ASSETS / "viewer.css").read_text(encoding="utf-8")
    js = (ASSETS / "viewer.js").read_text(encoding="utf-8")
    version = hashlib.sha256((css + js).encode("utf-8")).hexdigest()[:12]
    return st.components.v2.component(
        "writing_feedback_" + version,
        html='<div class="feedback-root"></div>', css=css, js=js,
    )
copy_button = st.components.v2.component(
    "copy_revision",
    html='<button type="button">Copy revision</button><span role="status"></span>',
    css='button{padding:10px 16px;border:1px solid #3e494f;border-radius:8px;background:#252d32;color:#d4dcd9;cursor:pointer}span{margin-left:12px;font:14px sans-serif;color:#d4dcd9}',
    js="""export default function({parentElement,data}) {
      const button=parentElement.querySelector('button');
      const status=parentElement.querySelector('[role=status]');
      button.onclick=async()=>{try{await navigator.clipboard.writeText(data.text);
        status.textContent='Copied';}catch{status.textContent='Copy unavailable. Use Download revised text.';}};
      return ()=>{button.onclick=null;};
    }""",
)


def show_feedback(text, errors, report_id):
    viewer = build_viewer()
    previous = st.session_state.get("feedback_" + report_id)
    selected = getattr(previous, "selected", None)
    result = viewer(data=dict(text=text, errors=errors, report_id=report_id, selected=selected),
                    key="feedback_" + report_id, on_selected_change=lambda: None)
    selected = getattr(result, "selected", None)
    if isinstance(selected, dict) and selected.get("report_id") == report_id:
        known = {e["error_id"] for e in errors}
        if selected.get("error_id") in known:
            st.caption(f"Selected feedback #{selected['error_id']}")


def copy_revision(text, report_id):
    copy_button(data={"text": text}, key="copy_" + report_id)
