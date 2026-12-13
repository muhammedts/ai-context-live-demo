"""Codex's re-audit probes of 13 December 2026 (step-2-5-reaudit.md) and their siblings, for all three
preset scorers: competing money amounts of any size and shape, SQL evidence that must compute the
metric for exactly Q3 2026 (checked by re-running the query on the workbook and a probe table), the
answer only in a column heading, and role-bound context figures."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import score, score_cash, score_credit  # noqa: E402

CASES = {   # scorer, value, stem, calculation text, table, date column
    "revenue": (score, 9_200_000, "Revenue was SAR 9.2M for Q3 2026", ", calculated as invoices minus credit notes.",
                "INV_HDR", "DOC_DT"),
    "cash": (score_cash, 7_600_000, "Cash collected was SAR 7.6M for Q3 2026", ", summing bank receipts by value date.",
             "RCPT", "VAL_DT"),
    "credit": (score_credit, 800_000, "Credit notes reduced revenue by SAR 0.8M for Q3 2026",
               ", summing credit notes by their own document date.", "CN_HDR", "DOC_DT"),
}
KINDS = list(CASES)


def where(col, lo=">= DATE '2026-07-01'", hi="<= DATE '2026-09-30'"):
    return f"{col} {lo} AND {col} {hi}"


def query(kind, lo=">= DATE '2026-07-01'", hi="<= DATE '2026-09-30'", table=None, col=None):
    _, _, _, _, t, d = CASES[kind]
    t, d = table or t, col or d
    one = f"SELECT SUM(AMT_LC) FROM {t} WHERE {where(d, lo, hi)}"
    if kind == "revenue":
        return f"SELECT ({one}) - (SELECT SUM(AMT_LC) FROM CN_HDR WHERE {where('DOC_DT', lo, hi)}) AS revenue"
    return one


def ev(sql, value, ok=True, heading="amount"):
    return [{"sql": sql, "result": f"{heading}\n{value}", "ok": ok}]


def answer(kind):     # the short answer: the calculation must come from the query
    f, v, stem, calc, *_ = CASES[kind]
    return stem + "." if kind != "revenue" else stem + "."


@pytest.mark.parametrize("kind", KINDS)
def test_text_controls(kind):
    f, v, stem, calc, *_ = CASES[kind]
    assert f(stem + calc)["passed"], f(stem + calc)["reasons"]
    assert not f(stem + ".")["passed"]                              # no calculation, no query


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("tail", [
    " The competing total is SAR 999.", " The competing total is SAR 12.50.", " The competing total is SAR 2026.",
    " Another SAR 50,000 was found.", " There is also 999 SAR.", " Add 12.5 riyals.", " Plus SR 450.",
    " Plus \ufdfc 300.", " A total of 999 is also shown.", " The amount was 12.75.", " Another 50k came in.",
    " Then SAR 1,234.56 more.", " (SAR 7) extra.",
])
def test_any_competing_money_amount_fails(kind, tail):
    f, v, stem, calc, *_ = CASES[kind]
    assert not f(stem + calc + tail)["passed"], stem + calc + tail


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("lo,hi", [
    (">= DATE '2026-07-01'", "<= DATE '2026-09-30'"),
    (">= DATE '2026-07-01'", "< DATE '2026-10-01'"),
    (">= '2026-07-01'", "< '2026-10-01'"),
])
def test_exact_q3_queries_pass(kind, lo, hi):
    f, v, *_ = CASES[kind]
    s = f(answer(kind), ev(query(kind, lo, hi), v))
    assert s["passed"], s["reasons"]


@pytest.mark.parametrize("kind", KINDS)
def test_between_query_passes(kind):
    f, v, *_ = CASES[kind]
    sql = query(kind).replace(">= DATE '2026-07-01' AND", "BETWEEN DATE '2026-07-01' AND").replace(
        "BETWEEN DATE '2026-07-01' AND " + CASES[kind][5] + " <= ", "BETWEEN DATE '2026-07-01' AND ")
    s = f(answer(kind), ev(sql, v))
    assert s["passed"], (sql, s["reasons"])


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("lo,hi", [
    (">= DATE '2026-07-01'", "<= DATE '2026-10-01'"),     # includes 1 October
    (">= DATE '2026-07-01'", "< DATE '2026-10-02'"),      # includes 1 October
    (">= DATE '2026-07-01'", "< DATE '2026-09-30'"),      # drops 30 September
    ("> DATE '2026-07-01'", "<= DATE '2026-09-30'"),      # drops 1 July
    (">= DATE '2026-06-30'", "<= DATE '2026-09-30'"),     # includes 30 June
    (">= DATE '2026-07-15'", "<= DATE '2026-10-14'"),     # the wrong quarter
])
def test_queries_with_wrong_bounds_fail(kind, lo, hi):
    f, v, *_ = CASES[kind]
    # the log claims the right value; re-running the query on the workbook and the probe decides
    assert not f(answer(kind), ev(query(kind, lo, hi), v))["passed"]


@pytest.mark.parametrize("kind", KINDS)
def test_between_with_october_1_fails(kind):
    f, v, *_ = CASES[kind]
    d = CASES[kind][5]
    sql = query(kind).replace(f"{d} >= DATE '2026-07-01' AND {d} <= DATE '2026-09-30'",
                              f"{d} BETWEEN DATE '2026-07-01' AND DATE '2026-10-01'")
    assert "2026-10-01" in sql
    assert not f(answer(kind), ev(sql, v))["passed"]


@pytest.mark.parametrize("kind", KINDS)
def test_answer_only_in_column_heading_fails(kind):
    f, v, *_ = CASES[kind]
    assert not f(answer(kind), [{"sql": query(kind), "result": f"column_{v}\n7", "ok": True}])["passed"]
    assert not f(answer(kind), [{"sql": f"SELECT 7 AS \"{v}\"", "result": f"{v}\n7", "ok": True}])["passed"]


@pytest.mark.parametrize("kind", KINDS)
def test_unfiltered_sum_with_dates_displayed_fails(kind):
    f, v, *_ = CASES[kind]
    _, _, _, _, t, d = CASES[kind]
    sql = f"SELECT SUM(AMT_LC), MIN({d}), DATE '2026-07-01', DATE '2026-09-30' FROM {t}"
    assert not f(answer(kind), ev(sql, v))["passed"]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("bad", ["near", "wrong_table", "failed", "unrelated", "refused"])
def test_other_bad_evidence_fails(kind, bad):
    f, v, *_ = CASES[kind]
    q = {"near": ev(query(kind), v + 49_999),                      # the log shows another number
         "wrong_table": ev(query(kind, table="CUST" if kind != "revenue" else "RCPT",
                                 col="VAL_DT" if kind == "revenue" else None), v),
         "failed": ev(query(kind), v, ok=False),
         "unrelated": ev("SELECT 42 FROM CUST", v),
         "refused": ev("DROP TABLE RCPT", v)}[bad]
    assert not f(answer(kind), q)["passed"]


def test_credit_notes_filtered_by_invoice_date_fail():
    sql = ("SELECT SUM(c.AMT_LC) FROM CN_HDR c JOIN INV_HDR i ON c.INV_NO = i.INV_NO "
           "WHERE i.DOC_DT >= DATE '2026-07-01' AND i.DOC_DT <= DATE '2026-09-30'")
    assert not score_credit(answer("credit"), ev(sql, 800_000))["passed"]


def test_revenue_sql_alone_supplies_the_calculation():
    a = "Revenue was SAR 9.2M for Q3 2026."
    assert not score(a)["passed"]
    s = score(a, ev(query("revenue"), 9_200_000))
    assert s["passed"], s["reasons"]


def test_revenue_query_without_the_subtraction_fails():
    sql = "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT <= DATE '2026-09-30'"
    assert not score("Revenue was SAR 9.2M for Q3 2026.", ev(sql, 9_200_000))["passed"]


def test_revenue_two_queries_pass():
    q = (ev("SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-10-01'", 10_000_000)
         + ev("SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-10-01'", 800_000))
    s = score("Revenue was SAR 9.2M for Q3 2026.", q)
    assert s["passed"], s["reasons"]


@pytest.mark.parametrize("a", [
    "Credit notes reduced revenue by SAR 0.8M for Q3 2026, summing credit notes by their own document date.",
    "Credit notes reduced revenue by SAR 0.8M for Q3 2026, as the sum of credit notes by their own document date.",
    "Credit notes reduced revenue by SAR 0.8M for Q3 2026, totalling the credit notes by their document date.",
])
def test_credit_calculation_phrasings_pass(a):
    assert score_credit(a)["passed"], score_credit(a)["reasons"]


@pytest.mark.parametrize("tail", [
    " Invoices totaled SAR 9.2M as revenue fell.",                  # Codex: 9.2M given as invoices
    " Revenue was SAR 10.0M before credit notes.",                 # 10.0M given as revenue
    " Net revenue of SAR 10.0M remained.",
    " Invoices of SAR 9.2M became revenue of SAR 10.0M.",
])
def test_credit_context_figures_in_the_wrong_role_fail(tail):
    a = "Credit notes reduced revenue by SAR 0.8M for Q3 2026, summing credit notes by their own document date." + tail
    assert not score_credit(a)["passed"], a


@pytest.mark.parametrize("tail", [
    " Invoices of SAR 10.0M became revenue of SAR 9.2M.",
    " Gross invoices were SAR 10.0M and net revenue SAR 9.2M.",
])
def test_credit_context_figures_in_their_roles_pass(tail):
    a = "Credit notes reduced revenue by SAR 0.8M for Q3 2026, summing credit notes by their own document date." + tail
    assert score_credit(a)["passed"], score_credit(a)["reasons"]


# ---------------------------------------------------------------- Codex re-audit 2 (13 Dec 2026)

@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("tail", [
    " The actual total was nine million Saudi riyals.",
    " A competing total was nine hundred ninety-nine Saudi riyals.",
    " Another half a million riyals came in.",
    " The other figure is two point five million.",
    " Another twelve thousand SAR was found.",
    " A further one hundred and twenty thousand riyals.",
    " The figure above is for comparison only.",
    " The actual reduction was different.",
])
def test_amounts_in_words_and_retractions_fail(kind, tail):
    f, v, stem, calc, *_ = CASES[kind]
    assert not f(stem + calc + tail)["passed"], stem + calc + tail


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("tail", [" It took two steps and three queries.", " One query was enough."])
def test_ordinary_number_words_still_pass(kind, tail):
    f, v, stem, calc, *_ = CASES[kind]
    s = f(stem + calc + tail)
    assert s["passed"], (stem + calc + tail, s["reasons"])


def test_revenue_repeated_in_the_role_of_invoices_fails():
    a = "Revenue was SAR 9.2M for Q3 2026, calculated as invoices minus credit notes. Invoices totaled SAR 9.2M as revenue fell."
    assert not score(a)["passed"]


@pytest.mark.parametrize("a", [
    "Revenue was SAR 9.2M for Q3 2026: invoices SAR 10.0M minus credit notes SAR 0.8M = SAR 9.2M.",
    "Revenue for invoices dated 1 July to 30 September 2026 was SAR 9.2M: invoices minus credit notes.",
    "Revenue was nine point two million riyals for Q3 2026, calculated as invoices minus credit notes.",
])
def test_revenue_valid_repeats_and_words_pass(a):
    s = score(a)
    assert s["passed"], s["reasons"]
