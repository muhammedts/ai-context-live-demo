# Steps 2 and 3: build notes (question loop, SQL boundary, scorer, streaming API)

> **Step 3 passed audit** (Codex re-audit at 1fb5f0f, 13 December 2026): [audit/step-2-3-4-audit.md](step-2-3-4-audit.md). Step 2 failed that audit on the scorer; see "Fixes (audit 2-3-4)" at the end.

Tarek asked for steps 2 and 3 to be built together and audited together. This one file covers both steps.

## Result in short

- **Step 2:**
  - Context mode passed the scorer in **10 of 10** runs: SAR 9.2M, July to September 2026, invoices minus credit notes.
  - Lost mode finished in **2 steps in 10 of 10** runs, well within the limit of 6. It gave the same answer every time: 8,757,851, which is invoices only, for 15 July to 14 October 2026. That answer is recorded exactly as it came out.
  - The two raw requests differ only by the context text. Every SQL boundary rule has a test. Token totals equal the sums of the raw Ollama fields in all 20 logs.
- **Step 3:**
  - FastAPI on 127.0.0.1 only: `POST /ask` (server-sent events), `GET /workbook`, `GET /health`.
  - A test client receives a full event stream in both modes. A second question while one runs gets HTTP 409 with one clear `error` event.
  - The error paths are tested (Ollama down, model not pulled, bad tool JSON, timeout). A client disconnect closes the Ollama stream (tested over real HTTP).
  - A live run through the API with the real model streamed the whole answer.
- **Open point, for Tarek (step 6 decides it):** a warm context-mode answer took **103 to 132 s** in the 10 run-table runs (one separate API run took 94.1 s; corrected in Fixes) on this laptop. The stage cutoff is 60 s. Details under "Speed" below.
- **Open point, the parent folder:** the deck `Modern_Data_Platforms_v8_Mixed.pptx` no longer matches `audit\baseline.txt`. PowerPoint saved it at 11:26:16 today (it has been open in PowerPoint since 01:14). Nothing in this build writes outside `live-demo\`. I did not rewrite the baseline. See "Baseline".

## Files

| File | Status | What it is |
|---|---|---|
| `app\prompts.py` | new | ONE system prompt template for both tabs; Tab 2 = the same text + the context text in a delimited block; the `run_sql` tool definition |
| `app\sqltool.py` | new | The SQL boundary: parser checks, table and function allowlist, worker process with a 5 s kill, 200 rows / 20 columns / 8,000 characters cut |
| `app\server.py` | new | The question loop (`Demo.ask`), token totals, run logs, and the FastAPI app (`/ask`, `/workbook`, `/health`), bound to 127.0.0.1 |
| `app\ask.py` | new | Command line: `python -m app.ask --mode lost|context "question"` |
| `tests\score.py` | new | The scorer: figure, period, calculation |
| `tests\step2_runs.py` | new | The 20 live runs, written row by row to `audit\step-2-runs.md` |
| `tests\check_run_logs.py` | new | Recomputes token totals from the raw replies in run logs |
| `tests\fake_ollama.py` | new | Test stand-ins for Ollama: a scripted mock transport, and a real slow loopback HTTP server that records when its client hangs up |
| `tests\test_sqltool.py` | new | 73 tests: one per SQL boundary rule and attack |
| `tests\test_loop.py` | new | 31 tests: prompts, request parity, fresh conversations, token sums, step limit, tool errors, error paths, cancel, loopback |
| `tests\test_score.py` | new | 20 tests: correct, wrong figure, missing or wrong period, missing or wrong calculation |
| `tests\test_server.py` | new | 21 tests: event stream in both modes, 409, bad requests, error events, /workbook, /health, real-HTTP disconnect and 409, 127.0.0.1 binding |
| `audit\step-2-runs.md` | new | The table of all 20 live runs, as written by `step2_runs.py` |
| `config.yaml` | changed | Added `options.num_ctx: 8192`, `sql_timeout_seconds: 5`, `ollama_read_timeout_seconds: 120` and `run_log_dir: runs` (identical for both tabs) |
| `.gitignore` | changed | Added `runs/`. Run logs stay on the laptop for audits; they hold only requests and model replies. |

The plan lists one file for the local app (`app\server.py`). I put the SQL boundary in its own module, `app\sqltool.py`, for two reasons: the worker process imports only that module and the loader (not FastAPI), and the boundary is easier to audit on its own. `app\workbook.py` is already separate, as the plan says.

## How to run

```powershell
.\.venv\Scripts\python.exe -m app.ask --mode lost "What was our revenue last quarter?"
.\.venv\Scripts\python.exe -m app.ask --mode context "What was our revenue last quarter?"
.\.venv\Scripts\python.exe -m app.server                       # API on http://127.0.0.1:8765
.\.venv\Scripts\python.exe tests\step2_runs.py --pairs 10      # the 20 live runs
.\.venv\Scripts\python.exe tests\check_run_logs.py runs\*.jsonl
.\.venv\Scripts\python.exe tests\score.py "an answer to score"
.\.venv\Scripts\python.exe -m pytest tests -v -p no:cacheprovider
```

## Step 2: how it works

**Prompts (`app\prompts.py`).** There is one template. Both tabs get:
- the demo date from `config.yaml`, written out ("Thursday 15 October 2026") and as `2026-10-15`;
- the schema text;
- the same instructions.

Context mode appends `BUSINESS CONTEXT (from the workbook's context sheets) ... END OF BUSINESS CONTEXT` holding the context text, and nothing else differs. A test checks `context == lost + CONTEXT_BLOCK.format(context_text)`.

Another test checks that the template and tool description contain none of these words: revenue, invoice, credit, net, sales, minus, subtract, quarter, Q3, July, September, 9.2, million, SAR, riyal, INV_HDR, CN_HDR, RCPT, wrong, vague, guess, unsure. The only numbers in the instructions are "3 sentences" and "200 rows". Nothing asks either tab to be wrong or vague.

**The loop (`Demo.ask` in `app\server.py`):**
- Every run starts fresh: `[system, question]`.
- Each model call is one step.
  - If the reply has tool calls, each query runs through the SQL boundary and its result goes back as a `tool` message.
  - If the reply has no tool call, that text is the answer.
- On step 6, the last allowed step, the request has no tools, plus one user line: "You have reached the query limit. Give your final answer now, from the results you have." So a run always ends with an answer. This is identical for both tabs and contains no hint. If the model still tries a tool call there, the run ends with `stop_reason: step_limit`.
- Settings: temperature 0, seed 42, num_predict 400, num_ctx 8192, think false, keep_alive 2h, all from `config.yaml` and the same for both tabs.

**Token totals.** These are sums over the steps of Ollama's own `prompt_eval_count` (input), `eval_count` (output) and `prompt_eval_cached_count` (cached, `None` if Ollama never reports it).

The live logs show that Ollama 0.40.21 counts the whole prompt in `prompt_eval_count`, cached tokens included. `prompt_eval_cached_count` is the part of it read from the cache. The counters are shown exactly as reported; nothing is adjusted.

Every request body and every raw reply line goes to `runs\<time>-<mode>.jsonl`. `tests\check_run_logs.py` recomputes the totals from those raw lines.

**The SQL boundary (`app\sqltool.py`).** Checks in order; the first failure refuses the query with a short reason that goes back to the model:
1. **DuckDB's own parser** (parse only): exactly one statement, of type SELECT.
2. **A keyword scan** outside string literals: INSERT, UPDATE, DELETE, DROP, CREATE, ALTER, ATTACH, DETACH, COPY, INSTALL, LOAD, PRAGMA, SET, RESET, CALL, EXPORT, IMPORT and similar.
3. **DuckDB's parse tree** (`json_serialize_sql`, parse only):
   - Every table read must be a workbook data table, or a name the query defines with WITH.
   - Refused: table functions (read_csv, read_text, glob, range, duckdb_settings, ...); paths or URLs used as tables; other schemas or catalogs (information_schema, pg_catalog, memory.main); file, environment and settings functions (read_*, getenv, current_setting, ...).
4. **The query runs in a separate worker process** with its own locked in-memory DuckDB (`enable_external_access` off, extension install and autoload off, `lock_configuration` on).
   - A query gets 5 s. After that the process is killed, the model gets "the query took longer than 5 seconds and was stopped", and a new worker starts for the next query.
5. **Results are cut** to 200 rows and 20 columns, and the cut is stated in the result.
   - I also cut each result to 8,000 characters, so one wide result cannot push the system prompt out of the model's context window.

**Step events for the page.** Each query yields a `step` event with the SQL, the result (first 2,000 characters), ok/error, the seconds taken, and a plain-words summary built from the parse tree. Example: "Sum of AMT_LC from INV_HDR and CN_HDR, filtered on DOC_DT → 1 row".

### Shared-prompt changes made while building (applied to both tabs)

The coordinator allowed improving the shared prompt if context mode failed. All of these were scratch runs before the recorded 20 (logs in my scratch folder, not in `runs\`):

| Version | Change (same text in both tabs) | Context mode | Lost mode |
|---|---|---|---|
| First draft | — | SAR 9.5M for Oct–Dec 2025 (wrong quarter, credit notes joined to invoice dates) | 9,501,373: Jan–Mar 2026, paid invoices only |
| A | Before the first query, write the exact start and end dates of the period | SAR 3.0M, said "Jul–Sep 2025" (wrong year, wrong date arithmetic) | 1,699,895: invoices plus credit notes, Jul 16–Oct 15 2025 |
| B | Date also written out in words; dates line given as "Period: <first day> to <last day>" in YYYY-MM-DD | Right period, but answered "SAR 45.8 million" **without calling the tool** | not run |
| C (shipped) | B, plus "never state a figure that did not come from a run_sql result" and "Then call run_sql" | **SAR 9.2M, July 1–September 30 2026, invoices minus credit notes** | 8,757,851: invoices only, Jul 15–Oct 14 2026 |

None of the changes names a figure, a measure, a quarter or a table. They ask both tabs for the same procedure: write the period, then query, and use only queried figures. What Tab 1 does with that is an observation.

## Step 2: the 20 recorded runs

`tests\step2_runs.py --pairs 10` ran on 2026-12-13 from 11:40 to 12:07 on the presentation laptop, with model `qwen3.5:4b`. Each pair alternates which mode goes first (pair 1: context then lost; pair 2: lost then context; and so on). Each row was written to `audit\step-2-runs.md` the moment its run ended. Nothing was retried or left out.

While these runs were going, I ran unit tests in parallel for a few minutes (SQL worker and server tests). That may have added a few seconds to some runs; the times are shown as measured.

Input counts all prompt tokens, cached ones included; Cached is the part read from Ollama's cache.

| # | Mode | Answer (as given) | Figure | Period | Calc | Pass | Steps | Queries | Input | Output | Cached | Total | Seconds | Stop | Log |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | context | Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period. | yes | yes | yes | **PASS** | 3 | 2 | 6753 | 510 | 5491 | 7263 | 132.16 | answer | 20261213-114000-926838-context.jsonl |
| 2 | lost | The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is calculated by summing all invoice amounts (`AMT_LC`) from the `INV_HDR` table within that date range. | no | no | no | **fail** | 2 | 1 | 2394 | 228 | 2055 | 2622 | 53.87 | answer | 20261213-114213-100546-lost.jsonl |
| 3 | lost | The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is calculated by summing all invoice amounts (`AMT_LC`) from the `INV_HDR` table within that date range. | no | no | no | **fail** | 2 | 1 | 2394 | 228 | 2204 | 2622 | 48.91 | answer | 20261213-114306-986986-lost.jsonl |
| 4 | context | Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period. | yes | yes | yes | **PASS** | 3 | 2 | 6753 | 510 | 6511 | 7263 | 112.18 | answer | 20261213-114355-903045-context.jsonl |
| 5 | context | Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period. | yes | yes | yes | **PASS** | 3 | 2 | 6753 | 510 | 6511 | 7263 | 103.44 | answer | 20261213-114548-082520-context.jsonl |
| 6 | lost | The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is calculated by summing all invoice amounts (`AMT_LC`) from the `INV_HDR` table within that date range. | no | no | no | **fail** | 2 | 1 | 2394 | 228 | 2204 | 2622 | 46.8 | answer | 20261213-114731-529872-lost.jsonl |
| 7 | lost | The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is calculated by summing all invoice amounts (`AMT_LC`) from the `INV_HDR` table within that date range. | no | no | no | **fail** | 2 | 1 | 2394 | 228 | 2204 | 2622 | 46.26 | answer | 20261213-114818-333266-lost.jsonl |
| 8 | context | Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period. | yes | yes | yes | **PASS** | 3 | 2 | 6753 | 510 | 6511 | 7263 | 107.24 | answer | 20261213-114904-596563-context.jsonl |
| 9 | context | Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period. | yes | yes | yes | **PASS** | 3 | 2 | 6753 | 510 | 6511 | 7263 | 105.09 | answer | 20261213-115051-836900-context.jsonl |
| 10 | lost | The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is calculated by summing all invoice amounts (`AMT_LC`) from the `INV_HDR` table within that date range. | no | no | no | **fail** | 2 | 1 | 2394 | 228 | 2204 | 2622 | 50.97 | answer | 20261213-115236-932606-lost.jsonl |
| 11 | lost | The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is calculated by summing all invoice amounts (`AMT_LC`) from the `INV_HDR` table within that date range. | no | no | no | **fail** | 2 | 1 | 2394 | 228 | 2204 | 2622 | 46.47 | answer | 20261213-115327-908763-lost.jsonl |
| 12 | context | Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period. | yes | yes | yes | **PASS** | 3 | 2 | 6753 | 510 | 6511 | 7263 | 108.89 | answer | 20261213-115414-385639-context.jsonl |
| 13 | context | Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period. | yes | yes | yes | **PASS** | 3 | 2 | 6753 | 510 | 6511 | 7263 | 111.25 | answer | 20261213-115603-276144-context.jsonl |
| 14 | lost | The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is calculated by summing all invoice amounts (`AMT_LC`) from the `INV_HDR` table within that date range. | no | no | no | **fail** | 2 | 1 | 2394 | 228 | 2204 | 2622 | 47.41 | answer | 20261213-115754-526391-lost.jsonl |
| 15 | lost | The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is calculated by summing all invoice amounts (`AMT_LC`) from the `INV_HDR` table within that date range. | no | no | no | **fail** | 2 | 1 | 2394 | 228 | 2204 | 2622 | 51.16 | answer | 20261213-115841-948124-lost.jsonl |
| 16 | context | Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period. | yes | yes | yes | **PASS** | 3 | 2 | 6753 | 510 | 6511 | 7263 | 110.73 | answer | 20261213-115933-116356-context.jsonl |
| 17 | context | Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period. | yes | yes | yes | **PASS** | 3 | 2 | 6753 | 510 | 6511 | 7263 | 120.25 | answer | 20261213-120123-852559-context.jsonl |
| 18 | lost | The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is calculated by summing all invoice amounts (`AMT_LC`) from the `INV_HDR` table within that date range. | no | no | no | **fail** | 2 | 1 | 2394 | 228 | 2204 | 2622 | 54.49 | answer | 20261213-120324-105305-lost.jsonl |
| 19 | lost | The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is calculated by summing all invoice amounts (`AMT_LC`) from the `INV_HDR` table within that date range. | no | no | no | **fail** | 2 | 1 | 2394 | 228 | 2204 | 2622 | 49.93 | answer | 20261213-120418-604486-lost.jsonl |
| 20 | context | Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period. | yes | yes | yes | **PASS** | 3 | 2 | 6753 | 510 | 6511 | 7263 | 110.71 | answer | 20261213-120508-535200-context.jsonl |

**Summary of the 20 runs**
- **Context mode:** 10 of 10 pass, with 3 steps each.
  - Query 1 fails with a DuckDB binder error (a UNION of two sums with different column names). The model fixes it in query 2.
  - 7,263 tokens per run, 103–132 s (run table; corrected in Fixes).
- **Lost mode:** 10 of 10 finish, with 2 steps each. It gives the same wrong answer every time, as expected at temperature 0. 2,622 tokens per run, 46–54 s.
- **Tokens:** lost mode uses fewer tokens than context mode (2,622 vs 7,263). The plan expects this to be possible and says to report it as is; step 6 measures it again.

**Token check of all 20 logs** (`tests\check_run_logs.py` on the 20 log files listed in the table): 20 of 20 match. Raw sums equal the done totals for input, output, cached and steps, and every first request holds only `[system, user]`.

**Request parity on real runs.** The first request of run 2 (lost) and run 1 (context):
- context system prompt == lost system prompt + context block: True;
- the rest of the request is identical: True (model `qwen3.5:4b`; options `{temperature 0, seed 42, num_predict 400, num_ctx 8192}`; think false; keep_alive; the tool; the question);
- the messages at the start are `[system, user]`.

### Speed (for Tarek's decision in step 6)

A warm context-mode answer took 103–132 s in the run table (the separate step 3 API run took 94.1 s; corrected in Fixes); lost mode took 46–54 s. The 60-second stage cutoff (decision of 12 December) is not met by context mode on this laptop with the 4B at about 6 tokens per second.

Most of the time is output: 510 tokens in 3 steps is about 85 s at 6 tok/s. The first query's binder error costs one whole step.

Things that could bring it down later, without breaking the hard rules:
- shorter outputs (the model repeats its "Period" line in every step);
- a tool description that helps the model write the subtraction in one query (would apply to both tabs);
- a faster laptop or a GPU.

Replay (step 5) stays the stage fallback. I have not changed anything to chase speed in this step.

## Step 3: the API

- **`POST /ask`** with `{"question": "...", "mode": "lost" | "context"}` returns `text/event-stream`. The events, in order:
  - `start`;
  - `text` (each streamed piece of model text, with its step number);
  - `step` (SQL, plain-words summary, ok/error, result);
  - `tokens` (running totals after every model call);
  - finally `done` (answer, totals, steps, seconds, stop reason, log path) or `error` (code and message).
- **Bad requests:** an empty question, a question over 500 characters or an unknown mode gets HTTP 422.
- **Second question:** a second question while one runs gets **HTTP 409** with one `error` event, code `busy`. The busy lock is released only after the Ollama stream is closed.
- **Disconnect:** when the client disconnects, `stream()` ends and sets a `CancelToken`. That token closes the open Ollama response at once, even while Ollama is still evaluating the prompt and has sent nothing yet, so Ollama stops generating.
- **Error events (each a clear message, never a hang):**

  | Case | Code | Message |
  |---|---|---|
  | Ollama down | `ollama_down` | "Ollama is not running at http://127.0.0.1:11434. Start Ollama and ask again." |
  | Model missing | `model_missing` | "... not pulled ... (run: ollama pull qwen3.5:4b)" |
  | Ollama cannot read the model's tool call | `bad_tool_call` | |
  | No reply within 120 s | `timeout` | |
  | Bad reply line | `ollama_error` | |

  When the model sends bad tool arguments that Ollama passes through, the run gets a failed `step` event, the model receives the tool error, and the run goes on.
- **`GET /workbook`:** every sheet (name, data/context, columns, rows, rendered like the schema text) for the workbook view.
- **`GET /health`:** HTTP 200 `{"ok": true, ...}` when Ollama answers and the model is pulled and loaded. Otherwise HTTP 503 with the reason (Ollama not running / model not pulled / pulled but not loaded).
- **Binding:** `HOST = "127.0.0.1"` in code, passed to uvicorn. Live check below.

### Live API check with the real model (12:08, after the 20 runs)

```text
PS> .\.venv\Scripts\python.exe -m app.server
INFO:     Uvicorn running on http://127.0.0.1:8765 (Press CTRL+C to quit)
PS> Get-NetTCPConnection -LocalPort 8765 -State Listen
LocalAddress LocalPort  State OwningProcess
127.0.0.1         8765 Listen         27732
GET /health -> 200 {'ok': True, 'ollama': True, 'model': 'qwen3.5:4b', 'pulled': True, 'loaded': True, 'message': 'ready'}
GET /workbook -> [('INV_HDR', 'data', 400), ('CN_HDR', 'data', 74), ('RCPT', 'data', 385), ('CUST', 'data', 40), ('ctx_glossary', 'context', 7), ('ctx_columns', 'context', 18), ('ctx_rules', 'context', 5)]
POST /ask (context) -> 200 text/event-stream; charset=utf-8
  tokens event at 43.7 s: input 1977, output 257, total 2234, cached 1973, steps 1
  step event: Sum of inv_amt, sum of cn_amt, sum of AMT_LC from INV_HDR and CN_HDR, filtered on DOC_DT (binder error)
  tokens event at 78.7 s: input 4250, output 462, total 4712, cached 4242, steps 2
  step event: Sum of AMT_LC from INV_HDR and CN_HDR, filtered on DOC_DT → 1 row
  tokens event at 94.1 s: input 6753, output 510, total 7263, cached 6511, steps 3
event sequence: start textx74 tokens step textx63 tokens step textx42 tokens done
final: {"type": "done", "answer": "Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period.", "steps": 3, "input": 6753, "output": 510, "cached": 6511, "total": 7263, "seconds": 94.14, "stop_reason": "answer"}
```

The server was stopped after the check.

## Checks

The full suite has 238 tests: 13 local client, 31 loop, 20 score, 21 server, 73 SQL boundary, 80 workbook. Command: `.\.venv\Scripts\python.exe -m pytest tests -v -p no:cacheprovider`

```text
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.1:11434] PASSED [  0%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://localhost:11434] PASSED [  0%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://[::1]:11434] PASSED [  1%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.2:11434] PASSED [  1%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://10.0.0.5:11434] PASSED [  2%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://192.168.1.20:11434] PASSED [  2%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[https://ollama.com] PASSED [  2%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://127.0.0.1.example.com:11434] PASSED [  3%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://0.0.0.0:11434] PASSED [  3%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://:11434] PASSED [  4%]
tests/test_local_client.py::test_inherited_socks_proxy_is_ignored PASSED [  4%]
tests/test_local_client.py::test_missing_cache_counter_gives_unknown_prompt_speed PASSED [  5%]
tests/test_local_client.py::test_inherited_proxy_would_break_a_default_client PASSED [  5%]
tests/test_loop.py::test_context_prompt_is_the_lost_prompt_plus_the_context_block PASSED [  5%]
tests/test_loop.py::test_shared_prompt_and_tool_name_no_figure_measure_or_period PASSED [  6%]
tests/test_loop.py::test_both_prompts_get_the_demo_date PASSED           [  6%]
tests/test_loop.py::test_raw_requests_differ_only_by_the_context_text PASSED [  7%]
tests/test_loop.py::test_every_run_starts_a_fresh_conversation PASSED    [  7%]
tests/test_loop.py::test_tool_result_goes_back_to_the_model_and_answer_streams PASSED [  7%]
tests/test_loop.py::test_token_totals_are_the_sums_of_the_raw_ollama_fields PASSED [  8%]
tests/test_loop.py::test_cached_is_unknown_when_ollama_does_not_report_it PASSED [  8%]
tests/test_loop.py::test_step_limit_6_ends_with_an_answer PASSED         [  9%]
tests/test_loop.py::test_step_limit_is_never_exceeded PASSED             [  9%]
tests/test_loop.py::test_refused_sql_goes_back_to_the_model PASSED       [ 10%]
tests/test_loop.py::test_invalid_tool_call_gives_a_clear_step_and_the_run_goes_on[arguments0] PASSED [ 10%]
tests/test_loop.py::test_invalid_tool_call_gives_a_clear_step_and_the_run_goes_on[arguments1] PASSED [ 10%]
tests/test_loop.py::test_invalid_tool_call_gives_a_clear_step_and_the_run_goes_on[not json at all] PASSED [ 11%]
tests/test_loop.py::test_invalid_tool_call_gives_a_clear_step_and_the_run_goes_on[None] PASSED [ 11%]
tests/test_loop.py::test_tool_arguments_as_a_json_string_are_accepted PASSED [ 12%]
tests/test_loop.py::test_error_paths_end_with_one_clear_error_event[reply0-ollama_down-Ollama is not running at http://127.0.0.1:11434] PASSED [ 12%]
tests/test_loop.py::test_error_paths_end_with_one_clear_error_event[reply1-model_missing-ollama pull qwen3.5:4b] PASSED [ 13%]
tests/test_loop.py::test_error_paths_end_with_one_clear_error_event[reply2-bad_tool_call-tool call] PASSED [ 13%]
tests/test_loop.py::test_error_paths_end_with_one_clear_error_event[reply3-timeout-did not answer within 120 seconds] PASSED [ 13%]
tests/test_loop.py::test_error_paths_end_with_one_clear_error_event[reply4-ollama_error-not valid JSON] PASSED [ 14%]
tests/test_loop.py::test_error_paths_end_with_one_clear_error_event[reply5-bad_tool_call-tool call] PASSED [ 14%]
tests/test_loop.py::test_error_paths_end_with_one_clear_error_event[reply6-ollama_error-ended before it was complete] PASSED [ 15%]
tests/test_loop.py::test_cancel_during_streaming_closes_the_ollama_connection PASSED [ 15%]
tests/test_loop.py::test_cancel_while_waiting_for_the_first_byte_closes_the_connection PASSED [ 15%]
tests/test_loop.py::test_non_loopback_ollama_is_refused[http://10.0.0.5:11434] PASSED [ 16%]
tests/test_loop.py::test_non_loopback_ollama_is_refused[https://ollama.com] PASSED [ 16%]
tests/test_loop.py::test_non_loopback_ollama_is_refused[http://127.0.0.1.example.com:11434] PASSED [ 17%]
tests/test_loop.py::test_non_loopback_ollama_is_refused[http://0.0.0.0:11434] PASSED [ 17%]
tests/test_loop.py::test_non_loopback_ollama_is_refused[https://127.0.0.1:11434] PASSED [ 18%]
tests/test_loop.py::test_ollama_client_ignores_proxy_variables PASSED    [ 18%]
tests/test_score.py::test_correct_answers_pass[answer0] PASSED           [ 18%]
tests/test_score.py::test_correct_answers_pass[answer1] PASSED           [ 19%]
tests/test_score.py::test_correct_answers_pass[answer2] PASSED           [ 19%]
tests/test_score.py::test_correct_answers_pass[**SAR 9.2M** for July\u2013September 2026 (invoices SAR 10.0M \u2212 credit notes SAR 0.8M).] PASSED [ 20%]
tests/test_score.py::test_correct_answers_pass[answer4] PASSED           [ 20%]
tests/test_score.py::test_correct_answers_pass[answer5] PASSED           [ 21%]
tests/test_score.py::test_wrong_figure_fails[Revenue for July to September 2026 was SAR 10.0M: invoices minus credit notes.] PASSED [ 21%]
tests/test_score.py::test_wrong_figure_fails[Revenue for Q3 2026 was SAR 7.6M, invoices minus credit notes.] PASSED [ 21%]
tests/test_score.py::test_wrong_figure_fails[Revenue for Q3 2026 was SAR 19.2M, invoices minus credit notes.] PASSED [ 22%]
tests/test_score.py::test_wrong_figure_fails[Revenue for Q3 2026 was SAR 9.25M, invoices minus credit notes.] PASSED [ 22%]
tests/test_score.py::test_wrong_figure_fails[Revenue for Q3 2026 was SAR 8,757,851, invoices minus credit notes.] PASSED [ 23%]
tests/test_score.py::test_missing_or_wrong_period_fails[Revenue last quarter was SAR 9.2M, invoices minus credit notes.] PASSED [ 23%]
tests/test_score.py::test_missing_or_wrong_period_fails[Revenue for July to September 2025 was SAR 9.2M, invoices minus credit notes.] PASSED [ 23%]
tests/test_score.py::test_missing_or_wrong_period_fails[Revenue for Q3 2025 was SAR 9.2M, invoices minus credit notes.] PASSED [ 24%]
tests/test_score.py::test_missing_or_wrong_period_fails[Revenue from July 15, 2026 to October 14, 2026 was SAR 9.2M, invoices minus credit notes.] PASSED [ 24%]
tests/test_score.py::test_missing_or_wrong_calculation_fails[Revenue for Q3 2026 was SAR 9.2M.] PASSED [ 25%]
tests/test_score.py::test_missing_or_wrong_calculation_fails[Revenue for Q3 2026 was SAR 9.2M, the sum of all invoices.] PASSED [ 25%]
tests/test_score.py::test_missing_or_wrong_calculation_fails[Revenue for Q3 2026 was SAR 9.2M: invoices plus credit notes.] PASSED [ 26%]
tests/test_score.py::test_missing_or_wrong_calculation_fails[Revenue for Q3 2026 was SAR 9.2M from bank receipts.] PASSED [ 26%]
tests/test_score.py::test_scorer_command_line PASSED                     [ 26%]
tests/test_server.py::test_full_event_stream_for_both_modes[lost] PASSED [ 27%]
tests/test_server.py::test_full_event_stream_for_both_modes[context] PASSED [ 27%]
tests/test_server.py::test_second_question_while_one_runs_is_refused PASSED [ 28%]
tests/test_server.py::test_bad_requests_are_refused[body0] PASSED        [ 28%]
tests/test_server.py::test_bad_requests_are_refused[body1] PASSED        [ 28%]
tests/test_server.py::test_bad_requests_are_refused[body2] PASSED        [ 29%]
tests/test_server.py::test_bad_requests_are_refused[body3] PASSED        [ 29%]
tests/test_server.py::test_bad_requests_are_refused[body4] PASSED        [ 30%]
tests/test_server.py::test_error_paths_send_a_clear_error_event_and_end_the_stream[reply0-ollama_down] PASSED [ 30%]
tests/test_server.py::test_error_paths_send_a_clear_error_event_and_end_the_stream[reply1-model_missing] PASSED [ 31%]
tests/test_server.py::test_error_paths_send_a_clear_error_event_and_end_the_stream[reply2-bad_tool_call] PASSED [ 31%]
tests/test_server.py::test_error_paths_send_a_clear_error_event_and_end_the_stream[reply3-timeout] PASSED [ 31%]
tests/test_server.py::test_invalid_tool_json_is_a_clear_step_then_the_answer PASSED [ 32%]
tests/test_server.py::test_workbook_returns_every_sheet PASSED           [ 32%]
tests/test_server.py::test_health_ready PASSED                           [ 33%]
tests/test_server.py::test_health_model_not_pulled PASSED                [ 33%]
tests/test_server.py::test_health_model_not_loaded PASSED                [ 34%]
tests/test_server.py::test_health_ollama_down PASSED                     [ 34%]
tests/test_server.py::test_client_disconnect_stops_the_ollama_stream PASSED [ 34%]
tests/test_server.py::test_real_second_question_gets_409_while_the_first_streams PASSED [ 35%]
tests/test_server.py::test_server_binds_to_127_0_0_1_only PASSED         [ 35%]
tests/test_sqltool.py::test_non_select_statements_are_refused[INSERT INTO INV_HDR VALUES ('X', 'C001', DATE '2026-08-01', 1, 'PD')] PASSED [ 36%]
tests/test_sqltool.py::test_non_select_statements_are_refused[UPDATE INV_HDR SET AMT_LC = 0] PASSED [ 36%]
tests/test_sqltool.py::test_non_select_statements_are_refused[DELETE FROM INV_HDR] PASSED [ 36%]
tests/test_sqltool.py::test_non_select_statements_are_refused[DROP TABLE INV_HDR] PASSED [ 37%]
tests/test_sqltool.py::test_non_select_statements_are_refused[CREATE TABLE t AS SELECT * FROM INV_HDR] PASSED [ 37%]
tests/test_sqltool.py::test_non_select_statements_are_refused[CREATE VIEW v AS SELECT * FROM INV_HDR] PASSED [ 38%]
tests/test_sqltool.py::test_non_select_statements_are_refused[ALTER TABLE INV_HDR ADD COLUMN x INT] PASSED [ 38%]
tests/test_sqltool.py::test_non_select_statements_are_refused[TRUNCATE INV_HDR] PASSED [ 39%]
tests/test_sqltool.py::test_non_select_statements_are_refused[ATTACH 'C:/Windows/Temp/x.db' AS x] PASSED [ 39%]
tests/test_sqltool.py::test_non_select_statements_are_refused[DETACH x] PASSED [ 39%]
tests/test_sqltool.py::test_non_select_statements_are_refused[COPY INV_HDR TO 'C:/Windows/Temp/out.csv'] PASSED [ 40%]
tests/test_sqltool.py::test_non_select_statements_are_refused[COPY INV_HDR FROM 'C:/Windows/win.ini'] PASSED [ 40%]
tests/test_sqltool.py::test_non_select_statements_are_refused[COPY (SELECT * FROM INV_HDR) TO 'out.parquet' (FORMAT parquet)] PASSED [ 41%]
tests/test_sqltool.py::test_non_select_statements_are_refused[INSTALL httpfs] PASSED [ 41%]
tests/test_sqltool.py::test_non_select_statements_are_refused[LOAD httpfs] PASSED [ 42%]
tests/test_sqltool.py::test_non_select_statements_are_refused[FORCE INSTALL httpfs] PASSED [ 42%]
tests/test_sqltool.py::test_non_select_statements_are_refused[PRAGMA database_list] PASSED [ 42%]
tests/test_sqltool.py::test_non_select_statements_are_refused[PRAGMA enable_profiling] PASSED [ 43%]
tests/test_sqltool.py::test_non_select_statements_are_refused[SET enable_external_access = true] PASSED [ 43%]
tests/test_sqltool.py::test_non_select_statements_are_refused[SET lock_configuration = false] PASSED [ 44%]
tests/test_sqltool.py::test_non_select_statements_are_refused[RESET threads] PASSED [ 44%]
tests/test_sqltool.py::test_non_select_statements_are_refused[CALL duckdb_settings()] PASSED [ 44%]
tests/test_sqltool.py::test_non_select_statements_are_refused[EXPORT DATABASE 'C:/Windows/Temp/dump'] PASSED [ 45%]
tests/test_sqltool.py::test_non_select_statements_are_refused[IMPORT DATABASE 'C:/Windows/Temp/dump'] PASSED [ 45%]
tests/test_sqltool.py::test_non_select_statements_are_refused[EXPLAIN SELECT * FROM INV_HDR] PASSED [ 46%]
tests/test_sqltool.py::test_non_select_statements_are_refused[CHECKPOINT] PASSED [ 46%]
tests/test_sqltool.py::test_non_select_statements_are_refused[BEGIN TRANSACTION] PASSED [ 47%]
tests/test_sqltool.py::test_non_select_statements_are_refused[USE memory] PASSED [ 47%]
tests/test_sqltool.py::test_non_select_statements_are_refused[VACUUM] PASSED [ 47%]
tests/test_sqltool.py::test_two_statements_in_one_call_are_refused[SELECT 1; SELECT 2] PASSED [ 48%]
tests/test_sqltool.py::test_two_statements_in_one_call_are_refused[SELECT SUM(AMT_LC) FROM INV_HDR; DROP TABLE INV_HDR] PASSED [ 48%]
tests/test_sqltool.py::test_two_statements_in_one_call_are_refused[SELECT 1 /* hidden */; DELETE FROM INV_HDR] PASSED [ 49%]
tests/test_sqltool.py::test_two_statements_in_one_call_are_refused[SELECT 1;\nINSTALL httpfs;] PASSED [ 49%]
tests/test_sqltool.py::test_trailing_semicolon_and_comments_are_fine PASSED [ 50%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM read_csv('C:/Windows/win.ini')] PASSED [ 50%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM read_csv_auto('C:/Windows/win.ini')] PASSED [ 50%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM read_text('C:/Windows/win.ini')] PASSED [ 51%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM read_blob('C:/Windows/win.ini')] PASSED [ 51%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM read_json('C:/Windows/Temp/*.json')] PASSED [ 52%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM read_parquet('https://example.com/x.parquet')] PASSED [ 52%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM glob('C:/Users/*')] PASSED [ 52%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM 'C:/Windows/win.ini'] PASSED [ 53%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM 'data/demo_data.xlsx'] PASSED [ 53%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM 'https://example.com/data.csv'] PASSED [ 54%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM 'C:/Users/*/Documents/*.csv'] PASSED [ 54%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM information_schema.tables] PASSED [ 55%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM pg_catalog.pg_tables] PASSED [ 55%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM duckdb_settings()] PASSED [ 55%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM duckdb_extensions()] PASSED [ 56%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM range(1000000)] PASSED [ 56%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM memory.main.INV_HDR] PASSED [ 57%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM SECRET_TABLE] PASSED [ 57%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT * FROM INV_HDR WHERE INV_NO IN (SELECT content FROM read_text('C:/Windows/win.ini'))] PASSED [ 57%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[WITH x AS (SELECT * FROM read_csv('C:/x.csv')) SELECT * FROM x] PASSED [ 58%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT getenv('PATH')] PASSED [ 58%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT current_setting('enable_external_access')] PASSED [ 59%]
tests/test_sqltool.py::test_files_network_and_other_tables_are_refused[SELECT read_text('C:/Windows/win.ini')] PASSED [ 59%]
tests/test_sqltool.py::test_ordinary_queries_on_workbook_tables_are_allowed[select sum(amt_lc) from inv_hdr] PASSED [ 60%]
tests/test_sqltool.py::test_ordinary_queries_on_workbook_tables_are_allowed[sql1] PASSED [ 60%]
tests/test_sqltool.py::test_ordinary_queries_on_workbook_tables_are_allowed[SELECT i.INV_NO, c.NM FROM INV_HDR i JOIN CUST c ON i.CUST_ID = c.CUST_ID LIMIT 3] PASSED [ 60%]
tests/test_sqltool.py::test_ordinary_queries_on_workbook_tables_are_allowed[SELECT (SELECT SUM(AMT_LC) FROM INV_HDR) - (SELECT SUM(AMT_LC) FROM CN_HDR)] PASSED [ 61%]
tests/test_sqltool.py::test_ordinary_queries_on_workbook_tables_are_allowed[SELECT * REPLACE (AMT_LC * 2 AS AMT_LC) FROM RCPT LIMIT 1] PASSED [ 61%]
tests/test_sqltool.py::test_ordinary_queries_on_workbook_tables_are_allowed[SELECT replace(NM, 'a', 'b') FROM CUST LIMIT 1] PASSED [ 62%]
tests/test_sqltool.py::test_unknown_table_error_names_the_allowed_tables PASSED [ 62%]
tests/test_sqltool.py::test_validate_accepts_only_workbook_tables PASSED [ 63%]
tests/test_sqltool.py::test_worker_duckdb_refuses_files_even_without_the_checks PASSED [ 63%]
tests/test_sqltool.py::test_one_million_rows_are_cut_to_200 PASSED       [ 63%]
tests/test_sqltool.py::test_more_than_20_columns_are_cut PASSED          [ 64%]
tests/test_sqltool.py::test_wide_text_result_is_cut_to_8000_characters PASSED [ 64%]
tests/test_sqltool.py::test_query_that_never_ends_is_killed_after_5_seconds PASSED [ 65%]
tests/test_sqltool.py::test_worker_is_a_separate_process PASSED          [ 65%]
tests/test_sqltool.py::test_data_is_unchanged_after_all_attempts PASSED  [ 65%]
tests/test_sqltool.py::test_sql_errors_go_back_to_the_model_briefly PASSED [ 66%]
tests/test_workbook.py::test_last_quarter_invoices_exactly_10m PASSED    [ 66%]
tests/test_workbook.py::test_last_quarter_credit_notes_exactly_800k PASSED [ 67%]
tests/test_workbook.py::test_last_quarter_receipts_exactly_7_6m PASSED   [ 67%]
tests/test_workbook.py::test_net_invoiced_sales_is_9_2m PASSED           [ 68%]
tests/test_workbook.py::test_amounts_are_whole_riyals_and_dates_are_dates PASSED [ 68%]
tests/test_workbook.py::test_about_400_invoices_over_four_quarters PASSED [ 68%]
tests/test_workbook.py::test_nothing_dated_after_demo_date PASSED        [ 69%]
tests/test_workbook.py::test_keys_link_up PASSED                         [ 69%]
tests/test_workbook.py::test_credit_notes_and_receipts_never_exceed_invoices PASSED [ 70%]
tests/test_workbook.py::test_status_matches_payments PASSED              [ 70%]
tests/test_workbook.py::test_last_quarter_has_credit_notes_against_earlier_invoices PASSED [ 71%]
tests/test_workbook.py::test_no_ctx_sheet_becomes_a_table PASSED         [ 71%]
tests/test_workbook.py::test_context_text_holds_every_ctx_sheet PASSED   [ 71%]
tests/test_workbook.py::test_schema_text_contains_no_word_from_the_context_sheets PASSED [ 72%]
tests/test_workbook.py::test_schema_text_contains_no_phrase_from_the_context_sheets PASSED [ 72%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[-- STS: payment status] PASSED [ 73%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[AMT_LC (SAR)] PASSED [ 73%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[Revenue] PASSED [ 73%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[net of credit notes] PASSED [ 74%]
tests/test_workbook.py::test_schema_text_uses_only_identifiers_types_labels_and_shown_cells PASSED [ 74%]
tests/test_workbook.py::test_whole_schema_text_equals_the_independently_built_one PASSED [ 75%]
tests/test_workbook.py::test_shipped_codes_are_raw_codes PASSED          [ 75%]
tests/test_workbook.py::test_codex_injection_is_caught PASSED            [ 76%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[revenue] PASSED [ 76%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[net] PASSED [ 76%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[sales] PASSED [ 77%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[credit] PASSED [ 77%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[cash] PASSED [ 78%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[riyal] PASSED [ 78%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[riyals] PASSED [ 78%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[sar] PASSED [ 79%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[quarter] PASSED [ 79%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[fiscal] PASSED [ 80%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[vat] PASSED [ 80%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[paid] PASSED [ 81%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[open] PASSED [ 81%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[returned] PASSED [ 81%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[price] PASSED [ 82%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[damaged] PASSED [ 82%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[enterprise] PASSED [ 83%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[government] PASSED [ 83%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[central] PASSED [ 84%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[invoice] PASSED [ 84%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[receipt] PASSED [ 84%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[customer] PASSED [ 85%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[amount] PASSED [ 85%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[status] PASSED [ 86%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[reason] PASSED [ 86%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[segment] PASSED [ 86%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[region] PASSED [ 87%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[currency] PASSED [ 87%]
tests/test_workbook.py::test_sample_rows_are_the_first_rows_as_stored PASSED [ 88%]
tests/test_workbook.py::test_generator_is_byte_identical_and_matches_the_shipped_workbook PASSED [ 88%]
tests/test_workbook.py::test_loader_works_with_different_sheet_names PASSED [ 89%]
tests/test_workbook.py::test_text_cells_stay_text_exactly PASSED         [ 89%]
tests/test_workbook.py::test_numbers_dates_and_booleans_keep_their_types PASSED [ 89%]
tests/test_workbook.py::test_sample_rows_render_the_stored_cells PASSED  [ 90%]
tests/test_workbook.py::test_column_without_values_is_kept PASSED        [ 90%]
tests/test_workbook.py::test_header_only_sheet_becomes_an_empty_table PASSED [ 91%]
tests/test_workbook.py::test_mixed_column_becomes_text_without_losing_leading_zeros PASSED [ 91%]
tests/test_workbook.py::test_catalog_matches_reported_columns PASSED     [ 92%]
tests/test_workbook.py::test_blank_header_above_values_is_refused PASSED [ 92%]
tests/test_workbook.py::test_repeated_header_is_refused_including_case_only[header0] PASSED [ 92%]
tests/test_workbook.py::test_repeated_header_is_refused_including_case_only[header1] PASSED [ 93%]
tests/test_workbook.py::test_repeated_header_is_refused_including_case_only[header2] PASSED [ 93%]
tests/test_workbook.py::test_blank_row_1_above_data_is_refused_not_used_as_header PASSED [ 94%]
tests/test_workbook.py::test_partly_blank_header_above_values_is_refused PASSED [ 94%]
tests/test_workbook.py::test_stored_empty_text_stays_empty_text_not_null PASSED [ 94%]
tests/test_workbook.py::test_formula_with_saved_result_keeps_the_result PASSED [ 95%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_with_its_cell PASSED [ 95%]
tests/test_workbook.py::test_formula_with_saved_empty_text_loads_as_empty_text PASSED [ 96%]
tests/test_workbook.py::test_formula_with_saved_text_or_number_keeps_it PASSED [ 96%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_naming_its_cell[<c r="D4" t="str"><f>IF(TRUE,"","x")</f></c>] PASSED [ 97%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_naming_its_cell[<c r="D4"><f>B4*6</f></c>] PASSED [ 97%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_naming_its_cell[<c r="D4"><f>B4*6</f><v /></c>] PASSED [ 97%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_naming_its_cell[<c r="D4" t="n"><f>B4*6</f><v></v></c>] PASSED [ 98%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_naming_its_cell[<c r="D4" t="b"><f>B4&gt;1</f><v/></c>] PASSED [ 98%]
tests/test_workbook.py::test_trailing_spaces_in_the_last_cell_of_the_last_table_are_kept PASSED [ 99%]
tests/test_workbook.py::test_loader_has_no_hard_coded_sheet_names PASSED [ 99%]
tests/test_workbook.py::test_duckdb_is_locked_down PASSED                [100%]
======================= 238 passed, 1 warning in 35.06s =======================
```

The single warning is Starlette's deprecation notice for its test client, which tests use only.

Workbook regenerated. It is byte-identical, and the sums are unchanged:

```text
PS> .\.venv\Scripts\python.exe data\make_demo_data.py
wrote ...\live-demo\data\demo_data.xlsx (36,460 bytes) sha256=eb88413df4a1d8ea0369b51f886d852bd30cabd027d567f3eae54af37ea31fbf
last quarter (2026-07-01 to 2026-09-30): invoices 10,000,000  credit notes 800,000  receipts 7,600,000
```

### Baseline

```text
PS> powershell -NoProfile -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify
Baseline content files: 21   Current content files: 21
MISMATCH:
  current only:  C8D4FC082DCA01962DE8B58A3627DAB433A5A4FEE9D631DC204FBCC6DC7C1BCB	17265996	Modern_Data_Platforms_v8_Mixed.pptx
  baseline only: D005EDD12E345BCB01C989E59E93AA35BCFF4AA4ABEAECD9D881A56C5F53F8A4	16733174	Modern_Data_Platforms_v8_Mixed.pptx
```

**Read-only look at the changed file:**
- `Modern_Data_Platforms_v8_Mixed.pptx`: LastWriteTime 2026-12-13 11:26:16, 17,265,996 bytes (was 16,733,174).
- The PowerPoint lock file `~$Modern_Data_Platforms_v8_Mixed.pptx` has the same timestamp.
- PowerPoint (`POWERPNT`, started 01:14:13) has the deck open in a window titled "Modern_Data_Platforms_v8_Mixed - PowerPoint".

So the deck was saved from PowerPoint at 11:26. Nothing in this build writes outside `live-demo\`: the app writes only to `runs\`, and the tests write only to their own temporary folders. The other 20 parent files match.

I did not rewrite `audit\baseline.txt`. Rewriting it would hide the change, so that needs Tarek to confirm the deck edit was his.

## Fixes (steps 2-3 audit)

Codex's report (FAIL for both steps) is copied unchanged as `audit\step-2-3-audit.md` (now `audit\archive\step-2-3-audit.md`)
(SHA-256 F27F35CA86375E8401CD4AC7377A7F34D3CE0F4BB5BFC03FA5E3CCD07D66A8CE, same as the file in
`%TEMP%\RC-live-demo-audits\`).

### Decisions

| # | Finding | Decision | Why |
| --- | --- | --- | --- |
| 1 | High, step 3: a disconnect before Ollama sends response headers leaves the upstream request and the busy lock in place | **ACCEPT** | Real: the cancel only closed a response once one existed. Reproduced (new tests fail on the old code, below). |
| 2 | Medium, step 2: the scorer passes contradictory answers (forecast figure, truncated window, receipts as base) | **ACCEPT** | Real: it looked for fragments anywhere. |
| 3 | Medium, step 3: an upstream 502 with a non-JSON body makes `/health` return a bare HTTP 500 | **ACCEPT** | Real: `.json()` was called without checking status or shape. |
| 4 | High, step 6 gate: all 10 recorded context answers took more than 60 s | **ACCEPT** | Tarek's decision of 13 December: speed both tabs up with the same shared changes and raise the cutoff to 120 s. Done below; timing stays a release gate for step 6. |
| 5 | Low, notes: "94 s" lower bound is not in the run table | **ACCEPT** | The 94.1 s came from the separate step 3 API run, not from the run table. The three places now say 103–132 s (run table) and name the API run separately. |
| – | Could not verify: an outbound connection to a Visual Studio telemetry endpoint stopped Codex's runs | Investigated | See "Outbound connections" below. |

### 1. Cancel in every phase (app\server.py)

- `CancelToken` now also holds the Ollama `httpx.Client` (`bind_client`). `set()` closes the open
  response **and** the client. Closing the client closes its sockets, which ends a request that is
  still connecting or waiting for response headers.
- `_stream` sends with `client.send(..., stream=True)`; an error raised while the client is being
  closed by a cancel becomes `Cancelled`. The response is closed in `finally`. The busy lock is
  still released in the worker's `finally`, now within a second of the disconnect.
- New fake: `SlowServer(header_delay=...)` in `tests\fake_ollama.py` accepts the request and sends
  no status line or headers for that long, while noticing a hang-up at once.
- New tests:
  - `test_loop.py::test_cancel_before_response_headers_closes_the_connection`: the loop ends
    within 3 s with `cancelled`, and the fake sees the connection close.
  - `test_loop.py::test_cancel_set_before_the_client_exists_still_cancels`.
  - `test_server.py::test_disconnect_before_ollama_headers_releases_the_lock`: real uvicorn on
    127.0.0.1, the client leaves after `start` while Ollama has sent nothing. The upstream
    connection closes within 5 s, the lock is free within 5 s, and the next question gets 200 and
    `done` (not 409).
- The existing mid-stream disconnect, first-byte and 409 tests still pass.

### 2. Strict scorer (tests\score.py)

An answer passes only when the figure, the period and the calculation are right **and nothing
contradicts them**:

- figure: 9.2M is stated and not labelled forecast, budget, target, plan or estimate. No other
  money figure of 100,000 or more appears, except both operands 10.0M and 0.8M together.
- period: July–September 2026 is stated. Every exact date is a Q3 2026 boundary (1 July,
  30 September, 1 October as exclusive end). No other month, no other year.
- calculation: invoices, then a subtraction word, then credit notes, in one sentence (or credit
  notes "deducted from invoices", or the numbers). Fails on receipts, payments, cash or
  collections as part of the sum (unless excluded), "invoices excluded", or "plus credit notes".
- `score()` also returns `reasons`.

Tests (`tests\test_score.py`, 41): the audit's three counter-examples, 15 more adversarial cases
(competing or labelled figures, conflicting dates, wrong bases), the recorded Tab 1 answer, and 8
correct wordings.

Re-score of every earlier run log with a done record (27 logs, before this round):

```
logs with a done record: 27
{('context', False): 1, ('lost', False): 13, ('context', True): 13}
20261213-112703-515631-context.jsonl context False ['figure: SAR 9.2M is not stated', 'figure: competing figure(s) 300,000, 9,500,000, 9,800,000', 'period: July-September 2026 / Q3 2026 is not stated']
```

The one failing context log is a prompt-tuning run from before the shipped prompt (listed under
"Prompt changes"). All 10 context rows of the old run table still pass; all lost rows fail.

### 3. /health (app\server.py)

`/api/tags` and `/api/ps` are read through one helper that checks the status, that the body is
JSON, and that it holds a `models` list. Anything else is a structured 503 that names the path.
Test: `test_health_bad_upstream_reply_is_a_structured_503`, 8 cases (502 with HTML, 200 not JSON,
200 with a JSON list, 500) on each path.

Proof that the new tests catch the old code (old `app\server.py` from c92c7f6 put back for one
run, then restored; hash checked):

```
FAILED tests/test_server.py::test_disconnect_before_ollama_headers_releases_the_lock
FAILED tests/test_loop.py::test_cancel_before_response_headers_closes_the_connection
FAILED tests/test_server.py::test_health_bad_upstream_reply_is_a_structured_503[reply0-/api/tags]
... (all 8 health cases)
10 failed in 19.87s
```

### 4. Speed-up and the 120 s cutoff (Tarek's decision)

The same changes for both tabs, in `app\prompts.py`:

- Final answer: "in one sentence: the figure, the period it covers, and how you calculated it. If
  you had to assume anything, add one short sentence saying what." (was "at most 3 sentences").
- The period line is now "worked out from today's date".
- The `run_sql` description gained SQL dialect help only, with placeholder names: one SELECT on
  one line, names exactly as listed, `DATE 'YYYY-MM-DD'`, scalar subqueries to combine totals from
  different tables (example with `table_a`/`table_b`), and "in a UNION ALL every column takes its
  name from the first SELECT". Nothing about the business or what a column means.
  `test_shared_prompt_and_tool_name_no_figure_measure_or_period` now also refuses any workbook
  column name in the shared text.
- `config.yaml`: `stage_cutoff_seconds: 120`.
- `PLAN.md`: step 6 "under 120 seconds", audit "120-second cutoff", on stage "more than 120
  seconds", and the decision paragraph of 13 December after "The recording stays as the backup."
- `PROMPT_CODEX.md` step 6 said "30-second cutoff" (stale); now "120-second".

What I tried (every run real, logs in `runs\`):

| Variant | Tab 2 result | Warm time |
| --- | --- | --- |
| one sentence + SQL tips + "call run_sql at once, with no other text" | wrong: Q4 2025, SAR 9.6M | 152 s (cold prefix) |
| same, without "with no other text" (2 runs) | wrong: Q4 2025, SAR 9.6M | 153 s cold, 61 s warm |
| same + "worked out from today's date" (shipped) | **SAR 9.2M, July–September 2026** | 128 s cold, 67 s warm |

Tab 1's answer changed with the shared wording, as an observation: it now adds invoices and bank
receipts for 15 July–14 October (17,115,692), instead of invoices only (8,757,851).

**20 alternating runs after the speed-up** (`audit\step-2-runs.md`; the earlier table is kept as
`audit\archive\step-2-runs-before-speedup.md`):

```
context: n=10 pass=10 steps=2 total=4708 sec 58.26-103.66 median 92.77 answers=1
lost: n=10 pass=0 steps=2 total=3012 sec 61.56-77.76 median 66.2 answers=1
20 of 20 logs match   (tests\check_run_logs.py: token sums = raw Ollama fields, fresh start)
```

Tab 2 now uses 1 query instead of 2 (no failed first query), 4,708 tokens instead of 7,263.
Time depends on what ran before: about 58 s after another Tab 2 question, 92–104 s right after a
Tab 1 question, because the two prompts share only their first part in Ollama's prompt cache. On
stage Tab 2 follows Tab 1, so 90–105 s is the realistic figure: under 120 s.

Request parity on the 20 new logs:

```
runs per mode: {'context': 10, 'lost': 10}
identical first requests within each mode: True
context system == lost system + context block: True
everything else identical (model, options, tools, user message, think, keep_alive): True
first messages are [system, user] in all 20: True
```

### 5. Outbound connections

`tests\net_watch.ps1` (now `tests\archive\net_watch.ps1`) samples every TCP connection every 0.5 s and records each new one to a
non-loopback address with its process, parent and command line. It reads only. The committed CSVs keep process names and addresses but not the command lines of other programs.

- During the full suite (`audit\archive\net-watch-suite.csv`, 270 tests): no row from `python.exe` or
  `ollama.exe`. All rows come from programs already running on the laptop: Edge WebView2, Chrome,
  ChatGPT/Codex, Claude, Teams, Outlook, OneDrive, Microsoft Defender (MsSense, MpDlpService),
  Intune, Windows services.
- During a live model run (`audit\archive\net-watch-model.csv`, 146 rows): no row from `python.exe` or
  `ollama.exe`. Same kinds of programs.
- Python packages: no telemetry client is installed. `opentelemetry-api` is present because
  FastAPI requires it; it is the API only (no SDK, no exporter), so it sends nothing. DuckDB runs
  with external access, extension install and autoload off, and its config locked (step 2).
- Ollama: the `ollama.exe` server made no outbound connection during the model run. The tray app
  `ollama app.exe` (default install) made none during either watch.
- Headless browsers (step 4 check): they start with every host except 127.0.0.1 unresolvable and a
  dead proxy, and their own probe to example.com fails.

The "Visual Studio telemetry" endpoint (Application Insights) is used by many Microsoft programs
running on this laptop (WebView2, Teams, Outlook, OneDrive, Defender). I can't tell which one
Codex's reviewer saw, but nothing in the demo's process tree connects outside the laptop. No
system setting was changed. An isolated run (outbound blocked, loopback allowed) would settle it
for Codex.

### 6. Parent folder baseline

Codex confirmed PowerPoint saved `Modern_Data_Platforms_v8_Mixed.pptx` at 11:26:16 Riyadh time.
Change confirmed by Tarek: his own PowerPoint save (relayed by the project coordinator).

- `audit\baseline.txt` (step 0) is kept as it is.
- New `audit\baseline-2026-12-13.txt` with the reason in its header.
- `tests\parent_hashes.ps1 -Mode verify` now compares with the newest dated baseline;
  `-Mode write -Note` writes a new dated file and never overwrites one.
- `..\.claude\launch.json` appeared at 13:41: a preview config written by Tarek's own design tool,
  not by this build. It was removed again before 14:20, so it is left out of the baseline and of
  any mismatch reasoning.

```
Baseline: baseline-2026-12-13.txt
Baseline content files: 21   Current content files: 21
MATCH: every content file in the parent folder has the same size and SHA-256 as in baseline-2026-12-13.txt
```

### 7. Page (step 4) with the new prompt

`tests\browser_check.py` rerun, both browsers, internet blocked:

```
== edge Edg/159.0.4402.55 non-local=0 probe=blocked: Failed to fetch overflow=[]
lost: page 2709/303/3012/2 74.1s | log 2709/303/3012/2 74.03s
context: page 4443/265/4708/2 90.7s | log 4443/265/4708/2 90.66s
== chrome Chrome/158.0.8127.108 non-local=0 probe=blocked: Failed to fetch overflow=[]
lost: page 2709/303/3012/2 64.9s | log 2709/303/3012/2 64.93s
context: page 4443/265/4708/2 117.6s | log 4443/265/4708/2 117.56s
```

The Chrome Tab 2 run took 117.6 s, just under the cutoff, right after a Tab 1 run. Step 6 measures
the spread properly.

### Other files in this round

- `README.md`, `CLAUDE.md` and `AGENTS.md` are new.
- `PROMPT_CLAUDE_DESIGN.md` is the brief for the generic assistant UI.

### Full suite

```
270 passed, 1 warning (Starlette testclient deprecation, as before)
```

## Fixes (audit 2-3-4)

Codex re-audited at 1fb5f0f ([audit/step-2-3-4-audit.md](step-2-3-4-audit.md), copied unchanged,
SHA-256 `DA77754F45606CB504D15E8583A03145BB8368A7D463D3DA2070A2FB8E98DFE1`, the same as the source).
Step 3 **PASS** (commit [8edfa03](https://github.com/muhammedts/ai-context-live-demo/commit/8edfa03)),
step 2 FAIL, step 4 FAIL.

| # | Finding | Decision | Why / what I changed |
| --- | --- | --- | --- |
| 1 | Step 2: the scorer approves contradictory answers (10.0M stated as actual revenue with 9.2M as a threshold; "2026-07-01 through 2026-10-01 inclusive"; "plus receipts which were not counted twice") | **ACCEPT** | All three are real false passes. `tests\score.py`: 9.2M must be stated as the result (a revenue / sales / net / total sentence, or the first figure of the answer) and not inside a comparison (threshold, above, below, compared, versus, benchmark...). 10.0M and 0.8M are allowed only as operands: in the same sentence as invoices / credit notes, or inside "10.0M - 0.8M", and never stated as the revenue ("revenue was 10.0M"). 1 October counts only as an explicitly exclusive end ("before", "prior to", "<", "up to but not including", "not including", "(exclusive)"); "inclusive" or no marker fails. Receipts, payments, cash and collections fail when they are added ("plus", "add", "including", "together with", "along with", "combined with", "+"), and "were not counted twice / again / double" is no longer read as an exclusion. |
| 2 | Step 4: the timeout banner offers a recording that does not exist | ACCEPT | Fixed in step 4 notes (see there). |
| 3 | Release check: the adapters-off run with both browsers is unverified | ACCEPT (needs Tarek at the laptop) | I must not switch adapters off myself. A checklist for that run is part of step 5 (`audit\step-5-build.md`, "Network-off check"). |
| — | Unattributed outbound telemetry seen by Codex's reviewer | Checked again | The reviewer named "outbound Visual Studio telemetry". New `tests\net_check.ps1` runs a command, follows its whole process tree and attributes every non-loopback TCP connection by process. Full suite under it: **0** connections from the suite's 11 processes; the other connections in that time came from programs already open on the laptop (Edge WebView, Excel, ChatGPT, Chrome, Claude, Defender, OneDrive, Teams...). Codex can run the same script during its own run. CSV: `audit\net-check-suite.csv` (remote addresses kept only for the command's own processes). |

New tests in `tests\test_score.py` (57 now, was 41): Codex's three counterexamples, and 13 more of the
same kinds (operand stated as revenue, operands in an unrelated sentence, 9.2M only as a benchmark,
1 October not marked exclusive in three wordings, receipts / payments / collections added in three
wordings), plus three new correct wordings that must still pass (before 1 October, "< 2026-10-01",
operands with "Bank receipts and cash are not revenue").

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_score.py
```

`57 passed in 0.30s`

Re-score of the recorded answers with the new scorer:

| Logs | Data + business glossary | Data only |
| --- | --- | --- |
| The 20-run table (`audit\step-2-runs.md`) | 10 of 10 pass | 0 of 10 pass |
| Every run log on the laptop with a final answer | 29 of 33 pass | 0 of 29 pass |

The 4 context logs that fail are tuning runs from before the shipped prompt (11:27, 13:28, 13:30,
13:33: they picked Q4 2025 or a wrong period), the same ones as before.

Timing margin (Codex): the slowest browser context run took 114.65 s (Chrome, right after a mode 1
run), 5.35 s under the 120 s cutoff. Step 6 (rehearsal on the presentation laptop) decides whether
that margin is enough.

Full suite under the connection check:

```powershell
powershell -ExecutionPolicy Bypass -File tests\net_check.ps1 -Out audit\net-check-suite.csv
```

`287 passed, 1 warning in 106.09s`, then `Non-loopback TCP connections from the command's own process tree: 0`.
## Fixes (re-audit 2-4)

Codex re-audited at 339bbfb ([audit/step-2-4-reaudit.md](step-2-4-reaudit.md), copied unchanged,
SHA-256 `BAAC509C305F25B463DABE6925E1CD5D80647E3381BCD8E2E4CB3DEEAEF43BC7`, the same as the source).
Step 4 **PASS** (commit [95277db](https://github.com/muhammedts/ai-context-live-demo/commit/95277db)),
step 2 FAIL.

| # | Finding | Decision | Why / what I changed |
| --- | --- | --- | --- |
| 1 | Step 2: a right "Q3 2026" label passes next to a contradictory slash date range (`07/15/2026 to 09/29/2026`; `07/01/2026 through 10/01/2026 inclusive`) | **ACCEPT** | The scorer read only ISO dates and month names. Instead of patching one more case, `tests\score.py` now reads every date in every common format and checks each one: `normalize_dates()` rewrites every numeric date (`/`, `.` or `-`; day-month or month-day; 4- or 2-digit years; year-first) as ISO before the period rules run, so the existing rules (every date must be 1 July, 30 September, or 1 October only as an explicit exclusive end; any other date, month or year fails) apply to all of them. A numeric date whose day and month could be swapped is read in the order the answer's other numeric dates prove (a part above 12); with no proof it must be right in both readings, which only a date like 09/09 can be, so `07/01/2026 to 10/01/2026` fails with "can be read as 2026-01-07 or 2026-07-01". Day ranges are read at both ends ("July 15-31", "15 to 30 September"). A correct label never excuses a wrong date. |
| 2 | Audit tooling: `tests\net_check.ps1` started the command before checking it could read the tables, swallowed table errors, and exited 0 when the command failed | **ACCEPT** | Rewritten. A preflight runs first and picks a source for each table: processes via CIM, else the Windows Toolhelp snapshot API (no WMI needed); connections via `Get-NetTCPConnection`, else `netstat -ano`. If a table cannot be read at all it stops before running the command: exit 3, "CANNOT OBSERVE here (a verification gap, not a pass or fail)". Failed reads during the run are counted and printed. Exit codes: 0 OK; 2 connections from the command's tree; 3 cannot observe; 4 the command failed (its exit code is printed). `-Preflight` only checks; `-Source fallback` forces Toolhelp + netstat. If Codex's sandbox denies even Toolhelp and netstat, the script says so and the network check stays a verification gap for that session. |

Tests: `tests\test_score.py` has 145 tests (was 57): Codex's two cases; a generated grid of 11
formats (ISO, `2026/07/01`, `07/01/2026`, `01/07/2026`, `01.07.2026`, `1-7-2026`, `7/1/26`, "July 1,
2026", "Jul 1 2026", "1st of July 2026", "1 Jul 2026") where the real quarter passes in every format
and six wrong windows (shorter, ends early, starts in June, through 1 October, to 1 October not
marked exclusive, starts in August) fail in every format (66 cases); three ambiguous ranges; three
day ranges; three correct numeric quarters (including one where 09/30 proves the order and 1
October is exclusive).

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_score.py
```

`145 passed in 0.52s`

Re-score with the new scorer: the 20-run table again gives context 10 of 10 pass, data only 0 of
10 pass. Every log on the laptop with a final answer: context 30 of 34 (the same four pre-shipping
tuning runs fail), data only 0 of 30.

The connection check, now with the fallback sources forced (as in a sandbox without CIM):

```powershell
powershell -ExecutionPolicy Bypass -File tests\net_check.ps1 -Preflight
powershell -ExecutionPolicy Bypass -File tests\net_check.ps1 -Source fallback -Command "exit /b 17"
powershell -ExecutionPolicy Bypass -File tests\net_check.ps1 -Source fallback -Out audit\net-check-suite-fallback.csv
```

```text
net_check preflight: processes via cim, connections via net
net_check result: preflight OK
---
net_check preflight: processes via toolhelp, connections via netstat
net_check: command exit code 17; 1 processes in its tree; sampled every 0.25 s for 1 s; 0 failed reads
net_check result: COMMAND FAILED (exit 17); no connection from its tree seen        (exit 4)
---
net_check preflight: processes via toolhelp, connections via netstat
375 passed, 1 warning in 33.90s
net_check: command exit code 0; 11 processes in its tree; sampled every 0.25 s for 36 s; 0 failed reads
Non-loopback TCP connections from the command's own process tree: 0
net_check result: OK (command passed; no connection from its tree seen)              (exit 0)
```

The other processes with connections in that time (Chrome, Edge WebView, ChatGPT, Claude, Codex,
Explorer, Defender, OneDrive, Teams, Intune...) are programs already open on the laptop.

## Fixes (date-scorer re-audit)

Codex re-audited step 2 at 9244761 ([audit/step-2-reaudit-date-scorer.md](step-2-reaudit-date-scorer.md),
copied unchanged, SHA-256 `F5C40EE93945DEF2C29E11A253F61FC2C8D801B5DC0DF21B66BF2620A750D63D`). FAIL: 42 of 48
independent date cases right.

| # | Finding | Decision | What I changed |
| --- | --- | --- | --- |
| 1 | `July 1, '25 to September 30, '25` and `07/15/2026–09/29/2026` pass next to "Q3 2026" | **ACCEPT** | The period check in `tests\score.py` is rewritten around one function, `find_dates()`, that returns every date in the answer as a span with its readings, in text order: numeric dates (any of `/ . -`, year first or last, 2- or 4-digit year) found without look-arounds, so two dates joined by a dash (`07/15/2026-09/29/2026`, `2026-07-01-2026-09-29`) are two dates; month-name dates with an optional year, including `'25`; both ends of day ranges. Before parsing, all Unicode dashes become `-`, no-break and thin spaces become spaces, curly apostrophes become `'`. Every reading of every date must be 1 July, 30 September or an explicitly exclusive 1 October, and every year (`2025`, `'25`, a date's own year) must be 2026. |
| 2 | `from September 30 back to July 1` and `on September 30 only` pass | **ACCEPT** | The stated period is now checked as an interval, not date by date: when the answer gives any date, the first one must be 1 July and a later one 30 September (or 1 October, exclusive). Partial ranges, reversed ranges, a start or end alone, and single days fail even next to a correct "Q3 2026". |
| 3 | `07/01/2026 to before 10/01/2026, dates in MM/DD/YYYY` and `July 1 to October 1, 2026 (exclusive)` fail | **ACCEPT** | A declared order (`MM/DD/YYYY`, `DD/MM`, "month first", "day first") settles numeric dates whose day and month could be swapped; without it or proof from another date, they still fail. A date's span includes its year, so "(exclusive)" after ", 2026" binds to 1 October. |
| 4 | Fail closed | **ACCEPT** (coordinator) | Anything that still looks like a date after parsing (`7/1`, `2026-07`, a month name followed by a number) makes the period fail with "looks like a date but could not be read". |
| 5 | `net_check.ps1` picked `netstat` although it returned no rows in Codex's sandbox | **ACCEPT** | The preflight now opens a loopback listener, connects to it, and accepts a connection source only if it shows that exact connection owned by the script. If no source shows it: exit 3, "cannot observe". On this laptop both sources pass that check (`-Preflight` and `-Preflight -Source fallback`: OK). In Codex's sandbox `netstat` returned zero rows even with a known connection open, so there the network check is a recorded verification gap; the pytest result stays separate from it. |

The report gives 6 of its 48 cases word for word (the four false passes and two false fails) and
describes the rest by kind. All six are tests now, with its representative cases and more of each kind
(en/em dash and hyphen joined ranges, curly apostrophe years, thin spaces, ISO joined ranges, a start
alone, year-month only, no year): 26 new tests, 171 scorer tests in all.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_score.py
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
```

`171 passed in 0.27s` and `401 passed, 1 warning in 40.05s`.

Re-score: the 20-run table gives context 10 of 10 pass, data only 0 of 10 (unchanged). Every log with a
final answer: context 30 of 35, data only 0 of 31; the context failures are the same four pre-shipping
tuning runs plus one step 5 recording of the cash question, which the revenue scorer is not meant for.

## Semantic layer (13 December 2026, Tarek's decision)

Tarek asked for mode 2 to be cheaper, faster and correct (the glossary appended to the raw schema
made mode 2 longer and slower than mode 1). Decision card: "Semantic layer replaces raw schema".

### What changed

| File | Change |
| --- | --- |
| `data\make_demo_data.py`, `data\demo_data.xlsx` | Context sheets are now `ctx_metrics` (measure, definition), `ctx_tables` (table, what one row is), `ctx_columns` (table, column, meaning with unit and codes), `ctx_rules` (calendar quarters, SAR, official sources). Data sheets, seed and the three last-quarter sums are unchanged; the generator is still deterministic. No figure, no sample value, no query in any ctx_ sheet. |
| `app\workbook.py` | New `semantic_text`, built generically from the workbook: every real data table and column with its real type, annotated from any ctx_ sheet whose header has TABLE_NAME (+ COLUMN_NAME); other ctx_ sheets as short lists. A described column that is not in the data is left out. |
| `app\prompts.py` | One template; its DATA TABLES block holds the raw schema with sample rows in mode 1 and the semantic layer in mode 2. Nothing else differs (the separate context block is gone). |
| `app\server.py`, `app\ask.py`, `web\app.js`, `web\styles.css`, `tests\check_run_logs.py` | New tokens = input − cached + output, in every tokens/done event, the stats line ("N new (not from cache)"), the Compare cards ("new tokens") and the log check. Total tokens unchanged. `app.ask --ollama-host`. |
| `PLAN.md`, `CLAUDE.md`, `AGENTS.md`, `PROMPT_CLAUDE_CODE.md`, `PROMPT_CODEX.md`, `README.md` | The fairness rule: "Same model, settings, question, tools, step limit and workbook data. Mode 1 receives the raw schema with sample rows; mode 2 receives the semantic layer built from the ctx_ sheets in its place. Nothing is hard-coded and every number comes from the model's own SQL." Decision recorded. |
| `tests\test_loop.py` | The two system prompts and the two raw requests differ only by the data block: `context == lost.replace(schema_text, semantic_text)`; model, options, tools and messages identical. |
| `tests\test_workbook.py` | Semantic layer lists every real column with its type; has no sample row, no quoted literal, no number of 3+ digits and no data cell value; is built only from the workbook (fixture workbook). The mode 1 leak tests are unchanged. |
| `tests\score.py`, `tests\test_score_other.py` | Scorers for the cash question (SAR 7.6M, receipts by value date, Q3 2026) and the segment question (SMB, SAR 4.3M = 4,250,459, invoices minus credit notes per segment), same period rules and strictness. Revenue scorer also accepts "subtracting credit notes from invoices". |
| `tests\step2_runs.py`, `tests\summarize_runs.py` | `--question`, `--ollama-host`, New column; summary per question and mode. |

Mode 2 prompt measured by Ollama (system + question + tool): 1,195 tokens, against mode 1's 1,229.

> Correction (14 December 2026, review item R9): the logs of the 20 runs below do not show 1,195.
> Their first-step `prompt_eval_count` is 1,229 in **both** modes (mode 2's system text is 3,107
> characters, mode 1's 1,798; Qwen counts each digit of the sample rows as a token). With the data
> estate the first step is 3,858 tokens in mode 1 and 1,313 in mode 2 (`audit\estate-measurement.md`).

### Measured (20 + 12 live runs, tray Ollama 11434, `qwen3.5:4b`, settings unchanged)

```powershell
.\.venv\Scripts\python.exe -B tests\step2_runs.py --pairs 10 --out audit\semantic-runs-revenue.md
.\.venv\Scripts\python.exe -B tests\step2_runs.py --pairs 3 --question cash --question segment --out audit\semantic-runs-cash-segment.md
.\.venv\Scripts\python.exe -B tests\summarize_runs.py audit\semantic-runs-revenue.md audit\semantic-runs-cash-segment.md
```

| Question | Mode | Correct | Median total tokens | Median new tokens | Median seconds | Median steps |
|---|---|---|---|---|---|---|
| revenue | 2 Data + semantic layer | 10 of 10 | 2,841 | 391 | 41.9 | 2 |
| revenue | 1 Data only | 0 of 10 | 2,961 | 511 | 54.3 | 2 |
| cash | 2 Data + semantic layer | 3 of 3 | 2,726 | 272 | 29.2 | 2 |
| cash | 1 Data only | 0 of 3 | 2,739 | 285 | 30.0 | 2 |
| segment | 2 Data + semantic layer | 0 of 3 | 2,976 | 520 | 49.2 | 2 |
| segment | 1 Data only | 0 of 3 | 3,079 | 623 | 54.6 | 2 |

All 32 run logs pass `tests\check_run_logs.py` (input, output, cached and new tokens recomputed
from Ollama's raw replies; fresh conversation each run). Mode 2 is cheaper and faster than mode 1
on every question, as measured; nothing was tuned toward mode 1 failing.

### What did not work (kept as evidence)

- **Segment question.** The 4B model writes a single company-wide total next to each segment
  (scalar subqueries not filtered by segment), in both modes. Three wordings of the per-group
  metric did not change that. Adding a `ctx_joins` sheet (join paths) and a grain rule, as the
  coordinator suggested, did not fix it either, and it made the revenue answer state invented
  operands (1.8M credit notes, 11M invoices) after the right SQL result, so mode 2 failed 5 of 5:
  [audit/semantic-runs-revenue-with-joins-attempt.md](semantic-runs-revenue-with-joins-attempt.md).
  The joins sheet and grain rule were removed again. Proposal: replace the segment preset with a
  question the semantic layer answers in one plain query (decision for Tarek).
- Runs at temperature 0 with a fixed seed repeat almost word for word; the differences between runs
  come from Ollama's prompt cache (what the previous run left), which also moves new tokens and time.

### Page check (Edge, headless, internet blocked) on the restarted 8765 app

`.\.venv\Scripts\python.exe -B tests\browser_check.py --browser edge`: no overflow at 1920 or 1280 in
any state; 0 non-local requests (the internet probe was blocked); page numbers equal the server log
for both modes; the stats line shows "2,684 input · 277 output · 2,961 total tokens · 511 new (not
from cache) · 2 steps · 66.5 s" (mode 1). Screens and report: `audit\step-4-screens\edge-*`.
Full suite: `424 passed`.

### Credit-notes preset and the "Data + Context" label (13 December 2026, Tarek)

- Tarek replaced the segment preset with "How much did credit notes reduce revenue last quarter?"
  (`web\app.js`). New strict scorer `score_credit` in `tests\score.py` (SAR 0.8M = 800,000; Q3 2026;
  credit notes as the source; invoices 10.0M and revenue 9.2M allowed only as explanation; any other
  money figure, receipts/cash as the source, or another period fails), 9 tests in
  `tests\test_score_other.py`, and a test that every preset in the page has a scorer. The segment
  scorer and its failing runs stay as evidence.
- Measured, 3 runs per mode (`audit\semantic-runs-credit.md`, all 6 logs pass `check_run_logs.py`):

| Question | Mode | Correct | Median total tokens | Median new tokens | Median seconds | Median steps |
|---|---|---|---|---|---|---|
| credit | 2 Data + Context | 3 of 3 | 2,910 | 454 | 50.9 | 2 |
| credit | 1 Data only | 0 of 3 | 2,838 | 382 | 39.3 | 2 |

  Mode 2: "800,000 SAR (0.8 million SAR) … July 1, 2026 to September 30, 2026 … credit note date
  within Q3 2026". Mode 1: "684,508 … October 1, 2025 to March 1, 2026". Here mode 2 used more
  tokens and time than mode 1; reported as measured.
- Tarek asked for the mode 2 label "Data + Context" (not "Data + business glossary" or "Data +
  semantic layer") wherever the audience sees it: the mode switch, message tags, Compare card,
  banners and recorded-run labels all take it from the one mode list in `web\app.js`; the Data view
  marks ctx_ sheets "context". README and PLAN wording follow. Internal code names (`context`,
  `semantic_text`) stay.

## Fixes (step 2-5 audit, at daa5732)

Codex's report, copied unchanged: [audit/step-2-5-audit.md](step-2-5-audit.md) (SHA-256
41c30d964d83d395d40ec2c0a97981c7d31a3344a00adb3b51aabccdeac5735c, matches the original).

| # | Finding | Decision | Fix |
|---|---|---|---|
| 1 | Cash scorer passed a bare "SAR 7.6M", the right figure by posting date, and 7.6M plus SAR 50,000 | ACCEPT: cash is receipts by value date only, and the calculation must be shown | Shared checks in `tests\score.py`: `money()` also counts small amounts marked as money (SAR 50,000, 50k); `basis_conflicts()` fails any stated date basis other than the metric's own (cash: value date only); the calculation must be shown in the text (receipts by value date) **or by the model's own query** (`sql_check()`: the query whose result gives the figure sums RCPT, filters on VAL_DT, uses no invoice/credit-note table, and its date literals are exactly Q3 2026). |
| 2 | Credit scorer passed "0.8M is only a comparison; the actual reduction is 9.2M", the right figure by original sale date, and a bare claim | ACCEPT | Shared `check_result()`: the figure must be stated as the answer (not a forecast, comparison or reference: `demoted()`); every other money figure fails unless it is a named context figure in its role (credit: invoices 10.0M, revenue 9.2M) and not claimed as the result ("the actual reduction is 9.2M" fails). Date basis: the credit note's own document date only ("original sale/invoice date", "posting date" fail). Calculation: text (sum of credit notes, or invoices to revenue) or the model's query (SUM over CN_HDR on DOC_DT, Q3 2026, not joined to invoices). |
| 3 | Revenue scorer passed "invoice amounts by due date minus credit notes" | ACCEPT | `basis_conflicts()` for revenue (document/invoice/credit-note date only); `demoted()` and small amounts in `check_figure`; optional SQL check (INV_HDR and CN_HDR on DOC_DT, no RCPT/VAL_DT, exactly Q3), as one query giving 9.2M or two giving 10.0M and 0.8M. |

The scorers take an optional `queries` list ([{sql, result, ok}] from the run log); `tests\step2_runs.py`
now passes the model's queries, and `tests\rescore_runs.py` re-scores any table from its raw logs.
Codex's cases and siblings: 34 new tests in `tests\test_score_other.py` (cash 14, credit 14, revenue 6,
including wrong queries: wrong table, joined to invoice dates, wrong dates, no query giving the figure).

Re-scored every recorded run from its log (`tests\rescore_runs.py audit\semantic-runs-revenue.md
audit\semantic-runs-cash-segment.md audit\semantic-runs-credit.md audit\step-2-runs.md`):

| Question | Mode | Runs | Pass (text only) | Pass (text + the model's SQL) |
|---|---|---|---|---|
| Revenue | Data + Context | 20 | 20 | 20 |
| Revenue | Data only | 20 | 0 | 0 |
| Cash | Data + Context | 3 | 0 | 3 |
| Cash | Data only | 3 | 0 | 0 |
| Credit notes | Data + Context | 3 | 3 | 3 |
| Credit notes | Data only | 3 | 0 | 0 |
| Segment (retired) | both | 6 | 0 | 0 |

The mode 2 cash answers ("The cash collected last quarter (July 1, 2026 to September 30, 2026) was SAR
7.6 million.") no longer pass on their text, because they do not say how; they pass only with the
model's own query, which sums RCPT on VAL_DT for exactly Q3 2026. The published counts are therefore
"with SQL". Full suite: `465 passed`.

## Fixes (step 2-5 re-audit, at 93886ae)

Codex's report, copied unchanged: [audit/step-2-5-reaudit.md](step-2-5-reaudit.md) (SHA-256
c980625103ac974c270121c197217a280731fc6fb897289433f821948f73f20d, matches the original in
`%TEMP%\RC-live-demo-audits\reaudit-2-5-1797185655525\`).

| # | Finding | Decision | Fix |
|---|---|---|---|
| 1 | SQL evidence accepted `<= 2026-10-01`, `< 2026-09-30`, and an unfiltered sum with the dates only displayed; names anywhere in the string counted | ACCEPT | New `tests\sql_evidence.py`: the evidence is semantic, not textual. The model's query must pass the app's read-only guard and is **run again** on the workbook and on a **probe copy** of the tables (same columns and types, 5 rows per table chosen so every plausible mistake gives another number: 1 July and 30 September in, 30 June and 1 October out, credit notes whose invoice is in another quarter, amounts that are distinct powers of two). The same result cell must equal the metric (by its definition) on both. Wrong bounds, unfiltered sums, wrong tables, credit notes by invoice date and a revenue query without the subtraction cannot pass both. |
| 2 | The expected number only in a column heading passed; a result SAR 49,999 off passed | ACCEPT | Only result **cells** count: the cell must equal the exact metric (10,000,000 / 800,000 / 9,200,000 / 7,600,000) in the re-run and in a data row of the result the model was shown (the heading line is never read). No tolerance. |
| 3 | SAR 999, SAR 12.50 and SAR 2026 after a correct answer passed | ACCEPT | `money()`: every amount marked as money (SAR, SR, riyals, the riyal signs, before or after) at any size, with decimals and year-shaped values; bare numbers stated as a money result ("a total of 999", "the amount was 12.75"); amounts with a unit (50k). Dates are read separately. |
| 4 | Revenue: valid SQL could not supply the calculation; credit: "summing credit notes…" not recognised; "Invoices totaled SAR 9.2M as revenue fell" passed | ACCEPT | Revenue now takes the calculation from the model's SQL when it computes revenue (or invoices and credit notes in two queries), like cash and credit notes. "summing/totalling credit notes" counts. Context figures are bound to their own role word (`role_of()`: the word right after the figure, "SAR 10.0M of invoices", else the nearest before it): 9.2M given as invoices, or 10.0M as revenue, fails, in every scorer. |

Tests: 109 new in `tests\test_score_audit_grid.py` (Codex's probes for all three scorers and siblings: 13
competing-amount formats, 6 wrong-bound queries plus BETWEEN … 1 October, heading-only results, unfiltered
sums, wrong tables, failed/refused/unrelated queries, invoice-date credit notes, revenue without the
subtraction, inclusive/exclusive/BETWEEN correct queries, revenue from SQL alone or from two queries,
credit phrasings and roles). Full suite: `574 passed`.

Re-scored every recorded run from its raw log with the new scorers (`tests\rescore_runs.py`, same four
tables): unchanged. Revenue: Data + Context 20/20, Data only 0/20; cash 3/3 (0/3 on text alone) and
0/3; credit notes 3/3 and 0/3; segment 0/3 and 0/3.

## No suggested questions on screen (13 December 2026, Tarek)

Tarek: "remove the recommendations, i will write it to be more transpernt". He types each question on stage.

- `web\`: the three chips are gone. The empty state keeps the greeting and adds a quiet hint, "Type a question below, in your own words."; chip CSS removed.
- `config.yaml` `questions:` holds the three rehearsal questions (tests, rehearsal, recordings). This is not an answer-shaping key, so it does not change the recordings' config hash.
- R matching (`normQuestion` in `web\app.js`): it ignores only case, surrounding or repeated whitespace, trailing punctuation (`? . ! , ; :` and the Arabic question mark) and straight or curly apostrophes. Any other difference in wording does not match, and there is no fuzzy matching. Cases are in `tests\question_match_cases.json`: 14 that must match and 14 that must not. The page check runs them in the browser.
- Tests: `test_the_page_shows_no_suggested_questions`; `test_every_preset_question_has_a_scorer` now reads `config.yaml`. `tests\browser_check.py` types the first question, as on stage, instead of clicking a chip.
- PLAN.md ("What the audience sees", step 4 and 5 text, the on-stage table) and README (the on-stage table) now say Tarek types the question.
- Page check (`tests\browser_check.py --browser edge`, app on 8765): empty state has 0 chips and shows the hint; 0 of 28 matching cases wrong in the browser; no overflow at 1920x1080 or 1280x720; 0 non-local requests. Console errors are the check's own deliberate cases: health 503 while the model loads, the blocked internet probe, busy 409, and the over-long question's 422. Screens and report: `audit\step-4-screens\`.

## Fixes (step 2-5 re-audit 2, at 5347a91)

Codex's report, copied unchanged: [audit/step-2-5-reaudit-2.md](step-2-5-reaudit-2.md) (SHA-256
75e1c66ec43737109bc9a075304abb5c6d7ba77d7806ff733804afbdea8a8e76, matches the original in
`%TEMP%\RC-live-demo-audits\reaudit-2-5-next-1797190878732\`).

| # | Finding | Decision | Fix |
|---|---|---|---|
| 1 | High: competing amounts in words passed ("nine million Saudi riyals", "nine hundred ninety-nine Saudi riyals"); "The figure above is for comparison only." passed | ACCEPT | `words_to_number()` and `word_money()` read English number words: units, tens, hundred, thousand, million, billion, "point", "half a million", "a quarter million" and "dozen". A word amount counts as money when a currency word is next to it or it has a scale word. One the parser cannot read counts as an unreadable competing amount, so the check fails closed. `retracted()`: a sentence anywhere that calls a figure a comparison or reference ("the figure above is for comparison only", "the actual total was ...") fails the answer, in every scorer. Ordinary words ("two steps", "one query") still pass. |
| 2 | High: `SUM(DISTINCT AMT_LC)` passed (the probe used unique amounts) | ACCEPT | New probe table (`tests\sql_evidence.py`). Every table has two in-period documents with the same amount. Invoices have every status (PD, OP, PT), credit notes several reasons, and invoice I5 has two credit notes and two receipts in Q3 (a join fan-out trap). There is a second customer for segment and region filters, plus the date-boundary and wrong-date-column rows as before. `tests\test_sql_evidence.py` documents the mistake classes with one wrong query each: 46 queries in all, including SUM(DISTINCT), COUNT, AVG, MIN, MAX, each date bound, no date filter, the wrong date column, both dates, fan-out joins, status, reason, segment and region filters, the wrong sign, wrong tables and revenue instead. Each must give another number on the probe and be refused as evidence; 7 right variants must give the metric. |
| 3 | Medium: revenue accepted "Invoices totaled SAR 9.2M as revenue fell" when 9.2M is repeated | ACCEPT | Every statement of 9.2M outside the calculation must have revenue as its subject (`subject_role()`: the role word right after the figure, else the first role word of its sentence). Valid repeats ("... = SAR 9.2M", "Revenue for invoices dated ... was SAR 9.2M") still pass. |
| 4 | Low: decimals compared as floats (a cell 0.0000000000000001 off passed) | ACCEPT | Cells and logged text are compared as exact `Decimal` values with the whole-riyal metric. A tiny fraction, ".5" or an extra digit fails (tests). |

Tests: 146 new (`tests\test_sql_evidence.py` and the re-audit 2 block of `tests\test_score_audit_grid.py`).
Full suite: `721 passed`. Every recorded run re-scored unchanged. Revenue: Data + Context 20/20, Data only
0/20. Cash: 3/3 (0/3 on text alone) and 0/3. Credit notes: 3/3 and 0/3.
