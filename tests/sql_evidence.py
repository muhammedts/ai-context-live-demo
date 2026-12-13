"""SQL evidence for the scorers (tests\\score.py): does a query the model ran compute the metric?

Text checks on SQL (table and column names somewhere in the string, date literals somewhere,
a number near the answer somewhere in the result) can be fooled: a filter that includes 1 October,
an unfiltered sum shown next to the right dates, the answer only in a column heading. So the check
is semantic instead:

1. The query passes the app's own read-only guard (app.sqltool.validate) and the run log says it
   ran (ok).
2. It is run again on the real workbook. One result CELL (never a heading or alias) must equal the
   metric's exact value (computed here by the metric's definition), and the same cell must be in a
   data row of the result the model was shown in the log.
3. It is run on a PROBE copy of the tables: same columns and types, a few rows chosen so that every
   plausible mistake gives a different number (1 July and 30 September in, 30 June and 1 October
   out, credit notes whose invoice falls in another quarter, receipts outside the quarter, amounts
   that are distinct powers of two so no two mistakes add up the same). The same cell must equal the
   metric on the probe too. A query that includes 1 October, drops 30 September, sums without its
   date filter, filters credit notes by the invoice date or reads the wrong table cannot pass both.
"""
from __future__ import annotations

import functools
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

Q3 = ("2026-07-01", "2026-09-30")
# The probe rows. Amounts are distinct powers of two.
PROBE = {
    "CUST": [("C1", "Probe Co", "SMB", "CEN")],
    "INV_HDR": [("I1", "C1", "2026-06-30", 1, "PD"), ("I2", "C1", "2026-07-01", 2, "PD"),
                ("I3", "C1", "2026-09-30", 4, "PD"), ("I4", "C1", "2026-10-01", 8, "PD"),
                ("I5", "C1", "2026-08-15", 16, "PD")],
    "CN_HDR": [("N1", "I1", "2026-07-10", 32, "PA"), ("N2", "I3", "2026-10-01", 64, "PA"),
               ("N3", "I2", "2026-06-30", 128, "PA"), ("N4", "I5", "2026-09-30", 256, "PA"),
               ("N5", "I4", "2026-07-01", 512, "PA")],
    "RCPT": [("R1", "I1", "2026-06-30", 1024), ("R2", "I2", "2026-07-01", 2048), ("R3", "I3", "2026-09-30", 4096),
             ("R4", "I4", "2026-10-01", 8192), ("R5", "I5", "2026-08-01", 16384)],
}
# The metrics, by their definitions in the workbook's ctx_ sheets: each by its own date, Q3 2026.
_INV = "SELECT COALESCE(SUM(AMT_LC), 0) FROM INV_HDR WHERE DOC_DT BETWEEN DATE '{0}' AND DATE '{1}'"
_CN = "SELECT COALESCE(SUM(AMT_LC), 0) FROM CN_HDR WHERE DOC_DT BETWEEN DATE '{0}' AND DATE '{1}'"
_RC = "SELECT COALESCE(SUM(AMT_LC), 0) FROM RCPT WHERE VAL_DT BETWEEN DATE '{0}' AND DATE '{1}'"
METRICS = {
    "revenue": f"SELECT ({_INV}) - ({_CN})",
    "invoices": _INV,
    "credit_notes": _CN,
    "cash": _RC,
}
LABEL = {"revenue": "revenue (invoices minus credit notes)", "invoices": "invoices", "credit_notes": "credit notes",
         "cash": "receipts by value date"}


@functools.lru_cache(maxsize=None)
def _books():
    """(real connection, probe connection, table names). Loaded once per test process."""
    from app.workbook import load_workbook
    real = load_workbook(ROOT / "data" / "demo_data.xlsx")
    probe = load_workbook(ROOT / "data" / "demo_data.xlsx")   # same tables, columns and types
    for t, rows in PROBE.items():
        probe.con.execute(f"DELETE FROM {t}")
        for r in rows:
            probe.con.execute(f"INSERT INTO {t} VALUES ({', '.join('?' * len(r))})", list(r))
    return real.con, probe.con, list(real.tables)


@functools.lru_cache(maxsize=None)
def expected(metric: str) -> tuple[float, float]:
    """(value on the real workbook, value on the probe) of a metric, by its definition."""
    real, probe, _ = _books()
    sql = METRICS[metric].format(*Q3)
    return float(real.execute(sql).fetchone()[0]), float(probe.execute(sql).fetchone()[0])


def _num(v) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        import decimal
        if isinstance(v, decimal.Decimal):
            return float(v)
    except ImportError:  # pragma: no cover
        pass
    return None


def _logged_cells(result: str) -> list[list[float | None]]:
    """The data rows of the result text the model was shown (format_result: a heading line, then
    one ' | '-separated line per row, then notes in brackets). The heading is never used."""
    lines = [ln for ln in str(result or "").splitlines()]
    out = []
    for ln in lines[1:]:
        if ln.startswith("(") or not ln.strip():
            continue
        row = []
        for cell in ln.split(" | "):
            c = cell.strip().replace(",", "")
            row.append(float(c) if re.fullmatch(r"-?\d+(?:\.\d+)?", c) else None)
        out.append(row)
    return out


def _run(con, sql: str):
    try:
        return [list(r) for r in con.execute(sql).fetchmany(201)]
    except Exception:  # noqa: BLE001 - a query that fails here is no evidence
        return None


def check(queries: list[dict] | None, metric: str) -> tuple[bool, str]:
    """(True, "") when one of the queries computes the metric; else (False, why)."""
    from app.sqltool import SqlRefused, validate
    real, probe, tables = _books()
    want_real, want_probe = expected(metric)
    gave_value = []
    for q in queries or []:
        if not q.get("ok", True) or not q.get("sql"):
            continue
        sql = str(q["sql"])
        try:
            validate(sql, tables)
        except SqlRefused:
            continue
        rows_real, rows_probe = _run(real, sql), _run(probe, sql)
        if rows_real is None:
            continue
        logged = _logged_cells(q.get("result"))
        for i, row in enumerate(rows_real):
            for j, v in enumerate(row):
                if _num(v) != want_real:
                    continue
                shown = i < len(logged) and j < len(logged[i]) and logged[i][j] == want_real
                if not shown:
                    continue
                gave_value.append(sql)
                pv = rows_probe[i][j] if rows_probe and i < len(rows_probe) and j < len(rows_probe[i]) else None
                if _num(pv) == want_probe:
                    return True, ""
                gave_value[-1] = (sql, pv)
    if not gave_value:
        return False, f"no query result cell gives {LABEL[metric]} = {want_real:,.0f}"
    sql, pv = gave_value[0] if isinstance(gave_value[0], tuple) else (gave_value[0], None)
    return False, (f"the query that gave {want_real:,.0f} does not compute {LABEL[metric]} for exactly "
                   f"1 July to 30 September 2026 (on the probe table it gives {pv}, the metric gives {want_probe:,.0f})")
