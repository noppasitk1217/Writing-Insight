"""Conservative, immutable-source position resolution for detected errors."""

import re
from typing import Any

# Abbreviations that should not trigger a sentence boundary even before capitalized words.
_ALWAYS_NON_SPLITTING_ABBR = re.compile(
    r"(?:^|[\s(\[\"'])(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|e\.g|i\.e|U\.S|U\.K)\.$",
    re.IGNORECASE,
)

# Abbreviations that only stay mid-sentence when followed by a lowercase word or comma.
_LOWERCASE_NEXT_ABBR = re.compile(
    r"(?:^|[\s(\[\"'])(?:etc|a\.m|p\.m)\.$",
    re.IGNORECASE,
)


def _unnecessary_age_insertion(sentence: str, correction: str) -> bool:
    """Reject redundant age endings only in standalone personal age statements."""
    age = re.fullmatch(
        r"(?:I|you|he|she|we|they)\s+(?:(?:am|is|are|was|were)\s+)?"
        r"\d{1,3}(?P<ending>\s+years?(?:\s+old)?)?[.!]?\s*",
        sentence.strip(), re.IGNORECASE,
    )
    if not age:
        return False
    ending = (age["ending"] or "").strip().lower()
    added = correction.strip().lower()
    return (added == "old" and ending.endswith("old")) or (
        added == "years old" and (not ending or ending.endswith("old"))
    )


def _paragraph_spans(text: str) -> list[tuple[int, int]]:
    """Return 0-based (start, end) character spans for non-empty paragraphs."""
    return [
        (m.start(), m.end())
        for m in re.finditer(r"\S(?:.|\n)*?(?=\r?\n[ \t]*\r?\n|\Z)", text)
    ]


def _is_non_splitting_abbreviation(
    source: str, previous: int, match: re.Match[str]
) -> bool:
    """Return True if a matched period belongs to an abbreviation rather than sentence end."""
    punct_char = source[match.start()]
    # Multi-dot ellipses/typos like '..' or '!' / '?' should split normally.
    if punct_char != "." or (
        match.start() + 1 < len(source) and source[match.start() + 1] == "."
    ):
        return False

    prefix = source[previous : match.start() + 1]
    if _ALWAYS_NON_SPLITTING_ABBR.search(prefix):
        return True

    if _LOWERCASE_NEXT_ABBR.search(prefix):
        rest = source[match.end() :]
        if rest and (rest[0].islower() or rest[0] == ","):
            return True

    return False


def _sentence_spans(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Split a paragraph slice into conservative (start, end) sentence character spans."""
    source = text[start:end]
    segments: list[tuple[int, int]] = []
    previous = 0

    for match in re.finditer(r'[.!?]+(?:["\'\])]*)\s+', source):
        if _is_non_splitting_abbreviation(source, previous, match):
            continue
        seg_start, seg_end = previous, match.end()
        if source[seg_start:seg_end].strip():
            segments.append((start + seg_start, start + seg_end))
        previous = seg_end

    if source[previous:].strip():
        segments.append((start + previous, end))

    return segments


def extract_numbered_sentences(text: str) -> list[dict[str, Any]]:
    """Split immutable text into 1-based paragraph/sentence items matching resolve_errors."""
    items: list[dict[str, Any]] = []
    for p_idx, (p_start, p_end) in enumerate(_paragraph_spans(text), 1):
        for s_idx, (s_start, s_end) in enumerate(_sentence_spans(text, p_start, p_end), 1):
            items.append(
                {
                    "paragraph": p_idx,
                    "sentence": s_idx,
                    "text": text[s_start:s_end].strip(),
                }
            )
    return items


def _resolve_insertion_offset(
    source: str, left: str, right: str
) -> int | None:
    """Locate a unique insertion offset within a sentence slice, or None if ambiguous."""
    candidates: list[int] = []

    if left and right:
        # 1. Exact adjacent boundary: left immediately followed by right
        for match in re.finditer(re.escape(left), source):
            pos = match.end()
            if source[pos:].startswith(right):
                candidates.append(pos)

        # 2. Whitespace-separated boundary: left + whitespace + right
        if not candidates:
            ws_right_re = re.compile(r"\s+" + re.escape(right))
            for match in re.finditer(re.escape(left), source):
                pos = match.end()
                if ws_right_re.match(source[pos:]):
                    candidates.append(pos)

        return candidates[0] if len(candidates) == 1 else None

    if not left and right:
        leading_ws = len(source) - len(source.lstrip())
        if source[leading_ws:].startswith(right):
            return leading_ws
        return None

    if left and not right:
        trimmed_end = len(source.rstrip())
        if source[:trimmed_end].endswith(left):
            return trimmed_end
        return None

    return None


def _locate_para_sent(
    text: str, paragraphs: list[tuple[int, int]], abs_pos: int
) -> tuple[int, int] | None:
    """Return 1-based (paragraph, sentence) containing abs_pos, or None."""
    for p_idx, (p_start, p_end) in enumerate(paragraphs, 1):
        if p_start <= abs_pos <= p_end:
            sentences = _sentence_spans(text, p_start, p_end)
            for s_idx, (s_start, s_end) in enumerate(sentences, 1):
                if s_start <= abs_pos < s_end:
                    return (p_idx, s_idx)
            for s_idx, (s_start, s_end) in enumerate(sentences, 1):
                if s_start <= abs_pos <= s_end:
                    return (p_idx, s_idx)
            return (p_idx, 1)
    return None


def resolve_errors(text: str, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Resolve 1-based paragraph/sentence references into immutable character offsets.

    Uses conservative fallback matching across the reported paragraph and full text when
    the model's sentence index is slightly off. True duplicates (identical matched span,
    operation, original, correction) are collapsed after resolution; distinct locations
    are never merged.
    """
    paragraphs = _paragraph_spans(text)
    resolved: list[dict[str, Any]] = []

    for orig_idx, rec in enumerate(records):
        result = dict(rec)
        result.update(
            {
                "start": None,
                "end": None,
                "resolution_status": "needs_location_review",
                "_orig_idx": orig_idx,
            }
        )
        try:
            para_idx = int(rec["paragraph"]) - 1
            sent_idx = int(rec["sentence"]) - 1
            operation = rec["operation"]

            if operation == "replace" and rec.get("original", "") == rec.get("correction", ""):
                continue

            if operation == "insert":
                left = rec.get("anchor_left", "")
                right = rec.get("anchor_right", "")
                abs_pos: int | None = None

                # Step 1: exact reported paragraph & sentence
                if 0 <= para_idx < len(paragraphs) and sent_idx >= 0:
                    sentences = _sentence_spans(text, *paragraphs[para_idx])
                    if sent_idx < len(sentences):
                        sent_start, sent_end = sentences[sent_idx]
                        if _unnecessary_age_insertion(text[sent_start:sent_end], rec["correction"]):
                            continue
                        offset = _resolve_insertion_offset(
                            text[sent_start:sent_end], left, right
                        )
                        if offset is not None:
                            abs_pos = sent_start + offset

                # Step 2a: fallback within reported paragraph
                if abs_pos is None and 0 <= para_idx < len(paragraphs):
                    p_start, p_end = paragraphs[para_idx]
                    offset = _resolve_insertion_offset(text[p_start:p_end], left, right)
                    if offset is not None:
                        abs_pos = p_start + offset

                # Step 2b: fallback across full text if unique
                if abs_pos is None:
                    abs_pos = _resolve_insertion_offset(text, left, right)

                if abs_pos is not None:
                    correction_word = rec.get("correction", "").strip()
                    if correction_word.isalpha() and (
                        re.match(r"^\s*" + re.escape(correction_word) + r"\b", text[abs_pos:])
                        or re.search(r"\b" + re.escape(correction_word) + r"\s*$", text[:abs_pos])
                    ):
                        continue

                    result.update(
                        start=abs_pos,
                        end=abs_pos,
                        resolution_status="matched",
                    )
                    located = _locate_para_sent(text, paragraphs, abs_pos)
                    if located is not None:
                        result["paragraph"], result["sentence"] = located
            else:
                original = rec.get("original", "")
                occurrence_idx = int(rec["occurrence"]) - 1
                matched_span: tuple[int, int] | None = None

                # A bare space has no reliable identity among other spaces in a sentence.
                if original and original.strip() and occurrence_idx >= 0:
                    # Step 1: exact reported paragraph & sentence
                    if 0 <= para_idx < len(paragraphs) and sent_idx >= 0:
                        sentences = _sentence_spans(text, *paragraphs[para_idx])
                        if sent_idx < len(sentences):
                            sent_start, sent_end = sentences[sent_idx]
                            matches = list(
                                re.finditer(re.escape(original), text[sent_start:sent_end])
                            )
                            if occurrence_idx < len(matches):
                                match = matches[occurrence_idx]
                                matched_span = (
                                    sent_start + match.start(),
                                    sent_start + match.end(),
                                )

                    # Step 2a: fallback within reported paragraph
                    if matched_span is None and 0 <= para_idx < len(paragraphs):
                        p_start, p_end = paragraphs[para_idx]
                        p_matches = list(
                            re.finditer(re.escape(original), text[p_start:p_end])
                        )
                        if len(p_matches) == 1:
                            match = p_matches[0]
                            matched_span = (p_start + match.start(), p_start + match.end())

                    # Step 2b: fallback across full text if unique
                    if matched_span is None:
                        full_matches = list(re.finditer(re.escape(original), text))
                        if len(full_matches) == 1:
                            match = full_matches[0]
                            matched_span = (match.start(), match.end())

                if matched_span is not None:
                    result.update(
                        start=matched_span[0],
                        end=matched_span[1],
                        resolution_status="matched",
                    )
                    located = _locate_para_sent(text, paragraphs, matched_span[0])
                    if located is not None:
                        result["paragraph"], result["sentence"] = located
        except (IndexError, KeyError, ValueError, TypeError):
            pass

        resolved.append(result)

    # Sort strictly by paragraph and sentence first, then matched source position.
    resolved.sort(
        key=lambda item: (
            int(item.get("paragraph", 10**9)),
            int(item.get("sentence", 10**9)),
            item["start"] is None,
            item["start"] if item["start"] is not None else 10**12,
            item["_orig_idx"],
        )
    )

    # Deduplicate only true duplicates after position resolution.
    deduped: list[dict[str, Any]] = []
    seen_matched_keys: set[tuple[Any, ...]] = set()
    for item in resolved:
        item.pop("_orig_idx", None)
        if item["resolution_status"] == "matched":
            dedupe_key = (
                item["start"],
                item["end"],
                item["operation"],
                item["original"],
                item["correction"],
            )
            if dedupe_key in seen_matched_keys:
                continue
            seen_matched_keys.add(dedupe_key)
        deduped.append(item)

    for row in deduped:
        original = row.get("original", "")
        if (row["operation"] == "delete" and any(ch.isspace() for ch in original)
                and original.strip() and all(ch in ",.;:!?" for ch in original.strip())):
            row["resolution_status"] = "review_edit"
        if row.get("error_type") == "Connector":
            row["resolution_status"] = "review_meaning"

    # Check the edit set before exposing the same rows to the table, highlights and draft.
    matched = sorted((row for row in deduped if row["resolution_status"] == "matched"),
                     key=lambda row: (row["start"], row["end"]))
    for idx, row in enumerate(matched):
        start, end = row["start"], row["end"]
        for j in range(idx + 1, len(matched)):
            other = matched[j]
            if other["start"] >= end and not (start == end == other["start"] == other["end"]):
                break
            row["resolution_status"] = other["resolution_status"] = "conflicting_edits"

    for row in matched:
        if row["resolution_status"] != "matched" or row["operation"] != "insert":
            continue
        if row["correction"].strip().lower() not in {"a", "an", "the"}:
            continue
        sentence_start = _sentence_spans(text, *paragraphs[row["paragraph"] - 1])[row["sentence"] - 1][0]
        pos = row["start"]
        word = re.match(r"[A-Z][a-z]+\b", text[pos:])
        if pos != sentence_start or not word:
            continue
        # Without a coordinated case change, applying this could create 'The Food'.
        # Leave proper names intact as well: the reader can confirm their capitalization.
        if not any(edit["resolution_status"] == "matched" and edit["start"] == pos
                   and edit["operation"] == "replace" and edit["correction"][:1].islower()
                   for edit in matched):
            row["resolution_status"] = "review_capitalization"

    # Assign sequential 1-based error_id after sorting and deduplication.
    for error_id, item in enumerate(deduped, 1):
        item["error_id"] = error_id

    return deduped
