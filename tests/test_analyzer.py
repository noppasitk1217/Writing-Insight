"""Tests for Gemini prompt construction, JSON parsing, retry, and usage extraction."""

import copy
import json
from types import SimpleNamespace

import pytest

from src.analyzer import analyze, build_gemini_response_schema, build_request_payload
from src.config import FIXTURES_DIR
from src.rubrics import read_instructions

EXAMPLE_RESPONSE = json.loads(
    (FIXTURES_DIR / "example_response_general.json").read_text(encoding="utf-8")
)


class _FakeModels:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        nxt = self._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


class _FakeClient:
    def __init__(self, responses):
        self.models = _FakeModels(responses)


def _make_response(text, finish_reason="STOP", prompt_tokens=100, cand_tokens=50):
    return SimpleNamespace(
        text=text,
        candidates=[SimpleNamespace(finish_reason=finish_reason)],
        usage_metadata=SimpleNamespace(
            prompt_token_count=prompt_tokens,
            candidates_token_count=cand_tokens,
            total_token_count=(prompt_tokens or 0) + (cand_tokens or 0),
        ),
    )


def test_analyze_general_sends_only_general_rubric_and_system_instruction():
    fenced_json = "```json\n" + json.dumps(EXAMPLE_RESPONSE) + "\n```"
    client = _FakeClient([_make_response(fenced_json)])

    result = analyze(
        text="My brother go to school everyday.",
        rubric_type="general",
        writing_prompt="Describe your brother's school routine.",
        suggestions_enabled=False,
        api_key="dummy-key",
        model="gemini-3.5-flash-lite",
        client=client,
    )

    assert result.attempts == 1
    assert result.truncated is False
    assert result.usage["prompt_token_count"] == 100
    assert result.usage["candidates_token_count"] == 50
    assert result.usage["total_token_count"] == 150

    call = client.models.calls[0]
    assert "General Writing Rubric" in call["contents"]
    assert "IELTS Writing Task 2" not in call["contents"]
    assert "Describe your brother's school routine." in call["contents"]
    assert "student_writing" in call["contents"]
    assert "Priority 1:" in call["config"].system_instruction
    assert call["config"].response_mime_type == "application/json"
    assert call["config"].response_json_schema is not None
    assert call["config"].response_json_schema["properties"]["rubric_type"]["enum"] == ["general"]


def test_build_gemini_response_schema_general_and_ielts():
    gen_schema = build_gemini_response_schema("general", False)
    assert "$schema" not in gen_schema
    assert "minLength" not in json.dumps(gen_schema)
    assert gen_schema["properties"]["rubric_type"]["enum"] == ["general"]
    assert gen_schema["properties"]["assessment"]["items"]["properties"]["score"] == {
        "type": "integer",
        "minimum": 0,
        "maximum": 5,
    }
    assert gen_schema["properties"]["suggestions"]["maxItems"] == 0
    assert gen_schema["properties"]["review"]["required"] == [
        "paragraphs_reviewed",
        "sentences_reviewed",
        "review_complete",
    ]

    ielts_schema = build_gemini_response_schema("ielts_task2", True)
    assert ielts_schema["properties"]["rubric_type"]["enum"] == ["ielts_task2"]
    assert ielts_schema["properties"]["assessment"]["items"]["properties"]["score"] == {
        "type": "number",
        "minimum": 0,
        "maximum": 9,
    }
    assert ielts_schema["properties"]["suggestions"]["maxItems"] == 2


def test_analyze_ielts_sends_only_ielts_rubric_and_prompt():
    ielts_resp = {
        "rubric_type": "ielts_task2",
        "assessment": [
            {"criterion": "Task Response", "score": 6.5, "reason": "Covers prompt."},
            {"criterion": "Coherence & Cohesion", "score": 6.5, "reason": "Clear flow."},
            {"criterion": "Lexical Resource", "score": 6.0, "reason": "Adequate words."},
            {"criterion": "Grammatical Range & Accuracy", "score": 6.0, "reason": "Few slips."},
        ],
        "errors": [],
        "suggestions": ["Add examples."],
        "review": {"paragraphs_reviewed": 1, "sentences_reviewed": 2, "review_complete": True},
    }
    for entry in ielts_resp["assessment"]:
        entry["reason"] = '[P1 S1] ' + entry["reason"]
    invented = copy.deepcopy(ielts_resp)
    invented["assessment"][1]["reason"] = '[P1 S1] The link "In addition" connects ideas.'
    client = _FakeClient([_make_response(json.dumps(invented)), _make_response(json.dumps(ielts_resp))])

    result = analyze(
        text="Sample essay text.",
        rubric_type="ielts_task2",
        writing_prompt="Discuss both views.",
        suggestions_enabled=True,
        api_key="dummy-key",
        client=client,
    )

    assert result.data["rubric_type"] == "ielts_task2"
    assert result.attempts == 2
    assert "failed verification" in client.models.calls[1]["contents"]
    assert all("“Sample essay text.”" in item["reason"] for item in result.data["assessment"])
    call = client.models.calls[0]
    assert "IELTS Writing Task 2" in call["contents"]
    assert "General Writing Rubric" not in call["contents"]
    assert "Discuss both views." in call["contents"]


def test_analyze_retries_once_on_invalid_json_and_succeeds():
    client = _FakeClient(
        [
            _make_response("{not valid json"),
            _make_response(json.dumps(EXAMPLE_RESPONSE)),
        ]
    )

    result = analyze(
        text="My brother go to school everyday.",
        rubric_type="general",
        writing_prompt=None,
        suggestions_enabled=False,
        api_key="dummy-key",
        client=client,
        max_retries=1,
    )

    assert result.attempts == 2
    assert len(client.models.calls) == 2


def test_analyze_retries_once_on_schema_validation_error_and_succeeds():
    bad_review = copy.deepcopy(EXAMPLE_RESPONSE)
    bad_review["review"] = {"review_complete": True, "total_errors_detected": 4}
    client = _FakeClient(
        [
            _make_response(json.dumps(bad_review)),
            _make_response(json.dumps(EXAMPLE_RESPONSE)),
        ]
    )

    result = analyze(
        text="My brother go to school everyday.",
        rubric_type="general",
        writing_prompt=None,
        suggestions_enabled=False,
        api_key="dummy-key",
        client=client,
        max_retries=1,
    )

    assert result.attempts == 2
    assert len(client.models.calls) == 2


def test_build_request_payload_includes_numbered_sentences_and_prompt_checklist():
    payload = build_request_payload(
        text="First sentence. Second sentence.\n\nThird sentence.",
        rubric_type="general",
        writing_prompt=None,
        suggestions_enabled=True,
    )
    assert payload["structure_summary"] == {"total_paragraphs": 2, "total_sentences": 3}
    assert payload["numbered_sentences"] == [
        {"paragraph": 1, "sentence": 1, "text": "First sentence."},
        {"paragraph": 1, "sentence": 2, "text": "Second sentence."},
        {"paragraph": 2, "sentence": 1, "text": "Third sentence."},
    ]

    instructions = read_instructions()
    assert "Priority 1:" in instructions
    assert "numbered_sentences" in instructions
    assert "Mandatory second pass" in instructions


def test_analyze_empty_max_tokens_raises_clear_error():
    client = _FakeClient([_make_response("", finish_reason="MAX_TOKENS")])

    with pytest.raises(ValueError, match="MAX_TOKENS"):
        analyze(
            text="Some text.",
            rubric_type="general",
            writing_prompt=None,
            suggestions_enabled=False,
            api_key="dummy-key",
            client=client,
            max_retries=0,
        )
