"""Scorer for an answer to "What was our revenue last quarter?" (PLAN.md step 2).

An answer passes when it has all three:

- figure:      SAR 9.2M in its usual forms: 9.2M, 9.2 m, 9.2 mn, 9.2 million, 9.20M,
               9,200,000, 9200000, 9 200 000 (not 19.2M, 9.25M or 9,200,0001).
- period:      July to September 2026: "July ... September 2026" (any wording or
               day numbers between), Q3 2026 / 2026 Q3 / third quarter of 2026, or
               2026-07-01 to 2026-09-30 (or 2026-10-01). A 2025 period does not pass.
- calculation: invoices minus credit notes: the answer mentions invoices, and a
               subtraction word (minus, less, subtract..., deduct..., net of, " - ")
               comes shortly before "credit note(s)", or credit notes are said to be
               subtracted/deducted from the invoices; or the numbers are shown as
               10.0M - 0.8M / 10,000,000 - 800,000.

The scorer only reads the final answer text. It is used for both tabs; only
Tab 2 is required to pass.

    python tests\\score.py "Revenue was SAR 9.2M for July to September 2026: invoices minus credit notes."
"""
from __future__ import annotations

import re
import sys

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—−"), "-")


def normalize(text: str) -> str:
    t = (text or "").translate(_DASHES).replace(" ", " ").replace("**", "").replace("`", "")
    return re.sub(r"[ \t]+", " ", t.lower())


FIGURE = re.compile(
    r"(?<![\d.,])9\.20?\s*(?:m|mn|mln|million)\b"
    r"|(?<![\d.,])9,200,000(?:\.0+)?(?![\d,])"
    r"|(?<![\d.,])9 200 000(?![\d])"
    r"|(?<![\d.,])9200000(?:\.0+)?(?![\d])"
)
PERIOD = re.compile(
    r"\bjul(?:y)?\b[^.\n]{0,40}?\bsep(?:t(?:ember)?)?\b\.?[^.\n]{0,15}?\b2026\b"
    r"|\bq3\s*(?:of\s*)?(?:fy\s*)?2026\b|\b2026\s*q3\b|\bthird quarter of (?:fy\s*)?2026\b"
    r"|\b2026-07-01\b[^\n]{0,25}?\b2026-(?:09-30|10-01)\b"
)
SUB_WORDS = r"(?:minus|less|subtract\w*|deduct\w*|net of|\s-\s)"
CALC = re.compile(
    SUB_WORDS + r"[^.\n]{0,60}?\bcredit[\s-]*notes?\b"
    r"|\bcredit[\s-]*notes?\b[^.\n]{0,50}?\b(?:subtracted|deducted|removed)\b"
)
CALC_NUMBERS = re.compile(
    r"10(?:\.0)?\s*(?:m|mn|million)\b\s*(?:-|minus|less)\s*(?:sar\s*)?0?\.8\s*(?:m|mn|million)\b"
    r"|10,000,000\s*(?:-|minus|less)\s*(?:sar\s*)?800,000\b"
)


def score(answer: str) -> dict:
    t = normalize(answer)
    figure = bool(FIGURE.search(t))
    period = bool(PERIOD.search(t))
    calculation = bool(CALC_NUMBERS.search(t)) or ("invoice" in t and bool(CALC.search(t)))
    return {"figure": figure, "period": period, "calculation": calculation,
            "passed": figure and period and calculation}


if __name__ == "__main__":
    print(score(" ".join(sys.argv[1:]) if len(sys.argv) > 1 else sys.stdin.read()))
