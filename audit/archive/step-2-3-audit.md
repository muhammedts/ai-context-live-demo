FAIL

# Steps 2 and 3 audit · 13 December 2026

| Step | Verdict | Basis |
| --- | --- | --- |
| 2 · Question loop and token totals | **FAIL** | Prompt parity and the 20 recorded runs verified. The scorer approves contradictory answers, and automatic review blocked the independent live sample and complete suite. |
| 3 · Streaming API | **FAIL** | Both modes and the expected error events worked in memory. A disconnect before upstream response headers leaves the active request and busy lock in place. |

## Findings

| Severity | File and line | Issue | Fix |
| --- | --- | --- | --- |
| High · Step 3 | `app/server.py:123`, `app/server.py:129`, `app/server.py:313`, `app/server.py:405`, `app/server.py:423` | Cancellation closes a response only after one is bound. In a controlled ASGI test I disconnected after the API sent `start` while the upstream request was waiting for HTTP response headers. The upstream operation stayed pending and a retry still got HTTP 409. The lock was released only after I let the upstream return headers. The production read timeout is configured at 120 seconds per read. | Use an upstream request that can be cancelled while connecting or awaiting headers, for example an owned async task and client with cancellation propagated through `finally`. Add a regression for pre-header disconnect and require immediate upstream cancellation and release of the busy lock. Keep the existing mid-stream test. |
| Medium · Step 2 | `tests/score.py:34`, `tests/score.py:40`, `tests/score.py:46`, `tests/score.py:56` | The scorer checks whether fragments appear anywhere. It passed an answer that stated actual revenue of SAR 8.2M and mentioned SAR 9.2M only as the forecast. It also passed July 21 through September 2, 2026, and an answer that deducted credits from receipts and said invoices were excluded. This can inflate the Step 2 and rehearsal pass rates. The 10 recorded context answers were manually checked and do state the correct figure, period and calculation. | Tie the figure, period and operands to the stated answer. For the date range require correct boundaries or an unambiguous quarter label. Reject conflicting figures, truncated windows and a calculation that names receipts as the base. Add all three counterexamples to the scorer tests. |
| Medium · Step 3 | `app/server.py:435`, `app/server.py:437`, `app/server.py:440`, `app/server.py:442` | An upstream HTTP 502 with a non-JSON body makes `/health` return an unstructured HTTP 500, which I reproduced in memory. | Check the status and response shape before consuming the body. Convert upstream errors and invalid status responses to a structured 503 and cover both `/api/tags` and `/api/ps`. |
| High · Step 6 release gate | `PLAN.md:269`, `audit/step-2-runs.md:8`, `audit/step-2-3-build.md:151` | All 10 recorded context answers took more than 60 seconds. The verified range for the 10 rows was 103.44–132.16 seconds. This puts the live context answer beyond the current stage cutoff on this laptop. | Treat timing as a release gate. Rehearse the actual warm workflow after changing the settings or hardware, with identical settings for both tabs, and verify the recorded fallback. |
| Low · Build notes | `audit/step-2-3-build.md:16`, `audit/step-2-3-build.md:138`, `audit/step-2-3-build.md:151` | The build notes claim a lower bound of 94 seconds. The 10 context runs listed in the run table and their matching raw logs have a minimum of 103.44 seconds. | Use the source-table range or label any separately timed run with its own evidence. |

## What I ran and verified

### Step 2 · Prompts, request parity and token totals

- Read `PLAN.md`, the build notes, the run table and implementation. Local `HEAD` is `c92c7f6cf86674f9dc1ba33e53155d52778385b2`. The audited source, config and run table matched that local commit.
- Independently compared the logged raw first request of every recorded run. Both modes begin with `[system, user]`. After removing the appended workbook context block, the complete request bodies were equal. The schema, model `qwen3.5:4b`, question, tool, temperature `0`, seed `42`, `num_ctx=8192`, `num_predict=400`, `think=false`, and `keep_alive=2h` matched. The recorded runtime configuration and live API fixture both gave a six-step limit.
- Reviewed all listed prompt changes and actual shared prompt. It specifies a demo date, asks for explicit period dates, requires a SQL result and asks for a short answer with assumptions when needed. It supplies no target figure, revenue definition or target quarter and gives both tabs the same instructions. The lost mode's dates and result came from its recorded messages and SQL.
- Recomputed the input, output, cached and total counters from raw Ollama terminal chunks in all 20 run-table logs. The per-step request sequence, counters and fresh start matched all 20. Ran `tests/check_run_logs.py runs\*.jsonl` separately. It passed on all 23 available builder logs, including three outside the sample in the run table.
- Ran `tests/score.py` as a CLI on one correct answer, a simple wrong figure, a missing period and a missing calculation. Those four gave the expected verdicts. The additional three contradictory cases reproduced the scoring finding above.

### Step 2 · Recorded live model results

The independent five-per-mode run was blocked during its first context run. Its partial JSONL held 76 records and zero completed Ollama calls. The following are the first five pairs from the builder's logs, which I independently checked against the raw records. They are not independent model reruns.

| Builder row | Mode | Answer | Steps | Input | Output | Cached | Total tokens | Wall seconds |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Context | A | 3 | 6,753 | 510 | 5,491 | 7,263 | 132.16 |
| 2 | Lost | B | 2 | 2,394 | 228 | 2,055 | 2,622 | 53.87 |
| 3 | Lost | B | 2 | 2,394 | 228 | 2,204 | 2,622 | 48.91 |
| 4 | Context | A | 3 | 6,753 | 510 | 6,511 | 7,263 | 112.18 |
| 5 | Context | A | 3 | 6,753 | 510 | 6,511 | 7,263 | 103.44 |
| 6 | Lost | B | 2 | 2,394 | 228 | 2,204 | 2,622 | 46.80 |
| 7 | Lost | B | 2 | 2,394 | 228 | 2,204 | 2,622 | 46.26 |
| 8 | Context | A | 3 | 6,753 | 510 | 6,511 | 7,263 | 107.24 |
| 9 | Context | A | 3 | 6,753 | 510 | 6,511 | 7,263 | 105.09 |
| 10 | Lost | B | 2 | 2,394 | 228 | 2,204 | 2,622 | 50.97 |

- **A** · The model reported SAR 9.2M for 1 July through 30 September 2026 from invoices minus credit notes issued in that period. All 10 recorded context rows gave this result.
- **B** · The model reported 8,757,851 for 15 July through 14 October 2026 from gross invoice amounts in `INV_HDR`. All 10 recorded lost rows gave this result in two steps. Their verified range was 46.26–54.49 seconds.

### Step 2 · SQL boundary

| PLAN.md rule | Independent check |
| --- | --- |
| Exactly one read-only SELECT | Parser rejected canonical INSERT, DROP, ATTACH, COPY, INSTALL, LOAD, SET, PRAGMA and multiple statements. These were validation-only checks. |
| Workbook data tables only and no external reads | The table gate rejected the context sheet and file and network read fixtures before execution. The file path was a scratch fixture name and the network fixture was reserved and inert. I read the actual locked database settings and confirmed external access, extension installation and autoload were disabled, and configuration locking was on. |
| Cap of 200 rows and 20 columns | Executed the actual worker fetch routine with an in-memory channel. It returned 200 rows and a truncation signal for a logical one-million-row workbook query. It returned 20 columns for a 25-column query. |
| Separate worker and 5-second kill | Source uses a spawned child process. In a controlled timeout with a mocked channel, the caller waited at the configured 5-second boundary and invoked the process kill and cleanup methods. A completed independent OS-worker timeout run was unavailable after the suite was stopped. |

### Step 3 · Streaming and errors

- In a socket-free ASGI and HTTP transport fixture, both modes emitted complete SSE streams with `start`, `text`, `tokens`, and `done`. The wire-equivalent request bodies differed only by context. The live model logs were checked separately.
- Simulated unavailable Ollama, missing model, rejected tool JSON, malformed upstream JSON and a read timeout. Each `/ask` case emitted `start` and a terminal, named `error` event. Invalid tool arguments returned a failed `step` and a subsequent `done` when the substitute model recovered.
- Sent a real concurrent request to the same in-process ASGI app while the first request was active. It returned a single `busy` SSE error with HTTP 409.
- After the first streamed text, a client disconnect called `close` on the bound upstream response and released the busy lock in the controlled in-memory fixture. Before upstream headers, the disconnect failed to do so, as described in the finding.
- Captured the production launcher arguments without opening a socket. The app specifies `127.0.0.1:8765`. Configuration also points Ollama traffic to `http://127.0.0.1:11434` and disables inherited proxies.

### Parent folder and hard rules

- Independently hashed the parent event directory. All 21 baseline paths were present; 20 matched exactly, with no additions or removals. The supplied baseline verifier also reported precisely one mismatch. The PowerPoint lock file is present and temporarily ignored as specified.
- `Modern_Data_Platforms_v8_Mixed.pptx` changed from 16,733,174 bytes and SHA-256 `D005EDD12E345BCB01C989E59E93AA35BCFF4AA4ABEAECD9D881A56C5F53F8A4` to 17,265,996 bytes and SHA-256 `C8D4FC082DCA01962DE8B58A3627DAB433A5A4FEE9D631DC204FBCC6DC7C1BCB`. The filesystem and embedded Office metadata both show 11:26:16 Riyadh time on 13 December 2026, and the package identifies Microsoft Office PowerPoint as the producing application. This is consistent with the owner's reported save. I did not find a path in the reviewed demo runtime that writes to the deck, and the baseline was left as recorded. The package metadata cannot by itself identify the process that saved the file.
- The workbook still matches the Step 1 hash. Production answers come from model replies and the token counts come from raw response fields. Both modes use the same workbook and loop with only context appended. Run logs and default audit harness output are project-local. Network-independent operation of the production setup still needs an isolated run.

## What I could not verify

- Automatic review rejected the five-per-mode live benchmark, the full pytest run and a narrower pytest retry after detecting an outbound HTTPS connection to a Visual Studio telemetry endpoint. The connection's origin and payload were not established. None of those executions produced a complete independent result. The build notes' suite and live results therefore cannot be treated as independent reruns.
- I did not confirm process-level cessation of real Ollama inference, production socket binding by observation, or an actual child-process timeout under the audit session. The recorded build evidence, source inspection and in-memory tests are identified separately above.
- Completing the blocked checks requires an isolated run environment that retains loopback and blocks outbound traffic.


