FAIL

# Steps 2–3 re-audit and Step 4 audit · 13 December 2026

| Step | Verdict | Basis |
| --- | --- | --- |
| 2 · Question loop and token totals | **FAIL** | The three original scorer cases are fixed. New contradictory answers still receive all-green scores. Prompt parity, raw counters and the 20 recorded live answers passed review. |
| 3 · Streaming API | **PASS** | The two prior findings are closed in independently exercised API and real loopback-transport fixtures. The complete repository suite could not be independently finished. |
| 4 · Web page | **FAIL** | The timeout banner advertises a recording when none exists. Browser-isolated Edge checks passed for transport, counters, Stop and layout. The required adapter-off run with both browsers remains unverified. |

Audited local `HEAD` `1fb5f0f28745e89b1f60efc292ab670ede5ab379`. Read `PLAN.md`, the Step 2–3 fixes, the replacement run table, the Step 4 rebuild notes, the prior report, the telemetry CSVs and application source.

## Findings

| Severity | File and line | Issue | Fix |
| --- | --- | --- | --- |
| Medium · Step 2 | `tests/score.py:75`, `tests/score.py:85`, `tests/score.py:94`, `tests/score.py:107`, `tests/score.py:149`, `tests/score.py:162` | The scorer still approves contradictory answers. It passed a response stating actual revenue of SAR 10.0M, mentioning 9.2M only as a comparison threshold and including 0.8M. It passed `2026-07-01 through 2026-10-01 inclusive`, which adds a day beyond Q3. It also passed an answer that said `plus receipts which were not counted twice`, because the nearby negation was treated as an exclusion. | Require the SAR 9.2M to be the stated result and allow the operand amounts only where they serve as operands. Accept 1 October only as an explicitly exclusive end. Bind exclusion and addition to the actual calculation terms. Add these three counterexamples as regressions. |
| Medium · Step 4 | `web/index.html:63`, `web/index.html:65`, `web/app.js:682`, `web/app.js:705`, `web/app.js:711` | The timeout banner and its accessibility announcement tell the presenter to play a recording, and the button is visible even though no saved run exists. Reproduced in Edge. R correctly said `No recorded run for this question`, left the live run active, and displayed no recorded badge. The archived Chrome timeout screenshot shows the same misleading banner. | Show the R instruction and replay button only when a saved run exists for the current question and mode. Otherwise show the delay without offering replay. Keep the empty-state behavior of R and add a browser assertion that the unavailable replay action is not advertised. |
| Release check · Step 4 | `PLAN.md:251`, `tests/browser_check.py:242` | An isolated browser can block its own outbound traffic while still loading loopback. That does not independently prove the required end-to-end Edge and Chrome run with Wi-Fi and Ethernet off. Automatic review stopped the independent browser command after it had written the Edge results. | Finish both browsers with the real local model on the presentation laptop with outbound networking disabled and loopback still available. Check the counters and query events against freshly recorded logs. |

## What I ran and verified

### Steps 2–3 · Scorer, prompts, counters and API

- Executed the strict scorer against the exact prior bad examples and a correct response. The competing forecast amount, partial quarter and credits deducted from receipts were rejected. The new false positives above were accepted. Independently rescored all 20 recorded live answers. All 10 current context answers were correct by inspection of the answer and SQL result, and all 10 data-only answers failed the scorer.
- Parsed each of the 20 raw JSONL logs. Each first request contained only `[system, user]`. After removing the appended context block, both complete request bodies were equal. Workbook schema, question, `qwen3.5:4b`, seed `42`, temperature `0`, `num_ctx=8192`, `num_predict=400`, tool and six-step limit agreed. The new help in `app/prompts.py:44` is SQL syntax and placeholder examples. It supplies neither business rules nor an expected period or answer. The logged context SQL subtracts credits in the database, with a result of `9200000`.
- Recomputed input, output, cached and total counters from every terminal Ollama message in the 20 logs. All matched. Each run had two model calls and one query. A separate generator probe showed `query_started` with the correct step and query number before SQL handling and before the matching `step` event. Its displayed result and counters were driven by server events.

| Recorded mode | Runs | Input | Output | Total | Steps | Queries | Wall seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Data only | 10 | 2,709 | 303 | 3,012 | 2 | 1 | 61.56–77.76 |
| Data + business glossary | 10 | 4,443 | 265 | 4,708 | 2 | 1 | 58.26–103.66 |

- The approved cutoff is now 120 seconds. The latest archived real Chrome context run took 114.65 seconds, within 5.35 seconds of the cutoff. This still needs the separate Step 6 rehearsal gate.
- Tested `/health` with HTTP 502 HTML, successful HTTP status with invalid JSON, and valid JSON with the wrong shape on each of `/api/tags` and `/api/ps`. All six returned a structured HTTP 503 that named the failed path. Verified the production launch argument is host `127.0.0.1`, port `8765`.
- In a real Edge-to-Uvicorn run with an instrumented loopback Ollama stand-in, the upstream deliberately delayed response headers for six seconds. Pressing Stop before the headers made the stand-in observe the TCP disconnect and released the API busy lock. The server JSONL ended in `cancelled`. The two fixture runs before that reached `done` in both modes. This is independent transport and API evidence, without observing production Ollama's inference thread.

### Step 4 · Browser, timings and fallback

- Independently opened the real page in a fresh, internet-restricted Edge profile and used the production API with the loopback stand-in. Browser DNS was restricted and non-loopback traffic went to a dead local proxy. The only observed non-loopback page-context request was my negative control `https://example.invalid/`, and it failed. The page itself requested only `/`, `/styles.css`, `/app.js`, `/health`, `/ask` and `/workbook` at `127.0.0.1`.
- Measured the document and visible element bounds at 1920×1080 and 1280×720 in Edge. No viewport overflow in the tested chat, Compare and Data views. Reviewed the saved Edge 1280×720 Compare screenshot and Chrome 1920×1080 timeout screenshot. The saved Chrome and Edge reports also record no overflow in their tested views.
- The independent Edge page counts matched its own test server logs for both modes, including the answer, steps and queries. The test used 714 input, 37 output and 751 total tokens in each mode. I separately opened the saved Edge and Chrome real-run reports and checked the four embedded done records byte for value against the corresponding actual JSONL done records, then recomputed each raw total. Their answers, input, output, total, steps and query counts matched. Seconds on the page are the page stopwatch rounded to one decimal. They need not be exactly the same number as the server measurement.

| Saved live browser run | Mode | Input / output / total | Steps / queries | Page seconds | Server seconds |
| --- | --- | --- | --- | ---: | ---: |
| Edge | Data only | 2,709 / 303 / 3,012 | 2 / 1 | 99.1 | 99.11 |
| Edge | Data + business glossary | 4,443 / 265 / 4,708 | 2 / 1 | 107.6 | 107.59 |
| Chrome | Data only | 2,709 / 303 / 3,012 | 2 / 1 | 114.2 | 114.14 |
| Chrome | Data + business glossary | 4,443 / 265 / 4,708 | 2 / 1 | 114.7 | 114.65 |

- Each saved browser report listed only one non-loopback request, the builder's negative control `GET https://example.com/`, which the blocked proxy refused. I found no active sample answers or invented counters in the served files, and the sample note stayed hidden. The reference `design/` directory is outside the static mount. Actual query progress comes from `query_started` and `step`; until the upstream requested a query, the UI said `No queries yet`.
- The current recording list is empty. R left the running question in place and played nothing; the recorded badge stayed hidden. Code requires a question and mode match. With no playback files or server loader in Step 4, provenance and playback of a real recording remain Step 5 checks.

### Telemetry, hard rules and baseline

- Inspected `tests/net_watch.ps1` and both recorded CSVs. The suite sample had 69 unique connection observations and the model sample 146. Neither showed `python.exe`, Ollama or a direct child of either among the captured non-loopback connections. That is useful evidence but periodic TCP sampling cannot identify the endpoint observed by automatic review or rule out connections between samples. The review reports did not reveal process attribution or payload.
- Attempted the full pytest run with a loopback-only Python socket audit guard and scratch output. Automatic review stopped it after detecting outbound Visual Studio telemetry. Review also stopped the browser process chain before an independent Chrome report was saved. The audited build reports 271 tests passing, but I did not independently obtain a full-suite result.
- `app/sqltool.py` and `app/workbook.py` have no changes from the previous audited commit. The reviewed SQL path retains the one-SELECT and allowed-table validation, locked DuckDB and bounded worker. The independent browser fixture exercised a local read-only SQL call through that path. All checked requests started fresh and the shipped workbook still matches `EB88413DF4A1D8EA0369B51F886D852BD30CABD027D567F3EAE54AF37EA31FBF`.
- Independently compared paths, sizes and SHA-256 hashes against `audit/baseline-2026-12-13.txt`. All 21 parent content files matched; only the transient Office lock file was excluded. The shipped verifier also returned `MATCH`. Compared with the original baseline, the only changed content file is the owner-confirmed PowerPoint save.

## What I could not verify

- End-to-end real-model execution of both browsers with adapters switched off, or a fresh independent Chrome layout and request trace. The independent Edge run used browser-level isolation and a loopback stand-in. The real-model Chrome evidence is from the audited builder logs and screenshots.
- A complete independent pytest run, attribution of the telemetry connection and its payload, or direct evidence of production model inference ceasing after disconnect. I verified the upstream transport closed and API busy state cleared.
- Playback of real saved runs, cloud-disabled Ollama launch and the final rehearsal timing distribution are later gates.


