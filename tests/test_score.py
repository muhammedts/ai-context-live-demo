"""Step 2: the scorer (tests\\score.py) on correct, wrong-figure, missing-period and missing-calculation answers."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from score import score  # noqa: E402

CORRECT = [
    "Revenue for the last quarter (July 1, 2026 to September 30, 2026) was SAR 9.2M, calculated as total invoices minus credit notes issued in that period.",
    "Net invoiced sales for Q3 2026 were SAR 9.2 million: invoices of SAR 10.0M less credit notes of SAR 0.8M.",
    "Period: 2026-07-01 to 2026-09-30. I summed all invoice amounts, then subtracted the credit note amounts. Revenue: SAR 9,200,000.",
    "**SAR 9.2M** for July–September 2026 (invoices SAR 10.0M − credit notes SAR 0.8M).",
    "Revenue last quarter (1 July 2026 – 30 September 2026) was 9200000 SAR: total invoiced amount net of credit notes.",
    "In the third quarter of 2026 revenue was SAR 9.20M, computed as 10,000,000 - 800,000 (invoices minus credit notes).",
]


@pytest.mark.parametrize("answer", CORRECT)
def test_correct_answers_pass(answer):
    assert score(answer) == {"figure": True, "period": True, "calculation": True, "passed": True}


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


def test_scorer_command_line(capsys):
    import subprocess
    out = subprocess.run([sys.executable, str(Path(__file__).parent / "score.py"), CORRECT[0]],
                         capture_output=True, text=True, check=True).stdout
    assert "'passed': True" in out
