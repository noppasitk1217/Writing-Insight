"""Writing Insight v2 entrypoint."""
import streamlit as st
from app_pages.writing import render as writing
from app_pages.assessment import render as assessment
from src.session import initialize, get_setting
from src.ui import apply_styles
from src.config import DEFAULT_DEVELOPER_NAME

st.set_page_config(page_title="Writing Insight", layout="wide")
initialize()
apply_styles()
st.markdown('<header class="workspace-header"><h1>Writing Insight</h1><p>Write. Review. Refine.</p></header>', unsafe_allow_html=True)
writing_page = st.Page(writing, title="Writing Space", url_path="writing", default=True)
assessment_page = st.Page(assessment, title="Assessment", url_path="assessment", visibility="hidden")
st.session_state["_writing_page"] = writing_page
st.session_state["_assessment_page"] = assessment_page
st.navigation([writing_page, assessment_page], position="hidden").run()
st.caption(f"Developed by {get_setting('DEVELOPER_NAME', DEFAULT_DEVELOPER_NAME)} · Writing Insight 2.0")
