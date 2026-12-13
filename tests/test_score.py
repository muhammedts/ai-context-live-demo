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


# ---- the steps 2-4 re-audit: a right "Q3 2026" label next to a wrong numeric date range

def test_reaudit_slash_range_inside_the_quarter_fails():
    s = score("Revenue for Q3 2026 (07/15/2026 to 09/29/2026) was SAR 9.2M: invoices minus credit notes.")
    assert not s["period"] and not s["passed"], s


def test_reaudit_slash_range_through_october_1_inclusive_fails():
    s = score("Revenue for Q3 2026 (07/01/2026 through 10/01/2026 inclusive) was SAR 9.2M: invoices minus credit notes.")
    assert not s["period"] and not s["passed"], s


# A generated grid: the same answer with its period written in many date formats. Only the
# real quarter (1 July to 30 September 2026, or to 1 October exclusive) may pass.
def _fmt(fmt: str, m: int, d: int) -> str:
    names = {6: ("June", "Jun"), 7: ("July", "Jul"), 9: ("September", "Sep"), 10: ("October", "Oct"), 8: ("August", "Aug")}
    ordinal = lambda n: f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
    return {"iso": f"2026-{m:02d}-{d:02d}", "ymd/": f"2026/{m:02d}/{d:02d}", "mdy/": f"{m:02d}/{d:02d}/2026",
            "dmy/": f"{d:02d}/{m:02d}/2026", "dmy.": f"{d:02d}.{m:02d}.2026", "dmy-": f"{d}-{m}-2026",
            "mdy-short": f"{m}/{d}/26", "long": f"{names[m][0]} {d}, 2026", "abbr": f"{names[m][1]} {d} 2026",
            "ordinal": f"{ordinal(d)} of {names[m][0]} 2026", "day-month": f"{d} {names[m][1]} 2026"}[fmt]


FORMATS = ["iso", "ymd/", "mdy/", "dmy/", "dmy.", "dmy-", "mdy-short", "long", "abbr", "ordinal", "day-month"]


def _answer(period: str) -> str:
    return f"Revenue for Q3 2026 ({period}) was SAR 9.2M: invoices minus credit notes."


@pytest.mark.parametrize("fmt", FORMATS)
def test_grid_the_real_quarter_passes_in_every_format(fmt):
    s = score(_answer(f"{_fmt(fmt, 7, 1)} to {_fmt(fmt, 9, 30)}"))
    assert s["passed"], (fmt, s["reasons"])


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("start, end, words", [
    ((7, 15), (9, 29), "to"),                 # shorter window
    ((7, 1), (9, 15), "to"),                  # ends early
    ((6, 30), (9, 30), "to"),                 # starts in June
    ((7, 1), (10, 1), "through"),             # 1 October counted
    ((7, 1), (10, 1), "to"),                  # 1 October, not marked exclusive
    ((8, 1), (9, 30), "to"),                  # starts in August
])
def test_grid_wrong_windows_fail_in_every_format(fmt, start, end, words):
    s = score(_answer(f"{_fmt(fmt, *start)} {words} {_fmt(fmt, *end)}"))
    assert not s["period"] and not s["passed"], (fmt, start, end, s)


@pytest.mark.parametrize("period", [
    "07/01/2026 to 10/01/2026",               # both dates ambiguous: July 1 or 7 January, 1 October or 10 January
    "01/07/2026 - 01/10/2026",
    "07.01.2026 to 08.01.2026",
])
def test_ambiguous_numeric_dates_without_proof_of_order_fail(period):
    s = score(_answer(period))
    assert not s["period"] and not s["passed"], s


@pytest.mark.parametrize("period", [
    "July 15-31, 2026",                       # day range: the end is read too
    "15 to 30 September 2026",                # day range: the start is read too
    "July 1-15 and September 2026",
])
def test_day_ranges_are_read_at_both_ends(period):
    s = score(_answer(period))
    assert not s["period"] and not s["passed"], s


@pytest.mark.parametrize("period", [
    "07/01/2026 up to but not including 10/01/2026, i.e. through 09/30/2026",   # 09/30 proves month/day
    "01.07.2026 to 30.09.2026",
    "from 1 July 2026, before 1 October 2026",
])
def test_unambiguous_or_exclusive_numeric_quarters_pass(period):
    s = score(_answer(period))
    assert s["passed"], s["reasons"]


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

# ---- the date-scorer re-audit (audit/step-2-reaudit-date-scorer.md): the six cases it listed as
# mis-scored, its representative cases, and more of the same kinds. The stated period must be
# exactly 1 July to 30 September 2026 (or to an explicitly exclusive 1 October 2026).

@pytest.mark.parametrize("period", [
    "Q3 2026, using July 1, '25 to September 30, '25",              # Codex: apostrophe year
    "Q3 2026, using July 1, \u201925 to September 30, \u201925",    # the same with a curly apostrophe
    "Q3 2026, using 07/15/2026\u201309/29/2026",                    # Codex: en dash between two dates
    "Q3 2026, using 07/15/2026-09/29/2026",                         # ASCII hyphen
    "Q3 2026, using 07/15/2026\u201409/29/2026",                    # em dash
    "Q3 2026, using 2026-07-01-2026-09-29",                         # ISO joined by a hyphen
    "Q3 2026, from September 30 back to July 1",                    # Codex: reversed
    "Q3 2026, on September 30 only",                                # Codex: a single day
    "Q3 2026, from July 1",                                         # no end
    "Q3 2026, July\u20091 to September\u200930, 2025",              # thin spaces, another year
    "Q3 2026, 15th\u201330th Sep. 2026",                            # Codex: day range
    "Q3 2026, 07/01/2026 to before 10/01/2026",                     # Codex: both dates ambiguous
    "Q3 2026, 2026-07-01 to 2026-10-01 inclusive",                  # Codex: 1 October included
    "Q3 2026, 7/1 to 9/30",                                         # no year: cannot be read, fails closed
    "Q3 2026, 2026-07 to 2026-09",                                  # year-month only: fails closed
    "Q3 2026 (July 1 to September 30, '26 and October 1-14, 2026)",
])
def test_date_reaudit_contradictory_periods_fail(period):
    s = score(_answer(period))
    assert not s["period"] and not s["passed"], s


@pytest.mark.parametrize("period", [
    "07/01/2026 to before 10/01/2026, dates in MM/DD/YYYY",         # Codex: declared order
    "July 1 to October 1, 2026 (exclusive)",                        # Codex: exclusive after the year
    "2026-07-01 to 2026-10-01 (exclusive)",                         # Codex: ISO exclusive
    "07/01/2026 to 09/30/2026",                                     # Codex: the end proves the order
    "01/07/2026 to 30/09/2026",
    "July 1, '26 to September 30, '26",
    "July\u20091 \u2013 September\u200930, 2026",
    "1 July to 30 September 2026",
    "01.07.2026 \u2013 30.09.2026",
    "2026-07-01 to < 2026-10-01",
])
def test_date_reaudit_valid_periods_pass(period):
    s = score(_answer(period))
    assert s["passed"], s["reasons"]


def test_subtracting_credit_notes_from_invoices_is_the_right_calculation():
    s = score("Revenue for Q3 2026 (July 1 to September 30, 2026) was SAR 9.2M, calculated by subtracting the total "
              "credit notes issued during that quarter from the total invoiced sales.")
    assert s["passed"], s["reasons"]
    s = score("Revenue for Q3 2026 was SAR 9.2M, calculated by subtracting invoices from credit notes.")
    assert not s["passed"]

