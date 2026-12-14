"""Loads the demo workbook into DuckDB and builds the two prompt texts.

Rule (PLAN.md, "Excel workbook"): a sheet whose name starts with ``ctx_`` (any
letter case) is context; every other sheet is data. Nothing here names a
particular sheet or column, so any workbook that follows the rule works without
a code change.

Cells are read exactly as Excel stores them (openpyxl, cached formula values):
text stays text ("0007" stays "0007", "NA" stays "NA", a stored empty string
stays ''), numbers stay numbers, dates stay dates. Only a truly blank cell
becomes NULL. Nothing is guessed.

Data sheets:
- The physical row 1 is the header. Every non-blank header cell becomes a
  column, even when the column has no values (type VARCHAR). Header text is
  used as written.
- A sheet with a header and no rows becomes an empty table with its columns.
- A sheet with no cells at all is skipped and listed in ``skipped_sheets``.
- Errors (ValueError naming the sheet, and the cell or column) instead of a
  guess: row 1 blank while the sheet holds data; a blank header above values;
  two headers that are the same SQL name (SQL names ignore letter case); a
  formula cell with no saved result (open the workbook in Excel and save it).
  A formula whose saved result is empty text (t="str" with an empty <v> in the
  sheet XML) loads as ''.
- Fully blank rows below the header are ignored.

Column type, from the stored cell values (blank cells ignored):
  all booleans -> BOOLEAN; all whole numbers -> BIGINT; numbers -> DOUBLE;
  all dates at midnight -> DATE; dates with a time -> TIMESTAMP;
  no values -> VARCHAR; anything else (text, or a mix) -> VARCHAR, where
  non-text cells are written the way they render in the schema text.

Outputs:
- ``schema_text`` (both tabs): table names, column names, column types and the
  first three rows of each table, exactly as stored. No descriptions. Sample
  text values are quoted SQL-style ('PD'), blank cells are NULL.
- ``context_text``: every ctx_ sheet, printed as a table. Not sent to the model and not used by the
  app: the leak tests compare it with ``schema_text``, and ``python -m app.workbook`` prints it.
- ``semantic_text`` (Tab 2, in place of ``schema_text``; Tarek's decision of 13 December 2026):
  the semantic layer. Every data table with its real columns and types, annotated from the
  context sheets, then the other context sheets as short lists. A context sheet whose header has
  TABLE_NAME and COLUMN_NAME describes columns; one with TABLE_NAME and no COLUMN_NAME describes
  tables. A described column or table that is not in the data is left out, so the text is always
  true to the workbook. No sample rows and no cell values from the data sheets.

Usage:
    from app.workbook import load_workbook
    wb = load_workbook("data/demo_data.xlsx")
    wb.con.sql("SELECT COUNT(*) FROM <table>")
"""
from __future__ import annotations

import datetime as dt
import posixpath
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import openpyxl
import pandas as pd

CTX_PREFIX = "ctx_"
SAMPLE_ROWS = 3

# The only words schema_text adds itself, besides identifiers, type names and
# cell values. They are fixed layout labels, identical in both tabs.
SCHEMA_TEMPLATE_WORDS = ("TABLE", "COLUMNS", "SAMPLE", "ROWS")

DEFAULT_WORKBOOK = Path(__file__).resolve().parents[1] / "data" / "demo_data.xlsx"


@dataclass
class LoadedWorkbook:
    path: Path
    con: duckdb.DuckDBPyConnection
    tables: list[str]
    context_sheets: list[str]
    schema_text: str
    context_text: str
    semantic_text: str = ""
    unmatched_context: list[str] = field(default_factory=list)   # context rows naming no real table/column
    columns: dict[str, list[tuple[str, str]]] = field(default_factory=dict)  # table -> [(column, type)]
    skipped_sheets: list[str] = field(default_factory=list)  # sheets with no cells at all


def is_context_sheet(name: str) -> bool:
    return name.lower().startswith(CTX_PREFIX)


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def render(v) -> str:
    """How a stored cell value is written in the prompt texts."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, dt.datetime):
        return v.date().isoformat() if v.time() == dt.time() else v.isoformat(sep=" ")
    if isinstance(v, (dt.date, dt.time)):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def column_type(values: list) -> str:
    vals = [v for v in values if v is not None]
    if not vals:
        return "VARCHAR"
    if all(isinstance(v, bool) for v in vals):
        return "BOOLEAN"
    if all(isinstance(v, int) and not isinstance(v, bool) for v in vals):
        return "BIGINT"
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
        return "DOUBLE"
    if all(isinstance(v, dt.datetime) for v in vals):
        return "DATE" if all(v.time() == dt.time() for v in vals) else "TIMESTAMP"
    if all(isinstance(v, dt.date) and not isinstance(v, dt.datetime) for v in vals):
        return "DATE"
    return "VARCHAR"


def convert(v, duck_type: str):
    if v is None:
        return None
    if duck_type == "VARCHAR":
        return v if isinstance(v, str) else render(v)
    if duck_type == "DATE" and isinstance(v, dt.datetime):
        return v.date()
    if duck_type == "DOUBLE":
        return float(v)
    return v


def sql_literal(v) -> str:
    """How a value is written in the schema text's sample rows.

    Text is quoted the way SQL writes it ('0007', 'NA', '' for empty text, inner
    quotes doubled), so leading and trailing spaces stay visible and text can
    never be confused with a number or with NULL. A blank cell is NULL.
    Numbers, dates and booleans are written bare.
    """
    if v is None:
        return "NULL"
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    return render(v)


_NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_NS_REL_ATTR = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_NS_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def formula_cells_with_saved_empty_text(path: Path, sheet_title: str) -> set[str]:
    """Cell references of the formula cells on one sheet whose saved result is empty text.

    Read from the sheet's own XML. A formula cell stores its result in a <v>
    element, and its type in the cell's ``t`` attribute. A text result is
    ``t="str"``, so ``t="str"`` with a <v> that is present but empty (``<v/>`` or
    ``<v></v>``, e.g. the result of ``IF(TRUE,"","x")``) is a saved empty text
    result. Everything else that openpyxl reads as None has no saved result:
    no <v> at all, or an empty <v> in a number, boolean or untyped cell, which is
    not a value (openpyxl itself writes uncalculated formulas as ``<v />`` with no
    type). openpyxl returns None for all of these, so only the XML tells them apart.
    """
    with zipfile.ZipFile(path) as z:
        book = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rel_id = next(s.get(_NS_REL_ATTR) for s in book.iter(f"{_NS_MAIN}sheet")
                      if s.get("name") == sheet_title)
        target = next(r.get("Target") for r in rels.iter(f"{_NS_PKG_REL}Relationship")
                      if r.get("Id") == rel_id)
        part = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
        refs = set()
        with z.open(part) as fh:
            for _, el in ET.iterparse(fh):
                if el.tag == f"{_NS_MAIN}c":
                    v = el.find(f"{_NS_MAIN}v")
                    if (el.get("t") == "str" and el.find(f"{_NS_MAIN}f") is not None
                            and v is not None and not v.text):
                        refs.add(el.get("r"))
                    el.clear()
        return refs


def read_sheet(ws, ws_formulas, saved_results=None) -> tuple[list[str], list[list]] | None:
    """Header and rows of one worksheet as stored. None when the sheet has no cells.

    ``ws`` holds cached values (data_only=True); ``ws_formulas`` is the same sheet
    with formulas, used only to tell a blank cell from a formula. For a formula
    cell that openpyxl reads as None, ``saved_results()`` (called at most once,
    and only when such a cell exists) gives the formula cells whose XML stores
    empty text as their result: those load as ''. Any other such formula has no
    saved result and the load is refused, naming the cell.
    """
    title = ws.title
    rows, stored = [], None
    for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=ws.max_column,
                                             values_only=True), start=1):
        row = list(row)
        for c_idx, v in enumerate(row, start=1):
            if v is None and ws_formulas.cell(row=r_idx, column=c_idx).data_type == "f":
                ref = ws_formulas.cell(row=r_idx, column=c_idx).coordinate
                if stored is None:
                    stored = saved_results() if saved_results else set()
                if ref in stored:
                    row[c_idx - 1] = ""  # saved empty result
                    continue
                raise ValueError(f"sheet {title!r} cell {ref}: formula has no saved result; "
                                 "open the workbook in Excel and save it, then load it again")
        rows.append(row)

    def blank(r):
        return all(v is None for v in r)

    if all(blank(r) for r in rows):
        return None
    header_cells, body = rows[0], [r for r in rows[1:] if not blank(r)]
    if all(h is None or render(h).strip() == "" for h in header_cells):
        raise ValueError(f"sheet {title!r}: row 1 is empty but the sheet holds data; "
                         "the column headers must be in row 1")
    header, keep, seen = [], [], {}
    for i, h in enumerate(header_cells):
        name = "" if h is None else render(h)
        if not name.strip():
            if any(r[i] is not None for r in body):
                raise ValueError(f"sheet {title!r}: column {i + 1} has values but no header in row 1")
            continue  # an unused, unnamed column
        key = name.lower()  # SQL identifiers ignore letter case
        if key in seen:
            j, other = seen[key]
            raise ValueError(f"sheet {title!r}: headers {other!r} (column {j + 1}) and {name!r} "
                             f"(column {i + 1}) are the same SQL column name")
        seen[key] = (i, name)
        header.append(name)
        keep.append(i)
    return header, [[r[i] for i in keep] for r in body]


def _pipe_table(header: list[str], rows: list[list], cell=render) -> list[str]:
    return [" | ".join(header)] + [" | ".join(cell(v) for v in r) for r in rows]


def _join_blocks(lines: list[str]) -> str:
    """Join lines; drop only the final block separator (never strip cell text)."""
    while lines and lines[-1] == "":
        lines = lines[:-1]
    return "\n".join(lines) + "\n" if lines else ""


def _key(s) -> str:
    return render(s).strip().lower()


def unmatched_context(ctx: dict[str, tuple[list[str], list[list]]], columns: dict[str, list[tuple[str, str]]]) -> list[str]:
    """Context rows that name a table or column the data does not have (a typo, or a renamed column).
    They are left out of the semantic layer; this lists them so the loader can say so instead of
    dropping them silently. Names match case-insensitively, as in DuckDB."""
    real = {t.lower(): {c.lower() for c, _ in cols} for t, cols in columns.items()}
    out = []
    for name, (header, rows) in ctx.items():
        keys = [_key(h) for h in header]
        if "table_name" not in keys:
            continue
        ti = keys.index("table_name")
        ci = keys.index("column_name") if "column_name" in keys else None
        for r in rows:
            table = render(r[ti]).strip()
            if not table:
                continue
            if table.lower() not in real:
                out.append(f"{name}: table {table} is not a data table")
            elif ci is not None and render(r[ci]).strip() and render(r[ci]).strip().lower() not in real[table.lower()]:
                out.append(f"{name}: column {table}.{render(r[ci]).strip()} is not in the data")
    return out


def build_semantic_text(ctx: dict[str, tuple[list[str], list[list]]], columns: dict[str, list[tuple[str, str]]]) -> str:
    """The semantic layer: the data tables the context sheets document, with their columns (real names
    and types) and meaning, then every other context sheet as a list of "first cell: other cells" lines.
    A table the context sheets do not document is not expanded (when any table is documented): the
    catalog names it (e.g. a "not certified for reporting" rule), as a real semantic layer would."""
    table_doc, column_doc, others = {}, {}, []
    for name, (header, rows) in ctx.items():
        keys = [_key(h) for h in header]
        if "table_name" in keys and "column_name" in keys:
            ti, ci = keys.index("table_name"), keys.index("column_name")
            rest = [i for i in range(len(header)) if i not in (ti, ci)]
            for r in rows:
                column_doc[(_key(r[ti]), _key(r[ci]))] = "; ".join(render(r[i]) for i in rest if render(r[i]).strip())
        elif "table_name" in keys:
            ti = keys.index("table_name")
            for r in rows:
                table_doc[_key(r[ti])] = "; ".join(render(v) for i, v in enumerate(r) if i != ti and render(v).strip())
        else:
            others.append((name, rows))
    lines = []
    for table, cols in columns.items():
        doc = table_doc.get(table.lower())
        if table_doc and doc is None:
            continue   # not documented in the context sheets: named there (e.g. "not certified"), not expanded
        lines.append(f"TABLE {table}" + (f": {doc}" if doc else ""))
        for col, typ in cols:
            doc = column_doc.get((table.lower(), col.lower()))
            lines.append(f"- {col} {typ}" + (f": {doc}" if doc else ""))
    for name, rows in others:
        lines.append("")
        lines.append(name[len(CTX_PREFIX):].replace("_", " ").upper())
        for r in rows:
            cells = [render(v) for v in r if v is not None and render(v).strip()]
            if cells:
                lines.append("- " + (f"{cells[0]}: " + "; ".join(cells[1:]) if len(cells) > 1 else cells[0]))
    return _join_blocks(lines)


def load_workbook(path: str | Path = DEFAULT_WORKBOOK, lock: bool = True) -> LoadedWorkbook:
    """Load the workbook into a fresh in-memory DuckDB.

    With lock=True (default) DuckDB is locked down after loading: no external
    file or network access, no extension install/autoload, configuration locked.
    Step 2 adds the rest of the SQL boundary (statement checks, worker process,
    timeouts, row limits).
    """
    path = Path(path)
    book = openpyxl.load_workbook(path, data_only=True)       # cached values
    book_formulas = openpyxl.load_workbook(path, data_only=False)  # formulas, for the check only
    con = duckdb.connect(":memory:")
    tables, context_sheets, skipped, columns = [], [], [], {}
    schema_lines, context_lines, ctx_sheets = [], [], {}

    try:
        for ws in book.worksheets:  # workbook order
            name = ws.title
            sheet = read_sheet(ws, book_formulas[name],
                               lambda: formula_cells_with_saved_empty_text(path, name))
            if is_context_sheet(name):
                context_sheets.append(name)
                context_lines.append(f"### {name}")
                if sheet:
                    context_lines += _pipe_table(*sheet)
                    ctx_sheets[name] = sheet
                context_lines.append("")
                continue
            if sheet is None:
                skipped.append(name)
                continue
            header, body = sheet
            types = [column_type([r[i] for r in body]) for i in range(len(header))]
            ddl = ", ".join(f"{quote_ident(h)} {t}" for h, t in zip(header, types))
            con.execute(f"CREATE TABLE {quote_ident(name)} ({ddl})")
            if body:
                # Values are already converted to their final Python types; an all-object
                # frame passes them through unchanged (no pandas type or NA inference),
                # and DuckDB casts them into the declared column types.
                frame = pd.DataFrame(
                    {f"c{i}": pd.Series([convert(r[i], t) for r in body], dtype=object)
                     for i, t in enumerate(types)})
                con.register("_rows", frame)
                con.execute(f"INSERT INTO {quote_ident(name)} SELECT * FROM _rows")
                con.unregister("_rows")
            tables.append(name)
            columns[name] = list(zip(header, types))

            sample = con.execute(f"SELECT * FROM {quote_ident(name)} LIMIT {SAMPLE_ROWS}").fetchall()
            schema_lines.append(f"TABLE {name}")
            schema_lines.append("COLUMNS: " + ", ".join(f"{h} {t}" for h, t in zip(header, types)))
            schema_lines.append("SAMPLE ROWS:")
            schema_lines += _pipe_table(header, [list(r) for r in sample], cell=sql_literal)
            schema_lines.append("")
    finally:
        book.close()
        book_formulas.close()

    if lock:
        con.execute("SET enable_external_access = false")
        con.execute("SET autoinstall_known_extensions = false")
        con.execute("SET autoload_known_extensions = false")
        con.execute("SET lock_configuration = true")

    return LoadedWorkbook(
        path=path,
        con=con,
        tables=tables,
        context_sheets=context_sheets,
        schema_text=_join_blocks(schema_lines),
        context_text=_join_blocks(context_lines),
        semantic_text=build_semantic_text(ctx_sheets, columns),
        unmatched_context=unmatched_context(ctx_sheets, columns),
        columns=columns,
        skipped_sheets=skipped,
    )


if __name__ == "__main__":
    import sys

    wb = load_workbook(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_WORKBOOK)
    print("=== tables:", wb.tables)
    print("=== context sheets:", wb.context_sheets)
    if wb.skipped_sheets:
        print("=== skipped (no cells):", wb.skipped_sheets)
    print("=== schema_text ===")
    print(wb.schema_text)
    print("=== context_text ===")
    print(wb.context_text)
    print("=== semantic_text ===")
    print(wb.semantic_text)
