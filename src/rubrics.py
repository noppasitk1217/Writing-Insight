"""Helpers to load instructions, rubric Markdown files, and test fixtures."""

import json
from typing import Any

from src.config import FIXTURES_DIR, PROMPTS_DIR


def read_instructions() -> str:
    """Read the system instructions prompt from prompts/system_instructions.md."""
    return (PROMPTS_DIR / "system_instructions.md").read_text(encoding="utf-8")


def read_rubric(mode: str) -> str:
    """Read the selected rubric Markdown file for 'general' or 'ielts_task2'."""
    if mode == "general":
        file_name = "general_rubric.md"
    elif mode == "ielts_task2":
        file_name = "ielts_task2_rubric.md"
    else:
        raise ValueError(f"Unsupported rubric mode: {mode!r}")
    return (PROMPTS_DIR / file_name).read_text(encoding="utf-8")


def load_sample_cases(*, include_levelled: bool = False) -> list[dict[str, Any]]:
    """Load the original pilot cases, optionally with the graded practice essays."""
    payload = json.loads((FIXTURES_DIR / "writing_samples.json").read_text(encoding="utf-8"))
    cases = list(payload["cases"])
    if include_levelled:
        practice = json.loads((FIXTURES_DIR / "levelled_writing_samples.json").read_text(encoding="utf-8"))
        cases.extend(practice["cases"])
    for case in cases:
        essay_path = (FIXTURES_DIR / case["essay_file"]).resolve()
        if not essay_path.is_relative_to((FIXTURES_DIR / "samples").resolve()):
            raise ValueError(f"Sample path is outside the sample directory: {case['case_id']}")
        case["student_writing"] = essay_path.read_text(encoding="utf-8-sig")
    cases.sort(key=lambda case: case["case_id"])
    return cases
