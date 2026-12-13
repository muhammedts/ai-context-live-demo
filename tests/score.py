"""Strict scorer for an answer to "What was our revenue last quarter?" (PLAN.md step 2).

An answer passes only when all three parts are right AND nothing in it contradicts them.

figure
    SAR 9.2M must be stated (9.2M, 9.2 m, 9.2 mn, 9.2 million, 9.20M, 9,200,000,
    9200000, 9 200 000) as the result: in a sentence about revenue / sales / the net
    figure, not labelled as a forecast, budget, target, plan or estimate, and not used
    as a comparison ("above the 9.2M threshold"). No other money figure may appear (any
    amount of 100,000 or more), except the two operands of the right calculation, 10.0M
    and 0.8M (10,000,000 and 800,000), only when both are shown, each next to what it
    is (10.0M next to invoices, 0.8M next to credit notes, or both in "10.0M - 0.8M"),
    and never stated as the revenue itself ("revenue was 10.0M").
period
    July to September 2026 must be stated: "July ... September 2026", Q3 2026 /
    2026 Q3 / third quarter of 2026, or 2026-07-01 to 2026-09-30. Every exact date
    in the answer must be a boundary of that quarter (1 July, 30 September, or
    1 October 2026 only as an explicitly exclusive end: "before 1 October",
    "< 2026-10-01", "up to but not including", "1 October (exclusive)"; "through
    2026-10-01 inclusive" fails). Every date in the answer is read, whatever its
    format: ISO (2026-07-01), numeric with / . or - (07/01/2026, 01.07.2026,
    1-7-26), month names and abbreviations with or without ordinals ("July 1st",
    "1st of Jul"), and both ends of day ranges ("July 15-31", "15 to 30 September").
    A numeric date whose day and month could be swapped is read in the order that the
    answer's other numeric dates prove (a part above 12); if nothing proves the order,
    it must be right in both readings, so "07/01/2026 to 10/01/2026" fails. A correct
    "Q3 2026" label does not excuse a wrong date range. Any other date, any month outside
    July-September (October only as "October 1"), or any year other than 2026
    fails, so "July 21 to September 2" and "15 July to 14 October" fail.
calculation
    Invoices minus credit notes, in one sentence and in that order (invoices, then
    a subtraction word, then credit notes), or credit notes "subtracted / deducted
    from invoices", or the numbers 10.0M - 0.8M / 10,000,000 - 800,000. It fails if
    the answer names receipts, payments, cash or collections as part of the
    calculation (unless clearly excluded: "not receipts", "excluding cash", "receipts
    are not revenue"; "plus receipts", "including payments" and "not counted twice"
    are not exclusions), says invoices were excluded, or adds credit notes.

The scorer reads only the final answer text. It is used for both tabs; only
Tab 2 is required to pass. score() also returns "reasons": every rule that failed.

    python tests\\score.py "Revenue was SAR 9.2M for July to September 2026: invoices minus credit notes."
"""
from __future__ import annotations

import re
import sys

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—−"), "-")


def normalize(text: str) -> str:
    t = (text or "").translate(_DASHES).replace(" ", " ").replace(" ", " ")
    t = t.replace("**", "").replace("`", "")
    return re.sub(r"[ \t]+", " ", t.lower())


def sentences(t: str) -> list[str]:
    """Split on full stops that are not decimal points, on new lines and on semicolons."""
    return [s for s in re.split(r"(?<!\d)\.(?!\d)|\.(?=\s)|\n|;", t) if s.strip()]


# ------------------------------------------------------------------ figures

_UNIT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "mln": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}
AMOUNT = re.compile(
    r"(?<![\d.,-])(\d+(?:\.\d+)?)\s*(k|thousand|m|mn|mln|million|bn|billion)\b"   # 9.2M, 0.8 million
    r"|(?<![\d.,-])(\d{1,3}(?:,\d{3})+)(?:\.\d+)?(?![\d,])"                        # 9,200,000
    r"|(?<![\d.,-])(\d{1,3}(?: \d{3})+)(?![\d])"                                    # 9 200 000
    r"|(?<![\d.,-])(\d{5,})(?:\.\d+)?(?![\d-])"                                     # 9200000
)
ANSWER_VALUE = 9_200_000
OPERANDS = {10_000_000, 800_000}
NOT_ACTUAL = re.compile(r"\b(?:forecast\w*|budget\w*|target\w*|plan(?:ned)?|estimat\w*|projected|expected|goal)\b")


def amounts(t: str) -> list[tuple[float, int, int]]:
    out = []
    for m in AMOUNT.finditer(t):
        if m.group(1):
            v = float(m.group(1)) * _UNIT[m.group(2)]
        else:
            v = float((m.group(3) or m.group(4) or m.group(5)).replace(",", "").replace(" ", ""))
        out.append((round(v), m.start(), m.end()))
    return out


COMPARISON = re.compile(r"\b(?:threshold|above|below|exceed\w*|compared|versus|vs|more than|less than|higher than|"
                        r"lower than|benchmark|against)\b")
RESULT_WORDS = re.compile(r"\b(?:revenue|sales|net|total)\b")
OPERAND_TERM = {10_000_000: re.compile(r"\binvoic"), 800_000: re.compile(r"\bcredit[\s-]*notes?\b")}
STATED_AS_REVENUE = re.compile(r"\b(?:revenue|sales)\b[^.;\n]{0,30}?\b(?:was|is|were|of|totall?ed|came to|amounted to|"
                               r"equals?|stood at)\b\s*(?:sar\s*|about\s*|approximately\s*)?$|\b(?:revenue|sales)\s*[:=]\s*(?:sar\s*)?$")


_BOUNDARY = re.compile(r"(?<!\d)\.(?!\d)|\.(?=\s)|\n|;")  # the same rule as sentences()


def _sentence_at(t: str, pos: int) -> str:
    start, end = 0, len(t)
    for m in _BOUNDARY.finditer(t):
        if m.end() <= pos:
            start = m.end()
        elif m.start() >= pos:
            end = m.start()
            break
    return t[start:end]


def check_figure(t: str) -> list[str]:
    reasons = []
    money = [a for a in amounts(t) if a[0] >= 100_000]
    hits = [a for a in money if a[0] == ANSWER_VALUE]
    if not hits:
        reasons.append("figure: SAR 9.2M is not stated")
    for v, s, e in hits:
        if NOT_ACTUAL.search(t[max(0, s - 45):e + 30]):
            reasons.append("figure: 9.2M is labelled as a forecast/target/estimate, not as the revenue")
            break
    first = min(money, key=lambda a: a[1]) if money else None
    if hits and not any((RESULT_WORDS.search(_sentence_at(t, s)) or (v, s, e) == first)
                        and not COMPARISON.search(t[max(0, s - 40):e + 25]) for v, s, e in hits):
        reasons.append("figure: 9.2M is not stated as the revenue (no revenue/sales sentence, or used as a comparison)")
    found = {a[0] for a in money}
    others = found - {ANSWER_VALUE} - (OPERANDS if OPERANDS <= found else set())
    if others:
        reasons.append("figure: competing figure(s) " + ", ".join(f"{v:,}" for v in sorted(others)))
    if OPERANDS <= found:
        calc_spans = [m.span() for m in CALC_NUMBERS.finditer(t)]
        for v, s, e in money:
            if v not in OPERANDS:
                continue
            if STATED_AS_REVENUE.search(t[max(0, s - 60):s]):
                reasons.append(f"figure: {v:,} is stated as the revenue; it is only an operand")
                break
            in_calc = any(a <= s and e <= b for a, b in calc_spans)
            if not in_calc and not OPERAND_TERM[v].search(_sentence_at(t, s)):
                reasons.append(f"figure: {v:,} is not shown as an operand (next to "
                               f"{'invoices' if v == 10_000_000 else 'credit notes'})")
                break
    return reasons


# ------------------------------------------------------------------ period

PERIOD = re.compile(
    r"\bjul(?:y)?\b[^\n]{0,40}?\bsep(?:t(?:ember)?)?\b\.?[^\n]{0,15}?\b2026\b"
    r"|\bq3\s*(?:of\s*)?(?:fy\s*)?2026\b|\b2026\s*q3\b|\bthird quarter of (?:fy\s*)?2026\b"
    r"|\b2026-07-01\b[^\n]{0,25}?\b2026-(?:09-30|10-01)\b"
)
_MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10,
           "nov": 11, "dec": 12}
_MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
MONTH_DAY = re.compile(r"\b" + _MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?\b(?!\s*(?:m|mn|million|k)\b)")
DAY_MONTH = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MON + r"\b")
ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
MONTH_WORD = re.compile(r"\b(january|february|march|april|june|october|november|december|jan|feb|apr|jun|oct|nov|dec)\b")
YEAR = re.compile(r"(?<![\d,.-])(20\d\d)(?![\d,-])")
ALLOWED_DAYS = {(7, 1), (9, 30), (10, 1)}
OCT1 = re.compile(r"\boct(?:ober)?\.?\s+1(?:st)?\b(?!\d)|\b1(?:st)?\s+(?:of\s+)?oct(?:ober)?\b")
EXCLUSIVE_BEFORE = re.compile(r"(?:\bbefore|\bprior to|<|\bup to but not including|\bnot including|\bexcluding)\s*,?\s*(?:the\s+)?$")
EXCLUSIVE_AFTER = re.compile(r"^\s*,?\s*\(?\s*(?:exclusive|not included|excluded)\b")
INCLUSIVE_AFTER = re.compile(r"^\s*,?\s*\(?\s*(?:inclusive|included)\b")


NUMERIC_DATE = re.compile(r"(?<![\d/.\-])(\d{1,4})([/.\-])(\d{1,2})\2(\d{2,4})(?![\d/\-]|\.\d)")
MONTH_DAY_RANGE = re.compile(r"\b" + _MON + r"\s+\d{1,2}(?:st|nd|rd|th)?\s*(?:-|to|through|thru|until|till|and)\s*"
                             r"(\d{1,2})(?:st|nd|rd|th)?\b(?!\s*(?:-|/|\.)\d)(?!\d)")
DAY_RANGE_MONTH = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:-|to|through|thru|until|till|and)\s*"
                             r"\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MON + r"\b")


def _valid(y: int, m: int, d: int) -> bool:
    import datetime
    try:
        datetime.date(y, m, d)
        return True
    except ValueError:
        return False


def normalize_dates(t: str) -> tuple[str, list[str]]:
    """Rewrite every numeric date as ISO (yyyy-mm-dd) so one set of rules checks them all.
    Returns the rewritten text and the reasons for dates that cannot be read safely."""
    reasons, found = [], []
    for m in NUMERIC_DATE.finditer(t):
        a, sep, b, c = m.group(1), m.group(2), m.group(3), m.group(4)
        if len(a) == 4:                                   # 2026/07/01, 2026.07.01, 2026-07-01
            found.append((m, [(int(a), int(b), int(c))]))
            continue
        if len(c) == 3 or len(a) == 3:
            continue
        y = int(c) + (2000 if len(c) == 2 else 0)
        a, b = int(a), int(b)
        found.append((m, [r for r in ((y, b, a), (y, a, b)) if _valid(*r)]))  # d/m/y, m/d/y
    # the answer's own unambiguous numeric dates prove the order of the ambiguous ones
    dm = any(int(m.group(1)) > 12 for m, _ in found if len(m.group(1)) <= 2)
    md = any(int(m.group(3)) > 12 for m, _ in found if len(m.group(1)) <= 2)
    out, last = [], 0
    for m, readings in found:
        readings = list(dict.fromkeys(readings))
        if len(readings) == 2 and dm != md:
            readings = [readings[0] if dm else readings[1]]
        if not readings:
            reasons.append(f"period: {m.group(0)} is not a valid date")
            continue
        if len(readings) == 2:
            iso = [f"{y:04d}-{mo:02d}-{d:02d}" for y, mo, d in readings]
            reasons.append(f"period: {m.group(0)} can be read as {iso[0]} or {iso[1]}, and nothing in the answer "
                           "says which")
            out.append(t[last:m.start()] + f"{iso[0]} / {iso[1]}")
        else:
            y, mo, d = readings[0]
            out.append(t[last:m.start()] + f"{y:04d}-{mo:02d}-{d:02d}")
        last = m.end()
    out.append(t[last:])
    return "".join(out), reasons


def check_period(t: str) -> list[str]:
    t, reasons = normalize_dates(t)
    if not PERIOD.search(t):
        reasons.append("period: July-September 2026 / Q3 2026 is not stated")
    days = []
    for m in MONTH_DAY.finditer(t):
        days.append((_MONTHS[m.group(1)[:3]], int(m.group(2))))
    for m in DAY_MONTH.finditer(t):
        days.append((_MONTHS[m.group(2)[:3]], int(m.group(1))))
    for m in MONTH_DAY_RANGE.finditer(t):                 # the end of "July 15-31"
        days.append((_MONTHS[m.group(1)[:3]], int(m.group(2))))
    for m in DAY_RANGE_MONTH.finditer(t):                 # the start of "15 to 30 September"
        days.append((_MONTHS[m.group(2)[:3]], int(m.group(1))))
    bad = sorted({d for d in days if d not in ALLOWED_DAYS})
    for y, mo, d in ((int(a), int(b), int(c)) for a, b, c in ISO.findall(t)):
        if y != 2026 or (mo, d) not in ALLOWED_DAYS:
            bad.append((mo, d))
    if bad:
        reasons.append("period: date(s) that are not a Q3 2026 boundary: "
                       + ", ".join(f"{mo:02d}-{d:02d}" for mo, d in bad))
    for m in list(ISO.finditer(t)) + list(OCT1.finditer(t)):
        if m.re is ISO and m.group(0) != "2026-10-01":
            continue
        before, after = t[max(0, m.start() - 30):m.start()], t[m.end():m.end() + 20]
        if INCLUSIVE_AFTER.search(after) or not (EXCLUSIVE_BEFORE.search(before) or EXCLUSIVE_AFTER.search(after)):
            reasons.append("period: 1 October is only right as an exclusive end (\"before 1 October\"); "
                           "here it is included or not marked exclusive")
            break
    oct_ok = {(10, 1)}
    for m in MONTH_WORD.finditer(t):
        mo = _MONTHS[m.group(1)[:3]]
        if mo == 10 and any(d in oct_ok for d in days if d[0] == 10):
            continue
        reasons.append(f"period: mentions a month outside July-September ({m.group(1)})")
        break
    years = {int(y) for y in YEAR.findall(t)} - {2026}
    if years:
        reasons.append("period: mentions another year " + ", ".join(map(str, sorted(years))))
    return reasons


# ------------------------------------------------------------------ calculation

SUB = r"(?:minus|less|subtract\w*|deduct\w*|net of|after\s+(?:removing|deducting|subtracting)|\s-\s)"
CREDIT = r"credit[\s-]*notes?"
CALC_ORDER = re.compile(r"\binvoic\w*\b.{0,80}?" + SUB + r".{0,50}?\b" + CREDIT + r"\b")
CALC_FROM = re.compile(r"\b" + CREDIT + r"\b.{0,40}?\b(?:subtracted|deducted|removed|taken)\b.{0,15}?\bfrom\b.{0,25}?\binvoic")
CALC_NUMBERS = re.compile(
    r"10(?:\.0)?\s*(?:m|mn|million)\b\s*(?:-|minus|less)\s*(?:sar\s*)?0?\.8\s*(?:m|mn|million)\b"
    r"|10,000,000\s*(?:-|minus|less)\s*(?:sar\s*)?800,000\b"
)
WRONG_BASE = re.compile(r"\b(?:bank\s+)?(?:receipts?|payments?|cash|collections?|collected)\b")
EXCLUDED_BEFORE = re.compile(r"(?:\bnot|\bexclud\w*|\brather than|\binstead of|\bwithout|\bignor\w*|\bno)\b[^.]{0,25}$")
EXCLUDED_AFTER = re.compile(r"^[^.;]{0,25}?\b(?:(?:are|is|were|was) (?:excluded|left out|not (?:included|counted|used|"
                            r"revenue|part of (?:the )?(?:revenue|calculation)))|not revenue|not included)\b"
                            r"(?!\s*(?:twice|again|double))")
ADDED_BEFORE = re.compile(r"(?:\bplus|\badd\w*|\btogether with|\balong with|\bincluding|\bcombined with|\+)\s+"
                          r"(?:the\s+|all\s+)?$")
INVOICES_EXCLUDED =re.compile(r"\binvoic\w*\b[^.]{0,30}?\b(?:excluded|not included|ignored|left out|omitted)\b"
                               r"|\b(?:exclud\w*|ignor\w*|without)\b[^.]{0,15}?\binvoic")
ADDS_CREDITS = re.compile(r"\b(?:plus|add\w*)\b[^.]{0,30}?\b" + CREDIT + r"\b")


def check_calculation(t: str) -> list[str]:
    reasons = []
    ok = bool(CALC_NUMBERS.search(t)) or any(CALC_ORDER.search(s) or CALC_FROM.search(s) for s in sentences(t))
    if not ok:
        reasons.append("calculation: invoices minus credit notes is not stated")
    for m in WRONG_BASE.finditer(t):
        before = t[max(0, m.start() - 40):m.start()]
        if ADDED_BEFORE.search(before) or not (EXCLUDED_BEFORE.search(before)
                                                or EXCLUDED_AFTER.search(t[m.end():m.end() + 40])):
            reasons.append(f"calculation: uses {m.group(0)!r}, which is not revenue")
            break
    if INVOICES_EXCLUDED.search(t):
        reasons.append("calculation: says invoices were excluded")
    if ADDS_CREDITS.search(t):
        reasons.append("calculation: adds credit notes instead of subtracting them")
    return reasons


def score(answer: str) -> dict:
    t = normalize(answer)
    f, p, c = check_figure(t), check_period(t), check_calculation(t)
    return {"figure": not f, "period": not p, "calculation": not c, "passed": not (f or p or c),
            "reasons": f + p + c}


if __name__ == "__main__":
    print(score(" ".join(sys.argv[1:]) if len(sys.argv) > 1 else sys.stdin.read()))
