FAIL

# Step 1 second re-audit · 13 December 2026

The header, literal empty-text, and whitespace fixes passed. The shipped workbook, financial totals, and Tab 1 context isolation also passed. One formula-cache case remains open. A formula with an explicitly stored empty text result is rejected as though its cached result were missing.

## Findings

| Severity | File and line | Issue | Fix |
| --- | --- | --- | --- |
| Medium | `app/workbook.py:149`, `app/workbook.py:153`, `app/workbook.py:206`, `tests/test_workbook.py:509` | The loader uses the Python value `None` from openpyxl as the only test for a missing cache. In the scratch fixture, `Ledger Only!D3` has a formula `IF(TRUE,"","x")`, the XML cell type `t="str"`, and an explicitly present empty `<v/>` result. The loader raises `sheet 'Ledger Only' cell D3: formula has no saved result` and refuses the whole workbook. Numeric results, zero, and nonempty cached text work. | Preserve an explicitly present empty string cache as `''`, keeping the cell-specific error for formulas whose cache is absent. Use the worksheet cache metadata to distinguish these cases when openpyxl supplies `None`. Add a fixture for an empty string cache beside the missing-cache, numeric-cache and text-cache tests. |

## What I ran and verified

| Check | Independent result |
| --- | --- |
| Row 1 entirely blank or partly blank | Built separate temporary workbooks with a physical blank row 1, a whitespace-only row 1, and named headers around a missing header above a populated cell. Each rejected the load with its sheet and row or column in the error. Source hashes were unchanged. The first record was never accepted as a header. |
| Duplicate headers | Both `REF` / `REF` and `Qty` / `QTY` were rejected with the sheet name and both column positions. |
| Stored empty string and actual blank | In a separate workbook, a literal zero-length text cell came back as `''`, a genuine blank came back as SQL `NULL`, and the literal string `NULL` stayed text. The schema sample displayed `''`, `NULL`, and `'NULL'` distinctly. A record containing only an explicit empty text cell was retained. |
| Formulas | A truly uncached formula failed with its sheet, `D2`, and a recovery instruction. Numeric cached results `12`, `15`, and `0` and a nonempty text result survived. The typed empty text result at `D3` failed, as shown above. I used separate copies for missing cache, nonempty cache, and explicitly empty text cache. |
| Leading and trailing spaces | Verified both in DuckDB and in the actual schema text, including the final field of the final sample line. Also verified preservation of an apostrophe with SQL-style escaping in the sample. |
| Shipped Tab 1 schema diff | Read the archived pre-fix schema in `audit/step-1-build.md`, independently reconstructed it from the shipped workbook, and compared it with the current loader output. All 12 sample lines changed only by the addition of single quotes around text values. Identifiers, types, layout, numeric values and dates matched exactly. The exact schema check and both vocabulary and phrase leak checks passed. |

### Workbook, SQL and baseline

- Ran `.\.venv\Scripts\python.exe -B data\make_demo_data.py --out <scratch-file>` twice. Both 36,460-byte outputs and the shipped workbook matched the previous audit's full SHA-256 `EB88413DF4A1D8EA0369B51F886D852BD30CABD027D567F3EAE54AF37EA31FBF`. The shipped file was read only.
- Independently read the shipped workbook with openpyxl and queried its rows in a separate query-only SQLite ledger, filtering from 1 July inclusive through 1 October exclusive. Invoices by `DOC_DT` were **SAR 10,000,000** across 104 rows. Credit notes by their own `DOC_DT` were **SAR 800,000** across 24 rows. Receipts by `VAL_DT` were **SAR 7,600,000** across 110 rows. Net invoiced sales were **SAR 9,200,000**.
- Ran `.\.venv\Scripts\python.exe -B -m pytest tests -q -p no:cacheprovider --basetemp <scratch-dir>`. **86 passed in 15.44 s**, matching the builder's reported test count.
- Independently matched all 21 event-folder files outside `live-demo` against the baseline by path, size and SHA-256. No current Office lock file was present. `tests/parent_hashes.ps1 -Mode verify` returned `MATCH`. Baseline digest `48ADF10D2B1DE1796ED57F1BDB6B8E49E697822959342F81574D7C9E3DDCBB08` matches prior audits. The copy of `audit/step-1-reaudit.md` also matched the original digest.

### PLAN.md hard rules

- A context-only edit in a scratch copy changed only the context text. All four raw tables and schema text remained identical, and neither the shipped nor the replacement workbook exposed a `ctx_` sheet as a table. The workbook loader uses generic names at runtime and supplies no demo answer or token totals.
- The loader used local files and an in-memory connection. `enable_external_access`, `autoinstall_known_extensions`, and `autoload_known_extensions` were false, and `lock_configuration` was true. The model-facing SQL boundary and fresh conversation checks belong to Step 2. Offline browser behavior and cloud-disabled startup remain Steps 4 and 5 checks.
- GitHub setup was separate from this verdict.

## What I could not verify

- Formula cases were verified from controlled XLSX fixtures and package XML. I did not generate and save the fixture in the Excel desktop application.
- End-to-end model requests, read-only enforcement for model-issued SQL, live token counts, and an offline browser run require later stages.
- The baseline establishes the event folder's state. It does not cover unrelated files or Windows settings elsewhere.

## Format references

- [Microsoft Open XML formula result storage](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.spreadsheet.cellvalue)
- [Microsoft Open XML cell types](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.spreadsheet.cellvalues)

