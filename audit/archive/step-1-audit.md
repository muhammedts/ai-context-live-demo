FAIL

# Step 1 audit · 12 December 2026

The shipped workbook reconciles to SAR 9.2M in Q3 net invoiced sales. Both regenerations matched it byte for byte, all 65 tests passed, and I found no context in the shipped Tab 1 schema. Step 1 fails because a replacement workbook that follows the naming rule loses data and a table, and the leak tests accepted an injected code definition.

## Findings

| Severity | File and line | Issue | Fix |
| --- | --- | --- | --- |
| High | `app/workbook.py:98`, `app/workbook.py:115`, `app/workbook.py:125` | Import inference silently changes stored Excel values in both DuckDB and the prompt sample. A replacement sheet held text IDs `0007` and `0042` and the text code `NA`. DuckDB returned IDs `7` and `42` and a SQL `NULL` for `NA`. These changes can alter joins, filters and answers on a replacement workbook. This did not affect the shipped totals. | Preserve cell types and literal text during ingestion, including leading-zero IDs and strings such as `NA`. Distinguish blank cells from literal text markers. Keep native numeric and date cells queryable with appropriate DuckDB types. Add a regression that compares both table contents and rendered samples with the source cells. |
| Medium | `app/workbook.py:58`, `app/workbook.py:112`, `tests/test_workbook.py:223`, `PLAN.md:107` | The loader drops all-null columns and skips a header-only data sheet despite the rule that every non-`ctx_` sheet is data. In the replacement workbook, `OPT` disappeared from `Stock Ledger`, and `Schema Only` with headers `SKU` and `QTY` never became a table. The existing swap test expects a wholly blank sheet to be skipped and does not cover these cases. | Preserve declared columns even if all cells are blank, and create a zero-row table for a sheet with valid headers. Handle worksheets with no headers explicitly and document that behavior. Verify the replacement against DuckDB's actual catalog and column metadata. |
| Medium | `tests/test_workbook.py:145`, `tests/test_workbook.py:169`, `tests/test_workbook.py:183`, `tests/test_workbook.py:196` | The leak test exempts every word in every data cell, including cells outside the three displayed rows. In a scratch copy I put `WST = Western` in a customer cell outside the sample and injected the same code definition into the rendered `COLUMNS` line. Both vocabulary assertions, the sample-row assertion and all 28 fixed-word checks still passed. The real schema contains no such prose. | Build the expected schema from the exact workbook identifiers, types and permitted sample cells and compare the entire rendered text. Add a regression with a definition in an unsampled cell, and enforce the sample workbook's coded headers and raw code values independently. |

## What I ran and verified

### Independent SQL and data consistency

I read the shipped cells directly with openpyxl, staged them in a separate in-memory SQLite database and switched that connection to query-only before running the checks. The calculations use the date field assigned to each measure by the workbook's rules and the half-open interval from July 1 to October 1, 2026. A separate DuckDB check through the real loader returned the same three totals.

| Measure | Date used | Rows | SAR |
| --- | --- | ---: | ---: |
| `INV_HDR` gross invoiced sales | `DOC_DT` | 104 | 10,000,000 |
| `CN_HDR` credit notes | Own `DOC_DT` | 24 | 800,000 |
| `RCPT` cash collected | `VAL_DT` | 110 | 7,600,000 |
| Net invoiced sales | Separate invoice and credit-note document dates | | **9,200,000** |

```sql
WITH ledger AS (
    SELECT 'invoice' AS kind, DOC_DT AS booked, AMT_LC AS amount FROM INV_HDR
    UNION ALL SELECT 'credit', DOC_DT, AMT_LC FROM CN_HDR
    UNION ALL SELECT 'receipt', VAL_DT, AMT_LC FROM RCPT
)
SELECT kind, COUNT(*), SUM(amount)
FROM ledger
WHERE booked >= '2026-07-01' AND booked < '2026-10-01'
GROUP BY kind
ORDER BY kind;
```

A separate signed-document ledger summed Q3 invoices as positive amounts and Q3 credit notes as negative amounts, obtaining 9,200,000. Thirteen Q3 notes totalling SAR 422,432 relate to invoices before July. The rules count those notes by their own dates and include all three invoice payment statuses. Gross invoices and cash collected are different measures. The context contains the calculation and period rules without supplying the answer. Independent checks found no duplicate or missing keys, broken references, documents dated after the demo date, credits or receipts dated before their invoices, cumulative over-credit or overpayment, or inconsistent payment statuses.

### Regeneration, loader and tests

- Ran `.\.venv\Scripts\python.exe -B data\make_demo_data.py --out <scratch-path>` twice in separate processes. Both files were 36,460 bytes and matched the shipped `data/demo_data.xlsx` and the build notes. All three SHA-256 digests were `EB88413DF4A1D8EA0369B51F886D852BD30CABD027D567F3EAE54AF37EA31FBF`. The shipped file was never overwritten.
- Read the workbook package for comment and external-link parts and found neither. Independently reconstructed the shipped Tab 1 schema from the four raw coded data sheets and their first three rows. The emitted text matched exactly, including its headers and values. The sample contains no glosses or code explanations.
- Passed an independently created replacement workbook through `load_workbook`. Its populated sheets `Stock Ledger` and `Metrics` were queryable and returned 42 and 7.75 for their respective sums. Neither `Ctx_Meaning` nor `ctx_handbook` appeared in DuckDB. Their contents appeared only in the context text. The same fixture exposed the data fidelity and header-only cases above.
- Modified only a `ctx_` sheet in a separate scratch copy of the shipped workbook. The loaded table list, rows and schema text remained identical. The added text appeared only in `context_text`. Source and token inspection found no shipped business sheet or column names in executable `app/workbook.py` code. `INV_HDR` at line 15 is a docstring usage example.
- Ran `.\.venv\Scripts\python.exe -B -m pytest tests -q -p no:cacheprovider --basetemp <scratch-path>`. **65 passed** in 7.67 seconds, matching the count in the build notes.

### Hard rules and baseline

- At the workbook layer, both tabs have one shared schema and data source, with the context separately available. The loader does not compute or inject a demo answer or token count. The numeric constants in the generator are sample-data targets. Confirm fresh model conversations, identical model requests apart from context, and token accounting when the Step 2 question loop exists.
- Step 1 uses local files and an in-memory database. Default DuckDB settings showed `enable_external_access=false`, `autoinstall_known_extensions=false`, `autoload_known_extensions=false` and `lock_configuration=true`. The model-facing SELECT-only enforcement and worker boundary belong to Step 2. The disconnected browser run and cloud-disabled startup are later gates.
- Independently enumerated and SHA-256 hashed every content file in the parent event folder outside `live-demo`. All 21 paths, sizes and digests matched `audit/baseline.txt` with no additions or removals. The baseline hash `48ADF10D2B1DE1796ED57F1BDB6B8E49E697822959342F81574D7C9E3DDCBB08` matched Step 0. The baseline's transient PowerPoint lock file was absent during this audit. `tests/parent_hashes.ps1 -Mode verify` also returned `MATCH`.

## What I could not verify

- Live tab behavior, read-only model-issued SQL, fresh conversations, token totals and full offline operation require the later app and browser steps.
- The parent baseline covers the event folder. It cannot establish whether unrelated files or Windows settings elsewhere on the laptop changed.

