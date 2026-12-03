"""Run writing fixtures or short contrast cases locally and, with --live, through Gemini."""
import argparse
import json
import os
from pathlib import Path
import ssl
import sys
import time
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.analyzer import analyze
from src.config import DEFAULT_MODEL
from src.formatting import apply_matched_corrections, compute_general_total, compute_ielts_overall_band
from src.location_matcher import resolve_errors
from src.mechanical_checker import detect_mechanical_errors, merge_resolved_errors
from src.rubrics import load_sample_cases
from src.validation import validate_inputs


CONTRAST_CASES = [
    dict(case_id="C01", rubric_type="general", writing_prompt=None, student_writing=(
        "There are four people in my family. My uncle is 42. He works at a library.\n\n"
        "My cousin is 12. He naughty. I 17 year old. Sometimes I angry with him.\n\n"
        "My sister cooks. Food is yummy. On Sundays we visits her. "
        "She enjoys talking to my brother and me.")),
    dict(case_id="C02", rubric_type="general", writing_prompt=None, student_writing=(
        "Our committee took a decision after a long discussion. By then, we had had enough time "
        "to read every proposal. I explained that that option would cost less. "
        "My colleagues sent a copy of the decision to my manager and me.")),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--contrast", action="store_true", help="Run the short family and valid-usage controls")
    selection.add_argument("--cases", nargs="+", help="Select pilot or practice case IDs for a comparison")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.cases:
        by_id = {c["case_id"]: c for c in load_sample_cases(include_levelled=True)}
        unknown = set(args.cases) - by_id.keys()
        if unknown:
            parser.error(f"Unknown case IDs: {', '.join(sorted(unknown))}")
        cases = [by_id[i] for i in args.cases]
    else:
        cases = CONTRAST_CASES if args.contrast else load_sample_cases()
    client = None
    if args.live:
        from google import genai
        from google.genai import types
        os.environ.pop("SSLKEYLOGFILE", None)
        credentials = ROOT / ".streamlit" / "secrets.toml"
        config = tomllib.loads(credentials.read_text(encoding="utf-8-sig")) if credentials.exists() else {}
        key = config.get("GEMINI_API_KEY") or os.environ["GEMINI_API_KEY"]
        model = config.get("GEMINI_MODEL") or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
        tls = {"verify": ssl.create_default_context()}
        client = genai.Client(api_key=key, http_options=types.HttpOptions(
            client_args=tls, async_client_args=tls, timeout=90000))
    results = []
    stop_reason = None
    try:
        for case in cases:
            text, mode, task = (case[k] for k in ("student_writing", "rubric_type", "writing_prompt"))
            validated = validate_inputs(text, mode, task)
            local = merge_resolved_errors([], detect_mechanical_errors(text))
            row = dict(id=case["case_id"], words=validated.word_count, warnings=validated.warnings,
                       local_findings=local, local_revision=apply_matched_corrections(text, local))
            if "source_case_id" in case:
                row["source_case_id"] = case["source_case_id"]
            results.append(row)
            if client and not stop_reason:
                try:
                    result = analyze(text=text, rubric_type=mode, writing_prompt=task, suggestions_enabled=True,
                                     model=model, api_key=key, client=client, max_retries=1)
                    data = result.data
                    rows = merge_resolved_errors(resolve_errors(text, data["errors"]), local)
                    score = compute_general_total if mode == "general" else compute_ielts_overall_band
                    row.update(model=model, score=score(data["assessment"]), assessment=data["assessment"],
                               review=data["review"], findings=rows, revision=apply_matched_corrections(text, rows),
                               latency_s=result.latency_s, usage=result.usage)
                except Exception as exc:
                    code = getattr(exc, "code", None)
                    row["failure"] = f"{type(exc).__name__} ({code})"
                    if code in (401, 403, 404, 429) or type(exc).__name__ == "ConnectError":
                        stop_reason = row["failure"]
            elif stop_reason:
                row["skipped_live"] = stop_reason
            args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
            print(row["id"], row.get("score"), row.get("failure", row.get("skipped_live", "")), flush=True)
            if client and not stop_reason:
                time.sleep(2)
    finally:
        if client:
            client.close()


if __name__ == "__main__":
    main()
