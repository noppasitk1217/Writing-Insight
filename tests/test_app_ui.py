"""Streamlit AppTest UI tests with mocked Gemini analyzer."""

import json
import copy
from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.analyzer import AnalysisResult
from src.config import FIXTURES_DIR
from src.rubrics import load_sample_cases

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")
EXAMPLE_INPUT = json.loads(
    (FIXTURES_DIR / "example_input_general.json").read_text(encoding="utf-8")
)
EXAMPLE_RESPONSE = json.loads(
    (FIXTURES_DIR / "example_response_general.json").read_text(encoding="utf-8")
)


def test_sample_browser_filters_sorts_and_loads_both_modes():
    cases = {case["case_id"]: case for case in load_sample_cases(include_levelled=True)}
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    for mode in ("general", "ielts_task2", "general"):
        at.segmented_control[0].set_value(mode).run()
        assert not at.exception
        options = at.selectbox[0].options
        selected_cases = [cases[label.split(" — ", 1)[0]] for label in options]
        assert len(selected_cases) == 16
        prefix = "G" if mode == "general" else "I"
        assert [case["case_id"] for case in selected_cases] == [f"{prefix}{i:02}" for i in range(1, 17)]
        assert all(case["rubric_type"] == mode for case in selected_cases)
        ranges = [case["expected_score_range"] for case in selected_cases]
        assert ranges == sorted(ranges)
        assert all(case["score_rationale"] for case in selected_cases)
        at.selectbox[0].select(options[-1]).run()
        next(b for b in at.button if b.label == "Load sample").click().run()
        if any(b.label == "Replace" for b in at.button):
            next(b for b in at.button if b.label == "Replace").click().run()
        assert not at.exception
        assert at.radio[0].value == mode
        assert at.text_area[-1].value == selected_cases[-1]["student_writing"]
        if mode == "ielts_task2":
            assert at.text_area[0].value == selected_cases[-1]["writing_prompt"]


def button(at, label):
    return next(b for b in at.button if b.label == label)


def mock_result(data=None):
    return AnalysisResult(data=copy.deepcopy(data or EXAMPLE_RESPONSE), model="mock",
                          latency_s=0.1, usage={}, finish_reason="STOP",
                          truncated=False, attempts=1)


def saved_app():
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.session_state["writing_input"] = EXAMPLE_INPUT["student_writing"]
    at.session_state["analysis"] = dict(
        data=copy.deepcopy(EXAMPLE_RESPONSE), writing=EXAMPLE_INPUT["student_writing"],
        mode="general", word_count=14, include_suggestions=True, writing_prompt=None,
        report_id="test-report")
    return at.run()


def test_writing_starts_without_results_and_general_task_is_optional():
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception
    assert len(at.text_area) == 2
    assert not at.metric
    assert button(at, "Check writing").disabled
    assert any("Noppasit" in c.value for c in at.caption)
    at.text_area[1].set_value("A short piece of writing.").run()
    assert not button(at, "Check writing").disabled
    at.radio[0].set_value("ielts_task2").run()
    assert button(at, "Check writing").disabled
    at.text_area[0].set_value("Discuss both views.").run()
    assert not button(at, "Check writing").disabled


def test_general_task_reaches_analyzer_and_draft_survives_navigation(monkeypatch):
    captured = {}
    def analyze(**kwargs):
        captured.update(kwargs)
        return mock_result()
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setattr("src.analyzer.analyze", analyze)
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.text_area[0].set_value("Describe your brother.").run()
    at.text_area[1].set_value(EXAMPLE_INPUT["student_writing"]).run()
    button(at, "Check writing").click().run()
    assert not at.exception
    assert captured["writing_prompt"] == "Describe your brother."
    assert {m.label: m.value for m in at.metric}["General Score"] == "10/20"
    assert not at.text_area
    at.run()  # A second run on Assessment must not clean up the durable draft.
    button(at, "Back to writing").click().run()
    assert not at.exception
    assert at.text_area[0].value == "Describe your brother."
    assert at.text_area[1].value == EXAMPLE_INPUT["student_writing"]


def test_underlength_ielts_report_has_score_and_warning(monkeypatch):
    data = copy.deepcopy(EXAMPLE_RESPONSE)
    data["rubric_type"] = "ielts_task2"
    data["errors"] = []
    names = ["Task Response", "Coherence & Cohesion", "Lexical Resource", "Grammatical Range & Accuracy"]
    data["assessment"] = [dict(criterion=n, score=6, reason="A basic attempt.") for n in names]
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setattr("src.analyzer.analyze", lambda **kw: mock_result(data))
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.radio[0].set_value("ielts_task2").run()
    at.text_area[0].set_value("Discuss school uniforms.").run()
    at.text_area[1].set_value("Uniforms can save time.").run()
    button(at, "Check writing").click().run()
    assert not at.exception
    assert any("not an official IELTS score" in w.value for w in at.warning)
    assert any("250" in w.value for w in at.warning)
    assert {m.label: m.value for m in at.metric}["AI-Estimated Band"] == "6.0 / 9.0"


def test_changed_general_task_identifies_previous_report():
    at = saved_app()
    at.text_area[0].set_value("A different assignment.").run()
    button(at, "View previous assessment").click().run()
    assert not at.exception
    assert any("draft has changed" in w.value for w in at.warning)


def test_unresolved_feedback_visible_in_assessment():
    at = saved_app()
    record = at.session_state["analysis"]
    record["data"]["errors"][0]["original"] = "not present"
    at.session_state["analysis"] = record
    button(at, "View previous assessment").click().run()
    assert not at.exception
    assert any("need location verification" in w.value for w in at.warning)
    assert "Needs verification" in set(at.dataframe[0].value["Status"])
    assert not at.code


def test_failure_keeps_draft_and_previous_report(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    def fail(**kw):
        raise RuntimeError("Simulated service failure")
    monkeypatch.setattr("src.analyzer.analyze", fail)
    at = saved_app()
    button(at, "Check writing").click().run()
    assert not at.exception
    assert at.error
    assert at.text_area[1].value == EXAMPLE_INPUT["student_writing"]
    assert not at.metric
    button(at, "View previous assessment").click().run()
    assert not at.exception
    assert len(at.metric) == 3


def test_clear_requires_confirmation_and_preserves_previous_report():
    at = saved_app()
    button(at, "Confirm clear").click().run()
    assert not at.exception
    assert at.text_area[0].value == at.text_area[1].value == ""
    assert at.session_state["analysis"]["writing"] == EXAMPLE_INPUT["student_writing"]


def test_random_replaces_immediately_when_empty():
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    button(at, "Random").click().run()
    assert not at.exception
    assert at.text_area[0].value
    assert at.session_state["task_source"] == "bank"
    assert not any(b.label == "Replace" for b in at.button)


def test_random_replacement_can_be_cancelled_or_confirmed():
    at = saved_app()
    at.text_area[0].set_value("My original task").run()
    button(at, "Random").click().run()
    assert not at.exception
    assert at.text_area[0].value == "My original task"
    button(at, "Cancel").click().run()
    assert at.text_area[0].value == "My original task"
    button(at, "Random").click().run()
    candidate = at.session_state["task_candidate"]["prompt"]
    button(at, "Replace").click().run()
    assert not at.exception
    assert at.text_area[0].value == candidate
    assert at.text_area[1].value == EXAMPLE_INPUT["student_writing"]


def test_random_confirms_when_only_a_task_exists():
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.text_area[0].set_value("An existing task").run()
    button(at, "Random").click().run()
    assert not at.exception
    assert button(at, "Replace")
    assert at.text_area[0].value == "An existing task"


def test_focus_hides_tools_and_preserves_the_draft():
    at = saved_app()
    at.text_area[0].set_value("Keep this task").run()
    at.toggle[0].set_value(True).run()
    assert not at.exception
    assert len(at.text_area) == 1
    assert at.text_area[0].value == EXAMPLE_INPUT["student_writing"]
    assert not any(b.label == "Random" for b in at.button)
    assert not at.radio
    at.text_area[0].set_value("An edited focused draft.").run()
    at.toggle[0].set_value(False).run()
    assert not at.exception
    assert at.text_area[0].value == "Keep this task"
    assert at.text_area[1].value == "An edited focused draft."


def test_sample_metadata_is_not_sent_to_the_assessment(monkeypatch):
    calls = []
    def analyze(**kwargs):
        calls.append(kwargs)
        return mock_result()
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setattr("src.analyzer.analyze", analyze)
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    button(at, "Load sample").click().run()
    writing = at.text_area[1].value
    button(at, "Check writing").click().run()
    assert not at.exception
    assert calls[0]["text"] == writing
    assert set(calls[0]) == {
        "text", "rubric_type", "writing_prompt", "suggestions_enabled", "api_key", "model"
    }


def test_unavailable_task_bank_keeps_manual_writing_usable(monkeypatch):
    def unavailable():
        raise ValueError("Invalid bank")
    monkeypatch.setattr("app_pages.writing.load_tasks", unavailable)
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception
    button(at, "Random").click().run()
    assert any("question bank is unavailable" in e.value for e in at.error)
    at.text_area[1].set_value("A manually entered response.").run()
    assert not button(at, "Check writing").disabled


def test_switching_modes_restores_the_task_for_each_mode():
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.text_area[0].set_value("Write a personal letter.").run()
    at.radio[0].set_value("ielts_task2").run()
    at.text_area[0].set_value("Discuss both views on public transport.").run()
    at.radio[0].set_value("general").run()
    assert at.text_area[0].value == "Write a personal letter."
    at.radio[0].set_value("ielts_task2").run()
    assert at.text_area[0].value == "Discuss both views on public transport."
    assert not at.exception


def test_cancel_sample_replacement_preserves_task_and_writing():
    at = saved_app()
    at.text_area[0].set_value("Keep my assignment.").run()
    button(at, "Load sample").click().run()
    assert at.text_area[1].value == EXAMPLE_INPUT["student_writing"]
    button(at, "Cancel").click().run()
    assert at.text_area[0].value == "Keep my assignment."
    assert at.text_area[1].value == EXAMPLE_INPUT["student_writing"]
    assert not at.exception


def test_busy_service_explains_retry_without_losing_the_draft(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    class BusyError(Exception):
        code = 503
    def fail(**kwargs):
        raise BusyError("High demand")
    monkeypatch.setattr("src.analyzer.analyze", fail)
    at = saved_app()
    button(at, "Check writing").click().run()
    assert any("Gemini is busy" in e.value for e in at.error)
    assert at.text_area[1].value == EXAMPLE_INPUT["student_writing"]
    assert not at.exception
