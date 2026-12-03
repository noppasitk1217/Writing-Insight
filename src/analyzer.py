"""Single-request Gemini integration, JSON parsing, and bounded retry handling."""

import copy
from dataclasses import dataclass
import json
import re
import ssl
import time
from typing import Any

from jsonschema import ValidationError

from src.config import DEFAULT_MODEL, ERROR_TYPES, GENERAL_CRITERIA, IELTS_CRITERIA
from src.location_matcher import extract_numbered_sentences
from src.rubrics import read_instructions, read_rubric
from src.validation import SCHEMA, validate_analysis

_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)
_UNSUPPORTED_GEMINI_SCHEMA_KEYS = frozenset({"$schema", "minLength"})


@dataclass(frozen=True)
class AnalysisResult:
    """Structured result and diagnostics returned by a Gemini analysis run."""

    data: dict[str, Any]
    model: str
    latency_s: float
    usage: dict[str, int | None]
    finish_reason: str | None
    truncated: bool
    attempts: int


def _strip_unsupported_schema_keywords(node: Any) -> Any:
    """Recursively strip JSON Schema keywords unsupported by Gemini response_json_schema."""
    if isinstance(node, dict):
        return {
            key: _strip_unsupported_schema_keywords(val)
            for key, val in node.items()
            if key not in _UNSUPPORTED_GEMINI_SCHEMA_KEYS
        }
    if isinstance(node, list):
        return [_strip_unsupported_schema_keywords(item) for item in node]
    return node


def build_gemini_response_schema(
    rubric_type: str, suggestions_enabled: bool
) -> dict[str, Any]:
    """Build a mode-specific JSON schema compatible with Gemini response_json_schema."""
    schema = _strip_unsupported_schema_keywords(copy.deepcopy(SCHEMA))
    criteria = list(GENERAL_CRITERIA if rubric_type == "general" else IELTS_CRITERIA)

    schema["properties"]["rubric_type"]["enum"] = [rubric_type]
    assessment_props = schema["properties"]["assessment"]["items"]["properties"]
    assessment_props["criterion"]["enum"] = criteria
    if rubric_type == "general":
        assessment_props["score"] = {"type": "integer", "minimum": 0, "maximum": 5}
    else:
        assessment_props["score"] = {"type": "number", "minimum": 0, "maximum": 9}

    schema["properties"]["suggestions"]["maxItems"] = 2 if suggestions_enabled else 0
    return schema


def build_request_payload(
    *,
    text: str,
    rubric_type: str,
    writing_prompt: str | None,
    suggestions_enabled: bool,
) -> dict[str, Any]:
    """Build the JSON data payload containing only the selected rubric and untrusted essay."""
    criteria = list(GENERAL_CRITERIA if rubric_type == "general" else IELTS_CRITERIA)
    numbered = extract_numbered_sentences(text)
    return {
        "rubric_type": rubric_type,
        "writing_prompt": (writing_prompt or "").strip() or None,
        "include_suggestions": suggestions_enabled,
        "rubric_descriptors": read_rubric(rubric_type),
        "structure_summary": {
            "total_paragraphs": max((item["paragraph"] for item in numbered), default=0),
            "total_sentences": len(numbered),
        },
        "numbered_sentences": numbered,
        "student_writing": text,
        "response_schema_contract": {
            "required_top_level_keys": list(SCHEMA["required"]),
            "expected_criteria_names": criteria,
            "allowed_operations": ["replace", "insert", "delete"],
            "allowed_error_types": list(ERROR_TYPES),
        },
        "expected_response_json_schema": build_gemini_response_schema(
            rubric_type, suggestions_enabled
        ),
    }


def build_user_prompt(payload: dict[str, Any]) -> str:
    """Wrap the structured request payload with explicit data framing."""
    return (
        "Analyze the untrusted student writing inside INPUT_DATA_AS_JSON below "
        "and return one JSON object strictly matching the contract.\n\n"
        "INPUT_DATA_AS_JSON:\n"
        + json.dumps(payload, ensure_ascii=False)
    )


def _extract_usage(usage_metadata: Any) -> dict[str, int | None]:
    """Extract token counts safely from Gemini usage_metadata."""
    if usage_metadata is None:
        return {
            "prompt_token_count": None,
            "candidates_token_count": None,
            "total_token_count": None,
        }
    return {
        "prompt_token_count": getattr(usage_metadata, "prompt_token_count", None),
        "candidates_token_count": getattr(usage_metadata, "candidates_token_count", None),
        "total_token_count": getattr(usage_metadata, "total_token_count", None),
    }


def _extract_finish_reason(response: Any) -> str | None:
    """Extract candidate finish_reason safely as a string."""
    candidates = getattr(response, "candidates", None)
    if not candidates:
        return None
    reason = getattr(candidates[0], "finish_reason", None)
    return str(reason) if reason is not None else None


def _parse_json_response(raw_text: str) -> dict[str, Any]:
    """Parse JSON from model text, stripping optional markdown code fences."""
    cleaned = raw_text.strip()
    match = _CODE_FENCE_RE.match(cleaned)
    if match:
        cleaned = match.group(1).strip()
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("Model response JSON root must be an object.")
    return parsed


def _is_retryable_exception(exc: Exception) -> bool:
    """Determine whether an exception warrants one bounded retry."""
    if isinstance(exc, (json.JSONDecodeError, ValueError, ValidationError)):
        return True
    name = type(exc).__name__.lower()
    message = str(exc).lower()
    transient_markers = ("429", "rate", "quota", "timeout", "temporarily", "unavailable", "503", "500")
    return any(marker in name or marker in message for marker in transient_markers)


class _EvidenceError(ValueError):
    """A Task 2 criterion could not be grounded in the submitted essay."""


def _attach_ielts_evidence(assessment: list[dict[str, Any]], sentences: list[dict[str, Any]]) -> None:
    sources = {(s["paragraph"], s["sentence"]): s["text"] for s in sentences}
    for item in assessment:
        match = re.match(r"^\s*\[P(\d+)\s+S(\d+)\]\s*(.+)", item["reason"], re.I | re.S)
        source = sources.get((int(match[1]), int(match[2]))) if match else None
        if not source:
            raise _EvidenceError(f"{item['criterion']} needs a valid [P1 S2] reference from numbered_sentences.")
        explanation = match[3].strip()
        for quote in re.findall(r'["“]([^"”]+)["”]', explanation):
            if " ".join(quote.split()) not in " ".join(source.split()):
                raise _EvidenceError(f"{item['criterion']} must explain the cited sentence in your own words.")
        item["reason"] = f'{explanation} [P{match[1]} S{match[2]}] “{source}”'


def analyze(
    *,
    text: str,
    rubric_type: str,
    writing_prompt: str | None,
    suggestions_enabled: bool,
    api_key: str,
    model: str = DEFAULT_MODEL,
    client: Any = None,
    max_retries: int = 1,
    retry_delay: float | None = None,
) -> AnalysisResult:
    """Run one-request Gemini analysis with local validation and at most one bounded retry."""
    from google import genai
    from google.genai import types

    payload = build_request_payload(
        text=text,
        rubric_type=rubric_type,
        writing_prompt=writing_prompt,
        suggestions_enabled=suggestions_enabled,
    )
    user_prompt = build_user_prompt(payload)
    system_instruction = read_instructions()
    gemini_schema = build_gemini_response_schema(rubric_type, suggestions_enabled)

    active_client = client if client is not None else genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            client_args={"verify": ssl.create_default_context()},
            async_client_args={"verify": ssl.create_default_context()},
            timeout=90000,
        ),
    )
    effective_delay = (0.0 if client is not None else 1.5) if retry_delay is None else retry_delay
    total_allowed_attempts = 1 + max(0, max_retries)

    try:
        last_exc: Exception | None = None
        start_time = time.perf_counter()

        for attempt in range(1, total_allowed_attempts + 1):
            try:
                config = types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    response_json_schema=gemini_schema,
                    temperature=0.1,
                )
                response = active_client.models.generate_content(
                    model=model,
                    contents=user_prompt,
                    config=config,
                )
                finish_reason = _extract_finish_reason(response)
                truncated = bool(finish_reason and "MAX_TOKENS" in finish_reason.upper())
                raw_text = getattr(response, "text", None)

                if not raw_text:
                    reason_detail = f" (finish_reason={finish_reason})" if finish_reason else ""
                    raise ValueError(
                        f"The model returned no text; output may have been truncated or blocked{reason_detail}."
                    )

                data = _parse_json_response(raw_text)
                validate_analysis(data, rubric_type, suggestions_enabled)
                if rubric_type == "ielts_task2":
                    _attach_ielts_evidence(data["assessment"], payload["numbered_sentences"])

                latency_s = round(time.perf_counter() - start_time, 3)
                usage = _extract_usage(getattr(response, "usage_metadata", None))
                return AnalysisResult(
                    data=data,
                    model=model,
                    latency_s=latency_s,
                    usage=usage,
                    finish_reason=finish_reason,
                    truncated=truncated,
                    attempts=attempt,
                )
            except Exception as exc:
                last_exc = exc
                if attempt < total_allowed_attempts and _is_retryable_exception(exc):
                    if isinstance(exc, _EvidenceError):
                        user_prompt += f"\nPrevious assessment failed verification: {exc} Start every criterion reason with a valid [P# S#] source location."
                    if effective_delay > 0:
                        time.sleep(effective_delay)
                    continue
                raise

        assert last_exc is not None
        raise last_exc

    finally:
        if client is None:
            active_client.close()
