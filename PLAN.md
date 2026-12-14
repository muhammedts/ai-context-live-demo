# Live Graduate demo: implementation plan

Dec 12, 2026 · @Muhammed Tarek Soudi

## Goal

The demo turns the new hire from slides 4, 12 and 14 into a real AI that the audience watches answer live. The same open-source model gets the same question and the same Excel data twice. Without context it has to guess what revenue means, and whatever it does is shown as it happens. With context it answers SAR 9.2M in net invoiced sales and shows the calculation.

The page also shows how many tokens each answer took. That is the live proof for slide 9: undocumented data makes the AI search again and again.

Three rules keep the demo honest:

- Same model, settings, question, tools, step limit and workbook data. Mode 1 receives the raw schema with sample rows; mode 2 receives the semantic layer built from the ctx_ sheets in its place. Nothing is hard-coded and every number comes from the model's own SQL. Every run starts a fresh conversation. (Decision of 13 December 2026, Tarek: the semantic layer replaces the raw schema in mode 2, so mode 2 can be cheaper, faster and correct.)
- Nothing is hard-coded. The model writes its own queries and its own answer.
- Everything runs on the laptop, with no internet, so the venue network cannot break it.

## What the audience sees

One local web page that looks like any other AI chat tool: a generic "AI Assistant", large enough to read from the back of the room. Decision (13 December 2026): Tarek asked for a generic assistant instead of the "New hire / Colleague" tabs and pictures. The design was made in Claude Design; its source is kept unchanged in `design\` and the live page in `web\` is built from it.

| | Mode 1: Data only | Mode 2: Data + Context |
| --- | --- | --- |
| Shown after | Slide 12 | Slide 13 |
| The model receives | The raw schema: every data table's name, columns, types and three sample rows | The semantic layer built from the context sheets, in place of the raw schema (decision of 13 December 2026). Measured first-step prompt on the estate workbook: 3,858 tokens in mode 1, 1,313 in mode 2 |
| Behavior | Not scripted. It may pick a number, ask what revenue means, or reach the right figure and state its assumptions. | Must answer SAR 9.2M in net invoiced sales for July to September 2026, calculated as invoices minus credit notes |

The two modes are a switch in the header (keys 1 and 2). Every answer carries a tag with its mode. The page has:

- A composer on an empty page with a greeting and a one-line hint, and no suggested questions: Tarek types each question himself on stage, so the room sees nothing is pre-loaded (decision of 13 December 2026, Tarek: "remove the recommendations, i will write it to be more transparent"). The three rehearsal questions live in `config.yaml` (`questions:`) for tests, rehearsal and recordings, never on screen.
- The answer, streaming word by word, in large text.
- A "Ran N queries" block above each answer that lists each query the model ran, in plain words, with the SQL and its result on click. While a query runs it says "Running query N…" (the server's query_started event).
- A stats line under each answer: input tokens, output tokens, total tokens, number of steps (model calls) and seconds.
- A header dot with the model status and the model name in the footer, both from the server.

A Compare panel shows the last result of each mode side by side: answer, total tokens, steps and time, with a bar for tokens. This is the picture Tarek talks over.

A "Data" button opens a read-only view of every Excel sheet, so the audience sees that the data really is the same.
## Model and runtime

The model runs locally through Ollama, a free open-source model runner for Windows. The app talks to it on `localhost:11434`.

| Laptop | Model | Download | Speed on CPU (estimate) |
| --- | --- | --- | --- |
| 16 GB RAM or more | Qwen3.5 9B (`qwen3.5:9b`) | about 7 GB | about 6 to 12 tokens per second |
| 8 GB RAM | Qwen3.5 4B | about 3.5 GB | about 12 to 20 tokens per second |

Sizes and speeds come from a [guide to local models on 16 GB laptops](https://www.promptquorum.com/prompt-bites/best-local-llm-16gb-ram-laptop), updated October 2026. They are estimates, so step 1 measures the real speed on Tarek's laptop. Confirm the exact model tag and its license on the Ollama library page before the download.

The model name is one line in a config file. A dedicated graphics card makes the demo several times faster, and the same code uses it without changes.

Decision (12 December 2026): the presentation laptop (i7-1165G7, Iris Xe, 32 GB) measured about 6 tokens per second on `qwen3.5:4b`, under the 8 tokens per second target. Tarek chose to keep the 4B on this laptop and allow up to 60 seconds per answer, with short answers and the live steps narrated as they appear. The recording stays as the backup.

Decision (13 December 2026): step 2 measured warm Tab 2 answers at 94 to 132 seconds. Tarek chose to speed both tabs up with the same shared changes (one-sentence final answers, clearer table hints in the tool description) and to raise the cutoff to 120 seconds, narrating each query as it appears.

Settings that keep a live demo stable: temperature 0, a fixed seed, a limit of 400 output tokens per step, and the model loaded into memory before the talk with `keep_alive` set to 2 hours.

## Architecture

The model never does arithmetic on rows. It writes a SQL query, the app runs it on the workbook, and the model reads the result. Small models are weak at adding up hundreds of rows but good at writing a query, and this is also how real AI agents work.

```text
Web page (web\index.html)  --question-->  Local app (app\server.py)  --prompt-->  Open-source model (Ollama, localhost:11434)
Web page                    <--answer---   Local app                   <--SQL, answer--  Open-source model
                                           Local app --runs the SQL, read-only--> Excel workbook in DuckDB (data\demo_data.xlsx)
Everything runs on the laptop, with no internet.
```

The app and the model repeat the prompt, SQL and result loop until the model gives a final answer or reaches 6 steps. Both tabs use this same loop.

### SQL boundary

The model's SQL is untrusted input, so the limits are part of the acceptance criteria for step 2. [DuckDB advises](https://duckdb.org/security) isolation at process or operating-system level for untrusted SQL.

- The model can query only the tables loaded from the workbook's data sheets.
- One statement per call, and it must be a `SELECT`. Writes, `ATTACH`, `COPY`, `INSTALL`, `LOAD`, `PRAGMA` and `SET` are refused before they reach DuckDB.
- DuckDB runs with `enable_external_access` off, extension install and autoload off, and `lock_configuration` on, so a query cannot read files or reach the network.
- Results are cut to 200 rows and 20 columns before they go back to the model.
- Each query runs in a separate worker process with a 5-second limit. On timeout the process is killed and the model gets a short error.

| Part | Choice | Why |
| --- | --- | --- |
| Local app | Python 3.11 or newer, FastAPI, one file | Small, and easy for Codex to audit |
| Data engine | DuckDB, in memory, read-only | Reads Excel with openpyxl (values exactly as stored), fast SQL, no server |
| Web page | One HTML file with plain JavaScript and CSS | No build step, no downloads from the internet at show time |
| Model link | Ollama `/api/chat` with streaming and one tool, `run_sql` | Returns token counts for every call |

All files live in `D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo\`:

| Path inside `live-demo\` | Content |
| --- | --- |
| `PLAN.md` | This plan, for Claude Code and Codex to read |
| `config.yaml` | Model name, step limit, demo date, port |
| `app\server.py` | Routes, the question loop, token totals |
| `app\workbook.py` | Loads the Excel file, builds the schema text (mode 1) and the semantic layer (mode 2) |
| `app\prompts.py` | One system prompt template and one tool definition for both modes; only the data block differs |
| `web\index.html`, `web\styles.css`, `web\app.js` | The page (no image assets) |
| `data\demo_data.xlsx` | The workbook |
| `data\make_demo_data.py` | Rebuilds the sample workbook |
| `replay\` | Saved good runs for the fallback |
| `tests\` | Automated checks |
| `audit\` | Codex wrote one report per step here (removed 14 December 2026, see below) |
| `run_demo.bat` | Starts Ollama, warms the model, starts the app, opens the page |

## Excel workbook

One file, `live-demo\data\demo_data.xlsx`, feeds both tabs. A sheet whose name starts with `ctx_` is context. Every other sheet is data. Tarek can replace the file with his own workbook if it follows this rule, with no code change.

The sample workbook reproduces slide 12, so the live numbers match the deck.

| Sheet | Kind | Content | Sum for last quarter |
| --- | --- | --- | --- |
| `INV_HDR` | Data | About 400 invoices over four quarters: `INV_NO`, `CUST_ID`, `DOC_DT`, `AMT_LC`, `STS` | SAR 10.0M |
| `CN_HDR` | Data | Credit notes and returns: `CN_NO`, `INV_NO`, `DOC_DT`, `AMT_LC`, `RSN_CD` | SAR 0.8M |
| `RCPT` | Data | Bank receipts: `RCPT_NO`, `INV_NO`, `VAL_DT`, `AMT_LC` | SAR 7.6M |
| `CUST` | Data | Customers: `CUST_ID`, `NM`, `SEG`, `RGN` |  |
| 16 more data sheets | Data | The rest of a realistic billing/ERP export, consistent with the four certified tables: `INV_HDR_BAK` (backup cut on 1 September), `INV_STG` (staging: duplicates and unposted rows), `INV_LN` (invoice lines with tax), `TAX_DTL`, `SO_HDR` (sales orders), `QT_HDR` (quotes), `GL_JRNL` (monthly journals with accruals), `GL_ACCT`, `AR_AGE` (aging on 30 September), `RCPT_UNAPP` (unapplied receipts), `CN_TMP` (draft credit notes), `CUST_OLD`, `PRD`, `FX_RT`, `DEPT`, `RGN_MAP`. Several give a tempting but wrong Q3 "revenue": orders 11.6M, gross with tax 11.5M, staging 10.9M posted, ledger 9.0M. | not certified |
| `ctx_metrics` | Context | Measures: revenue (net invoiced sales) = invoices minus credit notes, each by its own document date; revenue per customer attribute; gross invoiced sales; cash collected = receipts by value date |  |
| `ctx_tables` | Context | One row per data table: what it holds and its grain |  |
| `ctx_columns` | Context | One row per table and column: plain meaning, unit, allowed codes |  |
| `ctx_rules` | Context | Fiscal quarters, currency, which table is the official source for which measure, and one line naming the other tables as not certified for reporting (no figures, no queries) |  |

Decision (13 December 2026, Tarek, decision card "Realistic data estate"): make the gap between the modes obvious with a realistic data estate, but "make sure this is not taking forever in the demo". The extra tables are built from their own random stream, so the four certified tables and their sums are byte-for-byte unchanged. Mode 1 gets every data table (names, columns, types, three sample rows each). Mode 2's semantic layer documents the certified tables and names the rest in that one line. Both modes can query every table.

Decision (14 December 2026, Tarek, decision card "Warm both modes' prompts before the talk, or only the model?"): warm both. `run_demo` keeps warming the model and both modes' prompts before the talk, so warm answers take about 35 to 40 s in either mode. The gap shows in tokens (about 8,000 against 3,000 on cash and credit notes) and in wrong against right answers, not in seconds. Measured in `audit\estate-measurement.md`.

The column names are short codes on purpose, as in a real billing system. That is the missing context, not a trick.

The demo date is fixed in `config.yaml` (15 October 2026), so "last quarter" always means July to September 2026. Both tabs get this date.

`make_demo_data.py` builds the workbook with a fixed random seed and checks the three sums to the riyal. All figures are illustrative, as on the slides.

In Tab 1 the model receives the table names, column names, column types and three sample rows per table. In Tab 2 it receives the semantic layer in their place: the tables the context sheets document, with their columns, types and meaning, and the other context sheets as text (Tarek's decision of 13 December 2026).

## Token and time counters

The numbers come from the model runner itself, not from an estimate. The last chunk of every Ollama reply carries `prompt_eval_count` (input tokens), `eval_count` (output tokens) and `total_duration` in nanoseconds, as the [Ollama usage page](https://docs.ollama.com/api/usage) describes.

The app adds these up over all steps of one question and sends them to the page after each step, so the counter climbs while the model works.

| Counter | Source |
| --- | --- |
| Input tokens | Sum of `prompt_eval_count` over all steps |
| Output tokens | Sum of `eval_count` over all steps |
| Total tokens | Input plus output |
| Steps | Number of model calls |
| Seconds | Wall clock from question to final answer |

The app also logs `prompt_eval_cached_count`, the prompt tokens Ollama read from its cache, for every call. Cached tokens make a run faster, so the rehearsal report shows them next to the time.

Tokens, steps and time are observations, not targets. Tab 1 may take more steps, because the model explores the tables. It may also cost fewer tokens: Tab 2 starts with a longer prompt, because it carries the context. The rehearsal in step 6 measures both. If Tab 2 costs more, Tarek says so on stage and adds "tokens per correct answer", where Tab 1 has no correct answer to divide by. The counters are never adjusted.

## Build steps and Codex audits

Note (14 December 2026, Tarek: "Clean up the reviews and all this not required stuff, and remove it from Git"): the build is done. `audit\` (build notes, Codex audits, the Fable and Astra reviews, run tables, screenshots), `design\`, the agent prompt files (`AGENTS.md`, `PROMPT_*.md`) and build-only scripts were removed from the repository. They remain in Git history (any commit up to 5a14cb1). The process below is kept as the record of how it was built.

Claude Code builds one step at a time, and Codex audits each step before the next one starts. Both work in the same folder and talk through files in `live-demo\audit\`.

1. Claude Code builds step N and writes `audit\step-N-build.md`: what was built, how to run it, and the test output.
2. Codex audits step N and writes `audit\step-N-audit.md`: PASS or FAIL, then findings with file and line.
3. On FAIL, Claude Code fixes the findings and Codex audits again. Step N+1 starts only after a PASS.

### Prompt for Claude Code (paste once)

```text
You are building a live demo for a conference talk.
Work only inside this folder:
D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo\

Read PLAN.md in that folder first. It is the specification. Follow its paths, names and rules exactly.

Build ONE step at a time, starting with step 0.
After each step:
1. Run the checks listed under "Done when" for that step.
2. Write audit\step-N-build.md with: files created or changed, the exact commands to run it, and the real output of the checks.
3. Stop and tell me the step is ready for audit. Do not start the next step.

When I say "audit N is in", read audit\step-N-audit.md. Fix every finding, add a "Fixes" section to step-N-build.md, and stop again.

Hard rules:
- Never hard-code an answer, a number or a token count. Same model, settings, question, tools, step limit and workbook data. Mode 1 receives the raw schema with sample rows; mode 2 receives the semantic layer built from the ctx_ sheets in its place. Nothing is hard-coded and every number comes from the model's own SQL.
- Never tell the model to be wrong or vague in Tab 1. What Tab 1 answers is an observation, not a target. Tokens, steps and time are observations too.
- Every run starts a fresh conversation.
- No internet at run time: no CDN links, no web fonts, no remote calls except localhost.
- The SQL tool is read-only.
- Do not touch any file outside live-demo\, and do not change the pptx or docx files in the parent folder. The only approved exception is the Ollama install and its model store (see "Setup scope" in PLAN.md).
```

### Prompt for Codex (paste once)

```text
You are the independent auditor of a live demo built by another AI coding agent.
The project is in:
D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo\

Read PLAN.md in that folder first. It is the specification.
You audit one step at a time. I will tell you the step number and paste the step's audit checks from PLAN.md.

For each audit:
1. Read audit\step-N-build.md, then read the code itself. Do not trust the build notes.
2. Run the commands and tests yourself and compare with the claimed output.
3. Check the step's "Done when" list and its audit checks, one by one.
4. Always check the hard rules: no hard-coded answers or token counts, identical setup in both tabs except the data block (raw schema with sample rows in mode 1, the semantic layer from the ctx_ sheets in mode 2), no internet at run time, read-only SQL inside the SQL boundary, a fresh conversation per run, nothing changed outside live-demo\ (compare the parent folder with audit\baseline.txt).
5. Write audit\step-N-audit.md: first line PASS or FAIL, then a table of findings (severity, file and line, what is wrong, how to fix), then what you ran and what you could not verify.

Do not fix the code yourself. Report only. Be strict: this runs live in front of an audience.
```

### Setup scope

Ollama and its model store are an approved prerequisite outside `live-demo\`. Tarek installs Ollama once and pulls the model, or approves Claude Code doing exactly that. Nothing else outside the folder may change.

Decision (12 December 2026): Tarek chose the normal system-wide install in Ollama's default location, with models in its default store, so he can use Ollama and the model in other projects too. Ollama is a laptop prerequisite, not part of the demo folder.

The alternative is to keep the model files inside the project by pointing `OLLAMA_MODELS` at `live-demo\models\`. That keeps everything in one place but puts about 7 GB into the event folder, which must then stay out of Git.

Step 0 writes `audit\baseline.txt`: every file in the parent event folder with its size and SHA-256 hash. Each later audit compares against it to prove the decks and notes are unchanged.

### Step 0: Setup and speed test

- Build: create the folder tree, `config.yaml`, `requirements.txt` and a Python virtual environment in `live-demo\.venv`. Confirm that Ollama is installed and the model is pulled (see Setup scope), write the baseline of the parent folder, and write `tests\speed_test.py`, which sends one 1,500-token prompt and prints tokens per second.
- Done when: the speed test prints input tokens, output tokens and tokens per second from the real model. `audit\step-0-build.md` records the laptop's RAM, processor and graphics card.
- Decision: under 8 tokens per second, switch to the smaller model in `config.yaml` and test again.

```text
Audit step 0. Check that the model named in config.yaml is the one Ollama actually loads, that its license allows this use, that requirements.txt pins versions, and that the speed figures in the build notes match your own run of tests\speed_test.py. Check the setup scope: what was installed or changed outside live-demo\, and whether it stays within what PLAN.md approves. Verify audit\baseline.txt against the parent folder with your own hashes.
```

### Step 1: Workbook and loader

- Build: `data\make_demo_data.py`, `data\demo_data.xlsx` and `app\workbook.py`. The loader puts every data sheet into DuckDB and returns the schema text (mode 1), the context text, and (since 13 December 2026) the semantic layer for mode 2: every real table and column with its type, annotated from the ctx_ sheets, then the metrics and rules, with no sample rows and no figures.
- Done when: tests prove the last-quarter sums are exactly 10,000,000, 800,000 and 7,600,000, that no `ctx_` sheet becomes a table, and that the schema text contains no word from the context sheets.

```text
Audit step 1. Recompute the three sums yourself with your own SQL. Confirm the generator is deterministic (run it twice, compare files). Look for any leak of context into the Tab 1 schema text: comments, friendly column names, sample rows that explain the codes. Swap in a workbook with different sheet names and confirm the loader still works.
```

### Step 2: Question loop and token totals

- Build: `app\prompts.py` and the loop in `app\server.py`, usable from the command line: `python -m app.ask --mode lost "question"` and `--mode context`. The loop gives the model one tool, `run_sql`, limits it to 6 steps, starts every run as a fresh conversation, and adds up the token counts. This step also builds the SQL boundary and a scorer, `tests\score.py`, which checks an answer for the figure, the period and the calculation.
- Done when: in 10 of 10 runs the context mode states SAR 9.2M as net invoiced sales, names July to September 2026, and shows invoices minus credit notes. The lost mode finishes within 6 steps in 10 of 10 runs, and its answers are recorded as they come out, right or wrong. A test proves the two requests differ only by the context text. Every SQL boundary rule has a test. A table of answers, scores, steps and tokens for all 20 runs is in the build notes.

```text
Audit step 2. Diff the two system prompts: the only difference allowed is the data block (mode 1: raw schema with sample rows; mode 2: the semantic layer built from the ctx_ sheets in its place). Capture the two raw requests sent to Ollama and confirm that model, temperature, seed, step limit, tool and workbook data are identical, and that each run starts with no earlier messages. Check every rule under "SQL boundary" in PLAN.md, then try to break it: INSERT, DROP, ATTACH, COPY, INSTALL, LOAD, SET, two statements in one call, reading a file from disk, a network read, a query that returns 1 million rows, a query that never ends. Run tests\score.py against a correct answer, a wrong figure, a missing period and a missing calculation. Confirm nothing pushes the lost mode toward a wrong or vague answer. Check that token totals equal the sum of the raw Ollama fields, by logging the raw replies. Run both modes 5 times yourself and report the answers.
```

### Step 3: Streaming API

- Build: FastAPI routes in `app\server.py`. `POST /ask` streams events (text, step, token totals, done) with server-sent events. `GET /workbook` returns the sheets for the workbook view. `GET /health` reports whether the model is loaded.
- Done when: a test client receives a full event stream for both modes, and a second question while one is running is queued or refused cleanly.

```text
Audit step 3. Check error paths: Ollama not running, model not pulled, model reply that is not valid tool JSON, client disconnects mid-stream. Each must produce a clear event, never a hung page. Confirm the server binds to 127.0.0.1 only.
```

### Step 4: Web page

- Build: `web\index.html`, `styles.css` and `app.js`, built from the Claude Design source in `design\`. A generic AI assistant: mode switch, typed questions (no suggested questions since 13 Dec 2026), streaming answer, "Ran N queries" block, stats line, Compare panel, Data view. Text readable at 1920 by 1080 from 10 meters. Keys: 1 and 2 switch mode and R plays the recorded run, but all three are ignored while typing in the composer; Alt+1 and Alt+2 switch mode from anywhere; Enter asks; typing a letter anywhere focuses the composer. The Compare panel needs full screen (F11) at 1280 by 720.
- Done when: both tabs work end to end in Edge and Chrome with the network cable out and Wi-Fi off. Both tabs are also proven to work with the network off (carried over from the step 0 audit).

```text
Audit step 4. Open the page with the network disabled and list every request that is not to 127.0.0.1. Confirm the numbers on the page equal the numbers in the server log for the same run. Check the page at 1920x1080 and 1280x720 for overflow. Check that nothing on the page claims more than the demo does (no fake progress, no invented figures).
```

### Step 5: Fallback and one-click start

- Build: replay mode and `run_demo.bat`. Every successful run is saved to `replay\`. Pressing R replays a saved real run of the same question in the same mode at its recorded speed (because the question is typed, "the same question" ignores only case, surrounding or repeated spaces, trailing punctuation and straight or curly apostrophes; any other difference in wording does not match), with a visible "Recorded run" label; when there is none, the page says "No recorded run for this question" and replays nothing. Never sample data. The start script starts Ollama, loads the model, starts the app and opens the page.
- Done when: from a cold laptop, one double-click gives a working page in under 2 minutes ("working page" = the page is open and recorded runs play with R; the time until live answers are ready is measured and reported alongside it, not hidden: decision of 13 December 2026 after the step 2-5 audit, flagged for Codex), replay works with Ollama stopped, and pressing R during a live answer cancels the live stream, shows the Recorded run label and leaves the comparison strip usable. The Ollama process that serves the demo is proven to start with cloud features disabled, for that process only (carried over from the step 0 audit).

```text
Audit step 5. Confirm the "Recorded run" label always shows in replay and cannot be hidden. Confirm replay files hold real past runs, not hand-written ones. Press R in the middle of a live answer: the live stream must stop on the server too, the label must show, and the comparison strip must stay usable. Run run_demo.bat twice in a row and with the port already in use.
```

### Step 6: Rehearsal report

- Build: `tests\rehearsal.py` runs the three rehearsal questions (`config.yaml` `questions:`) 10 times in each tab on the presentation laptop, alternating which tab goes first, and writes `audit\rehearsal.md`: answers, steps, tokens and seconds, with the median and the worst case.
- Done when: Tab 2 passes the scorer in every run, the worst-case time per answer (warm model) is under 120 seconds (the same cutoff as on stage), and the report records tokens, cached tokens, steps and time for both tabs exactly as they came out.

```text
Audit step 6. Rerun tests\rehearsal.py on the presentation laptop and compare with audit\rehearsal.md. Confirm the 120-second cutoff, the alternating run order, and that tokens, cached tokens, steps and time are reported as measured, with no result left out. Give a final verdict: is this safe to run live? List the three most likely ways it fails on stage and what the presenter should do for each.
```

## On stage

The demo adds about 3 minutes to a talk of about 22 minutes, which fits the 30-minute slot. Questions from the audience wait for the discussion hour.

| Moment | What Tarek does | What the room sees |
| --- | --- | --- |
| After slide 12 | Picks mode 1 "Data only" (key 1), types "What was our revenue last quarter?" and presses Enter | Whatever the model does without context: a guess, a question back, or an answer with its assumptions. The counters climb. |
| After slide 13 | Picks mode 2 "Data + Context" (key 2), types the same question | SAR 9.2M in net invoiced sales, with the period and the calculation. The Compare panel shows both runs. |
| Slide 14 | Returns to the deck | The payoff: why the assistant can now defend the number |

Three safeguards for a live run:

- Start `run_demo.bat` 10 minutes before the talk and ask the question once in each mode, so the model is warm.
- If an answer takes more than 120 seconds, press R. The recorded run plays with its label, and Tarek says it is a recording from this laptop.
- Keep the laptop on power and close other heavy programs. A model on battery saver runs at half speed.

## Decisions of 14 December 2026 (Tarek)

These are Tarek's own decisions, given in the project thread and confirmed on a decision card on 14 December 2026. They override any older line in this plan.

| Topic | Decision | Tarek's words |
| --- | --- | --- |
| Step 2 acceptance (review item R5) | A run passes when the model's own SQL result equals the expected figure exactly and the answer states that figure and the period. Answers the model never gave are out of scope for audits; the scorer is not hardened further against constructed cases. | "no ignore codex we cannot Harden every case" |
| Cable-out test (steps 4 and 5) | Waived. The venue has network. The rule stays that the demo makes no internet calls at run time, proven by the request logs. | "i will still have network at the demo" |
| R with no exact match (R3b) | Show that mode's recorded questions to pick from; the replay shows its own recorded question and the "Recorded run" label. | "yes why not" |
| Replay speed (R4a) | Recordings play at their recorded speed, not faster. | "40 sec is ok no need to double speed" |
| "New tokens" on the page (R7) | Hidden on the page; kept in logs and reports. | "yes hide it please" |
| Warm-up before the talk | Warm both modes' prompts (one question per mode), as `run_demo` does. | Decision card, 14 Dec |
| Step 6 rehearsal | Tarek rehearses himself; `tests\rehearsal.py` is available but optional. | "this is 100% on me i will manage" |

## Open decisions

The first choice to make, before step 0, is the setup scope: Ollama as an approved prerequisite outside the folder (recommended), or the model files kept inside `live-demo\models\`.

| Decision | Recommendation |
| --- | --- |
| Which laptop presents, and its RAM and graphics card | Decides the model size. Step 0 measures it. |
| Sample workbook from slide 12, or Tarek's own sheets | Start with the slide 12 workbook. Swap later through the `ctx_` naming rule. |
| Show the model's name on the page | Yes, small, in the footer. It proves the model is open source and stays vendor-neutral. |
| Questions in English only, or Arabic too | English first. Test Arabic in step 6 before promising it. |
| A third tab for "Who may see it?" (access by role) | Leave out of the first version. It doubles the build for one slide. |

## Sources

- [Ollama usage fields](https://docs.ollama.com/api/usage), opened 12 December 2026
- [Best local models for 16 GB laptops](https://www.promptquorum.com/prompt-bites/best-local-llm-16gb-ram-laptop), updated 17 October 2026
