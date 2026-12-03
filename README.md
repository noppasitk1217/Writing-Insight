# Writing Insight 2.0

**An error-first AI English writing evaluation and diagnostic application** built with **Streamlit**, **Python**, **Google Gemini**, and **Pandas**. Writing Insight 2.0 inspects English essays and paragraphs, pinpoints position-aware language errors against immutable source text, scores writing using structured rubrics, and exports complete diagnostic reports.

Developed by **Noppasit Kaewdee, Student ID: 6980022222**.

## Key Features

- **Two Assessment Modes:**
  - **General Writing (0–20):** Evaluates general English writing against a custom 4-criterion rubric, with optional task instructions.
  - **IELTS Writing Task 2:** Provides an unofficial AI-estimated IELTS band score across four official-style criteria.
- **Built-in Question Bank & Sample Essays:** Draw prompts from the 500-question bank via **Random**, or load levelled sample essays (`G01`–`G16` and `I01`–`I16`) with confirmation before replacing existing drafts.
- **Error-First Position-Aware Feedback:** Uses conservative 1-based span and insertion matching (`location_matcher.py`) so verified errors highlight directly in an interactive HTML/CSS/JS feedback viewer without mutating your original text. Unmatched items remain flagged as `Needs verification`.
- **Copyable Suggested Revision:** Generates a clean revised version applying only verified corrections.
- **Distraction-Free Focus Mode:** Hides setup chrome, collapses the task prompt into an expander, and enlarges the writing canvas in a low-brightness slate theme with muted mint accents.
- **Exportable Reports:** Download structured **CSV** (via Pandas), **TXT**, and full **JSON** reports from the **Assessment** page.

## Workflow

1. **Writing Space:** Choose **General Writing** or **IELTS Task 2** (each mode remembers its own task during the session). Optionally enter a task prompt, draw one with **Random**, or load a sample essay.
2. **Analyze:** Click **Check writing** to send a single structured-output request to Gemini and open the separate **Assessment** page.
3. **Review & Export:** Inspect the four criterion scores, source evidence, interactive feedback viewer, and suggested revision, or download CSV/TXT/JSON reports. Use **Back to writing** to return and refine your draft (drafts and reports are session-scoped and reset when the browser session or server restarts).
4. **Result Freshness:** Assessment results track the submitted text, mode, question, and recommendation setting. Editing inputs after an analysis displays a stale-result warning until re-checked.

## Screenshots

### Writing Space & Focus Mode

**Writing Space** — Main workspace featuring the Focus mode toggle, **General Writing / IELTS Task 2** mode selector, **Random** prompt and **Load sample** controls, optional task input, live word/paragraph counter, and the slate-themed essay editor.

![Writing Space](screenshots/writing_insight_writing_space.png)

**Focus Mode** — Distraction-free writing view that hides the header and setup controls while collapsing the writing task into an expandable bar to maximize editor space.

![Focus Mode](screenshots/writing_insight_focus_mode.png)

### General Writing Assessment

**Assessment Overview (0–20)** — Summary dashboard showing word count, overall General Score, detected issue count, and individual progress bars across all four rubric criteria.

![General Writing Assessment Results](screenshots/writing_insight_result_general.png)

**Language Feedback Table** — Categorized issue summary chips, position-aware diagnostic table (`Location`, `Original`, `Suggested correction`, `Category`, `Explanation`, `Status`), and CSV/full-report export buttons.

![General Writing Language Feedback](screenshots/writing_insight_language_feedback.png)

**Annotated Text Feedback Viewer** — Interactive viewer with category filtering, clickable inline highlights on the immutable source text, a synchronized issue list on the right, and an active explanation card below.

![Annotated Text Feedback Viewer](screenshots/writing_insight_annoted_text.png)

**Criterion Assessment & Recommendations** — Detailed criterion scores (`0–5`) with rationales, actionable improvement recommendations, assessment CSV download, and expandable **Usage & Diagnostics**.

![General Writing Assessment and Recommendations](screenshots/writing_insight_assessment_and_recommendations.png)

### IELTS Writing Task 2 Assessment

**Assessment Overview (Band 0–9)** — Summary view displaying the AI-estimated overall band, unofficial-score notice, and individual criterion scores (`Task Response`, `Coherence & Cohesion`, `Lexical Resource`, `Grammatical Range & Accuracy`).

![IELTS Task 2 Assessment Results](screenshots/writing_insight_result_ielts_task2.png)

**Language Feedback Table** — IELTS Task 2 diagnostic table highlighting location-verification and overlapping-edit review notices alongside category counts and CSV export.

![IELTS Task 2 Language Feedback](screenshots/writing_insight_language_feedback_ielts.png)

**Criterion Assessment & Recommendations** — Per-criterion band scores with `[P# S#]` source-evidence quotes, targeted improvement recommendations, and report downloads.

![IELTS Task 2 Assessment and Recommendations](screenshots/writing_insight_assessment_and_recommendations_ielts.png)

## Scoring Rubrics

Writing Insight 2.0 supports two analytic scoring modes, each returning four criterion scores with source-referenced explanations (`[P# S#]`) and error diagnostics across nine categories (`Grammar`, `Word Choice`, `Collocation`, `Spelling`, `Punctuation`, `Capitalization`, `Connector`, `Repetition`, `Other`).

### 1. General Writing (0–20)

A custom four-part analytic rubric (independent of official IELTS, Cambridge, or CEFR scales). Each criterion is scored as an integer from **0 to 5**, summed in Python for a total out of **20**:

- **Grammar:** Syntax, tense, agreement, articles, verb form, and structural accuracy.
- **Lexical Resource:** Vocabulary range and precision, word choice, collocation, and word-form/spelling impact.
- **Coherence & Cohesion:** Progression, ordering, referencing, paragraph structure, and logical use of connectors.
- **Content & Idea Development:** Relevance, clarity, elaboration, supporting reasons, and examples (including alignment with supplied task instructions when provided).

| Score | Grammar | Lexical Resource | Coherence & Cohesion | Content & Idea Development |
|---|---|---|---|---|
| **0** | No interpretable English grammar | No assessable English vocabulary | No assessable organization | No interpretable central topic |
| **1** | Pervasive breakdown; meaning obscured | Extremely restricted or inappropriate | Ideas mostly disconnected | Central idea unclear and unsupported |
| **2** | Limited structures; frequent errors | Limited range; recurring word-choice issues | Weak organization or misused connectors | Topic partly visible; poorly developed |
| **3** | Basic structures; recurring errors | Adequate everyday vocabulary; some repetition | Generally trackable; awkward transitions | Relevant central idea; uneven support |
| **4** | Mostly accurate; some variety | Good variety; mostly precise choices | Clear organization; mostly effective cohesion | Clear ideas with relevant support |
| **5** | Accurate, flexible structures | Varied, precise vocabulary and collocations | Logical progression and natural cohesion | Focused, well-developed, well-supported ideas |

### 2. IELTS Writing Task 2 (Unofficial AI-Estimated Band 0–9)

Evaluates the four official IELTS Task 2 dimensions independently on a **0–9** scale (referenced against the [IELTS Writing Band Descriptors](https://cdn.ielts.org/Guides/ielts-writing-band-descriptors.pdf#page=7)). Python computes the overall band by averaging the four criterion scores and rounding to the nearest **0.5** (half-up):

- **Task Response:** Relevance, completeness, position, and development relative to the supplied prompt.
- **Coherence & Cohesion:** Logical organization, progression, referencing, and linking.
- **Lexical Resource:** Vocabulary precision, range, and appropriate collocation.
- **Grammatical Range & Accuracy:** Sentence variety and grammatical control.

| Band | Task Response | Coherence & Cohesion | Lexical Resource | Grammatical Range & Accuracy |
|---|---|---|---|---|
| **4** | Tangential or unclear answer | Connections often unclear | Basic repertoire obscures meaning | Mostly simple attempts; frequent breakdowns |
| **5** | Partial answer; thin or repetitive support | Some organization; progression falters | Everyday words; limited message | Attempts at complexity frequently fail |
| **6** | Relevant answer; uneven explanation | Clear overall direction; awkward links | Meaning clear despite imprecision | Mixed sentence forms; uneven control |
| **7** | Developed position; some generalizations | Progresses with minor lapses | Some precision and flexibility | Complex forms often succeed; minor errors |
| **8** | Main claims convincingly sustained | Relationships easy to follow | Precise, flexible phrasing throughout | Varied, mostly accurate; isolated slips |
| **9** | Sustained depth and convincing detail | Effortless progression | Consistently nuanced and idiomatic | Broad, assured control; rare slips |

*(Performances below Band 4 distinguish fragmented meaning at Band 3, isolated pieces of meaning at Band 2, isolated words or ≤20 words at Band 1, and exceptional non-assessable cases at Band 0.)*

## Project Structure

```text
Writing Insight/
├── app.py                              # Streamlit user interface
├── app_pages/                          # Separate Writing Space and Assessment pages
├── components/feedback_viewer/         # Interactive HTML/CSS/JS text feedback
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
├── fixtures/                           # Question bank, sample essays, and evaluation fixtures
├── screenshots/                        # Application UI screenshots
└── tests/                              # Automated unit and Streamlit UI tests
```

### Sample Essays & Fixtures

Sample essays are stored as UTF-8 text files under `fixtures/samples/general/G01/sample_essay.txt`–`G16/sample_essay.txt` and `fixtures/samples/ielts/I01/sample_essay.txt`–`I16/sample_essay.txt`. The accompanying sample JSON metadata files define titles, IELTS task prompts, expected score ranges, and relative essay paths ordered by ascending expected score within each mode.

## Local Setup

1. Install dependencies (Python 3.10+, Streamlit 1.67+):
   ```bash
   python -m pip install -r requirements.txt
   ```
2. Configure your local Gemini API key (never commit `.streamlit/secrets.toml`):
   - **Windows (Command Prompt):**
     ```cmd
     copy .streamlit\secrets.toml.example .streamlit\secrets.toml
     ```
   - **macOS / Linux / PowerShell:**
     ```bash
     cp .streamlit/secrets.toml.example .streamlit/secrets.toml
     ```
   Edit `.streamlit/secrets.toml` to set `GEMINI_API_KEY` and confirm `GEMINI_MODEL` (defaults to `gemini-3.5-flash-lite`).
3. Launch the application:
   ```bash
   streamlit run app.py
   ```

## Running Automated Tests

All unit, schema, location-matching, formatting, mocked-Gemini, and Streamlit UI tests run offline:

```bash
python -m pytest -v
```

## Limitations & Disclaimers

- **Unofficial IELTS estimates:** IELTS Task 2 band estimates are AI-generated and cannot replace official IELTS human examiners or represent a complete IELTS Writing test score.
- **Model-dependent scoring:** Criterion scores, overall totals, and detected feedback may differ when using different Gemini models (configured via `GEMINI_MODEL`).
- **Whitespace word count:** The app counts whitespace-delimited tokens, which may differ from official exam word-counting policies.
- **Conservative location matching:** If an error cannot be uniquely matched to the immutable source text, it stays visible in the table and CSV as `Needs verification` rather than receiving a guessed highlight. The suggested revision applies only verified corrections.
- **Result context:** Results retain the submitted text, assessment mode, question, and recommendation setting. Editing these inputs displays a warning that the previous report needs to be updated. Failed analyses label any retained report as the previous successful result.
