"""Application constants, paths, and rubric metadata."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
PROMPTS_DIR = ROOT_DIR / "prompts"
SCHEMAS_DIR = ROOT_DIR / "schemas"
FIXTURES_DIR = ROOT_DIR / "fixtures"

DEFAULT_DEVELOPER_NAME = "6980022222 Noppasit Kaewdee"
COURSE_NAME = "PROGRAMMING FOR NATURAL LANGUAGE PROCESSING"
DEFAULT_MODEL = "gemini-3.5-flash-lite"

IELTS_MIN_WORDS = 250
PROTOTYPE_LONG_ESSAY_WORDS = 700

GENERAL_CRITERIA = (
    "Grammar",
    "Lexical Resource",
    "Coherence & Cohesion",
    "Content & Idea Development",
)

IELTS_CRITERIA = (
    "Task Response",
    "Coherence & Cohesion",
    "Lexical Resource",
    "Grammatical Range & Accuracy",
)

ERROR_TYPES = (
    "Grammar",
    "Word Choice",
    "Collocation",
    "Spelling",
    "Punctuation",
    "Capitalization",
    "Connector",
    "Repetition",
    "Other",
)

ERROR_CSV_COLUMNS = (
    "No.",
    "Location",
    "Original",
    "Correction",
    "Category",
    "Explanation",
    "Status",
)

RUBRIC_CSV_COLUMNS = (
    "Criterion",
    "Score",
    "Reason",
)

IELTS_DESCRIPTORS_URL = "https://cdn.ielts.org/Guides/ielts-writing-band-descriptors.pdf"
