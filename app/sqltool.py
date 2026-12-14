"""The run_sql tool: the SQL boundary from PLAN.md ("SQL boundary").

The model's SQL is untrusted input. Every query passes these checks, in order,
and is refused with a short reason (sent back to the model) at the first that fails:

1. Parse with DuckDB's own parser (``duckdb.extract_statements``, parse only,
   nothing runs). Exactly one statement, and its type must be SELECT. This
   refuses INSERT, UPDATE, DELETE, DROP, CREATE, ALTER, ATTACH, DETACH, COPY,
   INSTALL, LOAD, PRAGMA, SET, CALL, EXPORT, IMPORT, EXPLAIN and every other kind.
2. A keyword scan (outside string literals and quoted names) for the same
   write and system words, as a second, independent check.
3. Walk DuckDB's parse tree of the SELECT (``json_serialize_sql``, parse only):
   every table it reads must be one of the workbook's data tables (or a name the
   query defines itself with WITH). Table functions (read_csv, read_text, glob,
   range, duckdb_settings, ...), file paths or URLs used as tables
   (``FROM 'x.csv'``), other schemas (information_schema, pg_catalog) and
   file-reading scalar functions (read_text(), read_blob(), getenv() ...) are refused.
4. The query runs in a separate worker process that holds its own copy of the
   workbook in an in-memory DuckDB, locked by ``app.workbook.load_workbook``:
   ``enable_external_access`` off, extension install and autoload off,
   ``lock_configuration`` on. A query gets 5 seconds; after that the worker
   process is killed (and started again for the next query) and the model gets
   a short error.
5. The result is cut to 200 rows and 20 columns (and 8,000 characters, so one
   result cannot push the system prompt out of the model's context window)
   before it goes back to the model. The cut is stated in the result text.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

from app.workbook import render

MAX_ROWS = 200
MAX_COLS = 20
MAX_CHARS = 8000
MAX_SQL_CHARS = 4000
QUERY_TIMEOUT_S = 5.0
WORKER_START_TIMEOUT_S = 60.0

# Second, independent check (after the parser): these words never appear in a
# read-only query. Matched as whole words outside string literals and quoted names.
FORBIDDEN_WORDS = (
    "INSERT", "UPDATE", "DELETE", "MERGE", "UPSERT", "TRUNCATE", "DROP", "CREATE", "ALTER",
    "ATTACH", "DETACH", "COPY", "EXPORT", "IMPORT", "INSTALL", "LOAD", "FORCE", "PRAGMA", "SET", "RESET",
    "CALL", "CHECKPOINT", "VACUUM", "USE", "BEGIN", "COMMIT", "ROLLBACK", "GRANT", "REVOKE", "SECRET",
)
# Scalar functions that read files, the environment or settings.
FORBIDDEN_FUNCTION_PREFIXES = ("read_", "parquet_", "sniff_", "duckdb_", "pg_", "iceberg_", "delta_")
FORBIDDEN_FUNCTIONS = {"glob", "getenv", "current_setting", "which_secret", "load_extension",
                       "query", "query_table", "sqlite_scan", "postgres_scan", "mysql_scan"}
AGGREGATES = {"sum": "sum", "count": "count", "avg": "average", "mean": "average", "min": "minimum",
              "max": "maximum", "count_star": "count"}


class SqlRefused(ValueError):
    """The query broke a rule of the SQL boundary. The message is sent to the model."""


@dataclass
class SqlResult:
    ok: bool
    text: str                      # what the model receives
    columns: list[str] = field(default_factory=list)
    rows: list[list] = field(default_factory=list)   # after the cut
    row_count_shown: int = 0
    more_rows: bool = False
    total_columns: int = 0
    seconds: float = 0.0
    error: str | None = None


# ------------------------------------------------------------------ checks

_LITERALS = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"")


def _strip_literals(sql: str) -> str:
    return _LITERALS.sub(" ", sql)


def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def parse_select(sql: str) -> dict:
    """Checks 1 to 3 that need no data: returns DuckDB's parse tree of the one SELECT."""
    if not isinstance(sql, str) or not sql.strip():
        raise SqlRefused("empty query")
    if len(sql) > MAX_SQL_CHARS:
        raise SqlRefused(f"query is longer than {MAX_SQL_CHARS} characters")
    try:
        statements = duckdb.extract_statements(sql)
    except duckdb.Error as e:
        raise SqlRefused(f"SQL syntax error: {_short(e)}") from None
    if len(statements) != 1:
        raise SqlRefused(f"send exactly one statement per call (got {len(statements)})")
    if statements[0].type != duckdb.StatementType.SELECT:
        raise SqlRefused(f"only SELECT queries are allowed (got {statements[0].type.name})")
    words = set(re.findall(r"[A-Za-z_]+", _strip_literals(sql).upper()))
    bad = sorted(words & set(FORBIDDEN_WORDS))
    if bad:
        raise SqlRefused(f"only read-only SELECT queries are allowed (found {', '.join(bad)})")
    with duckdb.connect(":memory:") as con:  # parse only: json_serialize_sql never runs the query
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
        tree = json.loads(con.execute("SELECT json_serialize_sql(?)", [sql]).fetchone()[0])
    if tree.get("error"):
        raise SqlRefused(f"only SELECT queries are allowed ({tree.get('error_message', 'not a SELECT')})")
    return tree


def check_tables(tree: dict, allowed_tables: list[str]) -> list[str]:
    """Check 3: only the workbook's data tables (and the query's own WITH names). Returns the tables read."""
    allowed = {t.lower(): t for t in allowed_tables}
    cte_names = {item["key"].lower() for n in _walk(tree) if isinstance(n.get("cte_map"), dict)
                 for item in n["cte_map"].get("map", []) if "key" in item}
    used = []
    for n in _walk(tree):
        kind = n.get("type")
        if kind == "TABLE_FUNCTION":
            name = (n.get("function") or {}).get("function_name", "?")
            raise SqlRefused(f"table functions such as {name}() are not allowed; "
                             f"query only these tables: {', '.join(allowed_tables)}")
        if kind == "BASE_TABLE":
            name = n.get("table_name", "")
            schema, catalog = n.get("schema_name", ""), n.get("catalog_name", "")
            if catalog or schema.lower() not in ("", "main"):
                raise SqlRefused(f"table {'.'.join(p for p in (catalog, schema, name) if p)} is not allowed; "
                                 f"query only these tables: {', '.join(allowed_tables)}")
            if name.lower() in cte_names and not schema:
                continue
            if name.lower() not in allowed:
                raise SqlRefused(f"unknown table {name!r}; query only these tables: {', '.join(allowed_tables)}")
            if allowed[name.lower()] not in used:
                used.append(allowed[name.lower()])
        if n.get("class") == "FUNCTION" and n.get("type") == "FUNCTION":
            fname = str(n.get("function_name", "")).lower()
            if fname in FORBIDDEN_FUNCTIONS or fname.startswith(FORBIDDEN_FUNCTION_PREFIXES):
                raise SqlRefused(f"function {fname}() is not allowed")
    return used


def validate(sql: str, allowed_tables: list[str]) -> tuple[dict, list[str]]:
    tree = parse_select(sql)
    return tree, check_tables(tree, allowed_tables)


def summarize(tree: dict, tables: list[str]) -> str:
    """A plain-words line for the "What the AI did" strip, built from the parse tree (no model involved)."""
    aggs, filters = [], []
    for n in _walk(tree):
        if n.get("class") in ("FUNCTION", "AGGREGATE") and str(n.get("function_name", "")).lower() in AGGREGATES:
            word = AGGREGATES[str(n["function_name"]).lower()]
            cols = [c["column_names"][-1] for c in _walk(n.get("arguments", [])) if c.get("class") == "COLUMN_REF"]
            label = f"{word} of {cols[-1]}" if cols and word != "count" else ("count of rows" if word == "count" else word)
            if label not in aggs:
                aggs.append(label)
    for n in _walk([x.get("where_clause") for x in _walk(tree) if x.get("where_clause")]):
        if n.get("class") == "COLUMN_REF":
            col = n["column_names"][-1]
            if col not in filters:
                filters.append(col)
    what = ", ".join(aggs) if aggs else "rows"
    src = " and ".join(tables) if tables else "no table"
    line = f"{what[0].upper() + what[1:]} from {src}"
    if filters:
        line += f", filtered on {', '.join(filters)}"
    return line


_DATE_TEXT = re.compile(r"\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?")
_DATE_TYPES = ("DATE", "TIMESTAMP", "TIMESTAMPTZ", "TIMESTAMP_S", "TIMESTAMP_MS", "TIMESTAMP_NS", "INTERVAL")
_DATE_FUNCTIONS = {"year", "quarter", "month", "day", "week", "weekofyear", "yearweek", "dayofyear", "dayofmonth",
                   "date_trunc", "datetrunc", "date_part", "datepart", "extract", "strftime", "strptime", "last_day",
                   "date_diff", "datediff", "date_sub", "date_add", "make_date", "current_date", "today", "now",
                   "to_timestamp", "epoch", "monthname", "dayname", "time_bucket", "age"}
_LOWER = {"COMPARE_GREATERTHANOREQUALTO": "from", "COMPARE_GREATERTHAN": "after"}
_UPPER = {"COMPARE_LESSTHANOREQUALTO": "to", "COMPARE_LESSTHAN": "before"}
_FLIP = {"COMPARE_GREATERTHANOREQUALTO": "COMPARE_LESSTHANOREQUALTO", "COMPARE_GREATERTHAN": "COMPARE_LESSTHAN",
         "COMPARE_LESSTHANOREQUALTO": "COMPARE_GREATERTHANOREQUALTO", "COMPARE_LESSTHAN": "COMPARE_GREATERTHAN"}


def _unwrap(node):
    """The node under any casts, and the cast nodes passed on the way."""
    casts = []
    while isinstance(node, dict) and node.get("class") == "CAST":
        casts.append(node)
        node = node.get("child")
    return node, casts


def _date_literal(node) -> tuple[str, list] | None:
    """A constant (or a cast of one) whose text is a date or date-time, with the nodes it is made of."""
    inner, casts = _unwrap(node)
    if not isinstance(inner, dict) or inner.get("class") != "CONSTANT":
        return None
    lit = inner.get("literal") or {}
    value = str(lit.get("text", lit.get("value", "")))
    return (value, casts + [inner]) if _DATE_TEXT.fullmatch(value) else None


def _column(node) -> str | None:
    inner, _ = _unwrap(node)
    if isinstance(inner, dict) and inner.get("class") == "COLUMN_REF":
        return ".".join(inner["column_names"])      # keep the table qualifier: o.DOC_DT and i.DOC_DT differ
    return None


def _is_dateish(n: dict) -> bool:
    if n.get("class") == "CONSTANT":
        lit = n.get("literal") or {}
        return bool(_DATE_TEXT.match(str(lit.get("text", lit.get("value", ""))))) or lit.get("kind") == "INTERVAL"
    if n.get("class") == "CAST":
        return str((n.get("type_expr") or {}).get("type_name", "")).upper() in _DATE_TYPES
    if n.get("class") in ("FUNCTION", "OPERATOR") and n.get("function_name"):
        return str(n["function_name"]).lower() in _DATE_FUNCTIONS
    return False


def _and_atoms(node) -> list:
    if isinstance(node, dict) and node.get("type") == "CONJUNCTION_AND":
        return [a for ch in node.get("children", []) for a in _and_atoms(ch)]
    return [node]


def date_ranges(tree: dict) -> tuple[list[str], bool]:
    """The date ranges a query keeps, in plain words and exactly as written, and whether that is the whole story.

    Only plain AND-ed WHERE conditions of the form column >=, >, <=, < or BETWEEN a date literal are read
    ("DOC_DT from 2026-07-01 to 2026-09-30", "DOC_DT from 2026-07-01, before 2026-10-01"). Anything else that
    touches dates (OR, NOT, CASE, functions such as year() or date_trunc(), intervals, a second bound of the same
    kind) makes the second value False, so the page never states a period the SQL did not keep (review item R1)."""
    dateish = {id(n) for n in _walk(tree) if _is_dateish(n)}
    used: set[int] = set()
    complete = True
    out: list[str] = []
    for holder in [n for n in _walk(tree) if n.get("where_clause")]:
        bounds: dict[str, dict[str, str]] = {}
        order: list[str] = []
        for atom in _and_atoms(holder["where_clause"]):
            if not isinstance(atom, dict):
                continue
            col, found = None, []
            if atom.get("class") == "BETWEEN":
                col, lo, hi = _column(atom.get("input")), _date_literal(atom.get("lower")), _date_literal(atom.get("upper"))
                if col and lo and hi:
                    found = [("lo", f"from {lo[0]}", lo[1]), ("hi", f"to {hi[0]}", hi[1])]
            elif atom.get("class") == "COMPARISON" and atom.get("type") in _FLIP:
                kind, left, right = atom["type"], atom.get("left"), atom.get("right")
                if _column(right) and _date_literal(left):       # '2026-07-01' <= DOC_DT
                    kind, left, right = _FLIP[kind], right, left
                col, d = _column(left), _date_literal(right)
                if col and d:
                    found = [("lo", f"{_LOWER[kind]} {d[0]}", d[1])] if kind in _LOWER else \
                            [("hi", f"{_UPPER[kind]} {d[0]}", d[1])]
            if not found:
                continue
            if col not in bounds:
                bounds[col] = {}
                order.append(col)
            for key, text, nodes in found:
                if key in bounds[col]:
                    complete = False               # two lower (or upper) bounds: not summarised
                    continue
                bounds[col][key] = text
                used.update(id(x) for x in nodes)
        for col in order:
            b = bounds[col]
            parts = [b[k] for k in ("lo", "hi") if k in b]
            sep = " " if len(parts) == 2 and b["lo"].startswith("from") and b["hi"].startswith("to") else ", "
            line = f"{col} " + sep.join(parts)
            if line not in out:
                out.append(line)
    if dateish - used:
        complete = False
    return out, complete


def sql_facts(sql: str, allowed_tables: list[str]) -> dict:
    """What a query read and which dates it kept, from DuckDB's parser only (no model, never run).
    Used by the page's query rows and Compare cards (review item R1). periods_complete is False when the
    query has date conditions that are not summarised in periods; the page then says to read the query."""
    try:
        tree, tables = validate(sql, allowed_tables)
    except SqlRefused:
        return {"tables": [], "periods": [], "periods_complete": True}
    try:
        periods, complete = date_ranges(tree)
    except Exception:                               # never let a summary break a live run
        periods, complete = [], False
    return {"tables": tables, "periods": periods, "periods_complete": complete}


def _short(e: Exception, limit: int = 300) -> str:
    lines = [ln.strip() for ln in str(e).splitlines() if ln.strip()]
    text = " ".join(lines[:2])
    return text[:limit]


def format_result(columns: list[str], rows: list[list], more_rows: bool, total_columns: int) -> str:
    lines = [" | ".join(columns)]
    lines += [" | ".join("NULL" if v is None else render(v) for v in r) for r in rows]
    notes = []
    if more_rows:
        notes.append(f"(only the first {MAX_ROWS} rows are shown; the result has more rows)")
    if total_columns > MAX_COLS:
        notes.append(f"(only the first {MAX_COLS} of {total_columns} columns are shown)")
    if not rows:
        notes.append("(no rows)")
    text = "\n".join(lines + notes)
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rsplit("\n", 1)[0] + f"\n(result cut to {MAX_CHARS} characters)"
    return text


# ------------------------------------------------------------------ worker process

def _worker_main(conn, workbook_path: str) -> None:  # runs in the child process
    from app.workbook import load_workbook
    try:
        wb = load_workbook(workbook_path, lock=True)
    except Exception as e:  # noqa: BLE001 - reported to the parent
        conn.send(("failed", _short(e)))
        return
    conn.send(("ready", wb.tables))
    con = wb.con
    while True:
        try:
            sql = conn.recv()
        except EOFError:
            return
        if sql is None:
            return
        try:
            cur = con.execute(sql)
            names = [d[0] for d in cur.description]
            batch = cur.fetchmany(MAX_ROWS + 1)
            more = len(batch) > MAX_ROWS
            rows = [list(r[:MAX_COLS]) for r in batch[:MAX_ROWS]]
            conn.send(("ok", names[:MAX_COLS], rows, more, len(names)))
        except Exception as e:  # noqa: BLE001 - DuckDB errors go back to the model
            conn.send(("error", _short(e)))


class SqlWorker:
    """Runs checked queries in a separate process with a time limit."""

    def __init__(self, workbook_path: str | Path, allowed_tables: list[str], timeout: float = QUERY_TIMEOUT_S):
        self.workbook_path = str(workbook_path)
        self.allowed_tables = list(allowed_tables)
        self.timeout = timeout
        self._ctx = mp.get_context("spawn")
        self._proc = None
        self._conn = None
        self._lock = threading.Lock()
        self.restarts = 0

    def start(self) -> None:
        parent, child = self._ctx.Pipe()
        proc = self._ctx.Process(target=_worker_main, args=(child, self.workbook_path), daemon=True,
                                 name="run_sql-worker")
        proc.start()
        child.close()
        if not parent.poll(WORKER_START_TIMEOUT_S):
            proc.kill()
            raise RuntimeError("the SQL worker did not start")
        msg = parent.recv()
        if msg[0] != "ready":
            proc.join(5)
            raise RuntimeError(f"the SQL worker could not load the workbook: {msg[1]}")
        self._proc, self._conn = proc, parent

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self._proc else None

    def _kill(self) -> None:
        if self._proc is not None:
            self._proc.kill()
            self._proc.join(5)
        if self._conn is not None:
            self._conn.close()
        self._proc = self._conn = None

    def close(self) -> None:
        with self._lock:
            if self._conn is not None and self._proc is not None and self._proc.is_alive():
                try:
                    self._conn.send(None)
                    self._proc.join(2)
                except (OSError, BrokenPipeError):
                    pass
            self._kill()

    def run(self, sql: str) -> tuple[SqlResult, str]:
        """Check and run one query. Returns the result and the plain-words summary."""
        try:
            tree, tables = validate(sql, self.allowed_tables)
        except SqlRefused as e:
            return SqlResult(ok=False, text=f"Query refused: {e}", error=str(e)), "Query refused"
        summary = summarize(tree, tables)
        with self._lock:
            if self._proc is None or not self._proc.is_alive():
                if self._proc is not None:
                    self.restarts += 1
                self._kill()
                self.start()
            t0 = time.perf_counter()
            self._conn.send(sql)
            if not self._conn.poll(self.timeout):
                self._kill()  # the process is killed; a new one starts on the next query
                self.restarts += 1
                secs = time.perf_counter() - t0
                msg = f"the query took longer than {self.timeout:g} seconds and was stopped"
                return SqlResult(ok=False, text=f"Query failed: {msg}", error=msg, seconds=secs), summary
            try:
                msg = self._conn.recv()
            except EOFError:
                self._kill()
                return SqlResult(ok=False, text="Query failed: the SQL worker stopped", error="worker stopped"), summary
            secs = time.perf_counter() - t0
        if msg[0] == "error":
            return SqlResult(ok=False, text=f"Query failed: {msg[1]}", error=msg[1], seconds=secs), summary
        _, names, rows, more, total_cols = msg
        text = format_result(names, rows, more, total_cols)
        result = SqlResult(ok=True, text=text, columns=names, rows=rows, row_count_shown=len(rows),
                           more_rows=more, total_columns=total_cols, seconds=secs)
        n = f"{len(rows)}{'+' if more else ''} row{'s' if len(rows) != 1 or more else ''}"
        return result, f"{summary} → {n}"
