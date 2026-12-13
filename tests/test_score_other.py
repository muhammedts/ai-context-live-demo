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
    "Credit notes dated 2026-07-01 to 2026-09-30 reduced revenue by 0.8 million SAR.",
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
    import re
    presets = re.findall(r"'([^']+\?)'", open(Path(__file__).resolve().parents[1] / "web" / "app.js",
                                               encoding="utf-8").read().split("questions", 1)[1][:600])
    assert presets and all(q in SCORERS for q in presets), presets
