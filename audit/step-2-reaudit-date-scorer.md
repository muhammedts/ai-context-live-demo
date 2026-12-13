FAIL

# Step 2 date-scorer re-audit · 13 December 2026

The two previous slash-date cases now fail, and the 20 archived answers re-score as before. Step 2 still fails because an otherwise correct answer can state a contradictory reporting period and pass the scorer.

Audited local commit `9244761a481db5ed860d32d021efb39499ccaf25`. Read the previous report, “Fixes (re-audit 2-4),” the new date parser and tests, `tests/net_check.ps1` and the Step 2 hard rules in `PLAN.md`.

## Findings

| Severity | File and line | Issue | Fix |
| --- | --- | --- | --- |
| Medium · Step 2 | `tests/score.py:166`, `tests/score.py:186`, `tests/score.py:220`, `tests/score.py:255` | Two ordinary date encodings still evade validation. The scorer passed `Q3 2026, using July 1, '25 to September 30, '25` and `Q3 2026, using 07/15/2026–09/29/2026`. The month-name rules accept the days but skip the abbreviated year. The compact range joins the slash tokens with a dash, which the numeric regex treats as a block on both adjacent matches. | Parse dates and range separators together, including Unicode separators and abbreviated years attached to month names. Require each explicit boundary to agree with the claimed quarter. Add both false passes and corresponding valid controls. |
| Medium · Step 2 | `tests/score.py:220`, `tests/score.py:224`, `tests/score.py:233` | The period check confirms the Q3 label and allowed dates individually. It also passed `Q3 2026, from September 30 back to July 1` and `Q3 2026, on September 30 only`. A permitted boundary is not sufficient to establish a full-quarter period. | Validate the actual interval in order, including its role in the answer. When an explicit range or single-day restriction contradicts the quarter label, reject it. |
| Low · Step 2 | `tests/score.py:196`, `tests/score.py:207`, `tests/score.py:240` | Two valid controls scored false. The scorer ignored the explicit format in `07/01/2026 to before 10/01/2026, dates in MM/DD/YYYY`. It also missed `(exclusive)` after the year in `July 1 to October 1, 2026 (exclusive)`. Unexplained ambiguous dates were correctly rejected, and a disambiguating numeric endpoint worked in either order. | Recognize an explicit date-order declaration and bind the exclusivity marker to the whole date, including its year. Keep rejection when order or inclusion is still genuinely ambiguous. |
| Medium · Audit tooling | `tests/net_check.ps1:89`, `tests/net_check.ps1:110`, `tests/net_check.ps1:119` | Preflight selected `netstat` although the TCP data source was blind in this session. A positive control held a real loopback listener and an established connection open. The same `netstat -ano -p TCP` returned exit 0, zero TCP rows and no record of the known port. A header or successful exit alone does not establish that the tool can observe connections. | Verify a known loopback listener or established connection is visible to the selected source before reporting coverage. Treat failure as `CANNOT OBSERVE`, preserve the independent pytest result, and keep attribution separate from test success. |

## What I ran and verified

### Date-scoring matrix

I ran 48 independent cases through `tests/score.py`. **42 matched the expected judgment**. The four false positives and two false negatives are listed above. The matrix included `/`, `.`, and `-` in day-first and month-first order, year-first forms, two- and four-digit years, month names and abbreviations, ordinals, partial day ranges, numeric ambiguity, and inclusive versus exclusive October 1.

| Representative case | Result |
| --- | --- |
| Previous `07/15/2026 to 09/29/2026` beside Q3 2026 | Rejected. |
| Previous `07/01/2026 through 10/01/2026 inclusive` beside Q3 2026 | Rejected. |
| Valid slash, dot and hyphen quarters in either day/month order with a numeric disambiguator; two-digit numeric years; valid named and ordinal controls | Accepted. |
| `07/01/2026` with no ordering evidence; `07/01/2026 to before 10/01/2026` with both dates ambiguous | Rejected. |
| `07/01/2026 to 09/30/2026` and `01/07/2026 to 30/09/2026` | Accepted. The end date proves the numeric order. |
| `July 15-31`, `15 to 30 September` and `15th–30th Sep. 2026` beside Q3 | Rejected. |
| ISO October 1 inclusive; ISO October 1 explicitly exclusive | Rejected and accepted, respectively. |

Ran `.\.venv\Scripts\python.exe -B -m pytest tests\test_score.py -q -p no:cacheprovider` with an explicit scratch temp directory. **145 passed**. The six discrepancies above came from the independent matrix.

### Recorded runs and PLAN.md hard rules

- Re-scored the complete recorded answers in the 20 JSONL logs named in `audit/step-2-runs.md`. **Mode 2 passed 10/10, mode 1 passed 0/10**, as before. In every mode 2 run the logged successful SQL result was `9200000`.
- Independently recomputed input, output, cached and total counts from terminal Ollama messages, and checked model-call counts and the six-step limit. All 20 matched. Every first request contained only system and user messages. Model, options, tool and shared schema matched in both modes, with the context block as the only difference.
- The audited local runtime files match the commit. Git shows no runtime changes under `app`, `web`, `data`, or `config.yaml` since `339bbfb`. The workbook loader exposed only `INV_HDR`, `CN_HDR`, `RCPT`, and `CUST` to DuckDB. I independently observed `enable_external_access=false`, both extension auto flags false, and `lock_configuration=true`. The configured Ollama endpoint is `127.0.0.1:11434`. The scorer's expected labels are test-side. Raw logged replies supply the demonstrated answer and counters.
- Independently compared file paths, sizes and SHA-256 hashes against `audit/baseline-2026-12-13.txt`. **All 21 parent content files matched**. The present Office lock file was excluded as specified. The shipped baseline verifier also returned `MATCH`.

### Full suite and outbound attribution

- Ran the full suite through `tests/net_check.ps1`. CIM and `Get-NetTCPConnection` were denied, so the monitor selected Toolhelp plus `netstat`. The default pytest temp directory failed to create numbered subdirectories in this sandbox. The first command finished with **293 passed, 82 fixture setup errors** and monitor exit 4, correctly carrying the failed command outcome.
- Re-ran the entire suite under `tests/net_check.ps1` with `--basetemp` pointing to a writable scratch directory. **375 passed, 1 Starlette deprecation warning in 127.32 seconds.** The wrapper reported exit 0 and zero observed non-loopback connections in a 12-process tree. The suite passed. The negative network count remains a verification gap because of the known-socket control.
- The verified live-socket control established an observation gap independent of those pytest results. The first monitor CSV contained no rows. A “zero observed” figure from this sandbox cannot establish zero external connections or identify the earlier telemetry endpoint's source. I found no direct link to a process from the monitored run.

## What I could not verify

- Reliable process attribution for outbound traffic in this sandbox, including the source of the earlier telemetry connection. The monitor did not say `CANNOT OBSERVE`, but the positive control proved it could not see even a known TCP connection here.
- Full network-disconnected operation with the real model remains part of the scheduled presentation-laptop checks.


