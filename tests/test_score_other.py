"""The scorers of the cash and segment preset questions (tests\\score.py), same strictness as revenue."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import SCORERS, score_cash, score_credit, score_segment  # noqa: E402


@pytest.mark.parametrize("answer", [
    "We collected SAR 7.6M in cash during the last quarter (July 1, 2026 to September 30, 2026), calculated by "
    "summing all receipt amounts where the value date falls within that period.",
    "7.6 million SAR, collected in the period 2026-07-01 to 2026-09-30, calculated as the sum of all bank receipts "
    "where the value date falls within this quarter.",
    "Cash collected in Q3 2026 was SAR 7,600,000: the total of bank receipts by value date (this is not revenue).",
])
def test_cash_correct_answers_pass(answer):
    s = score_cash(answer)
    assert s["passed"], s["reasons"]


@pytest.mark.parametrize("answer", [
    "The total cash collected last quarter (July 15, 2026, to October 14, 2026) was 8,357,841, the sum of receipts.",
    "Cash collected in Q3 2026 was SAR 9.2M: invoices minus credit notes.",
    "Cash collected in Q3 2026 was SAR 7.6M, the sum of receipts plus invoices.",
    "Cash collected in Q3 2026 was SAR 7.6M from bank receipts; revenue was SAR 9.2M.",
    "We collected SAR 7.6M in Q3 2025 from bank receipts.",
    "Q3 2026 receipts were SAR 7.6M (07/15/2026 to 09/30/2026).",
    "The forecast for Q3 2026 cash collected is SAR 7.6M from receipts.",
])
def test_cash_wrong_answers_fail(answer):
    assert not score_cash(answer)["passed"]


@pytest.mark.parametrize("answer", [
    "The SMB segment brought the most revenue in Q3 2026: SAR 4.3M (invoices minus credit notes), ahead of ENT "
    "(SAR 4.0M) and GOV (SAR 1.0M).",
    "Small and medium businesses (SMB) led last quarter (July 1 to September 30, 2026) with SAR 4,250,459 of "
    "revenue, calculated as invoices minus credit notes per segment.",
])
def test_segment_correct_answers_pass(answer):
    s = score_segment(answer)
    assert s["passed"], s["reasons"]


@pytest.mark.parametrize("answer", [
    "The SMB customer segment brought the most revenue last quarter, with a total of 777,632, summing invoice "
    "amounts between July 15, 2025, and October 14, 2025.",
    "The Government (GOV) segment brought the most revenue in Q3 2026, with SAR 12.4 million: invoices minus "
    "credit notes.",
    "ENT, GOV and SMB each brought SAR 9.2M of revenue in Q3 2026 (invoices minus credit notes).",
    "Enterprise led in Q3 2026 with SAR 4.0M; SMB had SAR 4.3M (invoices minus credit notes).",
    "SMB brought the most revenue in Q3 2026: SAR 4.6M of invoices.",
    "SMB brought the most revenue in Q3 2026, SAR 4.3M, from bank receipts.",
])
def test_segment_wrong_answers_fail(answer):
    assert not score_segment(answer)["passed"]


@pytest.mark.parametrize("answer", [
    "Credit notes reduced revenue by SAR 0.8M in the last quarter (July 1 to September 30, 2026): the total of "
    "credit notes by their document date.",
    "In Q3 2026 credit notes took SAR 800,000 off revenue: invoices of SAR 10.0M became SAR 9.2M of revenue.",
])
def test_credit_correct_answers_pass(answer):
    s = score_credit(answer)
    assert s["passed"], s["reasons"]


@pytest.mark.parametrize("answer", [
    "Credit notes reduced revenue by SAR 0.9M in Q3 2026.",
    "Credit notes reduced revenue by SAR 0.8M between July 15 and October 14, 2026.",
    "Credit notes reduced revenue by SAR 0.8M in Q3 2026, and receipts by SAR 7.6M.",
    "Revenue was reduced by SAR 0.8M in Q3 2026 by bank receipts.",
    "Credit notes reduced revenue by SAR 0.8M in Q3 2025.",
])
def test_credit_wrong_answers_fail(answer):
    assert not score_credit(answer)["passed"]


def test_every_preset_question_has_a_scorer():
    import yaml
    presets = yaml.safe_load(open(Path(__file__).resolve().parents[1] / "config.yaml", encoding="utf-8"))["questions"]
    assert len(presets) == 3 and all(q in SCORERS for q in presets), presets


def test_the_page_shows_no_suggested_questions():
    """Tarek types the question on stage (13 Dec 2026): no chips, the empty state keeps a hint."""
    root = Path(__file__).resolve().parents[1] / "web"
    page = "".join(open(root / f, encoding="utf-8").read() for f in ("index.html", "app.js", "styles.css"))
    assert "chip" not in page and "questions:" not in page
    assert 'class="empty__hint"' in page


def test_the_page_never_says_no_date_filter_and_names_a_no_query_answer():
    """Astra review A1/A5: unknown periods say "No period extracted", and an answer with no query says so."""
    page = open(Path(__file__).resolve().parents[1] / "web" / "app.js", encoding="utf-8").read()
    assert "no date filter" not in page.lower()
    assert "No workbook query: this figure was not computed from the data" in page
    assert "No period extracted — see the SQL" in page


# ---------------------------------------------------------------- step 2/5 audit (13 Dec 2026): Codex's cases and siblings
# The model's own queries, as the run log has them, prove the calculation when the text does not.
CASH_SQL = [{"sql": "SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT >= DATE '2026-07-01' AND VAL_DT <= DATE '2026-09-30'",
             "result": "SUM(AMT_LC)\n7600000", "ok": True}]
CREDIT_SQL = [{"sql": "SELECT SUM(AMT_LC) AS T FROM CN_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT <= DATE '2026-09-30'",
               "result": "T\n800000", "ok": True}]
REVENUE_SQL = [{"sql": "SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT BETWEEN DATE '2026-07-01' AND DATE "
                       "'2026-09-30') - (SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT BETWEEN DATE '2026-07-01' AND "
                       "DATE '2026-09-30') AS R", "result": "R\n9200000", "ok": True}]
OK_REVENUE = ("Revenue last quarter (July 1 to September 30, 2026) was SAR 9.2M: invoices minus credit notes.")


@pytest.mark.parametrize("answer", [
    "Cash collected in Q3 2026 was SAR 7.6M.",                                                       # Codex: no calculation
    "Cash collected in Q3 2026 was SAR 7.6M: the total of bank receipts by posting date.",           # Codex: posting date
    "Cash collected in Q3 2026 was SAR 7.6M plus SAR 50,000, the total of receipts by value date.",  # Codex: extra 50,000
    "Cash collected in Q3 2026 was SAR 7.6M, the receipts by value date, plus 50k of late payments.",
    "Cash collected in Q3 2026 was SAR 7.6M: the receipts by value date, adding SAR 5,000 of fees.",
    "Cash collected in Q3 2026 was SAR 7.6M, the receipts by due date.",
    "Cash collected in Q3 2026 was SAR 7.6M: receipts counted by their invoice date.",
    "Cash collected in Q3 2026 was SAR 7.6M, the sum of receipts by the date of payment.",
    "SAR 7.6M is only a comparison; we collected SAR 8.4M from receipts by value date in Q3 2026.",
])
def test_cash_audit_cases_fail(answer):
    assert not score_cash(answer)["passed"], answer


def test_cash_short_answer_passes_with_the_models_receipts_query():
    a = "The cash collected last quarter (July 1, 2026 to September 30, 2026) was SAR 7.6 million."
    assert not score_cash(a)["passed"]                                   # text alone shows no calculation
    assert score_cash(a, CASH_SQL)["passed"], score_cash(a, CASH_SQL)["reasons"]


@pytest.mark.parametrize("queries", [
    [{"sql": "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT <= DATE '2026-09-30'",
      "result": "S\n7600000", "ok": True}],                                                   # wrong table
    [{"sql": "SELECT SUM(AMT_LC) FROM RCPT r JOIN INV_HDR i ON r.INV_NO = i.INV_NO WHERE i.DOC_DT >= DATE '2026-07-01' "
             "AND i.DOC_DT <= DATE '2026-09-30'", "result": "S\n7600000", "ok": True}],         # by invoice date
    [{"sql": "SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT >= DATE '2026-07-15' AND VAL_DT <= DATE '2026-10-14'",
      "result": "S\n7600000", "ok": True}],                                                   # wrong dates
    [{"sql": "SELECT COUNT(*) FROM RCPT", "result": "312", "ok": True}],                   # no query gives 7.6M
])
def test_cash_wrong_query_fails(queries):
    a = "The cash collected last quarter (July 1, 2026 to September 30, 2026) was SAR 7.6 million."
    assert not score_cash(a, queries)["passed"]


@pytest.mark.parametrize("answer", [
    # Codex: 0.8M called a comparison, 9.2M claimed as the actual reduction
    "In Q3 2026, SAR 0.8M is only a comparison; the actual reduction from credit notes is SAR 9.2M.",
    "Credit notes reduced revenue by SAR 9.2M in Q3 2026 (SAR 0.8M is for reference only).",
    "The reduction from credit notes in Q3 2026 was SAR 10.0M; credit notes total SAR 0.8M.",
    "Credit notes reduced revenue by SAR 0.8M in Q3 2026, grouped by the original sale date.",        # Codex
    "Credit notes reduced revenue by SAR 0.8M in Q3 2026, counted by the invoice date.",
    "Credit notes reduced revenue by SAR 0.8M in Q3 2026, by posting date of the credit notes.",
    "Credit notes reduced revenue by SAR 0.8M in Q3 2026, assigned to the quarter of the original invoice.",
    "Credit notes reduced revenue by SAR 0.8M in Q3 2026.",                                         # Codex: no calculation
    "Credit notes dated 2026-07-01 to 2026-09-30 reduced revenue by 0.8 million SAR.",
    "Credit notes reduced revenue by SAR 0.8M in Q3 2026, the total of credit notes plus SAR 20,000 of fees.",
    "Credit notes reduced revenue by SAR 0.8M in Q3 2026: the sum of credit notes; revenue was SAR 9.4M.",
])
def test_credit_audit_cases_fail(answer):
    assert not score_credit(answer)["passed"], answer


def test_credit_short_answer_passes_with_the_models_credit_note_query():
    a = "Credit notes reduced revenue by 800,000 SAR in the last quarter (July 1, 2026 to September 30, 2026)."
    assert not score_credit(a)["passed"]
    assert score_credit(a, CREDIT_SQL)["passed"], score_credit(a, CREDIT_SQL)["reasons"]


def test_credit_query_joined_to_invoice_dates_fails():
    a = "Credit notes reduced revenue by 800,000 SAR in the last quarter (July 1, 2026 to September 30, 2026)."
    q = [{"sql": "SELECT SUM(c.AMT_LC) FROM CN_HDR c JOIN INV_HDR i ON c.INV_NO = i.INV_NO WHERE i.DOC_DT >= "
                 "DATE '2026-07-01' AND i.DOC_DT <= DATE '2026-09-30'", "result": "S\n800000", "ok": True}]
    assert not score_credit(a, q)["passed"]


def test_credit_context_figures_in_their_roles_pass():
    a = ("Credit notes reduced revenue by SAR 0.8M in Q3 2026 (July 1 to September 30, 2026): invoices of SAR 10.0M "
         "less SAR 0.8M of credit notes gave revenue of SAR 9.2M.")
    s = score_credit(a)
    assert s["passed"], s["reasons"]


@pytest.mark.parametrize("answer", [
    OK_REVENUE.replace("invoices minus credit notes", "invoice amounts by due date minus credit notes"),   # Codex
    OK_REVENUE.replace("invoices minus credit notes", "invoices by posting date minus credit notes"),
    OK_REVENUE.replace("invoices minus credit notes", "invoices minus credit notes, by receipt date"),
    "Revenue in Q3 2026 was SAR 9.2M (invoices minus credit notes); SAR 9.2M is only a comparison, the actual revenue is SAR 9.5M.",
    OK_REVENUE + " Add SAR 30,000 of late fees.",
])
def test_revenue_audit_cases_fail(answer):
    from score import score
    assert not score(answer)["passed"], answer


def test_revenue_with_the_models_query():
    from score import score
    assert score(OK_REVENUE)["passed"]
    assert score(OK_REVENUE, REVENUE_SQL)["passed"], score(OK_REVENUE, REVENUE_SQL)["reasons"]
    by_receipts = [{"sql": "SELECT SUM(AMT_LC) FROM RCPT WHERE VAL_DT BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'",
                    "result": "9200000", "ok": True}]
    assert not score(OK_REVENUE, by_receipts)["passed"]
    two = [{"sql": "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'",
            "result": "S\n10000000", "ok": True},
           {"sql": "SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'",
            "result": "S\n800000", "ok": True}]
    assert score(OK_REVENUE, two)["passed"], score(OK_REVENUE, two)["reasons"]
