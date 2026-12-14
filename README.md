# Live demo: same model, same data, with and without business context

A local demo for the talk **"Modern Data Platforms: Building an AI-Ready Data Foundation"**. It
shows that an AI assistant's problem is usually **context, not intelligence**.

The same small open-source model runs on the presenter's laptop and answers the same question,
"What was our revenue last quarter?", about the same Excel workbook, in two modes:

| Mode | The model receives | What happens (measured, not scripted) |
| --- | --- | --- |
| 1 · Data only (`lost`) | The data sheets only: cryptic tables and codes (`INV_HDR`, `AMT_LC`, `DOC_DT`) | It guesses: a wrong period, a wrong measure, a wrong number |
| 2 · Data + Context (`context`) | The **semantic layer** in place of the raw schema: every real table and column with its meaning, the metrics (revenue = invoices minus credit notes, each by its own date; cash = receipts by value date), the rules. Built from the workbook's `ctx_` sheets; no sample rows, no figures | SAR 9.2M in net invoiced sales for July to September 2026, invoices minus credit notes, with fewer tokens and in less time |

Everything else is identical: model, prompt template, tool, step limit, settings, workbook data. Mode 1 receives the raw schema with sample rows; mode 2 receives the semantic layer built from the ctx_ sheets in its place (Tarek's decision of 13 December 2026). Nothing is hard-coded and every number comes from the model's own SQL. The model
queries the workbook with read-only SQL. The page looks like any AI chat tool: a mode switch in
the header (keys 1 and 2, Alt+1/Alt+2 while typing), each query in a "Ran N queries" block, the
answer as it streams, a stats line (input, output and total tokens, new tokens, steps, seconds), a Compare
panel and a read-only Data view of every sheet. A "step" is one model call; a query is one SQL run.

All figures in the workbook are illustrative; they describe no real company.

## On stage (slides 12 to 14)

| Moment | Presenter | Room sees |
| --- | --- | --- |
| After slide 12 | Mode 1, Tarek types "What was our revenue last quarter?" (no suggested questions on screen) | Whatever the model does without context. Counters climb. |
| After slide 13 | Mode 2, types the same question (R matches it through case, spacing, end punctuation and apostrophes only) | SAR 9.2M with period and calculation; the Compare panel shows both runs |
| Slide 14 | Back to the deck | Why the assistant can now defend the number |

Safeguards: start 10 minutes early and ask once in each mode (warm model); if an answer takes
more than **120 seconds**, press R to play a recorded real run, clearly labelled (step 5); keep
the laptop on power.

## Status

Claude Code builds each step; Codex audits it independently (see "How this was built").

| Step | What | Built | Audit | Commit | Report |
| --- | --- | --- | --- | --- | --- |
| 0 | Setup and speed test | yes | PASS (re-audit) | [dca99a5](https://github.com/muhammedts/ai-context-live-demo/commit/dca99a5) | [step-0-reaudit.md](audit/step-0-reaudit.md) |
| 1 | Workbook and loader | yes | PASS (re-audit 3) | [0a7bfa7](https://github.com/muhammedts/ai-context-live-demo/commit/0a7bfa7) | [step-1-reaudit-3.md](audit/step-1-reaudit-3.md) |
| 2 | Question loop, SQL boundary, token totals | yes | FAIL (scorers, re-audit 2 at 5347a91), fixed, waiting for re-audit | [c92c7f6](https://github.com/muhammedts/ai-context-live-demo/commit/c92c7f6) + fixes | [step-2-5-reaudit-2.md](audit/step-2-5-reaudit-2.md) |
| 3 | Streaming API | yes | **PASS** (re-audit, at 1fb5f0f) | [1fb5f0f](https://github.com/muhammedts/ai-context-live-demo/commit/1fb5f0f) | [step-2-3-4-audit.md](audit/step-2-3-4-audit.md) |
| 4 | Web page (generic AI assistant, from the Claude Design source in `design\`) | yes, rebuilt and wired 13 Dec | **PASS** (re-audit, at 339bbfb) | [339bbfb](https://github.com/muhammedts/ai-context-live-demo/commit/339bbfb) | [step-2-4-reaudit.md](audit/step-2-4-reaudit.md) |
| 5 | Recorded-run fallback, one-click start | yes (branch step-5) | FAIL (re-audit 2 at 5a5f366), fixed, waiting for re-audit | [dc3df8b](https://github.com/muhammedts/ai-context-live-demo/commit/dc3df8b) | [step-5-build.md](audit/step-5-build.md) |
| 6 | Rehearsal report | no | | | |

## Measured on the presentation laptop

i7-1165G7, Iris Xe, 32 GB, Ollama on the CPU, `qwen3.5:4b`, about 6 output tokens per second.

**Current workbook: the realistic data estate** (14 December 2026, Tarek's decision card): 16 more data
tables (backup, staging, invoice lines, orders, quotes, ledger, aging, drafts and others). Mode 2's
semantic layer names them as not certified. Warm runs, alternating order (`audit\estate-measurement.md`):

| Question | Mode | Correct | Median total tokens | Median new tokens | Median seconds | Steps |
| --- | --- | --- | --- | --- | --- | --- |
| Revenue | 2 · Data + Context | **10 of 10** | **3,007** | 389 | 38.0 | 2 |
| Revenue | 1 · Data only | 0 of 10 | 3,956 | 102 | 18.2 | 1 (no query: makes up 378,985,000) |
| Cash collected | 2 · Data + Context | **3 of 3** | **2,894** | 272 | **26.2** | 2 |
| Cash collected | 1 · Data only | 0 of 3 | 8,126 | 414 | 47.2 | 2 |
| Credit notes | 2 · Data + Context | **3 of 3** | **2,899** | 275 | **27.1** | 2 |
| Credit notes | 1 · Data only | 0 of 3 | 8,027 | 313 | 38.0 | 2 |

Cold (model unloaded first), mode 2 answered in 68 to 83 s. Mode 1 hit the 120 s read timeout before
its first reply. `run_demo` warms the model and both prompts before the room sees anything.

Before the estate (four data tables), measured 13 December 2026 with the semantic layer (`audit\semantic-runs-revenue.md`: 20 alternating
runs; `audit\semantic-runs-cash-segment.md`: 3 per mode for the two other preset questions). Strict
scorers in `tests\score.py`. **New tokens** = input tokens Ollama had to process (not served from its
prompt cache) + output tokens; total tokens stays input + output.

| Question | Mode | Correct | Median total tokens | Median new tokens | Median seconds |
| --- | --- | --- | --- | --- | --- |
| Revenue | 2 · Data + Context | **10 of 10** | 2,841 | 391 | 41.9 |
| Revenue | 1 · Data only | 0 of 10 | 2,961 | 511 | 54.3 |
| Cash collected | 2 · Data + Context | **3 of 3** (with its SQL; 0 of 3 on the text alone) | 2,726 | 272 | 29.2 |
| Cash collected | 1 · Data only | 0 of 3 | 2,739 | 285 | 30.0 |
| Top segment | 2 · Data + Context | 0 of 3 | 2,976 | 520 | 49.2 |
| Top segment | 1 · Data only | 0 of 3 | 3,079 | 623 | 54.6 |
| Credit notes (preset since 13 Dec) | 2 · Data + Context | **3 of 3** | 2,910 | 454 | 50.9 |
| Credit notes | 1 · Data only | 0 of 3 | 2,838 | 382 | 39.3 |

Mode 2 is correct on revenue, cash and credit notes, and mode 1 on none. Mode 2 is cheaper and
faster on revenue and cash; on the credit-notes question it used 72 more tokens and 12 s more
(median) than mode 1, as measured. The 4B model gets the segment question wrong in both modes (it
writes one company-wide total for every segment), so Tarek replaced that preset with "How much did
credit notes reduce revenue last quarter?" on 13 December 2026 (`audit\semantic-runs-credit.md`;
mode 1 answers 684,508 for October 2025 to March 2026). Mode 1 still answers
17,115,692 or similar for revenue (invoices plus receipts, 15 July to 14 October).

Earlier measurements (glossary appended to the raw schema, before 13 December afternoon):
`audit\step-2-runs.md` (mode 2 4,708 tokens, median 93 s) and `audit\archive\step-2-runs-before-speedup.md`.

## Requirements

- Windows 10 or 11 (built and tested on Windows 11).
- [Ollama](https://ollama.com) for Windows, default install, with the model pulled once:
  `ollama pull qwen3.5:4b` (Apache 2.0). The app talks to it on `127.0.0.1:11434` only.
- Python 3.12. This repo uses a portable Python 3.12.10 in `tools\python-nuget\` that is **not** in Git.
  To recreate it: download the PSF `python` 3.12.10 package from nuget.org, unzip it into
  `tools\python-nuget\` (`audit\step-0-build.md` has the checksum), then create the virtual
  environment below. Any Python 3.12 works.
- Edge or Chrome for the page.
- No internet at run time.

## Set up and run

```powershell
tools\python-nuget\tools\python.exe -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider          # full test suite
.\.venv\Scripts\python.exe -B -m app.ask --mode lost    "What was our revenue last quarter?"
.\.venv\Scripts\python.exe -B -m app.ask --mode context "What was our revenue last quarter?"
.\.venv\Scripts\python.exe -B -m app.server                              # then open http://127.0.0.1:8765
```

One click: double-click `run_demo.bat`. It starts the demo's own Ollama with cloud features off
(proven from its log; on port 11435 when the tray Ollama holds 11434, which it leaves alone), starts
the app and opens the page at once (about 12 s: recorded runs play with R, the header says "Model
loading"), then warms the model (live answers ready after about 90 to 120 s from cold). If cloud-off
cannot be proven it starts replay-only. `run_demo.bat -Stop` stops what it started. Network-off check:
`audit\network-off-checklist.md`.

## Folder structure

| Path | What |
| --- | --- |
| `PLAN.md` | The specification |
| `config.yaml` | Model, settings, step limit, demo date, port, stage cutoff, the page's texts (`page:`) |
| `app\workbook.py` | Loads the workbook into an in-memory DuckDB; builds the schema text and the context text |
| `app\prompts.py` | The one shared system prompt and the `run_sql` tool |
| `app\sqltool.py` | The SQL boundary: one read-only SELECT, workbook tables only, 200 rows, 5 s timeout, separate process; also the tables and date filters each query used, from DuckDB's parser (shown on the page) |
| `app\server.py` | The question loop and the local API (`/ask` streaming, `/health`, `/workbook`, `/config`, `/prompts`), 127.0.0.1 only |
| `app\ask.py` | Command-line version of one question |
| `web\` | The page (plain HTML, CSS, JavaScript; no internet) |
| `data\demo_data.xlsx`, `data\make_demo_data.py` | The workbook and its deterministic generator |
| `tests\` | Tests, the scorer, run and log checkers, browser and network checks |
| `.github\workflows\tests.yml` | GitHub runs the offline test suite on Windows on every push |
| `audit\` | Build notes, Codex reports, run tables, screenshots, parent-folder baselines |
| `runs\` | One JSON-lines log per question (not in Git) |

## The workbook and the ctx_ rule

Every sheet whose name starts with `ctx_` is **context**: only mode 2 receives its text. Every
other sheet is a **data table** that both modes can query and whose name, columns and first three
rows both modes see. To use your own workbook, put the `.xlsx` path in `config.yaml` under
`workbook:` (or replace `data\demo_data.xlsx`), keep one header row per sheet, and name your
glossary sheets `ctx_...`. Formulas must have saved results (open and save the file in Excel).

How mode 2's semantic layer reads the context sheets: a ctx_ sheet whose header has `TABLE_NAME` and
`COLUMN_NAME` describes columns, one with `TABLE_NAME` only describes tables, and any other ctx_ sheet
becomes a short list. Names match the data case-insensitively. A row that names a table or column the
data does not have is left out, and the app says so at start ("context row left out of the semantic
layer: …"), so a typo never passes silently.

## Key decisions

- **Setup scope:** only the Ollama install and its model store (and later Git for Windows) live
  outside this folder; see `audit\changes-outside-folder.md`.
- **4B model:** `qwen3.5:9b` measured 3.6 tokens/s on this laptop, so the plan's rule switched to
  the 4B (about 6 tokens/s).
- **Cutoff 120 s** (13 December 2026, was 60 s): warm mode 2 answers measured 94 to 132 s; Tarek
  chose to speed both modes up with the same shared changes and raise the cutoff.
- **`think: false`:** Qwen's thinking mode off, for speed and comparable token counts.
- **`num_ctx: 8192`:** room for the prompt plus query results, the same for both modes.
- **Temperature 0, seed 42**, fresh conversation per question.

## How this was built

Claude Code (`CLAUDE.md`) builds one step at a time from `PLAN.md`, writes
`audit\step-N-build.md` and stops. Codex (`AGENTS.md`) audits the step independently and writes a
PASS/FAIL report. On FAIL, Claude Code copies the report into `audit\` unchanged, accepts or
rejects each finding with a reason, fixes, and adds a "Fixes" section. Each passed step is
committed and pushed with its link in the build notes. `PROMPT_CLAUDE_DESIGN.md` is the brief for
the generic assistant UI being designed with Claude Design.
