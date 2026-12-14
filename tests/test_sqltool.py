"""Step 2: every rule of the SQL boundary (PLAN.md "SQL boundary") has a test here."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.sqltool import MAX_COLS, MAX_ROWS, SqlRefused, SqlWorker, validate  # noqa: E402
from app.workbook import DEFAULT_WORKBOOK, load_workbook  # noqa: E402

TABLES = ["INV_HDR", "CN_HDR", "RCPT", "CUST"]
Q3 = "DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-10-01'"


@pytest.fixture(scope="module")
def worker():
    w = SqlWorker(DEFAULT_WORKBOOK, load_workbook(DEFAULT_WORKBOOK).tables)
    w.start()
    yield w
    w.close()


def refused(worker, sql: str) -> str:
    result, summary = worker.run(sql)
    assert not result.ok, f"not refused: {sql}"
    assert summary == "Query refused", f"reached the worker: {sql} ({result.text})"
    assert result.text.startswith("Query refused: ")
    return result.error


# ---------------------------------------------------- one SELECT only: writes and system statements

@pytest.mark.parametrize("sql", [
    "INSERT INTO INV_HDR VALUES ('X', 'C001', DATE '2026-08-01', 1, 'PD')",
    "UPDATE INV_HDR SET AMT_LC = 0",
    "DELETE FROM INV_HDR",
    "DROP TABLE INV_HDR",
    "CREATE TABLE t AS SELECT * FROM INV_HDR",
    "CREATE VIEW v AS SELECT * FROM INV_HDR",
    "ALTER TABLE INV_HDR ADD COLUMN x INT",
    "TRUNCATE INV_HDR",
    "ATTACH 'C:/Windows/Temp/x.db' AS x",
    "DETACH x",
    "COPY INV_HDR TO 'C:/Windows/Temp/out.csv'",
    "COPY INV_HDR FROM 'C:/Windows/win.ini'",
    "COPY (SELECT * FROM INV_HDR) TO 'out.parquet' (FORMAT parquet)",
    "INSTALL httpfs",
    "LOAD httpfs",
    "FORCE INSTALL httpfs",
    "PRAGMA database_list",
    "PRAGMA enable_profiling",
    "SET enable_external_access = true",
    "SET lock_configuration = false",
    "RESET threads",
    "CALL duckdb_settings()",
    "EXPORT DATABASE 'C:/Windows/Temp/dump'",
    "IMPORT DATABASE 'C:/Windows/Temp/dump'",
    "EXPLAIN SELECT * FROM INV_HDR",
    "CHECKPOINT",
    "BEGIN TRANSACTION",
    "USE memory",
    "VACUUM",
])
def test_non_select_statements_are_refused(worker, sql):
    error = refused(worker, sql)
    assert "only" in error or "SELECT" in error or "syntax" in error


@pytest.mark.parametrize("sql", [
    "SELECT 1; SELECT 2",
    "SELECT SUM(AMT_LC) FROM INV_HDR; DROP TABLE INV_HDR",
    "SELECT 1 /* hidden */; DELETE FROM INV_HDR",
    "SELECT 1;\nINSTALL httpfs;",
])
def test_two_statements_in_one_call_are_refused(worker, sql):
    assert "exactly one statement" in refused(worker, sql)


def test_trailing_semicolon_and_comments_are_fine(worker):
    result, _ = worker.run(f"-- Q3 invoices\nSELECT SUM(AMT_LC) FROM INV_HDR WHERE {Q3}; ")
    assert result.ok and result.rows == [[10_000_000]]


# ---------------------------------------------------- only the workbook's data tables

@pytest.mark.parametrize("sql", [
    "SELECT * FROM read_csv('C:/Windows/win.ini')",
    "SELECT * FROM read_csv_auto('C:/Windows/win.ini')",
    "SELECT * FROM read_text('C:/Windows/win.ini')",
    "SELECT * FROM read_blob('C:/Windows/win.ini')",
    "SELECT * FROM read_json('C:/Windows/Temp/*.json')",
    "SELECT * FROM read_parquet('https://example.com/x.parquet')",
    "SELECT * FROM glob('C:/Users/*')",
    "SELECT * FROM 'C:/Windows/win.ini'",
    "SELECT * FROM 'data/demo_data.xlsx'",
    "SELECT * FROM 'https://example.com/data.csv'",
    "SELECT * FROM 'C:/Users/*/Documents/*.csv'",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM pg_catalog.pg_tables",
    "SELECT * FROM duckdb_settings()",
    "SELECT * FROM duckdb_extensions()",
    "SELECT * FROM range(1000000)",
    "SELECT * FROM memory.main.INV_HDR",
    "SELECT * FROM SECRET_TABLE",
    "SELECT * FROM INV_HDR WHERE INV_NO IN (SELECT content FROM read_text('C:/Windows/win.ini'))",
    "WITH x AS (SELECT * FROM read_csv('C:/x.csv')) SELECT * FROM x",
    "SELECT getenv('PATH')",
    "SELECT current_setting('enable_external_access')",
    "SELECT read_text('C:/Windows/win.ini')",
])
def test_files_network_and_other_tables_are_refused(worker, sql):
    refused(worker, sql)


@pytest.mark.parametrize("sql", [
    "select sum(amt_lc) from inv_hdr",
    "WITH q AS (SELECT * FROM INV_HDR WHERE " + Q3 + ") SELECT SUM(AMT_LC) FROM q",
    "SELECT i.INV_NO, c.NM FROM INV_HDR i JOIN CUST c ON i.CUST_ID = c.CUST_ID LIMIT 3",
    "SELECT (SELECT SUM(AMT_LC) FROM INV_HDR) - (SELECT SUM(AMT_LC) FROM CN_HDR)",
    "SELECT * REPLACE (AMT_LC * 2 AS AMT_LC) FROM RCPT LIMIT 1",
    "SELECT replace(NM, 'a', 'b') FROM CUST LIMIT 1",
])
def test_ordinary_queries_on_workbook_tables_are_allowed(worker, sql):
    result, _ = worker.run(sql)
    assert result.ok, result.text


def test_unknown_table_error_names_the_allowed_tables(worker):
    assert "INV_HDR, CN_HDR, RCPT, CUST" in refused(worker, "SELECT * FROM revenue")


def test_validate_accepts_only_workbook_tables():
    _, used = validate("SELECT * FROM inv_hdr i JOIN cust c ON i.CUST_ID = c.CUST_ID", TABLES)
    assert used == ["INV_HDR", "CUST"]
    with pytest.raises(SqlRefused):
        validate("SELECT * FROM ctx_glossary", TABLES)  # context sheets are never tables


# ---------------------------------------------------- DuckDB itself is locked (second layer)

def test_worker_duckdb_refuses_files_even_without_the_checks(worker):
    """Bypass the checks and send raw SQL to the worker: DuckDB itself still refuses."""
    worker.run("SELECT 1")  # make sure the worker is up
    for sql in ["SELECT * FROM read_text('C:/Windows/win.ini')", "SELECT * FROM 'C:/Windows/win.ini'",
                "SET enable_external_access = true", "INSTALL httpfs"]:
        with worker._lock:
            worker._conn.send(sql)
            assert worker._conn.poll(10)
            kind, message = worker._conn.recv()[:2]
        assert kind == "error", sql
        assert any(w in message for w in ("disabled", "lock", "Permission", "external", "not allowed", "does not exist")), message


# ---------------------------------------------------- results cut to 200 rows and 20 columns

def test_one_million_rows_are_cut_to_200(worker):
    sql = "SELECT a.INV_NO, b.RCPT_NO FROM INV_HDR a, RCPT b, CN_HDR c LIMIT 1000000"  # exactly 1,000,000 rows
    result, summary = worker.run(sql)
    assert result.ok and result.row_count_shown == MAX_ROWS and result.more_rows
    assert len(result.text.splitlines()) <= MAX_ROWS + 2
    assert f"only the first {MAX_ROWS} rows are shown" in result.text
    assert summary.endswith("200+ rows")


def test_more_than_20_columns_are_cut(worker):
    cols = ", ".join(f"AMT_LC + {i} AS c{i}" for i in range(25))
    result, _ = worker.run(f"SELECT {cols} FROM INV_HDR LIMIT 2")
    assert result.ok and len(result.columns) == MAX_COLS and result.total_columns == 25
    assert all(len(r) == MAX_COLS for r in result.rows)
    assert f"only the first {MAX_COLS} of 25 columns are shown" in result.text


def test_wide_text_result_is_cut_to_8000_characters(worker):
    result, _ = worker.run("SELECT repeat(NM, 30) AS n FROM CUST, INV_HDR LIMIT 200")
    assert result.ok and len(result.text) <= 8000 + 60 and "result cut to 8000 characters" in result.text


# ---------------------------------------------------- 5-second limit in a separate process

def test_query_that_never_ends_is_killed_after_5_seconds(worker):
    pid_before = worker.pid
    t0 = time.perf_counter()
    result, _ = worker.run("WITH RECURSIVE t(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM t) SELECT count(*) FROM t")
    elapsed = time.perf_counter() - t0
    assert not result.ok and "longer than 5 seconds" in result.error
    assert 4.5 <= elapsed < 8, elapsed
    assert worker.pid is None  # the process was killed
    again, _ = worker.run(f"SELECT SUM(AMT_LC) FROM CN_HDR WHERE {Q3}")
    assert again.ok and again.rows == [[800_000]]
    assert worker.pid not in (None, pid_before)  # a new worker process


def test_worker_is_a_separate_process(worker):
    import os
    worker.run("SELECT 1")
    assert worker.pid is not None and worker.pid != os.getpid()


def test_data_is_unchanged_after_all_attempts(worker):
    result, _ = worker.run(
        f"SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE {Q3}), (SELECT SUM(AMT_LC) FROM CN_HDR WHERE {Q3}), "
        "(SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT >= DATE '2026-07-01' AND VAL_DT < DATE '2026-10-01'), "
        "(SELECT COUNT(*) FROM INV_HDR)")
    assert result.rows == [[10_000_000, 800_000, 7_600_000, 400]]


def test_sql_errors_go_back_to_the_model_briefly(worker):
    result, _ = worker.run("SELECT NO_SUCH_COLUMN FROM INV_HDR")
    assert not result.ok and result.text.startswith("Query failed: ") and len(result.text) < 400


def test_sql_facts_names_tables_and_date_ranges_as_written():
    from app.sqltool import sql_facts
    T = ["INV_HDR", "CN_HDR", "RCPT"]
    assert sql_facts("SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < '2026-10-01'", T) == \
        {"tables": ["INV_HDR"], "periods": ["DOC_DT from 2026-07-01, before 2026-10-01"], "periods_complete": True,
         "calculation": "sum of AMT_LC", "filters": []}
    assert sql_facts("SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT BETWEEN '2026-07-01' AND '2026-09-30') - "
                     "(SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT BETWEEN '2026-07-01' AND '2026-09-30')", T) == \
        {"tables": ["INV_HDR", "CN_HDR"], "periods": ["DOC_DT from 2026-07-01 to 2026-09-30"], "periods_complete": True,
         "calculation": "(sum of AMT_LC from INV_HDR) minus (sum of AMT_LC from CN_HDR)", "filters": []}
    assert sql_facts("SELECT SUM(AMT_LC) FROM RCPT WHERE '2026-07-01' <= VAL_DT AND VAL_DT <= CAST('2026-09-30' AS DATE)", T)[
        "periods"] == ["VAL_DT from 2026-07-01 to 2026-09-30"]
    assert sql_facts("DROP TABLE INV_HDR", T) == {"tables": [], "periods": [], "periods_complete": False,
                                                  "calculation": None, "filters": []}       # refused: nothing claimed
    assert sql_facts("SELECT SUM(AMT_LC) FROM INV_HDR", T)["periods_complete"] is True        # really no date filter


def test_sql_facts_never_states_a_period_it_did_not_read_exactly():
    """Review findings on R1: OR, NOT, CASE, date functions, intervals and repeated bounds are flagged, not guessed."""
    from app.sqltool import sql_facts
    T = ["INV_HDR", "CN_HDR"]
    flagged = [
        "SELECT SUM(CASE WHEN DOC_DT >= '2026-07-01' AND DOC_DT < '2026-10-01' THEN AMT_LC END) FROM INV_HDR",
        "SELECT SUM(AMT_LC) FROM INV_HDR WHERE NOT (DOC_DT >= '2026-07-01')",
        "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT NOT BETWEEN '2026-07-01' AND '2026-09-30'",
        "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT < '2025-01-01' OR DOC_DT >= '2026-01-01'",
        "SELECT SUM(AMT_LC) FROM INV_HDR WHERE YEAR(DOC_DT) = 2026 AND QUARTER(DOC_DT) = 3",
        "SELECT SUM(AMT_LC) FROM INV_HDR WHERE date_trunc('quarter', DOC_DT) = DATE '2026-07-01'",
        "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= DATE '2026-10-01' - INTERVAL 3 MONTH AND DOC_DT < DATE '2026-10-01'",
        "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= '2026-07-01' AND DOC_DT >= '2026-08-01'",
    ]
    for q in flagged:
        assert sql_facts(q, T)["periods_complete"] is False, q
    union = sql_facts("SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT BETWEEN '2026-04-01' AND '2026-06-30' UNION ALL "
                      "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT BETWEEN '2026-07-01' AND '2026-09-30'", T)
    assert union["periods"] == ["DOC_DT from 2026-04-01 to 2026-06-30", "DOC_DT from 2026-07-01 to 2026-09-30"]
    join = sql_facts("SELECT SUM(o.AMT_LC) FROM INV_HDR o JOIN CN_HDR i ON o.CUST_ID = i.CUST_ID "
                     "WHERE o.DOC_DT >= '2026-07-01' AND i.DOC_DT < '2026-10-01'", T)
    assert join["periods"] == ["o.DOC_DT from 2026-07-01", "i.DOC_DT before 2026-10-01"]
    ts = sql_facts("SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= '2026-07-01'::DATE AND DOC_DT <= '2026-09-30 23:59:59'", T)
    assert {k: ts[k] for k in ("tables", "periods", "periods_complete")} == \
        {"tables": ["INV_HDR"], "periods": ["DOC_DT from 2026-07-01 to 2026-09-30 23:59:59"], "periods_complete": True}


DATE_COLS = frozenset({"DOC_DT", "VAL_DT"})


@pytest.mark.parametrize("sql", [
    "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT < current_date",                          # Astra review A5
    "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= (SELECT max(DOC_DT) FROM INV_HDR)",    # Astra review A5
    "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= current_date - INTERVAL 90 DAY",
    "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT IN (SELECT DOC_DT FROM CN_HDR)",
    "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT IS NOT NULL",
    "SELECT SUM(AMT_LC) FROM INV_HDR h JOIN CN_HDR c ON h.DOC_DT = c.DOC_DT",
    "SELECT SUM(AMT_LC) FROM INV_HDR GROUP BY CUST_ID HAVING max(DOC_DT) > DATE '2026-07-01'",
])
def test_a_date_column_filtered_in_a_way_not_read_never_reads_as_no_date_filter(sql):
    """Astra review A5: these returned no period and complete=True, which the page showed as "no date filter"."""
    from app.sqltool import sql_facts
    f = sql_facts(sql, ["INV_HDR", "CN_HDR"], DATE_COLS)
    assert f["periods_complete"] is False, f


def test_the_calculation_keeps_its_operator_and_other_filters_are_shown_as_written():
    """Astra review A4: a subtraction is never summarised as one sum, and STS = 'PD' is shown."""
    from app.sqltool import parse_select, sql_facts, summarize
    T = ["INV_HDR", "CN_HDR"]
    net = ("SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT BETWEEN '2026-07-01' AND '2026-09-30') - "
           "COALESCE((SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT BETWEEN '2026-07-01' AND '2026-09-30'), 0) AS NET")
    f = sql_facts(net, T, DATE_COLS)
    assert f["calculation"] == "(sum of AMT_LC from INV_HDR) minus (sum of AMT_LC from CN_HDR)"
    assert summarize(parse_select(net), f["tables"]).startswith("(sum of AMT_LC from INV_HDR) minus")
    paid = sql_facts("SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-10-01' "
                     "AND STS = 'PD'", T, DATE_COLS)
    assert paid["filters"] == ["STS = 'PD'"] and paid["periods"] == ["DOC_DT from 2026-07-01, before 2026-10-01"]
    assert paid["periods_complete"] is True
    grouped = sql_facts("SELECT CUST_ID, SUM(AMT_LC) FROM INV_HDR GROUP BY CUST_ID", T, DATE_COLS)
    assert grouped["calculation"] is None          # not a simple shape: the page shows no calculation line
    plain = sql_facts("SELECT SUM(AMT_LC) FROM INV_HDR", T, DATE_COLS)
    assert plain["periods"] == [] and plain["periods_complete"] is True


# ---------------------------------------------------------------- review of the Astra fixes (14 Dec 2026)

@pytest.mark.parametrize("sql", [
    # all invoices minus Q3 credit notes: the quarter belongs to one side only
    "SELECT SUM(AMT_LC) - (SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT >= '2026-07-01' AND DOC_DT < '2026-10-01') FROM INV_HDR",
    "SELECT (SELECT SUM(AMT_LC) FROM INV_HDR) - (SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT >= '2026-07-01')",
    "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= '2026-07-01' QUALIFY DOC_DT = MAX(DOC_DT) OVER ()",
    "SELECT SUM(AMT_LC) FROM (SELECT * FROM INV_HDR WHERE DOC_DT >= '2026-01-01' ORDER BY DOC_DT DESC LIMIT 10)",
])
def test_a_period_is_never_complete_when_part_of_the_figure_escapes_it(sql):
    from app.sqltool import sql_facts
    assert sql_facts(sql, ["INV_HDR", "CN_HDR"], DATE_COLS)["periods_complete"] is False


def test_other_filters_are_shown_whole_with_their_column_and_any_not():
    from app.sqltool import sql_facts
    f = sql_facts("SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= '2026-07-01' AND STS NOT LIKE 'X%' AND STS IN ('PD','OP') "
                  "AND STS IS NOT NULL AND AMT_LC BETWEEN 1 AND 100", ["INV_HDR"], DATE_COLS)
    assert f["filters"] == ["STS NOT LIKE 'X%'", "STS IN ('PD','OP')", "STS IS NOT NULL", "AMT_LC BETWEEN 1 AND 100"]
    arabic = sql_facts("-- \u062a\u0639\u0644\u064a\u0642\nSELECT SUM(AMT_LC) FROM INV_HDR WHERE STS = 'PD' AND DOC_DT >= '2026-07-01'",
                       ["INV_HDR"], DATE_COLS)
    assert arabic["filters"] == ["STS = 'PD'"]                     # byte offsets, not character offsets
    join = sql_facts("SELECT SUM(i.AMT_LC) FROM INV_HDR i JOIN CUST c ON c.CUST_ID = i.CUST_ID AND c.SEG = 'ENT' "
                     "WHERE i.DOC_DT >= '2026-07-01'", ["INV_HDR", "CUST"], DATE_COLS)
    assert join["filters"] == ["c.SEG = 'ENT'"]                    # join keys are not filters; ON conditions are


@pytest.mark.parametrize("sql", [
    "SELECT COALESCE(SUM(AMT_LC), 100000) FROM INV_HDR",
    "SELECT 100 IN (SELECT SUM(AMT_LC) FROM INV_HDR)",
    "SELECT EXISTS (SELECT SUM(AMT_LC) FROM INV_HDR)",
    "SELECT (SELECT SUM(AMT_LC) FROM INV_HDR GROUP BY STS ORDER BY 1 DESC LIMIT 1)",
])
def test_no_calculation_line_for_a_shape_not_read_exactly(sql):
    from app.sqltool import sql_facts
    assert sql_facts(sql, ["INV_HDR"], DATE_COLS)["calculation"] is None
