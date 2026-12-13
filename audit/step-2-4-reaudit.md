FAIL

# Steps 2 and 4 re-audit · 13 December 2026

| Step | Verdict | Basis |
| --- | --- | --- |
| 2 — Question loop and scorer | **FAIL** | The original counterexamples are fixed and the 20 archived results agree. Two newly tested date ranges contradict the claimed quarter and still pass the scorer. |
| 4 — Timeout and replay controls | **PASS** | The banner and accessibility announcement are neutral without a matching recording. R leaves the live run alone. The matching-recording case replayed the real archived answer in a JavaScript fixture. The cable-out test remains scheduled for Step 5 as requested. |

Audited local commit `339bbfb10fdbdce7cef19863363c56e9bd7671b9`. Reviewed the original report, both “Fixes (audit 2-3-4)” sections, the scorer and tests, the live page, the latest Edge screenshot and browser report, the network monitor, the archived network CSV and PLAN.md.

## Findings

| Severity | File and line | Issue | Fix |
| --- | --- | --- | --- |
| Medium · Step 2 | `tests/score.py:139`, `tests/score.py:147`, `tests/score.py:149`, `tests/score.py:159` | A correct `Q3 2026` label passes the period check even when numeric slash dates state a contradictory window. Independent tests returned `passed=True` for `07/15/2026 to 09/29/2026` and `07/01/2026 through 10/01/2026 inclusive`, each with the otherwise correct answer. The equivalent ISO inclusive-end case is now correctly rejected. | Parse explicit numeric date ranges and compare their bounds and inclusion rules with the stated quarter. Normalize unambiguous numeric forms and reject an explicit date range when its format or interpretation is ambiguous. Add both counterexamples and a correct slash-formatted quarter as controls. |
| Medium · Audit tooling | `tests/net_check.ps1:32`, `tests/net_check.ps1:40`, `tests/net_check.ps1:52`, `tests/net_check.ps1:85`, `tests/net_check.ps1:93` | The monitor launches its child before checking whether process and TCP tables are readable. In this session both queries were denied. A harmless monitor probe failed on line 40. The code also suppresses TCP-table errors, and its final exit status reflects observed connections alone, so a failed test command can still produce exit 0 if no connection is observed. | Check both monitor capabilities before starting the child and fail explicitly when either is unavailable. Propagate or otherwise expose a nonzero child exit as a monitor failure, while retaining a separate flag for observed connections. |

## What I ran and verified

### Step 2 · Scoring and recorded runs

| Case | Independent outcome |
| --- | --- |
| The correct 9.2M answer for July–September 2026 with invoices minus credit notes | Passed. |
| SAR 9.2M mentioned only as a comparison or threshold, with SAR 10.0M stated as actual revenue | Rejected. |
| SAR 10.0M stated as revenue while both real operands and a separate 9.2M answer appear | Rejected. |
| `2026-07-01 through 2026-10-01 inclusive` | Rejected. |
| Ending before `2026-10-01` or explicitly marking that date exclusive | Passed the correct controls. |
| Receipts added with “were not counted twice,” or cash included in the calculation | Rejected. |
| July–September 2025, and a correct quarter label followed by contradictory 2025 ISO dates | Rejected. |
| Correct quarter label followed by a shortened or inclusive-end slash-date window | Accepted incorrectly. See finding. |

- Ran `.\.venv\Scripts\python.exe -B -m pytest tests\test_score.py -q -p no:cacheprovider`. **57 passed**. The independent counterexamples above are outside that suite.
- Re-read and scored the 20 raw JSONL logs named in `audit/step-2-runs.md`. All 10 context runs passed and all 10 data-only runs failed, matching the previous result. Input, output, cache and total counters matched the raw Ollama fields for all 20. Each first request began with system and user messages only. The requests were identical after removing the appended context block.

### Step 4 · Replay offer and keyboard behavior

- Executed the production JavaScript's cutoff callback, recording lookup, R handler and replay scheduler in a network-free fixture. Presentation and live I/O were stubbed. The positive fixture used the actual answer and counters from a completed archived model run. It tests selection and playback gating, while timing and file provenance remain Step 5 concerns.
- No entries, an entry for the same question in the wrong mode, and an entry in the right mode for the wrong question each showed only `Taking longer than usual.` The replay hint and action were hidden, the announcement was neutral, and `R` showed `No recorded run for this question` without replacing the live run.
- With a matching archived result supplied through the existing hook, the banner showed the `R` hint and replay button. `R` replaced the live fixture and replayed the archived result. When the composer had focus, the key did not trigger replay.
- The updated saved Edge report and timeout screenshot independently show the neutral banner and no recording action. The shipped recording list is empty at this commit. The archived Chrome screenshots predate this change and were not used as fresh evidence.

### Suite, network attribution and hard rules

- Preflight ran `Get-CimInstance Win32_Process` and `Get-NetTCPConnection`. Both were denied access to CIM resources. Running `tests/net_check.ps1` with a harmless `exit /b 17` probe reproduced the permission failure at line 40. I did not launch the full suite under a monitor that could not observe or attribute network activity.
- Recounted the builder's `audit/net-check-suite.csv`: 98 sampled rows, with zero marked as part of the tested process tree. Examples in its other-process rows were `EXCEL.EXE` and `msedgewebview2.exe` with 16 each, `ChatGPT.exe` with 8, and `chrome.exe` with 7. Twenty-four rows were labelled `System Idle Process`. The CSV does not identify the process responsible for the previously reported Visual Studio telemetry, and the external endpoint is not preserved for those other-process rows. The builder's 287-test result and its zero in-tree sample count are recorded evidence only.
- Source comparison shows no change to the prompt template, model/SQL API, SQL boundary, workbook loader or shipped workbook since `1fb5f0f`. The logged tabs use the same settings, tools and schema with only the context text appended. Answers are sourced from model replies and counters from terminal model fields. The page uses the same-origin loopback API. No shipped recording or sample payload was introduced. The full adapter-off real-model check is scheduled for Step 5 with Tarek.
- Independently compared paths, sizes and SHA-256 hashes to `audit/baseline-2026-12-13.txt`. All 21 parent content files matched. The known Office lock file was excluded as specified. The shipped baseline verifier also returned `MATCH`.

## What I could not verify

- A full independent suite under the network monitor or the process that made the previously reported telemetry connection. This needs a session permitted to read both the process and TCP tables.
- Real browser playback from persisted recordings and the cable-out run with the real model. Step 5 owns those checks.


