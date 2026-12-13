PASS

# Step 1 third re-audit · 13 December 2026

The formula-cache finding is closed. The loader preserves explicitly saved empty text and rejects formulas with missing results, naming the sheet and cell. All Step 1 acceptance checks passed on the audited local commit.

## Findings

| Severity | File and line | Issue | Fix |
| --- | --- | --- | --- |
| None | `app/workbook.py:151`, `app/workbook.py:176`, `app/workbook.py:199` | The previous finding is resolved. The independent fixtures distinguish saved empty text, actual blank cells, and missing formula results. | None required for Step 1. |

## What I ran and verified

### Formula-cache fixtures

I built two-sheet scratch workbooks, inspected their OOXML, and used the live loader and DuckDB to check the resulting cells and schema text. The formula sheet was second in the workbook. I ran the positive cases with both absolute and relative worksheet relationship targets.

| Fixture | Verified outcome |
| --- | --- |
| Text formula with `t="str"` and `<v/>` or `<v></v>` | Both results came back as `''` in DuckDB and appeared as `''` in the schema sample. A separate genuinely empty cell came back as SQL `NULL`. The count was two empty strings and one `NULL`. |
| Nonempty text formulas | `ok` and `  spaced  ` kept their exact characters. The schema sample preserved the leading and trailing spaces within quotes. |
| Numeric and boolean formulas with saved results | Returned 12, 0, 1.5 and -7 in a numeric column. Saved `TRUE` and `FALSE` remained boolean. A numeric zero and a false boolean were preserved as real results. |
| Formula with no `<v>` | Tested text, numeric, boolean and untyped formula cells in separate files. Each load failed with `sheet 'Audit Results' cell B5: formula has no saved result`. |
| Empty `<v>` in a numeric, boolean or untyped formula | All three loads failed with the same sheet-and-cell diagnostic, even though valid empty-text formulas appeared earlier in the same sheet. |

The type-aware rule is correct for these encodings. Open XML assigns separate type markers to strings, numbers and booleans, and `<v>` carries the cached formula result. I independently generated an ordinary uncalculated formula with openpyxl and inspected its package. It wrote an untyped formula with an empty `<v>` element. Using element presence alone would therefore accept that formula as though it had a result. The new check requires both the explicit text type and the empty value element before returning `''`. [Microsoft cell types](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.spreadsheet.cellvalues) · [Microsoft formula result storage](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.spreadsheet.cellvalue)

### Workbook, schema and totals

- Ran `data\make_demo_data.py --out <scratch-file>` twice. Both output files were 36,460 bytes and matched the shipped workbook and prior audit SHA-256 `EB88413DF4A1D8EA0369B51F886D852BD30CABD027D567F3EAE54AF37EA31FBF`.
- Ran the actual previous loader from `8142777^` and the audited loader against the shipped workbook. Their Tab 1 schema text was byte-for-byte identical, with UTF-8 SHA-256 `91C0BB3114E9D1548A1A76C433DA7E955BED8FA600CFE91C13920691AB57ED5B`. The context text and all rows in all four tables were also identical. The exact schema, vocabulary and phrase leak checks all passed.
- Staged cells from the shipped workbook in an independent SQLite ledger and ran the July–September 2026 query in query-only mode. The filter was inclusive of 1 July and exclusive of 1 October. An independent signed invoice and credit-note sum produced the net figure.

| Measure | Date column | Rows | SAR |
| --- | --- | ---: | ---: |
| `INV_HDR` invoices | `DOC_DT` | 104 | 10,000,000 |
| `CN_HDR` credit notes | Own `DOC_DT` | 24 | 800,000 |
| `RCPT` receipts | `VAL_DT` | 110 | 7,600,000 |
| Net invoiced sales | Document dates | | **9,200,000** |

### Tests, commit and workspace checks

- Ran `.\.venv\Scripts\python.exe -B -m pytest tests -q -p no:cacheprovider --basetemp <scratch-dir>`. **93 passed in 12.11 seconds**, matching the build notes' count.
- The audited loader, tests, generator, plan and workbook matched local Git commit `8142777152bfc580f20a0bdc59373342fb20fd43`. Local `HEAD` and the recorded `origin/main` ref point to the same commit. [Referenced GitHub commit](https://github.com/muhammedts/ai-context-live-demo/commit/8142777)
- Rehashed all 21 event-folder content files outside `live-demo`. Every path, size and digest matched. The supplied `tests/parent_hashes.ps1 -Mode verify` also returned `MATCH`. No transient Office lock file was present. The baseline SHA-256 remains `48ADF10D2B1DE1796ED57F1BDB6B8E49E697822959342F81574D7C9E3DDCBB08`. The copied second re-audit report matched its original SHA-256.

### PLAN.md hard rules

- The workbook layer emits data, schema and separate context. It contains no hard-coded answer or token counts. A context-only edit changed only `context_text`; all four raw tables and `schema_text` remained unchanged. The DuckDB catalog contains only the four data sheets.
- Runtime input for this step was local. DuckDB reported external access, extension auto-install and extension autoload disabled, with configuration locked. The model-facing SELECT-only boundary, fresh conversations and parity of live requests remain Step 2 verification items. Browser offline proof remains Step 4 and cloud-off launch proof remains Step 5.
- The build ledger records Ollama and Git for Windows as owner-approved prerequisites outside the project. The parent-folder hash check is independent of that ledger.

## What I could not verify

- GitHub's live commit page was inaccessible from the audit environment. I verified the supplied commit against local Git objects and the recorded `origin/main` reference.
- The baseline covers the parent event folder. It cannot establish the state of unrelated files or Windows settings, and I did not independently verify the historical Git installation approval.
- End-to-end live model runs, full SQL enforcement and disconnected browser operation require later stages.

