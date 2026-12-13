# Live demo: same model, same data, with and without business context

A local demo for the talk **"Modern Data Platforms: Building an AI-Ready Data Foundation"**. It
shows that an AI assistant's problem is usually **context, not intelligence**.

The same small open-source model runs on the presenter's laptop and answers the same question,
"What was our revenue last quarter?", about the same Excel workbook, in two modes:

| Mode | The model receives | What happens (measured, not scripted) |
| --- | --- | --- |
| 1 · Data only (`lost`) | The data sheets only: cryptic tables and codes (`INV_HDR`, `AMT_LC`, `DOC_DT`) | It guesses: a wrong period, a wrong measure, a wrong number |
| 2 · Data + business glossary (`context`) | The same sheets **plus** the workbook's `ctx_` sheets (glossary, column meanings, rules) | SAR 9.2M in net invoiced sales for July to September 2026, invoices minus credit notes |

Everything else is identical: model, prompt template, tool, step limit, settings. The model
queries the workbook with read-only SQL. The page looks like any AI chat tool: a mode switch in
the header (keys 1 and 2, Alt+1/Alt+2 while typing), each query in a "Ran N queries" block, the
answer as it streams, a stats line (input, output and total tokens, steps, seconds), a Compare
panel and a read-only Data view of every sheet. A "step" is one model call; a query is one SQL run.

All figures in the workbook are illustrative; they describe no real company.

## On stage (slides 12 to 14)

| Moment | Presenter | Room sees |
| --- | --- | --- |
| After slide 12 | Mode 1, clicks the revenue question | Whatever the model does without context. Counters climb. |
| After slide 13 | Mode 2, the same question | SAR 9.2M with period and calculation; the Compare panel shows both runs |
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
| 2 | Question loop, SQL boundary, token totals | yes | FAIL (date scorer, re-audit 3 at 9244761), fixed, waiting for re-audit | [c92c7f6](https://github.com/muhammedts/ai-context-live-demo/commit/c92c7f6) + fixes | [step-2-reaudit-date-scorer.md](audit/step-2-reaudit-date-scorer.md) |
| 3 | Streaming API | yes | **PASS** (re-audit, at 1fb5f0f) | [1fb5f0f](https://github.com/muhammedts/ai-context-live-demo/commit/1fb5f0f) | [step-2-3-4-audit.md](audit/step-2-3-4-audit.md) |
| 4 | Web page (generic AI assistant, from the Claude Design source in `design\`) | yes, rebuilt and wired 13 Dec | **PASS** (re-audit, at 339bbfb) | [339bbfb](https://github.com/muhammedts/ai-context-live-demo/commit/339bbfb) | [step-2-4-reaudit.md](audit/step-2-4-reaudit.md) |
| 5 | Recorded-run fallback, one-click start | no | | | |
| 6 | Rehearsal report | no | | | |

## Measured on the presentation laptop

i7-1165G7, Iris Xe, 32 GB, Ollama on the CPU, `qwen3.5:4b`, about 6 output tokens per second.
Numbers from `audit\step-2-runs.md` (20 alternating runs, 13 December 2026, after the speed-up):

| Mode | Correct (strict scorer) | Steps | Queries | Input | Output | Total tokens | Seconds (min–max, median) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2 · Data + business glossary | 10 of 10 | 2 | 1 | 4,443 | 265 | 4,708 | 58–104, median 93 |
| 1 · Data only | 0 of 10 (17,115,692: invoices plus receipts, 15 July–14 October) | 2 | 1 | 2,709 | 303 | 3,012 | 62–78, median 66 |

Mode 2 takes about 58 s when it runs right after another mode 2 question, and 92–104 s right
after a mode 1 question (the model can then reuse less of its cached prompt). On stage mode 2
follows mode 1, so expect about 90–105 s: under the 120 s cutoff, with narration.

Before the speed-up (same day): mode 2 took 103 to 132 s in 3 steps, 7,263 tokens; mode 1 took 46
to 54 s in 2 steps, 2,622 tokens (`audit\step-2-runs-before-speedup.md`).

Mode 1 uses fewer tokens than mode 2 here because the glossary makes the prompt longer. That is
reported as measured: tokens, steps and time are observations, never targets.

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

A one-click `run_demo.bat` (starts Ollama, warms the model, starts the app, opens the page) comes
in step 5.

## Folder structure

| Path | What |
| --- | --- |
| `PLAN.md` | The specification |
| `config.yaml` | Model, settings, step limit, demo date, port, stage cutoff |
| `app\workbook.py` | Loads the workbook into an in-memory DuckDB; builds the schema text and the context text |
| `app\prompts.py` | The one shared system prompt and the `run_sql` tool |
| `app\sqltool.py` | The SQL boundary: one read-only SELECT, workbook tables only, 200 rows, 5 s timeout, separate process |
| `app\server.py` | The question loop and the local API (`/ask` streaming, `/health`, `/workbook`), 127.0.0.1 only |
| `app\ask.py` | Command-line version of one question |
| `web\` | The page (plain HTML, CSS, JavaScript; no internet) |
| `data\demo_data.xlsx`, `data\make_demo_data.py` | The workbook and its deterministic generator |
| `tests\` | Tests, the scorer, run and log checkers, browser and network checks |
| `audit\` | Build notes, Codex reports, run tables, screenshots, parent-folder baselines |
| `runs\` | One JSON-lines log per question (not in Git) |

## The workbook and the ctx_ rule

Every sheet whose name starts with `ctx_` is **context**: only mode 2 receives its text. Every
other sheet is a **data table** that both modes can query and whose name, columns and first three
rows both modes see. To use your own workbook, put the `.xlsx` path in `config.yaml` under
`workbook:` (or replace `data\demo_data.xlsx`), keep one header row per sheet, and name your
glossary sheets `ctx_...`. Formulas must have saved results (open and save the file in Excel).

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
