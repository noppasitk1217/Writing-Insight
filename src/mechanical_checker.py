"""Deterministic high-precision mechanical error checker and span-safe merger."""

import re
from typing import Any

from src.location_matcher import _paragraph_spans, _sentence_spans

_SPACE_BEFORE_PUNCT_RE = re.compile(r"([A-Za-z0-9\)\"'])[ \t]+([,.;:!?])")
_DOUBLE_PERIOD_RE = re.compile(r"\b([A-Za-z0-9]+)\.\.(?!\.)")
_REPEATED_WORD_RE = re.compile(r"\b([A-Za-z]+)[ \t]+\1\b", re.IGNORECASE)
_LOWERCASE_I_RE = re.compile(r"(?<![A-Za-z0-9'’\.(])i(?![A-Za-z0-9'’\.)])")
_LOWERCASE_I_CONTRACTION_RE = re.compile(r"\bi('(?:m|ve|ll|d))\b")
_SENTENCE_START_LOWER_RE = re.compile(r'^[\s"\'(\[]*([a-z][a-zA-Z]*)')
_LOWERCASE_CALENDAR_RE = re.compile(
    r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"january|february|april|june|july|august|september|october|november|december)\b"
)

_ALLOWED_REPEATED_WORDS = frozenset({"had", "that"})

# Only unambiguous predicate adjectives in complete declarative sentences.
# A linking verb is missing, but its tense can depend on earlier paragraphs.
_BARE_PREDICATE = re.compile(
    r"(I|He|She|It|We|You|They)\s+(?:(?:very|quite|really)\s+)?"
    r"(?:naughty|happy|unhappy|angry|hungry|thirsty|nervous|afraid|proud|jealous)"
    r"(?=[.!]?\s*$)"
)


def _spans_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    """Return True if two source spans overlap or share the exact same insertion point."""
    if a_start == a_end and b_start == b_end:
        return a_start == b_start
    if a_start == a_end:
        return b_start <= a_start <= b_end
    if b_start == b_end:
        return a_start <= b_start <= a_end
    return a_start < b_end and b_start < a_end


def detect_mechanical_errors(text: str) -> list[dict[str, Any]]:
    """Detect high-precision mechanical errors on the immutable source text."""
    candidates: list[dict[str, Any]] = []

    for p_idx, (p_start, p_end) in enumerate(_paragraph_spans(text), 1):
        for s_idx, (s_start, s_end) in enumerate(_sentence_spans(text, p_start, p_end), 1):
            sent_text = text[s_start:s_end]

            def _add(
                rel_start: int,
                rel_end: int,
                original: str,
                correction: str,
                error_type: str,
                explanation: str,
            ) -> None:
                candidates.append(
                    {
                        "paragraph": p_idx,
                        "sentence": s_idx,
                        "occurrence": 1,
                        "operation": "replace",
                        "original": original,
                        "correction": correction,
                        "error_type": error_type,
                        "explanation": explanation,
                        "anchor_left": "",
                        "anchor_right": "",
                        "start": s_start + rel_start,
                        "end": s_start + rel_end,
                        "resolution_status": "matched",
                    }
                )

            predicate = _BARE_PREDICATE.match(sent_text)
            if predicate:
                subject = predicate[1]
                verb = {"I": "am", "He": "is", "She": "is", "It": "is"}.get(subject, "are")
                _add(0, predicate.end(), predicate[0],
                     subject + " " + verb + predicate[0][len(subject):], "Grammar",
                     "Supply a linking verb before the adjective. This example uses the present tense. Check the intended time.")
                candidates[-1]["resolution_status"] = "review_tense"

            # 1. Space before punctuation
            for m in _SPACE_BEFORE_PUNCT_RE.finditer(sent_text):
                _add(
                    m.start(),
                    m.end(),
                    m.group(0),
                    m.group(1) + m.group(2),
                    "Punctuation",
                    "Remove the extra space before the punctuation mark.",
                )

            # 2. Doubled period (excluding '...')
            for m in _DOUBLE_PERIOD_RE.finditer(sent_text):
                _add(
                    m.start(),
                    m.end(),
                    m.group(0),
                    m.group(1) + ".",
                    "Punctuation",
                    "Use a single period at the end of the sentence.",
                )

            # 3. Accidental adjacent repeated word
            for m in _REPEATED_WORD_RE.finditer(sent_text):
                word = m.group(1)
                if word.lower() in _ALLOWED_REPEATED_WORDS:
                    continue
                _add(
                    m.start(),
                    m.end(),
                    m.group(0),
                    word,
                    "Repetition",
                    f"Remove the accidentally repeated word '{word}'.",
                )

            # 4. Lowercase pronoun 'i' and contractions
            for m in _LOWERCASE_I_RE.finditer(sent_text):
                _add(
                    m.start(),
                    m.end(),
                    "i",
                    "I",
                    "Capitalization",
                    "Always capitalize the English pronoun 'I'.",
                )
            for m in _LOWERCASE_I_CONTRACTION_RE.finditer(sent_text):
                _add(
                    m.start(),
                    m.end(),
                    m.group(0),
                    "I" + m.group(1),
                    "Capitalization",
                    "Always capitalize the English pronoun 'I' in contractions.",
                )

            # 5. Lowercase sentence start
            start_match = _SENTENCE_START_LOWER_RE.match(sent_text)
            if start_match:
                first_word = start_match.group(1)
                if not (first_word == "i" and len(first_word) == 1):
                    _add(
                        start_match.start(1),
                        start_match.end(1),
                        first_word,
                        first_word[0].upper() + first_word[1:],
                        "Capitalization",
                        "Capitalize the first word of a sentence.",
                    )

            # 6. Lowercase days of week and unambiguous months
            for m in _LOWERCASE_CALENDAR_RE.finditer(sent_text):
                word = m.group(1)
                _add(
                    m.start(),
                    m.end(),
                    word,
                    word.capitalize(),
                    "Capitalization",
                    f"Capitalize the proper noun '{word.capitalize()}'.",
                )

    # Sort and keep non-overlapping mechanical findings
    candidates.sort(key=lambda item: (item["start"], item["end"]))
    non_overlapping: list[dict[str, Any]] = []
    for item in candidates:
        if any(
            _spans_overlap(item["start"], item["end"], kept["start"], kept["end"])
            for kept in non_overlapping
        ):
            continue
        non_overlapping.append(item)

    return non_overlapping


def merge_resolved_errors(
    llm_errors: list[dict[str, Any]],
    mechanical_errors: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge deterministic mechanical findings with LLM errors without duplicating spans."""
    combined: list[dict[str, Any]] = [dict(err) for err in llm_errors]

    matched_spans = [
        (int(err["start"]), int(err["end"]))
        for err in combined
        if err.get("resolution_status") in {"matched", "conflicting_edits", "review_capitalization"}
        and err.get("start") is not None
        and err.get("end") is not None
    ]

    for mech in mechanical_errors:
        m_start = int(mech["start"])
        m_end = int(mech["end"])
        if any(_spans_overlap(m_start, m_end, s, e) for s, e in matched_spans):
            continue
        combined.append(dict(mech))
        matched_spans.append((m_start, m_end))

    indexed = list(enumerate(combined))
    indexed.sort(
        key=lambda pair: (
            int(pair[1].get("paragraph", 10**9)),
            int(pair[1].get("sentence", 10**9)),
            pair[1].get("start") is None,
            pair[1]["start"] if pair[1].get("start") is not None else 10**12,
            pair[0],
        )
    )

    result: list[dict[str, Any]] = []
    for error_id, (_, item) in enumerate(indexed, 1):
        item["error_id"] = error_id
        result.append(item)
    return result
