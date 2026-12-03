# Writing Insight 2.0

Developed by **Noppasit** for *Programming for Natural Language Processing (PA4: LLM Application)*.

An error-first Streamlit + Python + Gemini + Pandas application that inspects English writing, identifies position-aware language errors, scores the piece against either a custom General Writing rubric (0–20) or an unofficial AI-estimated IELTS Writing Task 2 rubric, and exports complete Pandas CSV reports.

The app opens in **Writing Space**. Choose General Writing or IELTS Task 2, optionally
enter a General task or select **Random** to draw from the supplied 500-question bank.
An empty workspace receives the task immediately. If a task or writing exists,
**Replace / Cancel** confirms the change while retaining the writing.
Select **Check writing** to open the separate **Assessment** page after a successful
analysis. **Back to writing** restores the draft and task. Drafts and reports are
session-scoped and reset when the browser session or server restarts.

Each mode remembers its own task during the session. Loading a sample asks for
confirmation before replacing existing writing or a task. Start locally with
`../run_app.bat`. See `../QA_CLEANUP_CHECKLIST.md` for the latest browser QA record.

**Focus mode** hides the header and setup tools, collapses the task into a readable
expander, and expands the editor. Switching back restores the task and draft.
The interface uses a low-brightness slate background, a slightly lighter writing canvas,
off-white text and muted mint accents.

Assessment includes four criterion scores, source evidence, a selectable HTML/CSS/JS
feedback viewer, a copyable revision, CSV/TXT downloads and a full JSON report.
General task instructions are included in assessment when supplied. Sample expected
scores remain UI metadata and are excluded from the model request.

## Project Structure

```text
Writing Insight/
├── app.py                              # Streamlit user interface
├── app_pages/                          # Separate Writing Space and Assessment pages
├── components/feedback_viewer/          # Interactive HTML/CSS/JS text feedback
├── requirements.txt                    # Python dependencies
├── .gitignore
├── .streamlit/
│   ├── config.toml                     # Dark slate theme configuration
│   └── secrets.toml.example            # Template for GEMINI_API_KEY & GEMINI_MODEL
├── src/
│   ├── config.py                       # Paths, criteria, and CSV column contracts
│   ├── rubrics.py                      # Prompt, rubric, and fixture loaders
│   ├── validation.py                   # Input rules, JSON Schema, and semantic checks
│   ├── location_matcher.py             # Conservative 1-based span & insertion matcher
│   ├── formatting.py                   # Score math, Pandas DataFrames, CSV, safe HTML
│   ├── ui.py                           # Prose rendering, styles, and result freshness
│   ├── tasks.py                        # Task bank validation and shuffled decks
│   ├── session.py                      # Durable draft values across pages
│   ├── workspace.css                   # Responsive academic workspace styling
│   └── analyzer.py                     # Single-request Gemini API client & bounded retry
├── prompts/                            # System instructions and General / IELTS rubrics
├── schemas/                            # JSON Schema contract for model responses
├── fixtures/                           # 12 pilot cases and 20 levelled practice essays
└── tests/                              # Automated unit and Streamlit UI tests
```

Sample essay text lives in `fixtures/samples/general/G01/sample_essay.txt` through
`G16/sample_essay.txt` and `fixtures/samples/ielts/I01/sample_essay.txt` through
`I16/sample_essay.txt`. Edit these UTF-8 text files to change the writing loaded by
the app. The two sample JSON files contain titles, IELTS questions, expected ranges,
and relative essay paths. IDs follow ascending expected score within each mode.
`source_case_id` preserves the earlier IDs used in historical pilot result files.

## Local Setup

1. Install dependencies (Python 3.10+, Streamlit 1.67+):
   ```bash
   python -m pip install -r requirements.txt
   ```
2. Configure your local Gemini API key (never commit `.streamlit/secrets.toml`):
   ```bash
   copy .streamlit\secrets.toml.example .streamlit\secrets.toml
   ```
   Edit `.streamlit/secrets.toml` and set `GEMINI_API_KEY` (and confirm `GEMINI_MODEL`, defaulting to `gemini-3.5-flash-lite`).
3. Run the Streamlit app:
   ```bash
   streamlit run app.py
   ```

## Running Automated Tests

All unit, schema, location-matching, formatting, mocked-Gemini, and Streamlit UI tests run offline:

```bash
python -m pytest -v
```

## Deploying to Streamlit Community Cloud

1. Push the contents of `Writing Insight/` to your GitHub repository (ensure `.streamlit/secrets.toml` is **not** committed).
2. In Streamlit Community Cloud, create a new app pointing to your repository and set `app.py` as the main file path.
3. Under **App settings -> Secrets**, add:
   ```toml
   GEMINI_API_KEY = "YOUR_ACTUAL_GEMINI_API_KEY"
   GEMINI_MODEL = "gemini-3.5-flash-lite"
   ```

## Limitations & Disclaimers

- **No 100% error recall guarantee:** A model's self-reported `review_complete=true` flag does not prove every genuine language error was found.
- **Unofficial IELTS estimates:** IELTS Task 2 band estimates are AI-generated and cannot replace official IELTS human examiners or represent a complete IELTS Writing test score.
- **Whitespace word count:** The app counts whitespace-delimited tokens, which may differ from official exam word-counting policies.
- **Conservative location matching:** If an error cannot be uniquely matched to the immutable source text, it stays visible in the table and CSV as `Needs verification` rather than receiving a guessed highlight. The suggested revision applies only verified corrections.
- **Result context:** Results retain the submitted text, assessment mode, question, and recommendation setting. Editing these inputs displays a warning that the previous report needs to be updated. Failed analyses label any retained report as the previous successful result.
