"""Score calculation, Pandas DataFrame builders, CSV export, and safe HTML rendering."""

from decimal import Decimal, ROUND_HALF_UP
import html
from typing import Any

import pandas as pd

from src.config import (
    ERROR_CSV_COLUMNS,
    GENERAL_CRITERIA,
    IELTS_CRITERIA,
    RUBRIC_CSV_COLUMNS,
)


def compute_general_total(assessment: list[dict[str, Any]]) -> int:
    """Compute the /20 total score for General Writing mode."""
    return sum(int(item["score"]) for item in assessment)


def compute_ielts_overall_band(assessment: list[dict[str, Any]]) -> float:
    """Average the four IELTS criteria and round to the nearest 0.5 (half-up)."""
    total = sum(Decimal(str(item["score"])) for item in assessment)
    avg = total / Decimal("4")
    doubled = (avg * Decimal("2")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return float(doubled / Decimal("2"))


def build_errors_dataframe(resolved_errors: list[dict[str, Any]]) -> pd.DataFrame:
    """Build feedback rows with a location verification status for display and export."""
    columns = list(ERROR_CSV_COLUMNS)
    if not resolved_errors:
        return pd.DataFrame(columns=columns)

    rows = []
    for err in resolved_errors:
        original = err.get("original", "")
        correction = err.get("correction", "")
        rows.append(
            {
                "No.": err.get("error_id"),
                "Location": f"P{err.get('paragraph')} S{err.get('sentence')}",
                "Original": original if original else "(missing)",
                "Correction": correction if correction else "(delete)",
                "Category": err.get("error_type", ""),
                "Explanation": err.get("explanation", ""),
                "Status": {
                    "matched": "Location verified",
                    "conflicting_edits": "Review overlapping edits",
                    "review_capitalization": "Review capitalization",
                    "review_tense": "Check intended tense",
                    "review_edit": "Review punctuation removal",
                    "review_meaning": "Review intended meaning",
                }.get(err.get("resolution_status"), "Needs verification"),
            }
        )
    return pd.DataFrame(rows, columns=columns)


def build_display_errors_dataframe(resolved_errors: list[dict[str, Any]]) -> pd.DataFrame:
    """Build the Streamlit feedback table with the same columns as the CSV report."""
    return build_errors_dataframe(resolved_errors)


def build_rubric_dataframe(
    assessment: list[dict[str, Any]], rubric_type: str | None = None
) -> pd.DataFrame:
    """Build the rubric DataFrame ordered consistently by rubric criteria."""
    columns = list(RUBRIC_CSV_COLUMNS)
    if not assessment:
        return pd.DataFrame(columns=columns)

    if rubric_type == "general":
        order = {name: idx for idx, name in enumerate(GENERAL_CRITERIA)}
    elif rubric_type == "ielts_task2":
        order = {name: idx for idx, name in enumerate(IELTS_CRITERIA)}
    else:
        order = {item["criterion"]: idx for idx, item in enumerate(assessment)}

    sorted_items = sorted(
        assessment, key=lambda item: order.get(item["criterion"], 999)
    )
    rows = [
        {
            "Criterion": item.get("criterion", ""),
            "Score": item.get("score", ""),
            "Reason": item.get("reason", ""),
        }
        for item in sorted_items
    ]
    return pd.DataFrame(rows, columns=columns)


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize a Pandas DataFrame to UTF-8 with BOM CSV bytes for Excel compatibility."""
    return df.to_csv(index=False).encode("utf-8-sig")


def render_highlighted_text_html(
    text: str,
    resolved_errors: list[dict[str, Any]],
    max_height_px: int | None = 360,
) -> str:
    """Render immutable source text with accessible, theme-independent highlights."""
    matched = [
        err
        for err in resolved_errors
        if err.get("resolution_status") == "matched"
        and err.get("start") is not None
        and err.get("end") is not None
    ]
    matched.sort(key=lambda err: (err["start"], err["end"], err.get("error_id", 0)))

    chunks: list[str] = []
    cursor = 0

    for err in matched:
        start = int(err["start"])
        end = int(err["end"])
        if start < cursor or start < 0 or end > len(text):
            continue

        if start > cursor:
            chunks.append(html.escape(text[cursor:start]).replace("\n", "<br>"))

        err_id = err.get("error_id", "")
        err_type = err.get("error_type", "")
        orig = err.get("original", "")
        corr = err.get("correction", "")
        expl = err.get("explanation", "")
        op = err.get("operation", "replace")

        if op == "insert":
            tooltip = html.escape(f"#{err_id} [{err_type}] Insert '{corr}': {expl}", quote=True)
            badge_text = html.escape(f"[+{corr}]")
            chunks.append(
                f'<span title="{tooltip}" '
                'style="background-color:#2F4B41;color:#C5E5D6;'
                'border:1px solid #81B69D;border-radius:4px;padding:1px 4px;'
                'margin:0 2px;font-weight:600;font-size:0.9em;">'
                f"{badge_text}</span>"
            )
            cursor = start
        else:
            target_label = corr if corr else "(delete)"
            tooltip = html.escape(
                f"#{err_id} [{err_type}] '{orig}' -> '{target_label}': {expl}",
                quote=True,
            )
            span_html = html.escape(text[start:end]).replace("\n", "<br>")
            chunks.append(
                f'<mark title="{tooltip}" '
                'style="background-color:#51472F;color:#F1D6A3;'
                'border-bottom:2px solid #C6A56C;border-radius:3px;padding:1px 3px;">'
                f"{span_html}</mark>"
            )
            cursor = end

    if cursor < len(text):
        chunks.append(html.escape(text[cursor:]).replace("\n", "<br>"))

    height_style = f"max-height:{max_height_px}px;overflow-y:auto;" if max_height_px else ""
    return (
        '<div style="font-family:inherit;line-height:1.75;padding:14px 16px;'
        f'background-color:transparent;color:inherit;border:1px solid #536168;overflow-wrap:anywhere;'
        f'border-radius:10px;{height_style}">'
        + "".join(chunks)
        + "</div>"
    )


def count_error_categories(resolved_errors: list[dict[str, Any]]) -> dict[str, int]:
    """Count detected errors per category, sorted by frequency descending then name."""
    counts: dict[str, int] = {}
    for err in resolved_errors:
        category = str(err.get("error_type") or "").strip()
        if category:
            counts[category] = counts.get(category, 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))


def apply_matched_corrections(
    text: str, resolved_errors: list[dict[str, Any]]
) -> str:
    """Apply verified non-overlapping corrections onto immutable text for draft preview."""
    matched = [
        err
        for err in resolved_errors
        if err.get("resolution_status") == "matched"
        and err.get("start") is not None
        and err.get("end") is not None
    ]
    matched.sort(key=lambda err: (err["start"], err["end"], err.get("error_id", 0)))

    chunks: list[str] = []
    cursor = 0

    for err in matched:
        start = int(err["start"])
        end = int(err["end"])
        if start < cursor or start < 0 or end > len(text):
            continue

        if start > cursor:
            chunks.append(text[cursor:start])

        op = err.get("operation", "replace")
        corr = str(err.get("correction") or "")

        if op == "delete":
            if (
                (start > 0 and text[start - 1] == " " and end < len(text) and text[end] == " ")
                or (start == 0 and end < len(text) and text[end] == " ")
            ):
                cursor = end + 1
            else:
                cursor = end
        elif op == "insert":
            if corr:
                before_char = text[start - 1] if start > 0 else ""
                after_char = text[start] if start < len(text) else ""
                need_left_space = bool(
                    before_char
                    and not before_char.isspace()
                    and before_char not in "(\"'["
                    and corr[0].isalnum()
                )
                need_right_space = bool(
                    after_char
                    and not after_char.isspace()
                    and after_char not in ".,;:!?)\"']"
                    and corr[-1].isalnum()
                )
                if need_left_space:
                    chunks.append(" ")
                chunks.append(corr)
                if need_right_space:
                    chunks.append(" ")
            cursor = start
        else:
            chunks.append(corr)
            cursor = end

    if cursor < len(text):
        chunks.append(text[cursor:])

    return "".join(chunks)
