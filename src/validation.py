"""Input validation and JSON schema + semantic validation for model responses."""

from dataclasses import dataclass
import json
import math
from typing import Any

from jsonschema import Draft202012Validator, validate

from src.config import (
    GENERAL_CRITERIA,
    IELTS_CRITERIA,
    IELTS_MIN_WORDS,
    PROTOTYPE_LONG_ESSAY_WORDS,
    SCHEMAS_DIR,
)

SCHEMA: dict[str, Any] = json.loads(
    (SCHEMAS_DIR / "analysis_response.schema.json").read_text(encoding="utf-8")
)


@dataclass(frozen=True)
class InputValidationResult:
    """Result of validating user inputs before calling Gemini."""

    is_valid: bool
    word_count: int
    blocking_errors: list[str]
    warnings: list[str]


def count_words(text: str) -> int:
    """Return whitespace-delimited token count (not an official exam word count)."""
    if not text:
        return 0
    return len(text.split())


def is_primarily_non_english(text: str) -> bool:
    """Heuristically detect whether text is primarily non-ASCII-alphabetic."""
    alpha_chars = [ch for ch in text if ch.isalpha()]
    if len(alpha_chars) < 10:
        return False
    ascii_letters = sum(1 for ch in alpha_chars if "a" <= ch.lower() <= "z")
    return (ascii_letters / len(alpha_chars)) < 0.70


def validate_inputs(
    text: str, rubric_type: str, writing_prompt: str | None
) -> InputValidationResult:
    """Validate submission inputs and produce blocking errors and soft warnings."""
    blocking_errors: list[str] = []
    warnings: list[str] = []
    word_count = count_words(text)

    if rubric_type not in ("general", "ielts_task2"):
        blocking_errors.append("Unsupported assessment mode selected.")

    has_writing = bool(text and text.strip())
    if not has_writing:
        blocking_errors.append("Please enter English writing.")

    if rubric_type == "ielts_task2" and not (writing_prompt and writing_prompt.strip()):
        blocking_errors.append("Please provide the IELTS Task 2 writing question.")

    if has_writing:
        if rubric_type == "ielts_task2" and word_count < IELTS_MIN_WORDS:
            warnings.append(
                f"This Task 2 response is {word_count} words, which is shorter than "
                f"{IELTS_MIN_WORDS} words (whitespace-based app count). Reliability is reduced."
            )
        if word_count > PROTOTYPE_LONG_ESSAY_WORDS:
            warnings.append(
                f"This submission is {word_count} words (above the {PROTOTYPE_LONG_ESSAY_WORDS}-word "
                "prototype guideline; not an official exam word cap). Processing may take longer."
            )
        if is_primarily_non_english(text):
            warnings.append(
                "This application is designed for English writing; the input appears "
                "to contain substantial non-English text."
            )

    return InputValidationResult(
        is_valid=len(blocking_errors) == 0,
        word_count=word_count,
        blocking_errors=blocking_errors,
        warnings=warnings,
    )


def validate_analysis(
    data: dict[str, Any], rubric_type: str, suggestions_enabled: bool
) -> None:
    """Validate response JSON against local schema and semantic rules."""
    validate(instance=data, schema=SCHEMA, cls=Draft202012Validator)

    if data["rubric_type"] != rubric_type:
        raise ValueError("Unexpected rubric_type in the model response.")

    expected_criteria = GENERAL_CRITERIA if rubric_type == "general" else IELTS_CRITERIA
    actual_criteria = [item["criterion"] for item in data["assessment"]]
    if len(actual_criteria) != 4 or len(set(actual_criteria)) != 4 or set(actual_criteria) != set(expected_criteria):
        raise ValueError("Unexpected or duplicate rubric criteria in assessment.")

    for entry in data["assessment"]:
        score = entry["score"]
        if rubric_type == "general":
            if type(score) is not int or not (0 <= score <= 5):
                raise ValueError("General scores must be integers from 0 through 5.")
        elif rubric_type == "ielts_task2":
            if type(score) not in (int, float) or not math.isfinite(score) or not (0 <= score <= 9):
                raise ValueError("IELTS estimates must be finite numbers from 0 through 9.")

    suggestions = data["suggestions"]
    if not suggestions_enabled and suggestions:
        raise ValueError("Suggestions were returned when disabled.")
    if suggestions_enabled:
        for tip in suggestions:
            if not isinstance(tip, str) or not tip.strip():
                raise ValueError("Each suggestion must be a non-empty string.")

    for err in data["errors"]:
        action = err["operation"]
        original = err["original"]
        correction = err["correction"]
        anchor_left = err["anchor_left"]
        anchor_right = err["anchor_right"]

        if action == "replace":
            valid = bool(original) and bool(correction)
        elif action == "delete":
            valid = bool(original) and not correction
        elif action == "insert":
            valid = not original and bool(correction) and (bool(anchor_left) or bool(anchor_right))
        else:
            valid = False

        if not valid:
            raise ValueError("Error record has inconsistent operation/anchor fields.")
