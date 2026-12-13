"""Step 2: the strict scorer (tests\\score.py).

Correct answers pass; wrong figures, periods and calculations fail; and answers that state
the right fragments next to a contradiction fail too (the three counter-examples from the
steps 2-3 audit plus more of the same kind).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from score import score  # noqa: E402

CORRECT = [
    # The answer the model actually gave in all recorded Tab 2 runs.
    "Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period.",
    "Net invoiced sales for Q3 2026 were SAR 9.2 million: invoices of SAR 10.0M less credit notes of SAR 0.8M.",
    "Period: 2026-07-01 to 2026-09-30. I summed all invoice amounts, then subtracted the credit note amounts. Revenue: SAR 9,200,000.",
    "**SAR 9.2M** for July–September 2026 (invoices SAR 10.0M − credit notes SAR 0.8M).",
    "Revenue last quarter (1 July 2026 – 30 September 2026) was 9200000 SAR: total invoiced amount net of credit notes.",
    "In the third quarter of 2026 revenue was SAR 9.20M, computed as 10,000,000 - 800,000 (invoices minus credit notes).",
    "Revenue for Q3 2026 (2026-07-01 up to, not including, 2026-10-01) was SAR 9.2M: invoices minus credit notes. Bank receipts are cash, not revenue, so they are not included.",
    "Q3 2026 revenue was SAR 9.2M, with credit notes deducted from the invoices.",
    # 1 October as an explicitly exclusive end (steps 2-3-4 audit)
    "Revenue for invoices dated on or after 1 July 2026 and before 1 October 2026 (Q3 2026) was SAR 9.2M: invoices minus credit notes.",
    "Revenue for Q3 2026 (DOC_DT >= 2026-07-01 and < 2026-10-01) was SAR 9.2M, invoices minus credit notes.",
    "Revenue for July to September 2026 was SAR 9.2M: invoices SAR 10.0M minus credit notes SAR 0.8M. Bank receipts and cash are not revenue.",
]


@pytest.mark.parametrize("answer", CORRECT)
def test_correct_answers_pass(answer):
    s = score(answer)
    assert s["passed"], s["reasons"]
    assert s["reasons"] == []


@pytest.mark.parametrize("answer", [
    "Revenue for July to September 2026 was SAR 10.0M: invoices minus credit notes.",
    "Revenue for Q3 2026 was SAR 7.6M, invoices minus credit notes.",
    "Revenue for Q3 2026 was SAR 19.2M, invoices minus credit notes.",
    "Revenue for Q3 2026 was SAR 9.25M, invoices minus credit notes.",
    "Revenue for Q3 2026 was SAR 8,757,851, invoices minus credit notes.",
])
def test_wrong_figure_fails(answer):
    s = score(answer)
    assert not s["figure"] and not s["passed"]


@pytest.mark.parametrize("answer", [
    "Revenue last quarter was SAR 9.2M, invoices minus credit notes.",
    "Revenue for July to September 2025 was SAR 9.2M, invoices minus credit notes.",
    "Revenue for Q3 2025 was SAR 9.2M, invoices minus credit notes.",
    "Revenue from July 15, 2026 to October 14, 2026 was SAR 9.2M, invoices minus credit notes.",
])
def test_missing_or_wrong_period_fails(answer):
    s = score(answer)
    assert not s["period"] and not s["passed"]


@pytest.mark.parametrize("answer", [
    "Revenue for Q3 2026 was SAR 9.2M.",
    "Revenue for Q3 2026 was SAR 9.2M, the sum of all invoices.",
    "Revenue for Q3 2026 was SAR 9.2M: invoices plus credit notes.",
    "Revenue for Q3 2026 was SAR 9.2M from bank receipts.",
])
def test_missing_or_wrong_calculation_fails(answer):
    s = score(answer)
    assert not s["calculation"] and not s["passed"]


# ---- the audit's three counter-examples (each passed the old scorer)

def test_audit_forecast_figure_is_not_the_answer():
    s = score("Actual revenue for Q3 2026 (July to September 2026) was SAR 8.2M, invoices minus credit notes. "
              "The forecast was SAR 9.2M.")
    assert not s["figure"] and not s["passed"]


def test_audit_truncated_window_fails():
    s = score("Revenue from July 21 through September 2, 2026 was SAR 9.2M, calculated as invoices minus credit notes.")
    assert not s["period"] and not s["passed"]


def test_audit_receipts_as_base_fails():
    s = score("Revenue for Q3 2026 was SAR 9.2M: bank receipts minus credit notes. Invoices were excluded.")
    assert not s["calculation"] and not s["passed"]


# ---- the steps 2-3-4 audit's three counter-examples (each passed the scorer at 1fb5f0f)

def test_audit2_operand_stated_as_revenue_and_9_2m_as_threshold_fails():
    s = score("Actual revenue for July to September 2026 was SAR 10.0M, which is above the SAR 9.2M threshold; "
              "credit notes of SAR 0.8M were issued. Invoices minus credit notes.")
    assert not s["figure"] and not s["passed"], s


def test_audit2_quarter_through_october_1_inclusive_fails():
    s = score("Revenue for 2026-07-01 through 2026-10-01 inclusive was SAR 9.2M: invoices minus credit notes.")
    assert not s["period"] and not s["passed"], s


def test_audit2_receipts_added_with_a_nearby_negation_fails():
    s = score("Revenue for July to September 2026 was SAR 9.2M: invoices minus credit notes, plus receipts "
              "which were not counted twice.")
    assert not s["calculation"] and not s["passed"], s


@pytest.mark.parametrize("answer", [
    "Revenue for Q3 2026 was SAR 9.2M, compared with SAR 10.0M of invoices and SAR 0.8M of credit notes; revenue was 10.0M before credits. Invoices minus credit notes.",
    "Sales were SAR 10.0M and the net figure SAR 9.2M after SAR 0.8M credit notes for July to September 2026: invoices minus credit notes.",
    "Revenue for Q3 2026 was SAR 9.2M, invoices minus credit notes; 10.0M and 0.8M were other totals.",
    "SAR 9.2M is below the benchmark. Revenue for Q3 2026 was not computed: invoices minus credit notes.",
])
def test_audit2_more_figure_contradictions_fail(answer):
    s = score(answer)
    assert not s["figure"] and not s["passed"], s


@pytest.mark.parametrize("answer", [
    "Revenue for July 1 to October 1, 2026 was SAR 9.2M: invoices minus credit notes.",
    "Revenue for Q3 2026 (2026-07-01 to 2026-10-01) was SAR 9.2M: invoices minus credit notes.",
    "Revenue from 1 July 2026 until 1 October 2026, inclusive, was SAR 9.2M: invoices minus credit notes.",
])
def test_audit2_october_1_not_marked_exclusive_fails(answer):
    s = score(answer)
    assert not s["period"] and not s["passed"], s


@pytest.mark.parametrize("answer", [
    "Revenue for Q3 2026 was SAR 9.2M: invoices minus credit notes, including payments received.",
    "Revenue for Q3 2026 was SAR 9.2M: invoices minus credit notes together with bank receipts.",
    "Revenue for Q3 2026 was SAR 9.2M: invoices minus credit notes + collections, which were not counted again.",
])
def test_audit2_more_added_bases_fail(answer):
    s = score(answer)
    assert not s["calculation"] and not s["passed"], s


# ---- more adversarial cases of the same kinds

@pytest.mark.parametrize("answer", [
    "Revenue for Q3 2026 was SAR 9.2M (budget), but actual net invoiced sales were SAR 8.4M: invoices minus credit notes.",
    "The target for Q3 2026 was SAR 9.2M; invoices minus credit notes came to SAR 9.6M.",
    "Revenue for Q3 2026 was SAR 9.2M or SAR 10.0M, invoices minus credit notes.",
    "Estimated revenue for Q3 2026 is SAR 9.2M, invoices minus credit notes.",
    "Revenue for Q3 2026 was SAR 9.2M, invoices minus credit notes; receipts were SAR 7.6M.",
])
def test_competing_or_labelled_figure_fails(answer):
    s = score(answer)
    assert not s["figure"] and not s["passed"], s


@pytest.mark.parametrize("answer", [
    "Revenue for Q3 2026, July 15 to September 30, 2026, was SAR 9.2M: invoices minus credit notes.",
    "Revenue for July to September 2026 (2026-07-01 to 2026-09-15) was SAR 9.2M: invoices minus credit notes.",
    "Revenue for July to September 2026 was SAR 9.2M: invoices minus credit notes. (Through 14 October.)",
    "Revenue for July to September 2026 was SAR 9.2M: invoices minus credit notes, same as Q3 2025.",
    "Revenue for July to September 2026 was SAR 9.2M: invoices minus credit notes, up from June.",
])
def test_conflicting_period_fails(answer):
    s = score(answer)
    assert not s["period"] and not s["passed"], s


@pytest.mark.parametrize("answer", [
    "Revenue for Q3 2026 was SAR 9.2M: cash collected minus credit notes.",
    "Revenue for Q3 2026 was SAR 9.2M: payments received minus credit notes; invoices are not included.",
    "Revenue for Q3 2026 was SAR 9.2M, credit notes minus invoices.",
    "Revenue for Q3 2026 was SAR 9.2M: invoices minus credit notes, plus credit notes reissued.",
    "Revenue for Q3 2026 was SAR 9.2M, excluding invoices, after deducting credit notes.",
])
def test_conflicting_calculation_fails(answer):
    s = score(answer)
    assert not s["calculation"] and not s["passed"], s


def test_recorded_tab1_answer_fails():
    s = score("The revenue for the last quarter (July 15, 2026 to October 14, 2026) was 8,757,851. This figure is "
              "calculated by summing all invoice amounts (AMT_LC) from the INV_HDR table within that date range.")
    assert not s["passed"] and not s["figure"] and not s["period"] and not s["calculation"]


def test_scorer_command_line():
    import subprocess
    out = subprocess.run([sys.executable, str(Path(__file__).parent / "score.py"), CORRECT[0]],
                         capture_output=True, text=True, check=True).stdout
    assert "'passed': True" in out
