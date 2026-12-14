# Live demo: same model, same data, with and without business context

A local demo for the talk **"Modern Data Platforms: Building an AI-Ready Data Foundation"**. It
shows that an AI assistant's problem is usually **context, not intelligence**.

The same small open-source model runs on the presenter's laptop and answers the same question,
"What was our revenue last quarter?", about the same Excel workbook, in two modes:

| Mode | The model receives | What happens (measured, not scripted) |
| --- | --- | --- |
| 1 · Data only (`lost`) | The data sheets only: cryptic tables and codes (`INV_HDR`, `AMT_LC`, `DOC_DT`) | It guesses: a wrong period, a wrong measure, a wrong number |
| 2 · Data + Context (`context`) | The **semantic layer** in place of the raw schema: the four certified tables (INV_HDR, CN_HDR, RCPT, CUST) with every column and its meaning, the other tables named as not certified, the metrics (revenue = invoices minus credit notes, each by its own date; cash = receipts by value date), the rules. Built from the workbook's `ctx_` sheets; no sample rows, no figures | SAR 9.2M in net invoiced sales for July to September 2026, invoices minus credit notes. Its first prompt is shorter (fewer input tokens); steps, queries and seconds are measured, not promised |

Everything else is identical: model, prompt template, tool, step limit, settings, workbook data. Mode 1 receives the raw schema with sample rows; mode 2 receives the semantic layer built from the ctx_ sheets in its place (Tarek's decision of 13 December 2026). Nothing is hard-coded and every number comes from the model's own SQL. The model
queries the workbook with read-only SQL. The page looks like any AI chat tool: a mode switch in
the header (keys 1 and 2, Alt+1/Alt+2 while typing), each query in a "Ran N queries" block, the
answer as it streams, a stats line (input, output and total tokens, steps, seconds), a Compare
panel (each run's answer first, then the calculation, tables, date filters and other filters of its own SQL, with
the token figures smaller below), a red "No workbook query" box on any answer no query backed, a read-only Data view of every sheet and a
Prompt view of each mode's exact system prompt. A "step" is one model call; a query is one SQL run.

All figures in the workbook are illustrative; they describe no real company.

## How to use it (on the day)

### What you need

- **The laptop:** this one, on power, with Edge or Chrome.
- **Ollama:** installed, with the model pulled once while you have internet: `ollama pull qwen3.5:4b`.
- **This folder:** with its Python environment `.venv` (see "Set up and run" below for a new machine).
- **No internet needed:** the demo makes no remote calls, so Wi-Fi may stay on or off.

### First time only

1. Open PowerShell in this folder.
2. Run `powershell -ExecutionPolicy Bypass -File make_shortcuts.ps1`.
3. This creates two icons in the folder:
   - **Start AI Demo**: a blue square with a play mark.
   - **Stop AI Demo**: a blue square with a stop mark.
4. Pin them to the taskbar or copy them to the desktop if you like.
5. Run the script again whenever the folder moves.

### Start (about 10 to 15 minutes before you are on)

1. Double-click **Start AI Demo**. A console window starts everything and opens the page.
2. If the Ollama tray app is running, the window asks: `Close the tray Ollama and use port 11434? [y/N]`.
   - Press Enter (no) to leave the tray running. The demo then uses its own Ollama on port 11435.
   - Either way, the demo's Ollama runs with cloud features off. The window prints the proof.
3. Wait for the page header:

   | Header | Meaning | When (measured on this laptop) |
   | --- | --- | --- |
   | Model loading | The page and recorded runs (R) work; live answers are not ready yet | Page ready in about 15 to 30 s |
   | Model loaded | The model is in memory, but the warm-up of both modes is not complete; a first answer is slower | Between loading and ready |
   | Model ready | Warm-up complete: both modes' prompts are processed, live answers are ready | About 3 to 4 minutes from cold |
   | Replay N of 6 (red, beside it; the tooltip says more) | This browser holds fewer than the 6 pinned recorded runs; R may play nothing for some questions | Reload the page; see "When something is off" |
   | Model offline | Ollama is not answering | Start again, or press R for recorded runs |
   | Model replay only | Cloud-off could not be proven, so live answers are off | Press R for recorded runs; read the console window |

4. Press **F11** for full screen. The console window prints `PAGE READY` and `LIVE ANSWERS READY` with
   their times, then closes after 15 seconds.

### On stage

- **Choose the mode:**
  - Press **1** for Data only or **2** for Data + Context.
  - While typing, use **Alt+1** / **Alt+2** instead.
  - You can also click the switch in the header.
- **Ask a question:**
  - Type the question and press **Enter**. No questions are suggested on screen.
  - Typing any letter jumps into the question box. **R** types an R, except during a live answer or
    while the reminder shows (then it plays the recording, also in an empty question box).
  - **Arrow Up** in an empty box brings back the last question, so asking the same thing in mode 2 is two keys.
- **Read each answer:**
  - "Ran N queries" opens each query: its SQL, the result, and the calculation, period, tables and other filters it used.
    A period the parser could not read exactly says "No period extracted — see the SQL".
  - An answer with no successful query shows a red box: "No workbook query: this figure was not computed from the data"
    (live and recorded alike), and the tool line says "Ran 0 queries".
  - The stats line shows input, output and total tokens, steps and seconds. Total = input + output across
    the model calls, cached input included (the page says only "total tokens"; the logs keep the cached detail).
    The final seconds are the server's own time for the run.
- **The buttons in the header:**
  - **Compare** shows both modes side by side. Largest: the answer, then "Calculation" (for example
    "(sum of AMT_LC from INV_HDR) minus (sum of AMT_LC from CN_HDR)"), "Tables and date filters" and "Other filters"
    (such as `STS = 'PD'`). Below, smaller: total tokens, steps and seconds, and a thin token bar.
    Asking a question clears that mode's card until the answer arrives. If the two cards hold different
    questions, a yellow note says so.
  - **Data** shows every sheet of the workbook, read-only.
  - **Prompt** shows the exact system prompt each mode received, side by side.
  - **Play recording** plays a recorded real run (also **Alt+R**, which works even while typing; the footer
    shows the hint). During a live answer it does what R does (below). After an answer it plays the recorded
    run of the last question in the current mode; on an empty page, or with no recording for that question,
    it lists the mode's recorded questions. Greyed out when the browser holds no recording for the mode.
  - **Escape** closes whichever of these is open.
- **If an answer takes too long:**
  - After **120 seconds** a reminder says "Reminder: this is taking a while · press R or Alt+R to play the recorded run".
  - Press **R** (or **Alt+R**, or click **Play recorded run** / **Play recording**). The live answer is cancelled and the pinned recorded run of the same question in the same mode plays at its real speed, labelled **Recorded run**.
    R never cancels a live answer for a recording this browser has not loaded.
  - If your wording matches no recording, a list of that mode's recorded questions appears; click one.
  - Say it is a recording from this laptop.
- **Only one answer runs at a time.** Asking during an answer shows "An answer is still running".

### Stop

- Double-click **Stop AI Demo**. It stops only the Ollama and the app that Start started.
- The tray Ollama is never touched. If you closed it at start, reopen it from the Start menu.

### When something is off

| You see | Do this |
| --- | --- |
| "Port 11435 is also in use…" in the console window | Double-click **Stop AI Demo**, then **Start AI Demo** again |
| "Port 8765 is used by a leftover demo app from this folder" | An app started by hand or by a check. Press Enter to stop it and continue (any other program on the port is never stopped: close it yourself) |
| Header stays on "Model loading" for more than 5 minutes | Read the console window; the warm-up prints each mode's time. Press R meanwhile |
| "Replay N of 6" in the header, or the console's "N of 6 recordings on the server" with N below 6 | The workbook, model, settings or prompt changed since the recording, or the page could not download them. Reload the page first. To re-record: ask each config question once in each mode with live answers ready, check the answers, then pin them: `.\.venv\Scripts\python.exe -B -m app.replay pin` |
| "Replay: refresh failed" | The browser still holds all 6 recordings from before; R works. The app stopped answering a refresh |
| First live answer much slower than the rest | The model was cold or the question was not the warmed one. Only the first question of `config.yaml` is pre-warmed per mode |
| The page shows "settings not loaded … retrying" | The app is not answering; check its window or start again |
| Anything else | `runs\run_demo-<time>.txt` has every step with its time; `runs\app-*.log` and `runs\ollama-demo-*.log` have the details |

### Rehearse

- **Command:** `.\.venv\Scripts\python.exe -B tests\rehearsal.py` runs each mode 10 times, warm, on the Ollama
  that Start AI Demo started (it prints which; `--ollama-host` overrides).
- **Report:** tokens, cached tokens, steps, seconds and pass/fail go to `runs\rehearsal.md`. A pass needs a
  complete answer: a reply cut at the output or step limit fails, even with the right figure.
- **Time:** about 45 minutes.
- **Before you start:** Live answers must be ready.

### Use your own workbook

1. Put the data sheets and the `ctx_` sheets in an Excel file. "The workbook and the ctx_ rule" below explains the format.
2. Add `workbook: data\your_file.xlsx` to `config.yaml` (default `data\demo_data.xlsx`), and set the three `questions:` and the page's `placeholder:` text there.
3. Run the test suite, then start the demo.
4. Old recordings stop matching a changed workbook. Record new ones by asking each question once per mode, then pin them
   (`python -m app.replay pin`; `python -m app.replay list` shows which take R plays for each question and mode).

### Recorded runs (R)

- Every live run that ends with an answer is saved in `replay\` and sealed with SHA-256.
- R plays only the **pinned** take for each question and mode (`replay\pinned.txt`). Newer runs are kept as
  history and never replace a pinned take. A take cut at the output or step limit is never played.
- Without a pin, R plays the newest complete take for that question and mode.

## On stage (slides 12 to 14)

| Moment | Presenter | Room sees |
| --- | --- | --- |
| After slide 12 | Mode 1, Tarek types "What was our revenue last quarter?" (no suggested questions on screen) | Whatever the model does without context. Counters climb. |
| After slide 13 | Mode 2, types the same question (R matches it through case, spacing, end punctuation and apostrophes only) | SAR 9.2M with period and calculation; the Compare panel shows both runs |
| Slide 14 | Back to the deck | Why the assistant can now defend the number |

Safeguards: start 10 minutes early and ask once in each mode (warm model); if an answer takes
more than **120 seconds**, press R to play a recorded real run, clearly labelled (step 5); keep
the laptop on power.

## Build history

Claude Code built the demo step by step from `PLAN.md`, Codex audited each step, and two independent
reviews (Fable, Astra) followed. The build notes, audit reports, reviews, run tables and screenshots were
removed from the repository on 14 December 2026 to keep it to what the demo needs; they remain in Git
history (any commit before the clean-up, for example [5a14cb1](https://github.com/muhammedts/ai-context-live-demo/tree/5a14cb1)).

## Measured on the presentation laptop

i7-1165G7, Iris Xe, 32 GB, Ollama on the CPU, `qwen3.5:4b`, about 6 output tokens per second.

**Current workbook: the realistic data estate** (14 December 2026, Tarek's decision card): 16 more data
tables (backup, staging, invoice lines, orders, quotes, ledger, aging, drafts and others). Mode 2's
semantic layer names them as not certified. Warm runs, alternating order:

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

## Requirements

- Windows 10 or 11 (built and tested on Windows 11).
- [Ollama](https://ollama.com) for Windows, default install, with the model pulled once:
  `ollama pull qwen3.5:4b` (Apache 2.0). The app talks to it on `127.0.0.1:11434` only.
- Python 3.12. This repo uses a portable Python 3.12.10 in `tools\python-nuget\` that is **not** in Git.
  To recreate it: download the PSF `python` 3.12.10 package from nuget.org, unzip it into
  `tools\python-nuget\`, then create the virtual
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

One click: double-click **Start AI Demo** (made by `make_shortcuts.ps1`), or `run_demo.bat`. It starts the demo's own Ollama with cloud features off
(proven from its log; on port 11435 when the tray Ollama holds 11434, which it leaves alone), starts
the app and opens the page at once (about 12 s: recorded runs play with R, the header says "Model
loading"), then warms the model (live answers ready after about 90 to 120 s from cold). If cloud-off
cannot be proven it starts replay-only. `run_demo.bat -Stop` stops what it started.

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
| `run_demo.bat`, `run_demo.ps1` | One-click start and stop (`-Stop`) |
| `make_shortcuts.ps1`, `icons\` | Creates the Start AI Demo and Stop AI Demo icons in this folder (the `.lnk` files hold absolute paths, so they are not in Git); `icons\make_icon.py` draws the two `.ico` files with the standard library |
| `data\demo_data.xlsx`, `data\make_demo_data.py` | The workbook and its deterministic generator |
| `tests\` | Tests, the scorer, the rehearsal, and the page checks in a real browser (`browser_check.py`, `replay_check.py`, `noquery_check.py`, `replay_button_check.py`; their screenshots go to `runs\checks\`) |
| `replay\` | The six pinned recorded runs and `pinned.txt` (newer runs are saved here too but not in Git) |
| `.github\workflows\tests.yml` | GitHub runs the offline test suite on Windows on every push |
| `runs\` | One JSON-lines log per question, launcher logs, check output (not in Git) |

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
  outside this folder.
- **4B model:** `qwen3.5:9b` measured 3.6 tokens/s on this laptop, so the plan's rule switched to
  the 4B (about 6 tokens/s).
- **Cutoff 120 s** (13 December 2026, was 60 s): warm mode 2 answers measured 94 to 132 s; Tarek
  chose to speed both modes up with the same shared changes and raise the cutoff.
- **`think: false`:** Qwen's thinking mode off, for speed and comparable token counts.
- **`num_ctx: 8192`:** room for the prompt plus query results, the same for both modes.
- **Temperature 0, seed 42**, fresh conversation per question.
