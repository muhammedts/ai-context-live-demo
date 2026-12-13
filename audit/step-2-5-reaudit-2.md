FAIL

**Step 2 — FAIL** at `main` `5347a91` (scorer change `d6e4a53`)  
**Step 5 — FAIL** at `step-5` `5a5f366` (launcher change `8be055e`)

Independent re-audit, 13 December 2026. Both decisions reflect reproduced defects. The incomplete full-suite runs are separate verification gaps.

## Findings

| Severity | Step, file and line | Issue and reproduction | Recommended fix |
|---|---|---|---|
| High | 2 · `tests/score.py:90–120,148–151,176–205,420–455` | **All three scorers accepted a competing amount in words.** After a valid answer, append “The actual total was nine million Saudi riyals.” Each returned PASS. “A competing total was nine hundred ninety-nine Saudi riyals” also passed. Each accepted a second sentence saying “The figure above is for comparison only.” | Recognize written-out currency amounts or return an explicit review result when an amount cannot be parsed. Check later sentences that qualify or retract the claimed result. Add regression cases to every scorer. |
| High | 2 · `tests/sql_evidence.py:32–43,116–145` | **All three metrics accepted an incorrect aggregation.** Replacing `SUM(AMT_LC)` with `SUM(DISTINCT AMT_LC)` passed on both datasets. The probe uses unique monetary amounts. On a third in-memory copy, I inserted one additional qualifying transaction per fact table with a fresh document ID and an existing amount. The query then discarded legitimate transactions. See the totals below. | Include at least two qualifying documents with equal amounts and different document IDs in each table. Preserve the date-boundary rows and calculate expectations from the updated fixture. Reject DISTINCT-by-amount for these metrics. |
| Medium | 2 · `tests/score.py:127–151,176–205` | Revenue still accepts conflicting roles when the number is repeated. “Revenue was SAR 9.2M for Q3 2026, calculated as invoices minus credit notes. Invoices totaled SAR 9.2M as revenue fell.” passed. The gross invoice total is SAR 10M. Cash and credit correctly rejected that extra sentence. | Check each monetary assertion against the role it names, including repeated occurrences of the expected answer. Preserve valid gross/net explanations. |
| Low | 2 · `tests/sql_evidence.py:72–88,93–105,136–144` | The exact-match check converts DuckDB decimals and logged text to binary floats. A controlled decimal result differing by 0.0000000000000001 passed for each metric. Whole-riyal near misses were rejected. | Compare integers and decimal strings with exact decimal arithmetic. Reject non-integral results for these whole-riyal sums. |
| High | 5 · `app/server.py:488–507`, `run_demo.ps1:326–343`, `web/app.js:766–770` | **Two recordings can produce a false 6/6.** In a temporary configuration, I repeated the same rehearsal question three times and supplied only its two mode recordings. The server counted both recordings three times. The launcher printed PAGE READY and the header suppressed its warning. With just one configured question, 2/2 also triggered readiness. The shipped three-question list is distinct and does give a genuine 6/6. | Validate exactly three distinct, nonempty normalized rehearsal questions for this demo. Count unique question/mode pairs. Treat invalid configuration as degraded and show the missing coverage consistently in the console and header. |
| Medium | 5 · `app/replay.py:115–119,129–139`, `app/server.py:496–507` | A single recording containing the valid JSON value `[]` raised `AttributeError` in the index. Five healthy recordings remained, but the server function could not return them or 5/6 coverage. With an unreadable index, the page clears its replay list. A normal broken seal was isolated correctly. | Validate the decoded type and required fields before accessing them. Treat invalid records as individual failures and continue indexing the healthy recordings. Test a JSON array, null and an incomplete object. |
| Low | 5 · `audit/network-off-checklist.md:24–27` | The offline checklist still tells Tarek to click the revenue question. The suggested questions have been removed. | Tell the presenter to type the question and press Enter in both modes. |

## What I ran

I reviewed `PLAN.md`, both build-note sections, and the preceding `audit/step-2-5-reaudit.md`. I extracted both revisions with Git into temporary directories and checked that the scorer and SQL evidence files were byte-identical across them. The full revisions were `5347a91a38b4a3dd7f41ed10b9fc66cd927ad14d` and `5a5f366abadc6987e8b339e1128fa0190d5754ff`. All altered data, logs and configurations were disposable audit fixtures.

### Step 2

- Ran `pytest` on `tests/test_score.py`, `tests/test_score_other.py` and `tests/test_score_audit_grid.py` at the pinned main revision. **342 passed in 9.90 seconds.**
- Ran independent scorer and DuckDB checks with the real workbook and the supplied probe. The evidence path calls the app's SQL validator, executes the query on both connections and checks the same cell position against the logged data. Correct inclusive September 30 and exclusive October 1 bounds passed. Inclusive October 1, dropped September 30, missing date filters, wrong fact tables, wrong invoice-date joins for cash and credit, heading-only figures, shifted result cells, failed tools, and SAR 49,999 near misses failed. SQL alone supplied the calculation for all three valid controls.
- The second dataset caught a real failure that the first missed. Including October 1 left revenue at SAR 9.2M on the real workbook but changed the probe result from −778 to −834. Conversely, filtering cash by invoice date happened to give the correct probe total of 22,528, but the workbook produced 6,040,880. Both queries were refused as evidence.
- The added duplicate-amount control exposed an independent weakness. These figures are from the temporary third dataset only.

| Third-dataset metric | Correct total in SAR | DISTINCT-by-amount total in SAR |
|---|---:|---:|
| Revenue | 9,296,712 | 9,200,000 |
| Cash | 7,694,947 | 7,600,000 |
| Credit notes | 849,793 | 800,000 |

- All three scorers rejected competing SAR 999, SAR 12.50, SAR 2026 and 50k, along with a bare numeric result in “The amount was 999.” They rejected the tested wrong posting, due and original-sale date bases. The credit scorer now accepts “summing credit notes by their own document date” and rejects the previous incorrect gross/net roles.
- Independently re-scored **58 distinct raw logs** from `semantic-runs-revenue.md`, `semantic-runs-cash-segment.md`, `semantic-runs-credit.md` and `step-2-runs.md`, including the retired segment. I supplied the SQL, displayed result and success flag from each individual run to its scorer. The tables reproduced exactly.

| Question | Data + Context, text only | Data + Context, with SQL | Data only, with SQL |
|---|---:|---:|---:|
| Revenue | 20/20 | 20/20 | 0/20 |
| Cash | 0/3 | 3/3 | 0/3 |
| Credit notes | 3/3 | 3/3 | 0/3 |
| Segment, retired | 0/3 | 0/3 | 0/3 |

### Step 5

- Independently recomputed all six shipped SHA-256 seals and raw log hashes, checked mode, model, question, prompt and workbook hashes and compared the final events and answers with their logs. All six matched. With SQL evidence, all three Data + Context recordings passed and all three Data only recordings failed.
- Ran the actual replay store and isolated server coverage functions against the shipped workbook, generated prompts, configuration and temporary recording folders. Fed the resulting coverage into Windows PowerShell 5.1 launcher logic with process and HTTP fixtures. Ran the page's JavaScript matching, selection and warning functions in a separate harness. These tests exercised the decisions without starting a model or changing the tray process.

| Case | Server result | Console and header |
|---|---|---|
| All six current, valid records | 6/6 | PAGE READY, warning hidden |
| Missing file, broken seal, stale prompt, or duplicate file replacing a different required pair | 5/6 for each case | PAGE UP, REPLAY NOT READY, warning visible with 5 of 6 |
| Empty folder | 0/6 | PAGE UP, REPLAY NOT READY, warning visible with 0 of 6 |
| Unreadable index | No usable count | Console and header warn that recordings could not be read |
| Three duplicate configured questions with only two files | Incorrect 6/6 | PAGE READY, warning hidden |

- Clean launch and a second simulated start reused one proven model and one app. Forcing unproven cloud-off during reuse stopped the previous simulated model and left the app in replay-only mode. A fresh unproven start also ended in replay-only. Both simulations recorded zero model-tag, chat or generation calls in the unproven branch. The startup version check was allowed. In the isolated server functions, both modes returned HTTP 503 with the `replay_only` event and health returned 503 with `replay_only: true` before accessing a model client.
- The page and server passed **28/28 supplied question-matching cases each**. Seven additional examples covered mixed case and punctuation, Arabic question marks, ellipses, a changed measure, a different period, appended instructions and a different question. Both implementations agreed on all seven. The page rejected the wrong mode. I verified the chip removal and the typed-question hint. The archived Edge report records cancellation, a labeled Compare card and a 56.1-second replay of a 55.85-second run. That browser report is builder evidence.

## Hard rules and what remains unverified

- All 58 logged first requests started with only system and user messages. All stayed within six model calls. Input, output, total and available new-token values reconciled with raw Ollama replies. After masking the approved data block, the semantic measurement runs had one identical first request per question. The generated prompt substitution also matched exactly. The shared prompt contains no direction to underperform.
- I found no preset answer or token count in the live request path. The live SQL path still uses the workbook table allowlist, single read-only SELECT validation, disabled external access and extension loading, a five-second worker deadline and result caps of 200 rows and 20 columns. The test-side re-execution calls the validator directly. Its checks are separate from the live worker's deadline.
- Independent SHA-256 and size comparison matched **21/21** parent files against `audit/baseline-2026-12-13.txt`. The transient PowerPoint lock file was excluded as specified.
- Automatic approval review rejected the full-suite command and an integration probe after detecting outbound Visual Studio HTTPS telemetry despite the Python loopback guard. The source process and transmitted contents could not be established. Main's saved full-suite progress reached 75% with no completion summary. The sequential command stopped before the Step 5 full suite, and its separate focused run had reached 80% when interrupted. **Neither full-suite count is independently certified.** The builder reported 574 and 593 respectively. A permitted network-isolated run is needed to close the gap.
- I did not independently repeat the live Windows launcher, actual browser session or model startup timings. The console, header and fallback results above are isolated tests. Tarek's cable-out checklist still contains blank timings. The physical offline run remains unverified.

No project code was changed.

