FAIL

# Step 1 re-audit · 13 December 2026

The shipped workbook and the tightened leak checks passed. The replacement-workbook checks exposed two remaining paths that silently alter data. A wholly blank header row causes the loader to consume the first record, and the loader converts stored empty text and formulas without cached results to SQL `NULL`.

## Findings

| Severity | File and line | Issue | Fix |
| --- | --- | --- | --- |
| High | `app/workbook.py:123`, `app/workbook.py:129`, `app/workbook.py:138`, `tests/test_workbook.py:415` | The loader removes empty rows before identifying row 1 as the header. I left row 1 blank and put `0007, NA` and `0008, N/A` on rows 2 and 3. It created columns `0007` and `NA` and returned only the second record. One missing field in an otherwise populated header and identical duplicate headers are rejected clearly. Case-only duplicates fail later in DuckDB without a sheet name. | Validate the physical first row before dropping empty body rows. Reject an all-blank header on a populated sheet. Compare header names using DuckDB's identifier equivalence and report the sheet and column positions for duplicates. Test all-blank, partial and case-only duplicates separately. |
| Medium | `app/workbook.py:123`, `app/workbook.py:133`, `app/workbook.py:142`, `app/workbook.py:159`, `tests/test_workbook.py:362` | The loader merges distinguishable cells into SQL `NULL`. A stored zero-length text cell read as `''` in openpyxl, a genuine blank read as `None`, and an uncached `=1+2` formula was present in the source. The loader returned `NULL` for all three. An adjacent formula with a stored numeric result imported correctly. A workbook produced by a tool that does not calculate formulas can therefore lose values silently. | Preserve explicit empty text and use the source cell type to distinguish it from a blank. Detect formulas without cached results and report their sheet and cell with instructions to recalculate and save the workbook. Keep using valid cached results. Add tests for each of the three cell cases. |
| Low | `app/workbook.py:215`, `app/workbook.py:216` | The final cleanup strips trailing spaces from the last rendered cell. SQL returned `'stays '` while the last line of the prompt showed `'stays'`. The requested literal code samples rendered correctly. | Remove only the extra formatting newline or build the block separator independently. Add a sample regression with trailing spaces in the final column of the last table. |

## What I ran and verified

| Original finding or requested check | Result |
| --- | --- |
| 1. IDs, markers, numbers, dates and nulls | The independently created workbook kept text IDs `0007` through `0012` and literal codes `NA`, `N/A`, `NULL`, `None`, and `#N/A` in DuckDB. A genuinely empty code cell came back as SQL `NULL`. Separate sampled sheets put every marker into one of the first three rows, and all six expected lines matched character for character. The database catalog reported `BIGINT`, `DOUBLE`, `DATE`, `TIMESTAMP`, and `BOOLEAN` for native values. `#N/A` was explicitly stored as text in the fixture. The extended empty-text, formula and final-cell whitespace cases exposed the findings above. |
| 2. Declared columns, empty tables, bad headers | `OPT` remained a `VARCHAR` column with zero populated cells across six rows. The header-only `Shelf Layout` became a zero-row table with both columns. The wholly unused sheet was skipped and reported. A single missing header and an exact duplicate raised sheet-specific errors. A completely blank first row above data was accepted and lost the first record. A case-only duplicate raised a generic DuckDB catalog error. |
| 3. Original planted definition | Added `WST = Western` to `CUST!B30`. It stayed outside the schema and no longer enlarges the vocabulary exception. After a simulated rendering regression inserted it into the `COLUMNS` line, the word check flagged `western` and the exact comparison failed. |
| 3a. Column header comment | Planted `Sales region: WST = Western` as a comment on `CUST!D1`. The real schema and context remained identical to the shipped output. A simulated render that included the comment failed both word and exact checks. |
| 3b. Three-word sample phrase | Planted `small and medium` from the context in `CUST!B2`. The schema correctly rendered the source cell. The vocabulary exception covered its individual words, and the separate three-word check flagged the phrase. |
| 3c. New unsampled definition | Planted `DM = damaged goods` in `CN_HDR!E31`. It stayed outside the schema. The raw-code assertion rejected the changed cell. The word and phrase checks also rejected a simulated rendering that exposed its definition. |

### Amounts, reproducibility and full suite

I read the shipped workbook directly with openpyxl and used independent SQL against a query-only SQLite ledger. I filtered from 1 July inclusive to 1 October exclusive, using the respective document or value date.

| Measure | Rows | SAR |
| --- | ---: | ---: |
| `INV_HDR` by `DOC_DT` | 104 | 10,000,000 |
| `CN_HDR` by its own `DOC_DT` | 24 | 800,000 |
| `RCPT` by `VAL_DT` | 110 | 7,600,000 |
| Net invoiced sales for July–September 2026 | | **9,200,000** |

Ran `.\.venv\Scripts\python.exe -B data\make_demo_data.py --out <scratch-file>` twice. Both generated files, the shipped workbook and the prior Step 1 audit matched SHA-256 `EB88413DF4A1D8EA0369B51F886D852BD30CABD027D567F3EAE54AF37EA31FBF` at 36,460 bytes. The project workbook stayed in place.

Ran `.\.venv\Scripts\python.exe -B -m pytest tests -q -p no:cacheprovider --basetemp <scratch-dir>`. **78 passed in 11.85 s**, matching the build notes' test count. Also ran independent scratch probes through the actual loader and the test module's leak checks. The shipped schema matched the independent exact rendering and contained no flagged words or phrases.

### PLAN.md hard rules

- Changing only a `ctx_` sheet changed only `context_text`. The four data tables, rows and schema text stayed identical. A mixed-case `CtX_` sheet on the replacement workbook was excluded from DuckDB. The workbook loader has no hard-coded business sheet or column names and emits no answer or token counts.
- The workbook step loaded local files and an in-memory database. I confirmed external access and extension autoload/install are disabled and the connection configuration is locked. The model-facing SELECT-only worker, fresh conversations and request parity are Step 2 checks. Offline browser operation and cloud-disabled startup remain Steps 4 and 5 checks.
- Independently enumerated and rehashed all 21 parent-folder content files. All paths, sizes and SHA-256 hashes matched in both directions, with no Office lock file present. The shipped baseline verifier also returned `MATCH`. Baseline digest `48ADF10D2B1DE1796ED57F1BDB6B8E49E697822959342F81574D7C9E3DDCBB08` matches the prior audit. The copied initial audit also matched its original digest.

## What I could not verify

- No model-facing app or browser was in scope at Step 1. I did not certify live SQL enforcement, full tab parity, conversation resets, live token accounting, or disconnected end-to-end operation.
- The event-folder baseline establishes that folder's scope. There is no whole-machine before-state.

## Handoff to Claude Code

Muhammed asked that each completed step be committed and pushed to GitHub. After a step receives an audit PASS, commit and push its files to the agreed repository and branch. Record the GitHub commit link in the build notes. Include Step 0 if it has not already been pushed. Keep Step 1 open until the remaining findings are resolved and re-audited. If the repository or branch has not been agreed, ask Muhammed for the destination.

