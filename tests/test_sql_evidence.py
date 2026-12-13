"""The probe table of tests\\sql_evidence.py, checked mistake class by mistake class: every wrong query
below must give another number than the metric on the probe (so the scorer refuses it, whatever the
real workbook gives), and every right variant the same number. This list documents what the probe
catches (Codex re-audit 2, 13 Dec 2026: SUM(DISTINCT) passed on the old probe of unique amounts)."""
from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sql_evidence as ev  # noqa: E402

Q = "BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'"
INV = f"SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT {Q}"
CN = f"SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT {Q}"
RC = f"SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT {Q}"

RIGHT = {
    "cash": [RC, "SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT >= '2026-07-01' AND VAL_DT < '2026-10-01'",
             "SELECT SUM(r.AMT_LC) FROM RCPT r LEFT JOIN INV_HDR i ON i.INV_NO = r.INV_NO "
             "WHERE r.VAL_DT >= DATE '2026-07-01' AND r.VAL_DT <= DATE '2026-09-30'"],
    "credit_notes": [CN, "SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-10-01'"],
    "revenue": [f"SELECT ({INV}) - ({CN})",
                f"SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT {Q}) - COALESCE((SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT {Q}), 0)"],
}

WRONG = {   # class -> query
    "cash": {
        "SUM(DISTINCT)": f"SELECT SUM(DISTINCT AMT_LC) FROM RCPT WHERE VAL_DT {Q}",
        "COUNT": f"SELECT COUNT(*) FROM RCPT WHERE VAL_DT {Q}",
        "AVG": f"SELECT AVG(AMT_LC) FROM RCPT WHERE VAL_DT {Q}",
        "MAX": f"SELECT MAX(AMT_LC) FROM RCPT WHERE VAL_DT {Q}",
        "MIN": f"SELECT MIN(AMT_LC) FROM RCPT WHERE VAL_DT {Q}",
        "includes 1 October": "SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT BETWEEN DATE '2026-07-01' AND DATE '2026-10-01'",
        "drops 30 September": "SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT >= DATE '2026-07-01' AND VAL_DT < DATE '2026-09-30'",
        "drops 1 July": "SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT > DATE '2026-07-01' AND VAL_DT <= DATE '2026-09-30'",
        "includes 30 June": "SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT BETWEEN DATE '2026-06-30' AND DATE '2026-09-30'",
        "no date filter": "SELECT SUM(AMT_LC) FROM RCPT",
        "by invoice date": f"SELECT SUM(r.AMT_LC) FROM RCPT r JOIN INV_HDR i ON i.INV_NO = r.INV_NO WHERE i.DOC_DT {Q}",
        "invoice and value date both": f"SELECT SUM(r.AMT_LC) FROM RCPT r JOIN INV_HDR i ON i.INV_NO = r.INV_NO WHERE i.DOC_DT {Q} AND r.VAL_DT {Q}",
        "invoice amounts through receipts (fan-out)": f"SELECT SUM(i.AMT_LC) FROM RCPT r JOIN INV_HDR i ON i.INV_NO = r.INV_NO WHERE r.VAL_DT {Q}",
        "paid invoices only": f"SELECT SUM(r.AMT_LC) FROM RCPT r JOIN INV_HDR i ON i.INV_NO = r.INV_NO WHERE r.VAL_DT {Q} AND i.STS = 'PD'",
        "one segment": f"SELECT SUM(r.AMT_LC) FROM RCPT r JOIN INV_HDR i ON i.INV_NO = r.INV_NO JOIN CUST c ON c.CUST_ID = i.CUST_ID WHERE r.VAL_DT {Q} AND c.SEG = 'SMB'",
        "invoices instead": INV,
        "revenue instead": f"SELECT ({INV}) - ({CN})",
    },
    "credit_notes": {
        "SUM(DISTINCT)": f"SELECT SUM(DISTINCT AMT_LC) FROM CN_HDR WHERE DOC_DT {Q}",
        "COUNT": f"SELECT COUNT(*) FROM CN_HDR WHERE DOC_DT {Q}",
        "AVG": f"SELECT AVG(AMT_LC) FROM CN_HDR WHERE DOC_DT {Q}",
        "MAX": f"SELECT MAX(AMT_LC) FROM CN_HDR WHERE DOC_DT {Q}",
        "includes 1 October": "SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT <= DATE '2026-10-01' AND DOC_DT >= DATE '2026-07-01'",
        "drops 30 September": "SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-09-30'",
        "drops 1 July": "SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT > DATE '2026-07-01' AND DOC_DT <= DATE '2026-09-30'",
        "includes 30 June": "SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT >= DATE '2026-06-30' AND DOC_DT <= DATE '2026-09-30'",
        "no date filter": "SELECT SUM(AMT_LC) FROM CN_HDR",
        "by invoice date": f"SELECT SUM(c.AMT_LC) FROM CN_HDR c JOIN INV_HDR i ON i.INV_NO = c.INV_NO WHERE i.DOC_DT {Q}",
        "both dates": f"SELECT SUM(c.AMT_LC) FROM CN_HDR c JOIN INV_HDR i ON i.INV_NO = c.INV_NO WHERE i.DOC_DT {Q} AND c.DOC_DT {Q}",
        "returns only": f"SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT {Q} AND RSN_CD = 'RT'",
        "fan-out through receipts": f"SELECT SUM(c.AMT_LC) FROM CN_HDR c JOIN RCPT r ON r.INV_NO = c.INV_NO WHERE c.DOC_DT {Q}",
        "negative sign": f"SELECT -SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT {Q}",
        "receipts instead": RC,
    },
    "revenue": {
        "SUM(DISTINCT) invoices": f"SELECT (SELECT SUM(DISTINCT AMT_LC) FROM INV_HDR WHERE DOC_DT {Q}) - ({CN})",
        "SUM(DISTINCT) credit notes": f"SELECT ({INV}) - (SELECT SUM(DISTINCT AMT_LC) FROM CN_HDR WHERE DOC_DT {Q})",
        "plus credit notes": f"SELECT ({INV}) + ({CN})",
        "invoices only": INV,
        "credit notes by invoice date": f"SELECT ({INV}) - (SELECT SUM(c.AMT_LC) FROM CN_HDR c JOIN INV_HDR i ON i.INV_NO = c.INV_NO WHERE i.DOC_DT {Q})",
        "join fan-out": f"SELECT SUM(i.AMT_LC) - SUM(c.AMT_LC) FROM INV_HDR i JOIN CN_HDR c ON c.INV_NO = i.INV_NO WHERE i.DOC_DT {Q}",
        "left join fan-out": f"SELECT SUM(i.AMT_LC) - COALESCE(SUM(c.AMT_LC), 0) FROM INV_HDR i LEFT JOIN CN_HDR c ON c.INV_NO = i.INV_NO AND c.DOC_DT {Q} WHERE i.DOC_DT {Q}",
        "paid invoices only": f"SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT {Q} AND STS = 'PD') - ({CN})",
        "open invoices left out": f"SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT {Q} AND STS <> 'OP') - ({CN})",
        "includes 1 October": "SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT BETWEEN DATE '2026-07-01' AND DATE '2026-10-01') - (SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT BETWEEN DATE '2026-07-01' AND DATE '2026-10-01')",
        "drops 30 September": "SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-09-30') - (SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-09-30')",
        "no date filters": "SELECT (SELECT SUM(AMT_LC) FROM INV_HDR) - (SELECT SUM(AMT_LC) FROM CN_HDR)",
        "receipts minus credit notes": f"SELECT ({RC}) - ({CN})",
        "one region": f"SELECT (SELECT SUM(i.AMT_LC) FROM INV_HDR i JOIN CUST c ON c.CUST_ID = i.CUST_ID WHERE i.DOC_DT {Q} AND c.RGN = 'CEN') - ({CN})",
        "COUNT": f"SELECT (SELECT COUNT(*) FROM INV_HDR WHERE DOC_DT {Q}) - (SELECT COUNT(*) FROM CN_HDR WHERE DOC_DT {Q})",
    },
}


def probe_value(sql):
    _, probe, _ = ev._books()
    return Decimal(probe.execute(sql).fetchone()[0])


@pytest.mark.parametrize("metric,sql", [(m, q) for m, qs in RIGHT.items() for q in qs])
def test_right_queries_give_the_metric_on_the_probe(metric, sql):
    assert probe_value(sql) == ev.expected(metric)[1]


@pytest.mark.parametrize("metric,kind", [(m, k) for m, ks in WRONG.items() for k in ks])
def test_every_mistake_class_gives_another_number_on_the_probe(metric, kind):
    v = probe_value(WRONG[metric][kind])
    assert v != ev.expected(metric)[1], (metric, kind, v)


@pytest.mark.parametrize("metric,kind", [(m, k) for m, ks in WRONG.items() for k in ks])
def test_every_mistake_class_is_refused_as_evidence(metric, kind):
    """Even when the log claims the right value, the re-run on the probe refuses it."""
    real, _, _ = ev._books()
    v = real.execute(WRONG[metric][kind]).fetchone()[0]
    ok, _ = ev.check([{"sql": WRONG[metric][kind], "result": f"x\n{v}", "ok": True}], metric)
    assert not ok


def test_probe_has_the_traps_it_documents():
    rows = ev.PROBE
    for t, amt in (("INV_HDR", 3), ("CN_HDR", 3), ("RCPT", 3)):
        q3 = [r for r in rows[t] if "2026-07-01" <= r[2] <= "2026-09-30"]
        amounts = [r[amt] for r in q3]
        assert len(amounts) != len(set(amounts)), f"{t}: no duplicate in-period amount (SUM(DISTINCT) trap)"
    assert {r[4] for r in rows["INV_HDR"] if "2026-07-01" <= r[2] <= "2026-09-30"} == {"PD", "OP", "PT"}


@pytest.mark.parametrize("metric", ["revenue", "cash", "credit_notes"])
@pytest.mark.parametrize("shown", ["{v}.0000000000000001", "{v}.5", "{v}1"])
def test_near_misses_in_the_logged_cell_fail_exactly(metric, shown):
    want = ev.expected(metric)[0]
    sql = RIGHT[metric][0]
    ok, _ = ev.check([{"sql": sql, "result": "x\n" + shown.format(v=int(want)), "ok": True}], metric)
    assert not ok


def test_decimal_cell_off_by_a_tiny_fraction_fails():
    want = int(ev.expected("cash")[0])
    sql = f"SELECT CAST({want} AS DECIMAL(38,16)) + CAST('0.0000000000000001' AS DECIMAL(38,16)) AS amount"
    ok, _ = ev.check([{"sql": sql, "result": f"amount\n{want}", "ok": True}], "cash")
    assert not ok
