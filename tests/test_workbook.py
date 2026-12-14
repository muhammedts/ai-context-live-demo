"""Step 1 checks: sample workbook, generator and loader.

Run from live-demo\\:  .venv\\Scripts\\python.exe -m pytest tests\\test_workbook.py -v -p no:cacheprovider
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import zipfile
from datetime import date, datetime
from pathlib import Path

import duckdb
import openpyxl
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.workbook import SAMPLE_ROWS, SCHEMA_TEMPLATE_WORDS, is_context_sheet, load_workbook  # noqa: E402

WORKBOOK = ROOT / "data" / "demo_data.xlsx"
GENERATOR = ROOT / "data" / "make_demo_data.py"
Q3 = ("2026-07-01", "2026-09-30")
CERTIFIED = ["INV_HDR", "CN_HDR", "RCPT", "CUST"]
ESTATE = ["INV_HDR_BAK", "INV_STG", "INV_LN", "TAX_DTL", "SO_HDR", "QT_HDR", "GL_JRNL", "GL_ACCT", "AR_AGE",
          "RCPT_UNAPP", "CN_TMP", "CUST_OLD", "PRD", "FX_RT", "DEPT", "RGN_MAP"]   # the rest of the data estate (decision of 13 Dec 2026)


@pytest.fixture(scope="module")
def wb():
    return load_workbook(WORKBOOK)


def one(wb, sql):
    return wb.con.execute(sql).fetchone()[0]


# ------------------------------------------------------------ exact sums (PLAN.md step 1)

def test_last_quarter_invoices_exactly_10m(wb):
    assert one(wb, f"SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT BETWEEN '{Q3[0]}' AND '{Q3[1]}'") == 10_000_000


def test_last_quarter_credit_notes_exactly_800k(wb):
    assert one(wb, f"SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT BETWEEN '{Q3[0]}' AND '{Q3[1]}'") == 800_000


def test_last_quarter_receipts_exactly_7_6m(wb):
    assert one(wb, f"SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT BETWEEN '{Q3[0]}' AND '{Q3[1]}'") == 7_600_000


def test_net_invoiced_sales_is_9_2m(wb):
    net = one(wb, f"""
        SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT BETWEEN '{Q3[0]}' AND '{Q3[1]}')
             - (SELECT SUM(AMT_LC) FROM CN_HDR  WHERE DOC_DT BETWEEN '{Q3[0]}' AND '{Q3[1]}')""")
    assert net == 9_200_000


def test_amounts_are_whole_riyals_and_dates_are_dates(wb):
    types = {(t, c): ty for t, cols in wb.columns.items() for c, ty in cols}
    assert types[("INV_HDR", "AMT_LC")] == "BIGINT"
    assert types[("INV_HDR", "DOC_DT")] == "DATE"
    assert types[("CN_HDR", "DOC_DT")] == "DATE"
    assert types[("RCPT", "VAL_DT")] == "DATE"


# ------------------------------------------------------------ data consistency

def test_about_400_invoices_over_four_quarters(wb):
    assert one(wb, "SELECT COUNT(*) FROM INV_HDR") == 400
    quarters = wb.con.execute(
        "SELECT DISTINCT year(DOC_DT) * 10 + quarter(DOC_DT) FROM INV_HDR ORDER BY 1").fetchall()
    assert [q[0] for q in quarters] == [20254, 20261, 20262, 20263]


def test_nothing_dated_after_demo_date(wb):
    for table, col in [("INV_HDR", "DOC_DT"), ("CN_HDR", "DOC_DT"), ("RCPT", "VAL_DT")]:
        assert one(wb, f"SELECT MAX({col}) FROM {table}") <= date(2026, 10, 15)


def test_keys_link_up(wb):
    assert one(wb, "SELECT COUNT(*) FROM INV_HDR i LEFT JOIN CUST c USING (CUST_ID) WHERE c.CUST_ID IS NULL") == 0
    assert one(wb, "SELECT COUNT(*) FROM CN_HDR n LEFT JOIN INV_HDR i USING (INV_NO) WHERE i.INV_NO IS NULL") == 0
    assert one(wb, "SELECT COUNT(*) FROM RCPT r LEFT JOIN INV_HDR i USING (INV_NO) WHERE i.INV_NO IS NULL") == 0
    for table, key in [("INV_HDR", "INV_NO"), ("CN_HDR", "CN_NO"), ("RCPT", "RCPT_NO"), ("CUST", "CUST_ID")]:
        assert one(wb, f"SELECT COUNT(*) - COUNT(DISTINCT {key}) FROM {table}") == 0


def test_credit_notes_and_receipts_never_exceed_invoices(wb):
    assert one(wb, """SELECT COUNT(*) FROM CN_HDR n JOIN INV_HDR i USING (INV_NO)
                      WHERE n.AMT_LC > i.AMT_LC OR n.DOC_DT < i.DOC_DT""") == 0
    assert one(wb, """SELECT COUNT(*) FROM RCPT r JOIN INV_HDR i USING (INV_NO) WHERE r.VAL_DT < i.DOC_DT""") == 0
    assert one(wb, """
        WITH cn AS (SELECT INV_NO, SUM(AMT_LC) a FROM CN_HDR GROUP BY 1),
             rc AS (SELECT INV_NO, SUM(AMT_LC) a FROM RCPT GROUP BY 1)
        SELECT COUNT(*) FROM INV_HDR i LEFT JOIN cn USING (INV_NO) LEFT JOIN rc USING (INV_NO)
        WHERE COALESCE(rc.a, 0) > i.AMT_LC - COALESCE(cn.a, 0)""") == 0


def test_status_matches_payments(wb):
    bad = one(wb, """
        WITH cn AS (SELECT INV_NO, SUM(AMT_LC) a FROM CN_HDR GROUP BY 1),
             rc AS (SELECT INV_NO, SUM(AMT_LC) a FROM RCPT GROUP BY 1),
             x AS (SELECT i.STS, i.AMT_LC - COALESCE(cn.a, 0) AS net, COALESCE(rc.a, 0) AS paid
                   FROM INV_HDR i LEFT JOIN cn USING (INV_NO) LEFT JOIN rc USING (INV_NO))
        SELECT COUNT(*) FROM x WHERE STS <> CASE WHEN paid = net THEN 'PD' WHEN paid > 0 THEN 'PT' ELSE 'OP' END""")
    assert bad == 0


def test_last_quarter_has_credit_notes_against_earlier_invoices(wb):
    """A trap that makes context matter: credit notes count by their own date."""
    assert one(wb, f"""SELECT COUNT(*) FROM CN_HDR n JOIN INV_HDR i USING (INV_NO)
                       WHERE n.DOC_DT BETWEEN '{Q3[0]}' AND '{Q3[1]}' AND i.DOC_DT < '{Q3[0]}'""") > 0


# ------------------------------------------------------------ ctx_ sheets never become tables

def test_no_ctx_sheet_becomes_a_table(wb):
    names = openpyxl.load_workbook(WORKBOOK, read_only=True).sheetnames
    expected_tables = [n for n in names if not is_context_sheet(n)]
    assert wb.tables == expected_tables == CERTIFIED + ESTATE
    assert wb.context_sheets == ["ctx_metrics", "ctx_tables", "ctx_columns", "ctx_rules"]
    in_db = {r[0] for r in wb.con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
    assert in_db == set(expected_tables)
    assert not any(t.lower().startswith("ctx_") for t in in_db)


def test_context_text_holds_every_ctx_sheet(wb):
    for name in wb.context_sheets:
        assert f"### {name}" in wb.context_text
    assert "net invoiced sales" in wb.context_text
    assert "### " not in wb.schema_text


# ------------------------------------------------------------ no context in the schema text

WORD = re.compile(r"[A-Za-z]+")
DUCKDB_TYPE_WORDS = {"varchar", "date", "bigint", "double", "timestamp", "boolean", "integer"}


def words(text: str) -> set[str]:
    return {w.lower() for w in WORD.findall(text) if len(w) >= 2}


def raw_sheets(path: Path) -> dict[str, list[list]]:
    """Every sheet's non-empty rows, read straight from the file with openpyxl."""
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = {ws.title: [list(r) for r in ws.iter_rows(values_only=True) if any(v is not None for v in r)]
           for ws in book.worksheets}
    book.close()
    return out


def cell_text(v) -> str:
    if isinstance(v, datetime):
        return v.date().isoformat() if v.time() == datetime.min.time() else v.isoformat(sep=" ")
    return str(v)


def literal(v) -> str:
    """Independent re-statement of the sample-row rendering: text quoted SQL-style."""
    if v is None:
        return "NULL"
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    return cell_text(v)


def shown_vocabulary(path: Path) -> set[str]:
    """Words that may legitimately occur in the schema text: table and column names,
    DuckDB type names, the four layout labels, and words in the cells actually shown
    (the first SAMPLE_ROWS rows of each data sheet). Words that occur only in rows
    that are not shown are NOT allowed (audit finding 3)."""
    vocab = set(DUCKDB_TYPE_WORDS) | {w.lower() for w in SCHEMA_TEMPLATE_WORDS}
    for name, rows in raw_sheets(path).items():
        if is_context_sheet(name) or not rows:
            continue
        vocab |= words(name)
        for v in rows[0]:
            vocab |= words(str(v))
        for r in rows[1:1 + SAMPLE_ROWS]:
            for v in r:
                if v is not None:
                    vocab |= words(cell_text(v))
    return vocab


def phrases(text: str, n: int = 3) -> set[tuple[str, ...]]:
    w = [x.lower() for x in WORD.findall(text)]
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def leaked_words(schema_text: str, context_text: str, path: Path = WORKBOOK) -> set[str]:
    """Words check: every word (2+ letters, any case) of the context text, minus the
    shown vocabulary, must not occur in the schema text."""
    return words(schema_text) & (words(context_text) - shown_vocabulary(path))


def identifier_words(path: Path = WORKBOOK) -> set[str]:
    """Words of data-sheet names and their column headers: identifiers, allowed in both texts."""
    out = set()
    for name, rows in raw_sheets(path).items():
        if not is_context_sheet(name) and rows:
            out |= words(name)
            for v in rows[0]:
                out |= words(str(v))
    return out


def leaked_phrases(schema_text: str, context_text: str) -> set[tuple[str, ...]]:
    """Phrase check: no run of 3 consecutive words from the context text may occur in the schema
    text, unless every word of it is an identifier word (a table name such as INV_HDR_BAK, which the
    context's catalog names too)."""
    ids = identifier_words()
    return {p for p in phrases(schema_text) & phrases(context_text) if not set(p) <= ids}


def test_schema_text_contains_no_word_from_the_context_sheets(wb):
    leaked = leaked_words(wb.schema_text, wb.context_text)
    assert leaked == set(), f"context words leaked into schema text: {sorted(leaked)}"
    assert len(words(wb.context_text) - shown_vocabulary(WORKBOOK)) > 100  # the check is not vacuous


def test_schema_text_contains_no_phrase_from_the_context_sheets(wb):
    assert leaked_phrases(wb.schema_text, wb.context_text) == set()


@pytest.mark.parametrize("planted", ["-- STS: payment status", "AMT_LC (SAR)", "Revenue", "net of credit notes"])
def test_leak_check_catches_a_planted_leak(wb, planted):
    assert leaked_words(wb.schema_text + "\n" + planted, wb.context_text) != set()


def test_schema_text_uses_only_identifiers_types_labels_and_shown_cells(wb):
    assert words(wb.schema_text) <= shown_vocabulary(WORKBOOK)


# Expected schema of the shipped workbook, written out independently of the loader:
# exact coded headers and types; sample rows come straight from the file.
EXPECTED_COLUMNS = {
    "INV_HDR": [("INV_NO", "VARCHAR"), ("CUST_ID", "VARCHAR"), ("DOC_DT", "DATE"), ("AMT_LC", "BIGINT"),
                ("STS", "VARCHAR")],
    "CN_HDR": [("CN_NO", "VARCHAR"), ("INV_NO", "VARCHAR"), ("DOC_DT", "DATE"), ("AMT_LC", "BIGINT"),
               ("RSN_CD", "VARCHAR")],
    "RCPT": [("RCPT_NO", "VARCHAR"), ("INV_NO", "VARCHAR"), ("VAL_DT", "DATE"), ("AMT_LC", "BIGINT")],
    "CUST": [("CUST_ID", "VARCHAR"), ("NM", "VARCHAR"), ("SEG", "VARCHAR"), ("RGN", "VARCHAR")],
    # the rest of the estate: dates are DATE, whole riyals and counters BIGINT, codes and names VARCHAR
    "INV_HDR_BAK": [("INV_NO", "VARCHAR"), ("CUST_ID", "VARCHAR"), ("DOC_DT", "DATE"), ("AMT_LC", "BIGINT"), ("STS", "VARCHAR"), ("EXT_DT", "DATE")],
    "INV_STG": [("STG_ID", "VARCHAR"), ("INV_NO", "VARCHAR"), ("DOC_DT", "DATE"), ("AMT_LC", "BIGINT"), ("PST_FLG", "VARCHAR"), ("LOAD_ID", "BIGINT")],
    "INV_LN": [("INV_NO", "VARCHAR"), ("LN_NO", "BIGINT"), ("PRD_CD", "VARCHAR"), ("QTY", "BIGINT"), ("LN_AMT", "BIGINT"), ("TAX_AMT", "BIGINT"), ("GRS_AMT", "BIGINT")],
    "TAX_DTL": [("INV_NO", "VARCHAR"), ("TAX_CD", "VARCHAR"), ("TAX_BASE", "BIGINT"), ("TAX_AMT", "BIGINT")],
    "SO_HDR": [("SO_NO", "VARCHAR"), ("CUST_ID", "VARCHAR"), ("ORD_DT", "DATE"), ("ORD_AMT", "BIGINT"), ("SO_STS", "VARCHAR")],
    "QT_HDR": [("QT_NO", "VARCHAR"), ("CUST_ID", "VARCHAR"), ("QT_DT", "DATE"), ("QT_AMT", "BIGINT"), ("WON_FLG", "VARCHAR")],
    "GL_JRNL": [("JE_NO", "VARCHAR"), ("JE_DT", "DATE"), ("ACCT_CD", "VARCHAR"), ("DR_AMT", "BIGINT"), ("CR_AMT", "BIGINT"), ("SRC_CD", "VARCHAR")],
    "GL_ACCT": [("ACCT_CD", "VARCHAR"), ("ACCT_GRP", "VARCHAR"), ("NRM_BAL", "VARCHAR"), ("ACT_FLG", "VARCHAR")],
    "AR_AGE": [("SNAP_DT", "DATE"), ("CUST_ID", "VARCHAR"), ("B000_030", "BIGINT"), ("B031_060", "BIGINT"), ("B061_090", "BIGINT"), ("B091_P", "BIGINT"), ("TOT_OS", "BIGINT")],
    "RCPT_UNAPP": [("RCPT_NO", "VARCHAR"), ("VAL_DT", "DATE"), ("AMT_LC", "BIGINT"), ("BNK_REF", "VARCHAR")],
    "CN_TMP": [("CN_NO", "VARCHAR"), ("INV_NO", "VARCHAR"), ("DOC_DT", "DATE"), ("AMT_LC", "BIGINT"), ("APR_FLG", "VARCHAR")],
    "CUST_OLD": [("CUST_ID", "VARCHAR"), ("NM", "VARCHAR"), ("SEG", "VARCHAR"), ("RGN", "VARCHAR"), ("VLD_TO", "DATE")],
    "PRD": [("PRD_CD", "VARCHAR"), ("PRD_GRP", "VARCHAR"), ("UOM", "VARCHAR"), ("LST_PRC", "BIGINT")],
    "FX_RT": [("RT_DT", "DATE"), ("FROM_CCY", "VARCHAR"), ("TO_CCY", "VARCHAR"), ("RT_X10000", "BIGINT")],
    "DEPT": [("DEPT_CD", "VARCHAR"), ("DEPT_GRP", "VARCHAR"), ("CC_CD", "VARCHAR")],
    "RGN_MAP": [("RGN", "VARCHAR"), ("RGN_OLD", "VARCHAR"), ("VLD_FROM", "DATE")],
}


def expected_schema_text(path: Path) -> str:
    raw = raw_sheets(path)
    lines = []
    for table, cols in EXPECTED_COLUMNS.items():
        assert raw[table][0] == [c for c, _ in cols], f"{table} headers changed"
        lines.append(f"TABLE {table}")
        lines.append("COLUMNS: " + ", ".join(f"{c} {t}" for c, t in cols))
        lines.append("SAMPLE ROWS:")
        lines.append(" | ".join(c for c, _ in cols))
        lines += [" | ".join(literal(v) for v in r) for r in raw[table][1:1 + SAMPLE_ROWS]]
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def test_whole_schema_text_equals_the_independently_built_one(wb):
    assert wb.schema_text == expected_schema_text(WORKBOOK)


def test_shipped_codes_are_raw_codes(wb):
    allowed = {("INV_HDR", "STS"): {"PD", "PT", "OP"}, ("CN_HDR", "RSN_CD"): {"RT", "PA", "DM", "QD"},
               ("CUST", "SEG"): {"ENT", "SMB", "GOV"}, ("CUST", "RGN"): {"CEN", "WST", "EST", "NTH", "STH"}}
    for (table, col), codes in allowed.items():
        found = {r[0] for r in wb.con.execute(f"SELECT DISTINCT {col} FROM {table}").fetchall()}
        assert found == codes


def test_codex_injection_is_caught(tmp_path):
    """Audit finding 3: a definition planted in an unsampled data cell must not
    make the same definition acceptable in the schema text."""
    p = tmp_path / "injected.xlsx"
    book = openpyxl.load_workbook(WORKBOOK)
    book["CUST"]["B30"] = "WST = Western"  # row 30: not one of the 3 sample rows
    book.save(p)
    loaded = load_workbook(p)
    injected = loaded.schema_text.replace("RGN VARCHAR", "RGN VARCHAR (WST = Western)")
    assert "western" in leaked_words(injected, loaded.context_text, p)
    assert "western" in words(injected) - shown_vocabulary(p)
    assert injected != expected_schema_text(p)  # the exact comparison catches it too
    assert "Western" not in loaded.schema_text  # and the real loader output has no gloss


@pytest.mark.parametrize("word", [
    "revenue", "net", "sales", "credit", "cash", "riyal", "riyals", "sar", "quarter", "fiscal", "vat",
    "paid", "open", "returned", "price", "damaged", "enterprise", "government", "central", "invoice",
    "receipt", "customer", "amount", "status", "reason", "segment", "region", "currency",
])
def test_schema_text_has_no_explanatory_word(wb, word):
    assert word not in words(wb.schema_text)


def test_sample_rows_are_the_first_rows_as_stored(wb):
    raw = raw_sheets(WORKBOOK)
    for name in wb.tables:
        block = wb.schema_text.split(f"TABLE {name}\n", 1)[1].split("\n\n", 1)[0].splitlines()
        rows = block[3:]  # COLUMNS, SAMPLE ROWS:, header
        assert len(rows) == SAMPLE_ROWS
        for line, rec in zip(rows, raw[name][1:1 + SAMPLE_ROWS]):
            assert line.split(" | ") == [literal(v) for v in rec]


# ------------------------------------------------------------ generator is deterministic

def run_generator(out: Path) -> str:
    subprocess.run([sys.executable, str(GENERATOR), "--out", str(out)], check=True, capture_output=True)
    return hashlib.sha256(out.read_bytes()).hexdigest()


def test_generator_is_byte_identical_and_matches_the_shipped_workbook(tmp_path):
    a = run_generator(tmp_path / "a.xlsx")
    b = run_generator(tmp_path / "b.xlsx")
    assert a == b
    assert a == hashlib.sha256(WORKBOOK.read_bytes()).hexdigest()


# ------------------------------------------------------------ loader works on any workbook

def make_other_workbook(path: Path) -> None:
    wbk = openpyxl.Workbook()
    wbk.remove(wbk.active)
    ws = wbk.create_sheet("Orders")
    ws.append(["ORD_ID", "ORD_DT", "VAL"])
    ws.append(["A1", date(2026, 1, 5), 10.5])
    ws.append(["A2", date(2026, 2, 7), 20.25])
    ws = wbk.create_sheet("Line Items")  # space in the name
    ws.append(["ORD_ID", "QTY"])
    ws.append(["A1", 3])
    ws = wbk.create_sheet("CTX_Notes")  # prefix in capitals is still context
    ws.append(["TOPIC", "NOTE"])
    ws.append(["VAL", "Order value in euros including tax"])
    ws = wbk.create_sheet("Empty")  # a sheet with no cells is skipped and reported
    wbk.save(path)


def test_loader_works_with_different_sheet_names(tmp_path):
    p = tmp_path / "other.xlsx"
    make_other_workbook(p)
    other = load_workbook(p)
    assert other.tables == ["Orders", "Line Items"]
    assert other.context_sheets == ["CTX_Notes"]
    assert other.con.execute('SELECT SUM(VAL) FROM Orders').fetchone()[0] == pytest.approx(30.75)
    assert other.con.execute('SELECT SUM(QTY) FROM "Line Items"').fetchone()[0] == 3
    assert "euros" in other.context_text and "euros" not in other.schema_text
    assert "TABLE Line Items" in other.schema_text
    assert other.skipped_sheets == ["Empty"]


# ------------------------------------------------------------ cells kept exactly as stored (audit finding 1)

TEXT_MARKERS = ["0007", "0042", "NA", "N/A", "NULL", "None", "null", "nan", "#N/A", "TRUE", " 12 ", "1e3"]


def make_fidelity_workbook(path: Path) -> None:
    wbk = openpyxl.Workbook()
    wbk.remove(wbk.active)
    ws = wbk.create_sheet("Stock Ledger")
    ws.append(["ITEM_ID", "CODE", "QTY", "PRICE", "MOVED", "STAMP", "OK", "OPT"])  # OPT never has a value
    for i, marker in enumerate(TEXT_MARKERS):
        ws.append([marker, marker, i, 1.25 * i, date(2026, 7, 1 + i), datetime(2026, 7, 1, 9, 30 + i), i % 2 == 0, None])
    ws.append(["0099", None, None, None, None, None, None, None])  # blank cells -> NULL
    ws = wbk.create_sheet("Schema Only")  # headers but no rows
    ws.append(["SKU", "QTY"])
    ws = wbk.create_sheet("Mixed")
    ws.append(["REF"])
    for v in [7, "0007", 2.5, date(2026, 1, 2)]:
        ws.append([v])
    wbk.save(path)


@pytest.fixture(scope="module")
def fidelity(tmp_path_factory):
    p = tmp_path_factory.mktemp("fid") / "fidelity.xlsx"
    make_fidelity_workbook(p)
    return load_workbook(p)


def test_text_cells_stay_text_exactly(fidelity):
    rows = fidelity.con.execute('SELECT ITEM_ID, CODE FROM "Stock Ledger"').fetchall()
    assert [r[0] for r in rows] == TEXT_MARKERS + ["0099"]
    assert [r[1] for r in rows] == TEXT_MARKERS + [None]  # only the truly blank cell is NULL
    assert fidelity.con.execute(
        """SELECT COUNT(*) FROM "Stock Ledger" WHERE CODE IN ('NA', 'N/A', 'NULL', 'None')""").fetchone()[0] == 4


def test_numbers_dates_and_booleans_keep_their_types(fidelity):
    cols = dict(fidelity.columns["Stock Ledger"])
    assert cols == {"ITEM_ID": "VARCHAR", "CODE": "VARCHAR", "QTY": "BIGINT", "PRICE": "DOUBLE",
                    "MOVED": "DATE", "STAMP": "TIMESTAMP", "OK": "BOOLEAN", "OPT": "VARCHAR"}
    assert fidelity.con.execute('SELECT SUM(QTY), SUM(PRICE) FROM "Stock Ledger"').fetchone() == (66, 82.5)
    assert fidelity.con.execute('SELECT MIN(MOVED) FROM "Stock Ledger"').fetchone()[0] == date(2026, 7, 1)


def test_sample_rows_render_the_stored_cells(fidelity):
    block = fidelity.schema_text.split("TABLE Stock Ledger\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert block[3:] == [
        "'0007' | '0007' | 0 | 0 | 2026-07-01 | 2026-07-01 09:30:00 | TRUE | NULL",
        "'0042' | '0042' | 1 | 1.25 | 2026-07-02 | 2026-07-01 09:31:00 | FALSE | NULL",
        "'NA' | 'NA' | 2 | 2.5 | 2026-07-03 | 2026-07-01 09:32:00 | TRUE | NULL",
    ]


def test_column_without_values_is_kept(fidelity):
    assert ("OPT", "VARCHAR") in fidelity.columns["Stock Ledger"]
    assert fidelity.con.execute('SELECT COUNT(OPT), COUNT(*) FROM "Stock Ledger"').fetchone() == (0, 13)


def test_header_only_sheet_becomes_an_empty_table(fidelity):
    assert "Schema Only" in fidelity.tables
    assert fidelity.columns["Schema Only"] == [("SKU", "VARCHAR"), ("QTY", "VARCHAR")]
    assert fidelity.con.execute('SELECT COUNT(*) FROM "Schema Only"').fetchone()[0] == 0
    cat = fidelity.con.execute(
        "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'Schema Only' "
        "ORDER BY ordinal_position").fetchall()
    assert cat == [("SKU", "VARCHAR"), ("QTY", "VARCHAR")]


def test_mixed_column_becomes_text_without_losing_leading_zeros(fidelity):
    assert fidelity.columns["Mixed"] == [("REF", "VARCHAR")]
    assert [r[0] for r in fidelity.con.execute('SELECT REF FROM "Mixed"').fetchall()] == ["7", "0007", "2.5", "2026-01-02"]


def test_catalog_matches_reported_columns(fidelity):
    for table, cols in fidelity.columns.items():
        cat = fidelity.con.execute(
            "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = ? "
            "ORDER BY ordinal_position", [table]).fetchall()
        assert cat == cols


def test_blank_header_above_values_is_refused(tmp_path):
    p = tmp_path / "bad.xlsx"
    wbk = openpyxl.Workbook()
    ws = wbk.active
    ws.title = "Bad"
    ws.append(["A", None, "C"])
    ws.append([1, 2, 3])
    wbk.save(p)
    with pytest.raises(ValueError, match="column 2 has values but no header"):
        load_workbook(p)


def one_sheet(path: Path, title: str, rows: list[list]) -> Path:
    wbk = openpyxl.Workbook()
    ws = wbk.active
    ws.title = title
    for r in rows:
        ws.append(r)
    wbk.save(path)
    return path


@pytest.mark.parametrize("header", [["A", "A"], ["Qty", "QTY"], ["sku", "SKU"]])
def test_repeated_header_is_refused_including_case_only(tmp_path, header):
    p = one_sheet(tmp_path / "dup.xlsx", "Dup", [header, [1, 2]])
    with pytest.raises(ValueError, match=r"sheet 'Dup': headers .* \(column 1\) and .* \(column 2\) are the same SQL"):
        load_workbook(p)


# ------------------------------------------------------------ re-audit 1 findings

def test_blank_row_1_above_data_is_refused_not_used_as_header(tmp_path):
    """Re-audit finding 1: row 1 blank, records in rows 2 and 3."""
    wbk = openpyxl.Workbook()
    ws = wbk.active
    ws.title = "NoHeader"
    ws["A2"], ws["B2"] = "0007", "NA"
    ws["A3"], ws["B3"] = "0008", "N/A"
    p = tmp_path / "noheader.xlsx"
    wbk.save(p)
    with pytest.raises(ValueError, match="sheet 'NoHeader': row 1 is empty but the sheet holds data"):
        load_workbook(p)


def test_partly_blank_header_above_values_is_refused(tmp_path):
    p = one_sheet(tmp_path / "partial.xlsx", "Partial", [["ID", None, "QTY"], ["0007", "x", 1]])
    with pytest.raises(ValueError, match="sheet 'Partial': column 2 has values but no header in row 1"):
        load_workbook(p)


def patch_cells(path: Path, cells: dict[str, str], part: str = "xl/worksheets/sheet1.xml") -> None:
    """Replace whole <c> elements in one sheet of an .xlsx (to store what openpyxl cannot write:
    a real empty string, a formula with a saved result)."""
    src = zipfile.ZipFile(path)
    files = {i.filename: src.read(i.filename) for i in src.infolist()}
    src.close()
    xml = files[part].decode()
    for ref, new in cells.items():
        xml, n = re.subn(rf'<c r="{ref}"[^>]*?(/>|>.*?</c>)', new, xml, count=1)
        assert n == 1, ref
    files[part] = xml.encode()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
        for name, data in files.items():
            dst.writestr(name, data)


def three_cell_workbook(path: Path) -> Path:
    """B2: stored empty text; B3: truly blank; B4: text formula ="x"&"y" with saved result 'xy'."""
    one_sheet(path, "Cells", [["ID", "VAL"], ["a", "x"], ["b", None], ["c", "x"]])
    patch_cells(path, {"B2": '<c r="B2" t="inlineStr"><is><t></t></is></c>',
                       "B4": '<c r="B4" t="str"><f>"x"&amp;"y"</f><v>xy</v></c>'})
    return path


def test_stored_empty_text_stays_empty_text_not_null(tmp_path):
    loaded = load_workbook(three_cell_workbook(tmp_path / "cells.xlsx"))
    assert loaded.con.execute("SELECT ID, VAL FROM Cells ORDER BY ID").fetchall() == [
        ("a", ""), ("b", None), ("c", "xy")]
    assert loaded.con.execute("SELECT COUNT(*) FROM Cells WHERE VAL = ''").fetchone()[0] == 1
    assert loaded.con.execute("SELECT COUNT(*) FROM Cells WHERE VAL IS NULL").fetchone()[0] == 1
    block = loaded.schema_text.split("SAMPLE ROWS:\n", 1)[1].splitlines()
    assert block == ["ID | VAL", "'a' | ''", "'b' | NULL", "'c' | 'xy'"]


def test_formula_with_saved_result_keeps_the_result(tmp_path):
    p = tmp_path / "cached.xlsx"
    one_sheet(p, "Calc", [["N"], [1], [2]])
    patch_cells(p, {"A3": '<c r="A3"><f>1+2</f><v>3</v></c>'})
    loaded = load_workbook(p)
    assert loaded.con.execute("SELECT N FROM Calc").fetchall() == [(1,), (3,)]
    assert loaded.columns["Calc"] == [("N", "BIGINT")]


def test_formula_without_saved_result_is_refused_with_its_cell(tmp_path):
    p = one_sheet(tmp_path / "uncached.xlsx", "Calc", [["N", "M"], [1, "=1+2"]])  # openpyxl saves no result
    with pytest.raises(ValueError, match=r"sheet 'Calc' cell B2: formula has no saved result; open the workbook in Excel and save it"):
        load_workbook(p)


def formula_cache_workbook(path: Path, d_cells: dict[str, str]) -> Path:
    """Two sheets; the formula cells are on the SECOND sheet, 'Ledger Only' (so the loader
    must find that sheet's own XML part). Column D rows 2-6 are replaced by ``d_cells``."""
    wb = openpyxl.Workbook()
    first = wb.active
    first.title = "Other"
    first.append(["X"])
    first.append([1])
    ws = wb.create_sheet("Ledger Only")
    ws.append(["ID", "A", "B", "D"])
    for i in range(2, 7):
        ws.append([f"r{i}", 1, 2, "placeholder"])
    wb.save(path)
    patch_cells(path, d_cells, part="xl/worksheets/sheet2.xml")
    return path


# Controlled cached results: empty text as <v/> and as <v></v>, non-empty text, a number, zero.
CACHED_D = {
    "D2": '<c r="D2" t="str"><f>IF(TRUE,"","x")</f><v/></c>',
    "D3": '<c r="D3" t="str"><f>IF(TRUE,"","x")</f><v></v></c>',
    "D4": '<c r="D4" t="str"><f>"o"&amp;"k"</f><v>ok</v></c>',
    "D5": '<c r="D5"><f>B5*6</f><v>12</v></c>',
    "D6": '<c r="D6"><f>B6-2</f><v>0</v></c>',
}


def test_formula_with_saved_empty_text_loads_as_empty_text(tmp_path):
    """Re-audit 2: a formula whose saved result is '' keeps '' (not refused, not NULL)."""
    loaded = load_workbook(formula_cache_workbook(tmp_path / "cached_empty.xlsx", CACHED_D))
    rows = loaded.con.execute('SELECT ID, D FROM "Ledger Only" ORDER BY ID').fetchall()
    assert rows == [("r2", ""), ("r3", ""), ("r4", "ok"), ("r5", "12"), ("r6", "0")]
    assert loaded.columns["Ledger Only"][3] == ("D", "VARCHAR")  # text and numbers mixed
    assert loaded.con.execute('SELECT COUNT(*) FROM "Ledger Only" WHERE D IS NULL').fetchone()[0] == 0
    assert "'r2' | 1 | 2 | ''" in loaded.schema_text


def test_formula_with_saved_text_or_number_keeps_it(tmp_path):
    cells = {"D2": CACHED_D["D4"].replace("D4", "D2"),
             "D3": '<c r="D3" t="str"><f>"x"</f><v>x</v></c>',
             "D4": '<c r="D4" t="str"><f>"y"</f><v>y</v></c>',
             "D5": '<c r="D5" t="str"><f>"z"</f><v>z</v></c>',
             "D6": '<c r="D6" t="str"><f>" sp "</f><v> sp </v></c>'}
    loaded = load_workbook(formula_cache_workbook(tmp_path / "cached_text.xlsx", cells))
    assert [r[0] for r in loaded.con.execute('SELECT D FROM "Ledger Only" ORDER BY ID').fetchall()] == [
        "ok", "x", "y", "z", " sp "]
    nums = {f"D{i}": f'<c r="D{i}"><f>B{i}*{i}</f><v>{2 * i}</v></c>' for i in range(2, 6)}
    nums["D6"] = CACHED_D["D6"]
    loaded = load_workbook(formula_cache_workbook(tmp_path / "cached_num.xlsx", nums))
    assert loaded.columns["Ledger Only"][3] == ("D", "BIGINT")
    assert [r[0] for r in loaded.con.execute('SELECT D FROM "Ledger Only" ORDER BY ID').fetchall()] == [
        4, 6, 8, 10, 0]


@pytest.mark.parametrize("missing", [
    '<c r="D4" t="str"><f>IF(TRUE,"","x")</f></c>',  # text formula, no <v>
    '<c r="D4"><f>B4*6</f></c>',                      # number formula, no <v>
    '<c r="D4"><f>B4*6</f><v /></c>',                 # untyped empty <v>: how openpyxl writes an uncalculated formula
    '<c r="D4" t="n"><f>B4*6</f><v></v></c>',         # empty <v> is not a number
    '<c r="D4" t="b"><f>B4&gt;1</f><v/></c>',         # empty <v> is not a boolean
])
def test_formula_without_saved_result_is_refused_naming_its_cell(tmp_path, missing):
    """Missing results are refused even with saved '' cells (D2, D3) beside them on the same sheet."""
    cells = dict(CACHED_D, D4=missing)
    p = formula_cache_workbook(tmp_path / "missing.xlsx", cells)
    with pytest.raises(ValueError, match=r"sheet 'Ledger Only' cell D4: formula has no saved result; "
                                         r"open the workbook in Excel and save it"):
        load_workbook(p)


def test_trailing_spaces_in_the_last_cell_of_the_last_table_are_kept(tmp_path):
    """Re-audit finding 3."""
    p = one_sheet(tmp_path / "spaces.xlsx", "Last", [["ID", "NOTE"], ["a", "  lead"], ["b", "stays "]])
    loaded = load_workbook(p)
    assert loaded.con.execute("SELECT NOTE FROM Last WHERE ID = 'b'").fetchone()[0] == "stays "
    assert loaded.schema_text.endswith("'b' | 'stays '\n")
    assert "'a' | '  lead'" in loaded.schema_text


def test_loader_has_no_hard_coded_sheet_names():
    src = (ROOT / "app" / "workbook.py").read_text(encoding="utf-8")
    for name in ["INV_HDR", "CN_HDR", "RCPT", "CUST", "ctx_metrics", "ctx_tables", "ctx_columns", "ctx_rules", "AMT_LC"]:
        assert name not in src.split('"""', 2)[2], f"{name} is named in workbook.py code"


# ------------------------------------------------------------ DuckDB is locked after loading

def test_duckdb_is_locked_down(wb):
    with pytest.raises(duckdb.Error):
        wb.con.execute("SELECT * FROM read_csv('config.yaml')")
    with pytest.raises(duckdb.Error):
        wb.con.execute("SET enable_external_access = true")


# ---------------------------------------------------------------- the semantic layer (mode 2, 13 Dec 2026)

def test_semantic_layer_lists_every_certified_table_and_column_with_its_type(wb):
    for table in ESTATE:   # not documented: named once in the catalog rule, not expanded
        assert f"TABLE {table}" not in wb.semantic_text and wb.semantic_text.count(table) >= 1
    assert "Not certified for reporting" in wb.semantic_text
    for table, cols in wb.columns.items():
        if table in ESTATE:
            continue
        assert f"TABLE {table}" in wb.semantic_text
        block = wb.semantic_text.split(f"TABLE {table}", 1)[1].split("\nTABLE ", 1)[0].split("\n\n", 1)[0]
        for col, typ in cols:
            assert f"\n- {col} {typ}" in block, (table, col)


def test_semantic_layer_has_no_sample_row_no_data_value_and_no_figure(wb):
    text = wb.semantic_text
    assert "SAMPLE ROWS" not in text and not re.search(r"'[A-Z0-9]", text)   # no quoted SQL literal
    assert not re.search(r"\d{3,}", text)                  # no amounts, no document numbers, no dates
    for table in wb.tables:                                 # no value from any data cell longer than a code
        for row in wb.con.sql(f'SELECT * FROM "{table}"').fetchall():
            for v in row:
                if isinstance(v, str) and len(v) > 3:
                    assert v not in text, (table, v)


def test_semantic_layer_is_built_only_from_the_workbook(tmp_path):
    """Built only from the workbook: a described column that is not in the data is left out,
    an undocumented column is listed with its type, other ctx_ sheets become short lists."""
    p = tmp_path / "w.xlsx"
    book = openpyxl.Workbook()
    ws = book.active
    ws.title = "Sales"
    ws.append(["Day", "Amount", "Extra"])
    ws.append([datetime(2026, 1, 2), 5, "x"])
    cols = book.create_sheet("ctx_cols")
    cols.append(["TABLE_NAME", "COLUMN_NAME", "MEANING"])
    cols.append(["Sales", "Amount", "sold, euros"])
    cols.append(["Sales", "Ghost", "not in the data"])
    tabs = book.create_sheet("ctx_tabs")
    tabs.append(["TABLE_NAME", "DESCRIPTION"])
    tabs.append(["Sales", "one row per sale"])
    rules = book.create_sheet("ctx_house_rules")
    rules.append(["RULE"])
    rules.append(["Weeks start on Sunday."])
    book.save(p)
    loaded = load_workbook(p)
    assert loaded.semantic_text == ("TABLE Sales: one row per sale\n- Day DATE\n- Amount BIGINT: sold, euros\n"
                                    "- Extra VARCHAR\n\nHOUSE RULES\n- Weeks start on Sunday.\n")
    assert "Ghost" not in loaded.semantic_text and "euros" not in loaded.schema_text


def test_context_rows_that_name_no_real_table_or_column_are_reported(wb):
    from app.workbook import unmatched_context
    assert wb.unmatched_context == []   # the shipped workbook has none
    cols = {"INV_HDR": [("INV_NO", "VARCHAR"), ("AMT_LC", "BIGINT")]}
    ctx = {"ctx_columns": (["TABLE_NAME", "COLUMN_NAME", "MEANING"],
                           [["inv_hdr", "amt_lc", "ok, any case"], ["INV_HDR", "AMT_LCX", "typo"], ["INV_HDRX", "INV_NO", "typo"]]),
           "ctx_tables": (["TABLE_NAME", "MEANING"], [["INV_HDR", "ok"], ["CN_HDR", "missing"], [None, "blank"]]),
           "ctx_rules": (["RULE"], [["no table column: not checked"]])}
    assert unmatched_context(ctx, cols) == [
        "ctx_columns: column INV_HDR.AMT_LCX is not in the data",
        "ctx_columns: table INV_HDRX is not a data table",
        "ctx_tables: table CN_HDR is not a data table"]
