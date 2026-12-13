# Step 1 build notes: workbook and loader

Built 12 December 2026 by Claude Code, after the step 0 re-audit PASS (`audit\step-0-reaudit.md`). Ready for the Codex audit of step 1.

## Result

`data\make_demo_data.py` builds `data\demo_data.xlsx` deterministically. Two runs give byte-identical files (SHA-256 `eb88413d…ea31fbf`). For July to September 2026 the sums are exactly SAR 10,000,000 in invoices, 800,000 in credit notes and 7,600,000 in receipts. Net invoiced sales are therefore 9,200,000. `app\workbook.py` loads every non-`ctx_` sheet into DuckDB and returns the schema text and the context text. It names no sheet or column, and it also works on a workbook with different sheet names. 65 of 65 tests pass, and the parent-folder baseline still matches.

## Files created or changed

| Path | Status | What it is |
| --- | --- | --- |
| `data\make_demo_data.py` | created | Generator: seed 20261015, last-quarter sums enforced to the riyal (refuses to write otherwise), fixed document properties and zip timestamps |
| `data\demo_data.xlsx` | created | The workbook: 36,460 bytes, SHA-256 `EB88413DF4A1D8EA0369B51F886D852BD30CABD027D567F3EAE54AF37EA31FBF` |
| `app\__init__.py` | created | Empty; makes `app` a package (`python -m app.workbook`, later `python -m app.ask`) |
| `app\workbook.py` | created | Loader: `load_workbook(path) -> LoadedWorkbook(con, tables, context_sheets, schema_text, context_text, columns)` |
| `tests\test_workbook.py` | created | 52 step 1 tests (below) |
| `tests\speed_test.py` | changed | Re-audit "Low" finding: if `prompt_eval_count` or `prompt_eval_cached_count` is missing, the processed token count and prompt speed show as unknown (`n/a`) instead of assuming 0 cached |
| `tests\test_local_client.py` | changed | One test added for that case |
| `PLAN.md` | changed | Step 4 "Done when" now ends with "Both tabs are also proven to work with the network off (carried over from the step 0 audit)." Step 5 "Done when" now ends with "The Ollama process that serves the demo is proven to start with cloud features disabled, for that process only (carried over from the step 0 audit)." |
| `audit\step-0-reaudit.md` | created | Codex's re-audit, copied unchanged from `C:\Users\MuhammedSoudi\AppData\Local\Temp\RC-live-demo-audits\step-0-reaudit.md` (same SHA-256) |
| `audit\codex\` | created | Empty folder for Codex reports (see "Codex write access" at the end) |

Nothing outside `live-demo\` was changed. No package was added: `requirements.txt` is unchanged.

## The workbook

Data sheets use short coded column names, as PLAN.md says. Codes (STS, RSN_CD, SEG, RGN) are explained only in `ctx_columns`.

| Sheet | Rows | Columns |
| --- | --- | --- |
| `INV_HDR` | 400 | `INV_NO`, `CUST_ID`, `DOC_DT` (date), `AMT_LC` (whole SAR), `STS` (PD / PT / OP) |
| `CN_HDR` | 74 | `CN_NO`, `INV_NO`, `DOC_DT`, `AMT_LC` (positive), `RSN_CD` (RT / PA / DM / QD) |
| `RCPT` | 385 | `RCPT_NO`, `INV_NO`, `VAL_DT`, `AMT_LC` |
| `CUST` | 40 | `CUST_ID`, `NM` (fictional names), `SEG` (ENT / SMB / GOV), `RGN` (CEN / WST / EST / NTH / STH) |
| `ctx_glossary` | 7 | `TERM`, `DEFINITION`: revenue = net invoiced sales = invoices minus credit notes, each by its own document date; cash collected is different; last quarter; invoice status never removes an invoice |
| `ctx_columns` | 18 | `TABLE_NAME`, `COLUMN_NAME`, `MEANING`, `UNIT`, `ALLOWED_VALUES`: one row per data column |
| `ctx_rules` | 5 | `RULE_ID`, `RULE`: fiscal quarters, currency, official source per measure, period by document or value date, how to report revenue |

The context never states a figure for any period. The only number in it is a formatting example ("for example SAR 4.5M").

Sums per quarter, measured with the loader. Credit notes and invoices are by `DOC_DT`, receipts by `VAL_DT`.

| Quarter | Invoices | SAR | Credit notes | SAR | Receipts | SAR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2025 Q4 | 96 | 9,944,750 | 14 | 341,375 | 56 | 5,190,831 |
| 2026 Q1 | 99 | 10,042,140 | 17 | 343,133 | 98 | 8,582,504 |
| 2026 Q2 | 101 | 9,912,520 | 19 | 371,814 | 93 | 8,278,329 |
| **2026 Q3 (last quarter)** | 104 | **10,000,000** | 24 | **800,000** | 110 | **7,600,000** |
| 2026 Q4 up to 15 Oct | 0 | 0 | 0 | 0 | 28 | 2,013,420 |

Invoice status on the demo date: PD 244, PT 104, OP 52. All three are billed invoices and all count.

**Traps that make context matter**, all consistent with 9.2M:

- Without context, gross invoices (10.0M) or cash received (7.6M) both look like plausible answers for "revenue". The glossary says revenue is invoices minus credit notes.
- 13 of the 24 Q3 credit notes (SAR 422,432) reduce invoices dated before July. Counted by the credit note's own date (the glossary and rule R4), they belong to Q3. Joining to the invoice date would give a different figure.
- Receipts include short payments, payments for invoices from earlier quarters, and receipts in October. Cash by value date is a different measure (rule R3).
- No invoice is cancelled. The status codes are payment states only, and the glossary says so. That keeps the correct answer unambiguous.

How the generator hits the exact sums:

- Q3 invoice and credit-note amounts are drawn at random, then scaled to the target with largest-remainder rounding.
- Q3 credit notes are drawn only from invoices of at least SAR 110,000, and the largest note goes against the largest invoice, so no note exceeds half its invoice.
- Receipts are simulated per invoice: paid in one go, in two parts, or not yet paid. The Q3 receipts are then scaled down to 7,600,000, which can only shorten payments and never overpays an invoice.
- Statuses are computed last, from the final payments.

## The loader (`app\workbook.py`)

- **Context rule:** a sheet is context when its name starts with `ctx_` in any letter case. Every other non-empty sheet becomes a DuckDB table with the sheet's name, quoted, so names with spaces work.
- **Data types:** column names are stripped. Timestamps that are all midnight are stored as `DATE`. Whole-number amounts come through as `BIGINT`.
- **Schema text** (both tabs): for each table, `TABLE <name>`, a `COLUMNS:` line with names and DuckDB types, then `SAMPLE ROWS:` with the header and the first 3 rows as stored. No row selection, no descriptions, no friendly names.
- **Context text** (Tab 2 only): for each `ctx_` sheet, `### <sheet>` followed by the sheet as a pipe table.
- **Lock-down after loading:** `enable_external_access=false`, extension autoinstall and autoload off, `lock_configuration=true`. This is a head start on step 2's SQL boundary. Step 2 adds the statement checks, the worker process, the time limit and the row limits.
- **No hard-coded names:** the file names no sheet or column (a test checks this).

### Schema text exactly as Tab 1 receives it

```text
TABLE INV_HDR
COLUMNS: INV_NO VARCHAR, CUST_ID VARCHAR, DOC_DT DATE, AMT_LC BIGINT, STS VARCHAR
SAMPLE ROWS:
INV_NO | CUST_ID | DOC_DT | AMT_LC | STS
I2500001 | C016 | 2025-10-02 | 148878 | PD
I2500002 | C034 | 2025-10-03 | 94843 | PD
I2500003 | C010 | 2025-10-03 | 126709 | PD

TABLE CN_HDR
COLUMNS: CN_NO VARCHAR, INV_NO VARCHAR, DOC_DT DATE, AMT_LC BIGINT, RSN_CD VARCHAR
SAMPLE ROWS:
CN_NO | INV_NO | DOC_DT | AMT_LC | RSN_CD
CN250001 | I2500009 | 2025-10-21 | 29904 | DM
CN250002 | I2500019 | 2025-10-29 | 37423 | PA
CN250003 | I2500014 | 2025-11-07 | 37079 | PA

TABLE RCPT
COLUMNS: RCPT_NO VARCHAR, INV_NO VARCHAR, VAL_DT DATE, AMT_LC BIGINT
SAMPLE ROWS:
RCPT_NO | INV_NO | VAL_DT | AMT_LC
R2500001 | I2500005 | 2025-10-23 | 48841
R2500002 | I2500012 | 2025-10-26 | 14750
R2500003 | I2500011 | 2025-10-28 | 161431

TABLE CUST
COLUMNS: CUST_ID VARCHAR, NM VARCHAR, SEG VARCHAR, RGN VARCHAR
SAMPLE ROWS:
CUST_ID | NM | SEG | RGN
C001 | Falcon Contracting | ENT | STH
C002 | Al Waha Logistics | ENT | STH
C003 | Red Sea Electronics | SMB | EST
```

The context text (3,293 characters) is printed in full by `python -m app.workbook`.

## How "no word from the context sheets" is checked

`test_schema_text_contains_no_word_from_the_context_sheets`, with the helper `leaked_words()` in `tests\test_workbook.py`:

1. A **word** is a run of 2 or more letters A to Z, compared in lower case.
2. **Data vocabulary**: words that must be allowed in both texts, because they are what the context explains:
   - words in table and column names (`INV_HDR` gives `inv` and `hdr`);
   - DuckDB type names;
   - the four fixed layout labels `TABLE`, `COLUMNS`, `SAMPLE`, `ROWS`;
   - every word written in any cell of any data sheet (codes such as `PD` or `RT`, customer names).
3. **Context vocabulary** = the words of the context text minus the data vocabulary. Currently over 100 words, for example revenue, net, credit, cash, riyals, fiscal, quarter, paid, returned, enterprise, government.
4. **Leak** = any word of the schema text that is in the context vocabulary. The test requires none.

The check is backed by three more tests:

- `test_schema_text_uses_only_identifiers_types_labels_and_cell_values`: every word in the schema text is in the data vocabulary.
- `test_schema_text_has_no_explanatory_word[...]`: 28 named words are absent from the schema text.
- `test_leak_check_catches_a_planted_leak[...]`: adding "-- STS: payment status", "AMT_LC (SAR)", "Revenue" or "net of credit notes" to the schema text makes the check fail, so it is not vacuous.

## Exact commands

From `live-demo\`:

```powershell
# Rebuild the workbook (prints size, SHA-256, row counts and the three sums)
.\.venv\Scripts\python.exe data\make_demo_data.py

# Show what the loader returns: tables, context sheets, schema text, context text
.\.venv\Scripts\python.exe -m app.workbook
.\.venv\Scripts\python.exe -m app.workbook path\to\other.xlsx

# All tests (step 0 and step 1)
.\.venv\Scripts\python.exe -m pytest tests -v -p no:cacheprovider

# Baseline of the parent folder
powershell -NoProfile -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify
```

## Test output (verbatim)

```text
PS> .\.venv\Scripts\python.exe -m pytest tests -v -p no:cacheprovider
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo\.venv\Scripts\python.exe
rootdir: D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo
plugins: anyio-4.16.0
collecting ... collected 65 items

tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.1:11434] PASSED [  1%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://localhost:11434] PASSED [  3%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://[::1]:11434] PASSED [  4%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.2:11434] PASSED [  6%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://10.0.0.5:11434] PASSED [  7%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://192.168.1.20:11434] PASSED [  9%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[https://ollama.com] PASSED [ 10%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://127.0.0.1.example.com:11434] PASSED [ 12%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://0.0.0.0:11434] PASSED [ 13%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://:11434] PASSED [ 15%]
tests/test_local_client.py::test_inherited_socks_proxy_is_ignored PASSED [ 16%]
tests/test_local_client.py::test_missing_cache_counter_gives_unknown_prompt_speed PASSED [ 18%]
tests/test_local_client.py::test_inherited_proxy_would_break_a_default_client PASSED [ 20%]
tests/test_workbook.py::test_last_quarter_invoices_exactly_10m PASSED    [ 21%]
tests/test_workbook.py::test_last_quarter_credit_notes_exactly_800k PASSED [ 23%]
tests/test_workbook.py::test_last_quarter_receipts_exactly_7_6m PASSED   [ 24%]
tests/test_workbook.py::test_net_invoiced_sales_is_9_2m PASSED           [ 26%]
tests/test_workbook.py::test_amounts_are_whole_riyals_and_dates_are_dates PASSED [ 27%]
tests/test_workbook.py::test_about_400_invoices_over_four_quarters PASSED [ 29%]
tests/test_workbook.py::test_nothing_dated_after_demo_date PASSED        [ 30%]
tests/test_workbook.py::test_keys_link_up PASSED                         [ 32%]
tests/test_workbook.py::test_credit_notes_and_receipts_never_exceed_invoices PASSED [ 33%]
tests/test_workbook.py::test_status_matches_payments PASSED              [ 35%]
tests/test_workbook.py::test_last_quarter_has_credit_notes_against_earlier_invoices PASSED [ 36%]
tests/test_workbook.py::test_no_ctx_sheet_becomes_a_table PASSED         [ 38%]
tests/test_workbook.py::test_context_text_holds_every_ctx_sheet PASSED   [ 40%]
tests/test_workbook.py::test_schema_text_contains_no_word_from_the_context_sheets PASSED [ 41%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[-- STS: payment status] PASSED [ 43%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[AMT_LC (SAR)] PASSED [ 44%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[Revenue] PASSED [ 46%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[net of credit notes] PASSED [ 47%]
tests/test_workbook.py::test_schema_text_uses_only_identifiers_types_labels_and_cell_values PASSED [ 49%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[revenue] PASSED [ 50%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[net] PASSED [ 52%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[sales] PASSED [ 53%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[credit] PASSED [ 55%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[cash] PASSED [ 56%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[riyal] PASSED [ 58%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[riyals] PASSED [ 60%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[sar] PASSED [ 61%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[quarter] PASSED [ 63%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[fiscal] PASSED [ 64%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[vat] PASSED [ 66%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[paid] PASSED [ 67%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[open] PASSED [ 69%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[returned] PASSED [ 70%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[price] PASSED [ 72%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[damaged] PASSED [ 73%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[enterprise] PASSED [ 75%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[government] PASSED [ 76%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[central] PASSED [ 78%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[invoice] PASSED [ 80%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[receipt] PASSED [ 81%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[customer] PASSED [ 83%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[amount] PASSED [ 84%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[status] PASSED [ 86%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[reason] PASSED [ 87%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[segment] PASSED [ 89%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[region] PASSED [ 90%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[currency] PASSED [ 92%]
tests/test_workbook.py::test_sample_rows_are_the_first_rows_as_stored PASSED [ 93%]
tests/test_workbook.py::test_generator_is_byte_identical_and_matches_the_shipped_workbook PASSED [ 95%]
tests/test_workbook.py::test_loader_works_with_different_sheet_names PASSED [ 96%]
tests/test_workbook.py::test_loader_has_no_hard_coded_sheet_names PASSED [ 98%]
tests/test_workbook.py::test_duckdb_is_locked_down PASSED                [100%]

============================= 65 passed in 5.38s ==============================
```

Generator, twice (the second run writes to a scratch file):

```text
PS> .\.venv\Scripts\python.exe data\make_demo_data.py
wrote D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo\data\demo_data.xlsx (36,460 bytes) sha256=eb88413df4a1d8ea0369b51f886d852bd30cabd027d567f3eae54af37ea31fbf
rows: {'INV_HDR': 400, 'CN_HDR': 74, 'RCPT': 385, 'CUST': 40, 'ctx_glossary': 7, 'ctx_columns': 18, 'ctx_rules': 5}
last quarter (2026-07-01 to 2026-09-30): invoices 10,000,000  credit notes 800,000  receipts 7,600,000
PS> .\.venv\Scripts\python.exe data\make_demo_data.py --out C:\Users\MuhammedSoudi\AppData\Local\Temp\claude\s\248391862470\scratchpad\demo2.xlsx
wrote C:\Users\MuhammedSoudi\AppData\Local\Temp\claude\s\248391862470\scratchpad\demo2.xlsx (36,460 bytes) sha256=eb88413df4a1d8ea0369b51f886d852bd30cabd027d567f3eae54af37ea31fbf
rows: {'INV_HDR': 400, 'CN_HDR': 74, 'RCPT': 385, 'CUST': 40, 'ctx_glossary': 7, 'ctx_columns': 18, 'ctx_rules': 5}
last quarter (2026-07-01 to 2026-09-30): invoices 10,000,000  credit notes 800,000  receipts 7,600,000
```

Baseline:

```text
PS> powershell -NoProfile -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify
Baseline content files: 21   Current content files: 21
MATCH: every content file in the parent folder has the same size and SHA-256 as in baseline.txt
```

## Notes for later steps

- The generator's first draft failed its own guard ("credit note larger than half its invoice"). I fixed it by drawing Q3 credit notes only from invoices of at least SAR 110,000. The guard stays.
- The schema text is 1,048 characters and the context text 3,293. The Tab 2 prompt will be roughly 1,000 tokens longer than Tab 1's, before tool results. Step 2 should set `num_ctx` above Ollama's default of 4,096, the same for both tabs, and put the shared part of the prompt first so the cache helps both tabs.
- `make_demo_data.py` uses only the packages already pinned (openpyxl). No new dependencies.

## Codex write access (observation only; no permissions changed)

I created `live-demo\audit\codex\` as a plain folder. What I found about the denied writes:

- **Windows ACLs allow writes.** `live-demo\audit` inherits `NT AUTHORITY\Authenticated Users: Modify` (plus Administrators and SYSTEM: FullControl). The owner is `AzureAD\MuhammedSoudi`. The folder carries no read-only or other special attributes.
- **Controlled Folder Access is in audit mode** (`EnableControlledFolderAccess = 2`). It logs but does not block. The Defender Operational log shows no recent block or audit events (IDs 1123, 1124, 1127, 1128).
- **Conclusion:** the denials most likely come from Codex's own sandbox. Codex limits writes to the folders it was given as its workspace or writable roots, and its review blocked out-of-scope actions in both audits. A new folder inside `live-demo\` helps only if Codex is started with `live-demo\` (or `live-demo\audit\codex\`) as its workspace or a writable root. If Codex is started that way, it can write `audit\step-N-audit.md` directly. I cannot see Codex's settings from here.

## Fixes (after audit 1: FAIL)

Codex's report was copied unchanged from `C:\Users\MuhammedSoudi\AppData\Local\Temp\RC-live-demo-audits\step-1-audit.md` to `audit\step-1-audit.md` (now `audit\archive\step-1-audit.md`) (same SHA-256).

### Decisions on the findings

| # | Severity | Finding | Decision | Reason |
| --- | --- | --- | --- | --- |
| 1 | High | The loader changed stored values: text `0007` became `7`, text `NA` became NULL | **ACCEPT** | Correct. `pandas.read_excel` applies NA-string and type inference. On a replacement workbook that would change joins, filters and answers silently |
| 2 | Medium | A declared column with no values was dropped; a sheet with headers and no rows was skipped | **ACCEPT** | Correct. PLAN.md says every non-`ctx_` sheet is data, so its declared columns must exist |
| 3 | Medium | The leak test allowed words from any data cell, so a definition planted in an unsampled cell made the same definition acceptable in the schema text | **ACCEPT** | Correct. The exception was wider than needed. Only words that are actually shown may be allowed |

### Changes

**`app\workbook.py` (loader rewritten around openpyxl)**

- **Values exactly as stored.** Cells are read with `openpyxl` (`read_only=True, data_only=True`), so pandas no longer reads the file. Text stays text: `0007`, `NA`, `N/A`, `NULL`, `None`, `#N/A` and `" 12 "` are kept as written. Numbers, dates and booleans keep their Excel types. Only a truly empty cell becomes NULL.
- **Explicit column types** from the stored values (documented in the module docstring):
  - all booleans: `BOOLEAN`
  - whole numbers: `BIGINT`
  - other numbers: `DOUBLE`
  - dates at midnight: `DATE`
  - dates with a time: `TIMESTAMP`
  - no values: `VARCHAR`
  - text or a mix: `VARCHAR`, with non-text cells written as they render
- **Tables are created with those types**, then filled from an all-object pandas frame of the already-typed values. That frame does no pandas inference. It only hands the values to DuckDB, which made loading about 6 times faster than `executemany` (0.11 s against 0.67 s). The fidelity tests below prove that no value changes.
- **Every non-blank header is a column**, even with no values (`VARCHAR`, all NULL). A sheet with a header and no rows becomes an empty table with its columns.
- **Explicit edge cases:**
  - A sheet with no cells at all is skipped and reported in the new `skipped_sheets`.
  - A blank header above values raises `ValueError` naming the sheet and column, and so does a repeated header. The loader refuses to guess.
  - Fully empty rows are ignored, as are unnamed columns with no values.
- **Context sheets** are read the same way, so their text is also kept exactly.
- **The shipped workbook's schema text is unchanged**, character for character (checked by an exact test).

**`tests\test_workbook.py` (78 tests in the suite, up from 65)**

- **Finding 3, leak checks tightened:**
  - **Word check:** the allowed words are now only table and column names, type names, the four layout labels, and words in the cells actually shown, meaning the first 3 rows of each data sheet. Words that occur only in unshown rows are no longer allowed.
  - **New phrase check:** no run of 3 consecutive words from the context text may appear in the schema text, whatever the words are.
  - **New exact check:** the whole schema text must equal one built independently in the test. That version uses the expected coded headers and types written out by hand, and the first 3 rows read straight from the file with openpyxl.
  - **New code check:** the shipped code columns hold only the raw codes (STS {PD, PT, OP}, RSN_CD {RT, PA, DM, QD}, SEG {ENT, SMB, GOV}, RGN {CEN, WST, EST, NTH, STH}).
  - **Codex's own injection is now a regression test.** `WST = Western` goes into CUST row 30, outside the sample, and `(WST = Western)` into the `COLUMNS` line. The word check flags `western`, and the exact check also fails. The 4 earlier planted-leak tests remain.
- **Finding 1, fidelity tests** on a replacement workbook with sheets `Stock Ledger`, `Schema Only` and `Mixed`:
  - Text IDs and markers come back unchanged from DuckDB: `0007`, `0042`, `NA`, `N/A`, `NULL`, `None`, `null`, `nan`, `#N/A`, `TRUE`, `" 12 "`, `1e3`. Only the blank cell is NULL.
  - The rendered sample rows equal the stored cells.
  - Types come out as BIGINT, DOUBLE, DATE, TIMESTAMP and BOOLEAN where expected, and the sums are right.
  - A mixed column becomes VARCHAR and keeps `0007`.
  - DuckDB's catalog matches the reported columns.
- **Finding 2:**
  - Column `OPT` with no values is kept (VARCHAR, 0 non-null of 13 rows).
  - `Schema Only` becomes a 0-row table with `SKU` and `QTY` in DuckDB's catalog.
  - A sheet with no cells is skipped and reported.
  - A blank header above values, or a repeated header, raises an error.

No other file changed. `requirements.txt` is unchanged, since pandas, openpyxl and duckdb were already pinned.

### Rerun (verbatim)

Generator: the shipped workbook is still byte-identical and the sums are unchanged.

```text
PS> .\.venv\Scripts\python.exe data\make_demo_data.py
wrote D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo\data\demo_data.xlsx (36,460 bytes) sha256=eb88413df4a1d8ea0369b51f886d852bd30cabd027d567f3eae54af37ea31fbf
rows: {'INV_HDR': 400, 'CN_HDR': 74, 'RCPT': 385, 'CUST': 40, 'ctx_glossary': 7, 'ctx_columns': 18, 'ctx_rules': 5}
last quarter (2026-07-01 to 2026-09-30): invoices 10,000,000  credit notes 800,000  receipts 7,600,000
PS> (Get-FileHash data\demo_data.xlsx).Hash
EB88413DF4A1D8EA0369B51F886D852BD30CABD027D567F3EAE54AF37EA31FBF
```

The schema text from the new loader is identical to the one under "Schema text exactly as Tab 1 receives it" above (`test_whole_schema_text_equals_the_independently_built_one` checks every character).

Loader time, imports excluded: 0.11 s. Before this fix it was about 0.7 s, mostly `executemany`.

Full test suite:

```text
PS> .\.venv\Scripts\python.exe -m pytest tests -v -p no:cacheprovider
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo\.venv\Scripts\python.exe
rootdir: D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo
plugins: anyio-4.16.0
collecting ... collected 78 items

tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.1:11434] PASSED [  1%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://localhost:11434] PASSED [  2%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://[::1]:11434] PASSED [  3%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.2:11434] PASSED [  5%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://10.0.0.5:11434] PASSED [  6%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://192.168.1.20:11434] PASSED [  7%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[https://ollama.com] PASSED [  8%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://127.0.0.1.example.com:11434] PASSED [ 10%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://0.0.0.0:11434] PASSED [ 11%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://:11434] PASSED [ 12%]
tests/test_local_client.py::test_inherited_socks_proxy_is_ignored PASSED [ 14%]
tests/test_local_client.py::test_missing_cache_counter_gives_unknown_prompt_speed PASSED [ 15%]
tests/test_local_client.py::test_inherited_proxy_would_break_a_default_client PASSED [ 16%]
tests/test_workbook.py::test_last_quarter_invoices_exactly_10m PASSED    [ 17%]
tests/test_workbook.py::test_last_quarter_credit_notes_exactly_800k PASSED [ 19%]
tests/test_workbook.py::test_last_quarter_receipts_exactly_7_6m PASSED   [ 20%]
tests/test_workbook.py::test_net_invoiced_sales_is_9_2m PASSED           [ 21%]
tests/test_workbook.py::test_amounts_are_whole_riyals_and_dates_are_dates PASSED [ 23%]
tests/test_workbook.py::test_about_400_invoices_over_four_quarters PASSED [ 24%]
tests/test_workbook.py::test_nothing_dated_after_demo_date PASSED        [ 25%]
tests/test_workbook.py::test_keys_link_up PASSED                         [ 26%]
tests/test_workbook.py::test_credit_notes_and_receipts_never_exceed_invoices PASSED [ 28%]
tests/test_workbook.py::test_status_matches_payments PASSED              [ 29%]
tests/test_workbook.py::test_last_quarter_has_credit_notes_against_earlier_invoices PASSED [ 30%]
tests/test_workbook.py::test_no_ctx_sheet_becomes_a_table PASSED         [ 32%]
tests/test_workbook.py::test_context_text_holds_every_ctx_sheet PASSED   [ 33%]
tests/test_workbook.py::test_schema_text_contains_no_word_from_the_context_sheets PASSED [ 34%]
tests/test_workbook.py::test_schema_text_contains_no_phrase_from_the_context_sheets PASSED [ 35%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[-- STS: payment status] PASSED [ 37%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[AMT_LC (SAR)] PASSED [ 38%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[Revenue] PASSED [ 39%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[net of credit notes] PASSED [ 41%]
tests/test_workbook.py::test_schema_text_uses_only_identifiers_types_labels_and_shown_cells PASSED [ 42%]
tests/test_workbook.py::test_whole_schema_text_equals_the_independently_built_one PASSED [ 43%]
tests/test_workbook.py::test_shipped_codes_are_raw_codes PASSED          [ 44%]
tests/test_workbook.py::test_codex_injection_is_caught PASSED            [ 46%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[revenue] PASSED [ 47%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[net] PASSED [ 48%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[sales] PASSED [ 50%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[credit] PASSED [ 51%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[cash] PASSED [ 52%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[riyal] PASSED [ 53%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[riyals] PASSED [ 55%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[sar] PASSED [ 56%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[quarter] PASSED [ 57%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[fiscal] PASSED [ 58%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[vat] PASSED [ 60%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[paid] PASSED [ 61%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[open] PASSED [ 62%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[returned] PASSED [ 64%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[price] PASSED [ 65%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[damaged] PASSED [ 66%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[enterprise] PASSED [ 67%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[government] PASSED [ 69%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[central] PASSED [ 70%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[invoice] PASSED [ 71%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[receipt] PASSED [ 73%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[customer] PASSED [ 74%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[amount] PASSED [ 75%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[status] PASSED [ 76%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[reason] PASSED [ 78%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[segment] PASSED [ 79%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[region] PASSED [ 80%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[currency] PASSED [ 82%]
tests/test_workbook.py::test_sample_rows_are_the_first_rows_as_stored PASSED [ 83%]
tests/test_workbook.py::test_generator_is_byte_identical_and_matches_the_shipped_workbook PASSED [ 84%]
tests/test_workbook.py::test_loader_works_with_different_sheet_names PASSED [ 85%]
tests/test_workbook.py::test_text_cells_stay_text_exactly PASSED         [ 87%]
tests/test_workbook.py::test_numbers_dates_and_booleans_keep_their_types PASSED [ 88%]
tests/test_workbook.py::test_sample_rows_render_the_stored_cells PASSED  [ 89%]
tests/test_workbook.py::test_column_without_values_is_kept PASSED        [ 91%]
tests/test_workbook.py::test_header_only_sheet_becomes_an_empty_table PASSED [ 92%]
tests/test_workbook.py::test_mixed_column_becomes_text_without_losing_leading_zeros PASSED [ 93%]
tests/test_workbook.py::test_catalog_matches_reported_columns PASSED     [ 94%]
tests/test_workbook.py::test_blank_header_above_values_is_refused PASSED [ 96%]
tests/test_workbook.py::test_repeated_header_is_refused PASSED           [ 97%]
tests/test_workbook.py::test_loader_has_no_hard_coded_sheet_names PASSED [ 98%]
tests/test_workbook.py::test_duckdb_is_locked_down PASSED                [100%]

============================= 78 passed in 10.71s =============================
```

Baseline:

```text
PS> powershell -NoProfile -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify
Baseline content files: 21   Current content files: 21
MATCH: every content file in the parent folder has the same size and SHA-256 as in baseline.txt
```


## Fixes (re-audit 1)

Codex re-audit report (copied unchanged): `audit\archive\step-1-reaudit.md`. Copy checked: same SHA-256 as the original in `RC-live-demo-audits\`.

| # | Finding | Decision | Reason |
|---|---------|----------|--------|
| a | High: a blank row 1 makes the first data row the header and drops it silently | ACCEPT | Silent data loss. The loader now reads physical rows from row 1. If row 1 is blank and the sheet holds data, it refuses and says so. A partly blank header above values is refused too. Duplicate headers are compared without case (`Qty`/`QTY`), because SQL treats them as one column. |
| b | Medium: a stored empty string and a formula with no saved result both become NULL | ACCEPT | Both hide what the workbook holds. A stored `''` now stays `''` (not NULL) in the table and in the sample. A formula with no cached result is refused, naming the cell (e.g. `B2`) and saying to open and save the file in Excel. The loader reads the formulas with a second openpyxl load (`data_only=False`). A formula that has a saved result keeps it. |
| c | Low: trailing spaces cut from the last cell of the sample | ACCEPT | The cause was a whole-text `strip()`. Now only trailing empty lines are removed. Sample text values are also written SQL-style in quotes (`'stays '`), so spaces at either end are visible and '' differs from NULL. |

Not acted on: the report's request to commit and push each step to GitHub. The coordinator said to leave that for now. Git is not installed on this laptop, and `live-demo\` is not a repository.

### Changes

- `app\workbook.py`:
  - `read_sheet` checks row 1, missing headers, duplicate headers (case-insensitive) and uncached formulas.
  - It keeps `''` and drops only rows where every cell is empty.
  - `sql_literal()` quotes sample text.
  - `_join_blocks` no longer strips.
- `tests\test_workbook.py`: 8 new tests (86 in all).
  - blank row 1 is refused;
  - a partly blank header is refused;
  - a repeated header is refused, including case-only repeats (3 cases);
  - `''` stays separate from NULL;
  - a formula with a saved result keeps it;
  - a formula with no saved result is refused and names its cell;
  - trailing spaces are kept.
- The workbook generator is unchanged. The data is unchanged.

### Shipped schema text: before / after

The only change is that sample-row text values are now quoted. Identifiers, types, row counts, dates and numbers are unchanged. The leak tests and the exact comparison against the independently built schema text still pass. load_workbook takes 0.18 s.

```diff
@@ -5,3 +5,3 @@
-I2500001 | C016 | 2025-10-02 | 148878 | PD
-I2500002 | C034 | 2025-10-03 | 94843 | PD
-I2500003 | C010 | 2025-10-03 | 126709 | PD
+'I2500001' | 'C016' | 2025-10-02 | 148878 | 'PD'
+'I2500002' | 'C034' | 2025-10-03 | 94843 | 'PD'
+'I2500003' | 'C010' | 2025-10-03 | 126709 | 'PD'
@@ -13,3 +13,3 @@
-CN250001 | I2500009 | 2025-10-21 | 29904 | DM
-CN250002 | I2500019 | 2025-10-29 | 37423 | PA
-CN250003 | I2500014 | 2025-11-07 | 37079 | PA
+'CN250001' | 'I2500009' | 2025-10-21 | 29904 | 'DM'
+'CN250002' | 'I2500019' | 2025-10-29 | 37423 | 'PA'
+'CN250003' | 'I2500014' | 2025-11-07 | 37079 | 'PA'
@@ -21,3 +21,3 @@
-R2500001 | I2500005 | 2025-10-23 | 48841
-R2500002 | I2500012 | 2025-10-26 | 14750
-R2500003 | I2500011 | 2025-10-28 | 161431
+'R2500001' | 'I2500005' | 2025-10-23 | 48841
+'R2500002' | 'I2500012' | 2025-10-26 | 14750
+'R2500003' | 'I2500011' | 2025-10-28 | 161431
@@ -29,3 +29,3 @@
-C001 | Falcon Contracting | ENT | STH
-C002 | Al Waha Logistics | ENT | STH
-C003 | Red Sea Electronics | SMB | EST
+'C001' | 'Falcon Contracting' | 'ENT' | 'STH'
+'C002' | 'Al Waha Logistics' | 'ENT' | 'STH'
+'C003' | 'Red Sea Electronics' | 'SMB' | 'EST'
```

### Checks after the fixes

Workbook regenerated. It is byte-identical, and the sums are unchanged:

```text
PS> .\.venv\Scripts\python.exe data\make_demo_data.py
wrote ...\live-demo\data\demo_data.xlsx (36,460 bytes) sha256=eb88413df4a1d8ea0369b51f886d852bd30cabd027d567f3eae54af37ea31fbf
rows: {'INV_HDR': 400, 'CN_HDR': 74, 'RCPT': 385, 'CUST': 40, 'ctx_glossary': 7, 'ctx_columns': 18, 'ctx_rules': 5}
last quarter (2026-07-01 to 2026-09-30): invoices 10,000,000  credit notes 800,000  receipts 7,600,000
```

Full suite (`.\.venv\Scripts\python.exe -m pytest tests -v -p no:cacheprovider`):

```text
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.1:11434] PASSED [  1%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://localhost:11434] PASSED [  2%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://[::1]:11434] PASSED [  3%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.2:11434] PASSED [  4%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://10.0.0.5:11434] PASSED [  5%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://192.168.1.20:11434] PASSED [  6%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[https://ollama.com] PASSED [  8%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://127.0.0.1.example.com:11434] PASSED [  9%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://0.0.0.0:11434] PASSED [ 10%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://:11434] PASSED [ 11%]
tests/test_local_client.py::test_inherited_socks_proxy_is_ignored PASSED [ 12%]
tests/test_local_client.py::test_missing_cache_counter_gives_unknown_prompt_speed PASSED [ 13%]
tests/test_local_client.py::test_inherited_proxy_would_break_a_default_client PASSED [ 15%]
tests/test_workbook.py::test_last_quarter_invoices_exactly_10m PASSED    [ 16%]
tests/test_workbook.py::test_last_quarter_credit_notes_exactly_800k PASSED [ 17%]
tests/test_workbook.py::test_last_quarter_receipts_exactly_7_6m PASSED   [ 18%]
tests/test_workbook.py::test_net_invoiced_sales_is_9_2m PASSED           [ 19%]
tests/test_workbook.py::test_amounts_are_whole_riyals_and_dates_are_dates PASSED [ 20%]
tests/test_workbook.py::test_about_400_invoices_over_four_quarters PASSED [ 22%]
tests/test_workbook.py::test_nothing_dated_after_demo_date PASSED        [ 23%]
tests/test_workbook.py::test_keys_link_up PASSED                         [ 24%]
tests/test_workbook.py::test_credit_notes_and_receipts_never_exceed_invoices PASSED [ 25%]
tests/test_workbook.py::test_status_matches_payments PASSED              [ 26%]
tests/test_workbook.py::test_last_quarter_has_credit_notes_against_earlier_invoices PASSED [ 27%]
tests/test_workbook.py::test_no_ctx_sheet_becomes_a_table PASSED         [ 29%]
tests/test_workbook.py::test_context_text_holds_every_ctx_sheet PASSED   [ 30%]
tests/test_workbook.py::test_schema_text_contains_no_word_from_the_context_sheets PASSED [ 31%]
tests/test_workbook.py::test_schema_text_contains_no_phrase_from_the_context_sheets PASSED [ 32%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[-- STS: payment status] PASSED [ 33%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[AMT_LC (SAR)] PASSED [ 34%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[Revenue] PASSED [ 36%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[net of credit notes] PASSED [ 37%]
tests/test_workbook.py::test_schema_text_uses_only_identifiers_types_labels_and_shown_cells PASSED [ 38%]
tests/test_workbook.py::test_whole_schema_text_equals_the_independently_built_one PASSED [ 39%]
tests/test_workbook.py::test_shipped_codes_are_raw_codes PASSED          [ 40%]
tests/test_workbook.py::test_codex_injection_is_caught PASSED            [ 41%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[revenue] PASSED [ 43%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[net] PASSED [ 44%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[sales] PASSED [ 45%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[credit] PASSED [ 46%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[cash] PASSED [ 47%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[riyal] PASSED [ 48%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[riyals] PASSED [ 50%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[sar] PASSED [ 51%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[quarter] PASSED [ 52%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[fiscal] PASSED [ 53%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[vat] PASSED [ 54%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[paid] PASSED [ 55%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[open] PASSED [ 56%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[returned] PASSED [ 58%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[price] PASSED [ 59%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[damaged] PASSED [ 60%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[enterprise] PASSED [ 61%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[government] PASSED [ 62%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[central] PASSED [ 63%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[invoice] PASSED [ 65%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[receipt] PASSED [ 66%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[customer] PASSED [ 67%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[amount] PASSED [ 68%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[status] PASSED [ 69%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[reason] PASSED [ 70%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[segment] PASSED [ 72%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[region] PASSED [ 73%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[currency] PASSED [ 74%]
tests/test_workbook.py::test_sample_rows_are_the_first_rows_as_stored PASSED [ 75%]
tests/test_workbook.py::test_generator_is_byte_identical_and_matches_the_shipped_workbook PASSED [ 76%]
tests/test_workbook.py::test_loader_works_with_different_sheet_names PASSED [ 77%]
tests/test_workbook.py::test_text_cells_stay_text_exactly PASSED         [ 79%]
tests/test_workbook.py::test_numbers_dates_and_booleans_keep_their_types PASSED [ 80%]
tests/test_workbook.py::test_sample_rows_render_the_stored_cells PASSED  [ 81%]
tests/test_workbook.py::test_column_without_values_is_kept PASSED        [ 82%]
tests/test_workbook.py::test_header_only_sheet_becomes_an_empty_table PASSED [ 83%]
tests/test_workbook.py::test_mixed_column_becomes_text_without_losing_leading_zeros PASSED [ 84%]
tests/test_workbook.py::test_catalog_matches_reported_columns PASSED     [ 86%]
tests/test_workbook.py::test_blank_header_above_values_is_refused PASSED [ 87%]
tests/test_workbook.py::test_repeated_header_is_refused_including_case_only[header0] PASSED [ 88%]
tests/test_workbook.py::test_repeated_header_is_refused_including_case_only[header1] PASSED [ 89%]
tests/test_workbook.py::test_repeated_header_is_refused_including_case_only[header2] PASSED [ 90%]
tests/test_workbook.py::test_blank_row_1_above_data_is_refused_not_used_as_header PASSED [ 91%]
tests/test_workbook.py::test_partly_blank_header_above_values_is_refused PASSED [ 93%]
tests/test_workbook.py::test_stored_empty_text_stays_empty_text_not_null PASSED [ 94%]
tests/test_workbook.py::test_formula_with_saved_result_keeps_the_result PASSED [ 95%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_with_its_cell PASSED [ 96%]
tests/test_workbook.py::test_trailing_spaces_in_the_last_cell_of_the_last_table_are_kept PASSED [ 97%]
tests/test_workbook.py::test_loader_has_no_hard_coded_sheet_names PASSED [ 98%]
tests/test_workbook.py::test_duckdb_is_locked_down PASSED                [100%]
============================= 86 passed in 6.02s ==============================
```

Baseline:

```text
PS> powershell -NoProfile -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify
Baseline content files: 21   Current content files: 21
MATCH: every content file in the parent folder has the same size and SHA-256 as in baseline.txt
```

## Fixes (re-audit 2)

Codex second re-audit report (copied unchanged): `audit\archive\step-1-reaudit-2.md`. Copy checked: same SHA-256 as the original (D13C309F…C196).

| # | Finding | Decision | Reason |
|---|---------|----------|--------|
| 1 | Medium: a formula whose saved result is empty text (`t="str"`, `<v/>`) is refused as "no saved result" | ACCEPT | The saved result is a real value, and refusing it rejects a valid workbook. openpyxl returns None both for that cell and for a formula with no result, so the loader now reads the sheet's own XML to tell them apart. |

**How the two cases are told apart.** I did not use "any `<v>` element present means a saved result", because openpyxl itself writes an uncalculated formula as `<c r="B2"><f>1+2</f><v /></c>`: an empty `<v>` with no type. With that rule, every workbook made by openpyxl or pandas with formulas would load its uncalculated formulas silently as `''`. The existing test `test_formula_without_saved_result_is_refused_with_its_cell` caught exactly that.

The rule follows the Open XML cell types (see the Microsoft references in the report):

- **Loads as `''`:** a formula cell with `t="str"` (a text result) and a present but empty `<v>` (`<v/>` or `<v></v>`).
- **Refused, naming the cell:** a formula cell with no `<v>`, or with an empty `<v>` in a number, boolean or untyped cell. An empty `<v>` is not a valid number or boolean.
- **Unchanged:** a formula with a non-empty saved result (text, number, zero) keeps it, as before.

### Changes

- `app\workbook.py`:
  - New `formula_cells_with_saved_empty_text(path, sheet_title)`. It finds the sheet's XML part through `xl/workbook.xml` and its relationships, so it works on any sheet, not just the first. It streams the XML with `iterparse`.
  - `read_sheet` calls it only when a formula cell reads as None, and at most once per sheet. A workbook without such cells, like the shipped one, never parses any XML. `load_workbook` takes 0.17 s, as before.
  - Docstrings updated.
- `tests\test_workbook.py`: `patch_cells` takes a `part` argument. New fixture `formula_cache_workbook`: two sheets, with the formula cells on the second one, `Ledger Only`, column D. 7 new tests (93 in all):
  - `test_formula_with_saved_empty_text_loads_as_empty_text`:
    - `<v/>` and `<v></v>` load as `''`, never NULL, with text `ok`, 12 and 0 beside them;
    - the column is VARCHAR;
    - the sample shows `''`.
  - `test_formula_with_saved_text_or_number_keeps_it`:
    - text, including `' sp '` with its spaces;
    - numbers 4, 6, 8, 10, 0 as BIGINT.
  - `test_formula_without_saved_result_is_refused_naming_its_cell`, 5 cases, each with saved `''` cells D2 and D3 above it on the same sheet. Each fails with `sheet 'Ledger Only' cell D4: formula has no saved result; open the workbook in Excel and save it`. The cases:
    - `t="str"` with no `<v>`;
    - number with no `<v>`;
    - untyped `<v />` (openpyxl's own output);
    - `t="n"` with an empty `<v>`;
    - `t="b"` with an empty `<v>`.
- The workbook generator, the data and the shipped schema text are unchanged. The shipped workbook has no formulas, and the exact schema check passes.

### Checks after the fixes

Workbook regenerated. It is byte-identical, and the sums are unchanged:

```text
PS> .\.venv\Scripts\python.exe data\make_demo_data.py
wrote ...\live-demo\data\demo_data.xlsx (36,460 bytes) sha256=eb88413df4a1d8ea0369b51f886d852bd30cabd027d567f3eae54af37ea31fbf
rows: {'INV_HDR': 400, 'CN_HDR': 74, 'RCPT': 385, 'CUST': 40, 'ctx_glossary': 7, 'ctx_columns': 18, 'ctx_rules': 5}
last quarter (2026-07-01 to 2026-09-30): invoices 10,000,000  credit notes 800,000  receipts 7,600,000
```

Full suite (`.\.venv\Scripts\python.exe -m pytest tests -v -p no:cacheprovider`):

```text
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.1:11434] PASSED [  1%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://localhost:11434] PASSED [  2%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://[::1]:11434] PASSED [  3%]
tests/test_local_client.py::test_loopback_hosts_are_accepted[http://127.0.0.2:11434] PASSED [  4%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://10.0.0.5:11434] PASSED [  5%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://192.168.1.20:11434] PASSED [  6%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[https://ollama.com] PASSED [  7%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://127.0.0.1.example.com:11434] PASSED [  8%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://0.0.0.0:11434] PASSED [  9%]
tests/test_local_client.py::test_non_loopback_hosts_are_refused[http://:11434] PASSED [ 10%]
tests/test_local_client.py::test_inherited_socks_proxy_is_ignored PASSED [ 11%]
tests/test_local_client.py::test_missing_cache_counter_gives_unknown_prompt_speed PASSED [ 12%]
tests/test_local_client.py::test_inherited_proxy_would_break_a_default_client PASSED [ 13%]
tests/test_workbook.py::test_last_quarter_invoices_exactly_10m PASSED    [ 15%]
tests/test_workbook.py::test_last_quarter_credit_notes_exactly_800k PASSED [ 16%]
tests/test_workbook.py::test_last_quarter_receipts_exactly_7_6m PASSED   [ 17%]
tests/test_workbook.py::test_net_invoiced_sales_is_9_2m PASSED           [ 18%]
tests/test_workbook.py::test_amounts_are_whole_riyals_and_dates_are_dates PASSED [ 19%]
tests/test_workbook.py::test_about_400_invoices_over_four_quarters PASSED [ 20%]
tests/test_workbook.py::test_nothing_dated_after_demo_date PASSED        [ 21%]
tests/test_workbook.py::test_keys_link_up PASSED                         [ 22%]
tests/test_workbook.py::test_credit_notes_and_receipts_never_exceed_invoices PASSED [ 23%]
tests/test_workbook.py::test_status_matches_payments PASSED              [ 24%]
tests/test_workbook.py::test_last_quarter_has_credit_notes_against_earlier_invoices PASSED [ 25%]
tests/test_workbook.py::test_no_ctx_sheet_becomes_a_table PASSED         [ 26%]
tests/test_workbook.py::test_context_text_holds_every_ctx_sheet PASSED   [ 27%]
tests/test_workbook.py::test_schema_text_contains_no_word_from_the_context_sheets PASSED [ 29%]
tests/test_workbook.py::test_schema_text_contains_no_phrase_from_the_context_sheets PASSED [ 30%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[-- STS: payment status] PASSED [ 31%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[AMT_LC (SAR)] PASSED [ 32%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[Revenue] PASSED [ 33%]
tests/test_workbook.py::test_leak_check_catches_a_planted_leak[net of credit notes] PASSED [ 34%]
tests/test_workbook.py::test_schema_text_uses_only_identifiers_types_labels_and_shown_cells PASSED [ 35%]
tests/test_workbook.py::test_whole_schema_text_equals_the_independently_built_one PASSED [ 36%]
tests/test_workbook.py::test_shipped_codes_are_raw_codes PASSED          [ 37%]
tests/test_workbook.py::test_codex_injection_is_caught PASSED            [ 38%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[revenue] PASSED [ 39%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[net] PASSED [ 40%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[sales] PASSED [ 41%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[credit] PASSED [ 43%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[cash] PASSED [ 44%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[riyal] PASSED [ 45%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[riyals] PASSED [ 46%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[sar] PASSED [ 47%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[quarter] PASSED [ 48%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[fiscal] PASSED [ 49%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[vat] PASSED [ 50%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[paid] PASSED [ 51%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[open] PASSED [ 52%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[returned] PASSED [ 53%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[price] PASSED [ 54%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[damaged] PASSED [ 55%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[enterprise] PASSED [ 56%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[government] PASSED [ 58%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[central] PASSED [ 59%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[invoice] PASSED [ 60%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[receipt] PASSED [ 61%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[customer] PASSED [ 62%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[amount] PASSED [ 63%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[status] PASSED [ 64%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[reason] PASSED [ 65%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[segment] PASSED [ 66%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[region] PASSED [ 67%]
tests/test_workbook.py::test_schema_text_has_no_explanatory_word[currency] PASSED [ 68%]
tests/test_workbook.py::test_sample_rows_are_the_first_rows_as_stored PASSED [ 69%]
tests/test_workbook.py::test_generator_is_byte_identical_and_matches_the_shipped_workbook PASSED [ 70%]
tests/test_workbook.py::test_loader_works_with_different_sheet_names PASSED [ 72%]
tests/test_workbook.py::test_text_cells_stay_text_exactly PASSED         [ 73%]
tests/test_workbook.py::test_numbers_dates_and_booleans_keep_their_types PASSED [ 74%]
tests/test_workbook.py::test_sample_rows_render_the_stored_cells PASSED  [ 75%]
tests/test_workbook.py::test_column_without_values_is_kept PASSED        [ 76%]
tests/test_workbook.py::test_header_only_sheet_becomes_an_empty_table PASSED [ 77%]
tests/test_workbook.py::test_mixed_column_becomes_text_without_losing_leading_zeros PASSED [ 78%]
tests/test_workbook.py::test_catalog_matches_reported_columns PASSED     [ 79%]
tests/test_workbook.py::test_blank_header_above_values_is_refused PASSED [ 80%]
tests/test_workbook.py::test_repeated_header_is_refused_including_case_only[header0] PASSED [ 81%]
tests/test_workbook.py::test_repeated_header_is_refused_including_case_only[header1] PASSED [ 82%]
tests/test_workbook.py::test_repeated_header_is_refused_including_case_only[header2] PASSED [ 83%]
tests/test_workbook.py::test_blank_row_1_above_data_is_refused_not_used_as_header PASSED [ 84%]
tests/test_workbook.py::test_partly_blank_header_above_values_is_refused PASSED [ 86%]
tests/test_workbook.py::test_stored_empty_text_stays_empty_text_not_null PASSED [ 87%]
tests/test_workbook.py::test_formula_with_saved_result_keeps_the_result PASSED [ 88%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_with_its_cell PASSED [ 89%]
tests/test_workbook.py::test_formula_with_saved_empty_text_loads_as_empty_text PASSED [ 90%]
tests/test_workbook.py::test_formula_with_saved_text_or_number_keeps_it PASSED [ 91%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_naming_its_cell[<c r="D4" t="str"><f>IF(TRUE,"","x")</f></c>] PASSED [ 92%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_naming_its_cell[<c r="D4"><f>B4*6</f></c>] PASSED [ 93%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_naming_its_cell[<c r="D4"><f>B4*6</f><v /></c>] PASSED [ 94%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_naming_its_cell[<c r="D4" t="n"><f>B4*6</f><v></v></c>] PASSED [ 95%]
tests/test_workbook.py::test_formula_without_saved_result_is_refused_naming_its_cell[<c r="D4" t="b"><f>B4&gt;1</f><v/></c>] PASSED [ 96%]
tests/test_workbook.py::test_trailing_spaces_in_the_last_cell_of_the_last_table_are_kept PASSED [ 97%]
tests/test_workbook.py::test_loader_has_no_hard_coded_sheet_names PASSED [ 98%]
tests/test_workbook.py::test_duckdb_is_locked_down PASSED                [100%]
============================= 93 passed in 7.65s ==============================
```

Baseline:

```text
PS> powershell -NoProfile -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify
Baseline content files: 21   Current content files: 21
MATCH: every content file in the parent folder has the same size and SHA-256 as in baseline.txt
```

## Audit result: PASS (re-audit 3)

Codex's third re-audit passed step 1. The report is copied unchanged as `audit\step-1-reaudit-3.md` (same SHA-256 as the original).

- **Audited commit:** https://github.com/muhammedts/ai-context-live-demo/commit/8142777152bfc580f20a0bdc59373342fb20fd43
- **Pass commit:** "Step 1 passed audit". It adds only this note and the report copy; the code is the audited commit unchanged.