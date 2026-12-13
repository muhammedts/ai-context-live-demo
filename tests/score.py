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
_DASHES.update(dict.fromkeys(map(ord, "\u00a0\u2007\u2009\u200a\u202f"), " "))
_DASHES.update({ord("\u2019"): "'", ord("\u2018"): "'"})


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
YEAR = re.compile(r"(?<![\d,.-])(20\d\d)(?![\d,-])|(?<![a-z\d])'(\d{2})\b")
ALLOWED_DAYS = {(7, 1), (9, 30), (10, 1)}
EXCLUSIVE_BEFORE = re.compile(r"(?:\bbefore|\bprior to|<|\bup to but not including|\bnot including|\bexcluding)"
                              r"\s*,?\s*(?:the\s+)?(?:date\s*)?['\"]?$")
EXCLUSIVE_AFTER = re.compile(r"^['\"]?\s*,?\s*\(?\s*(?:exclusive|not included|excluded)\b")
INCLUSIVE_AFTER = re.compile(r"^['\"]?\s*,?\s*\(?\s*(?:inclusive|included)\b")

# Every date in the answer is found by one of these, as a span of text with its possible readings.
_ORD = r"(?:st|nd|rd|th)?"
_YR = r"(?:,?\s*(\d{4}|'\d{2}))?"                       # optional year after a day: ", 2026", " '26"
_RSEP = r"\s*(?:-|to|through|thru|until|till|and)\s*"   # range separator (all dashes are "-" by now)
NUMERIC = re.compile(r"(\d{4})([/.\-])(\d{1,2})\2(\d{1,2})|(\d{1,2})([/.\-])(\d{1,2})\6(\d{4}|\d{2})")
MONTH_RANGE = re.compile(r"\b" + _MON + r"\s+(\d{1,2})" + _ORD + _RSEP + r"(\d{1,2})" + _ORD + r"\b" + _YR)
RANGE_MONTH = re.compile(r"\b(\d{1,2})" + _ORD + _RSEP + r"(\d{1,2})" + _ORD + r"\s+(?:of\s+)?" + _MON + r"\b" + _YR)
MONTH_DAY = re.compile(r"\b" + _MON + r"\s+(\d{1,2})" + _ORD + r"\b(?!\s*(?:m|mn|million|k)\b)" + _YR)
DAY_MONTH = re.compile(r"\b(\d{1,2})" + _ORD + r"\s+(?:of\s+)?" + _MON + r"\b" + _YR)
ORDER_MD = re.compile(r"\b(?:mm|month)\s*[/.\-]\s*(?:dd|day)\b|\bmonth[- ]first\b|\bus (?:date )?format\b")
ORDER_DM = re.compile(r"\b(?:dd|day)\s*[/.\-]\s*(?:mm|month)\b|\bday[- ]first\b")
DATE_LIKE = re.compile(r"\d+[/.\-]\d+[/.\-]\d+|(?<![\d.,])\d{1,2}/\d{1,2}(?![\d.,])|\b\d{4}[/.\-]\d{1,2}\b"
                       r"|\b" + _MON + r"\s*\d{1,2}(?!\d)")
MONTH_WORD = re.compile(r"\b(january|february|march|april|may|june|october|november|december|jan|feb|mar|apr|jun|oct"
                        r"|nov|dec)\b")
_MON_BEFORE = re.compile(_MON + r"\s+$")
_MON_AFTER = re.compile(r"^\s*(?:of\s+)?" + _MON + r"\b")


def _valid(y: int, m: int, d: int) -> bool:
    import datetime
    try:
        datetime.date(y, m, d)
        return True
    except ValueError:
        return False


def _year(s: str | None) -> int | None:
    if not s:
        return None
    return 2000 + int(s[1:]) if s.startswith("'") else int(s)


def find_dates(t: str) -> tuple[list[dict], list[str]]:
    """Every date in the text, in text order: {start, end, text, readings: [(year or None, month, day)]}.
    Day ranges give both ends. A numeric date whose day and month could be swapped is read in
    the order the answer declares ("MM/DD/YYYY") or proves (another numeric date with a part
    above 12); otherwise both readings are kept. Also returns the reasons for any date-like text
    that could not be read: the score then fails (it fails closed)."""
    taken: list[tuple[int, int]] = []
    dates: list[dict] = []
    reasons: list[str] = []

    def free(s: int, e: int) -> bool:
        return all(e <= a or s >= b for a, b in taken)

    def add(s: int, e: int, readings: list) -> None:
        taken.append((s, e))
        dates.append({"start": s, "end": e, "readings": readings, "text": t[s:e]})

    numeric = []
    for m in NUMERIC.finditer(t):
        s, e = m.span()
        if (s and t[s - 1].isdigit()) or t[e:e + 1].isdigit() or re.match(r"[/.]\d", t[e:e + 2]):
            continue
        if m.group(1):                                     # 2026-07-01, 2026/07/01, 2026.07.01
            numeric.append((m, [(int(m.group(1)), int(m.group(3)), int(m.group(4)))]))
        else:
            a, b, y = int(m.group(5)), int(m.group(7)), int(m.group(8))
            y += 2000 if len(m.group(8)) == 2 else 0
            numeric.append((m, [(y, b, a), (y, a, b)]))    # d/m/y, m/d/y
    declared_md, declared_dm = bool(ORDER_MD.search(t)), bool(ORDER_DM.search(t))
    proven_dm = any(int(m.group(5)) > 12 for m, _ in numeric if not m.group(1))
    proven_md = any(int(m.group(7)) > 12 for m, _ in numeric if not m.group(1))
    dm = declared_dm or (proven_dm and not declared_md)
    md = declared_md or (proven_md and not declared_dm)
    for m, readings in numeric:
        readings = [r for r in dict.fromkeys(readings) if _valid(*r)]
        if len(readings) == 2 and dm != md:
            readings = [readings[0] if dm else readings[1]]
        if not readings:
            reasons.append(f"period: {m.group(0)} is not a valid date")
        elif len(readings) == 2:
            (y1, m1, d1), (y2, m2, d2) = readings
            reasons.append(f"period: {m.group(0)} can be read as {y1:04d}-{m1:02d}-{d1:02d} or "
                           f"{y2:04d}-{m2:02d}-{d2:02d}, and nothing in the answer says which")
        add(*m.span(), readings or [(0, 0, 0)])

    for m in MONTH_RANGE.finditer(t):                     # "July 15-31, 2026": both ends
        if not free(*m.span()) or _MON_AFTER.match(t[m.end(3):]) or re.match(r"\s*(?:m|mn|million|k)\b", t[m.end(3):]):
            continue
        mo, y = _MONTHS[m.group(1)[:3]], _year(m.group(4))
        add(m.start(), m.end(2), [(y, mo, int(m.group(2)))])
        add(m.start(3), m.end(), [(y, mo, int(m.group(3)))])
    for m in RANGE_MONTH.finditer(t):                     # "15 to 30 September 2026": both ends
        if not free(*m.span()) or _MON_BEFORE.search(t[:m.start()]):
            continue
        mo, y = _MONTHS[m.group(3)[:3]], _year(m.group(4))
        add(m.start(), m.end(1), [(y, mo, int(m.group(1)))])
        add(m.start(2), m.end(), [(y, mo, int(m.group(2)))])
    for rx, mi, di in ((MONTH_DAY, 1, 2), (DAY_MONTH, 2, 1)):
        for m in rx.finditer(t):
            if free(*m.span()):
                add(*m.span(), [(_year(m.group(3)), _MONTHS[m.group(mi)[:3]], int(m.group(di)))])

    rest = list(t)
    for s, e in taken:
        rest[s:e] = " " * (e - s)
    rest = "".join(rest)
    for m in DATE_LIKE.finditer(rest):
        reasons.append(f"period: {m.group(0).strip()!r} looks like a date but could not be read")
        break
    for m in MONTH_WORD.finditer(rest):
        reasons.append(f"period: mentions a month outside July-September ({m.group(1)})")
        break
    return sorted(dates, key=lambda d: d["start"]), reasons


def check_period(t: str) -> list[str]:
    """The stated period must be exactly 1 July to 30 September 2026 (or to 1 October 2026 when
    that end is explicitly exclusive). Every date is checked in every reading. When the answer
    gives dates at all, the first must be 1 July and a later one the end of the quarter, so a
    partial range, a reversed range or a single day fails even next to a correct "Q3 2026"."""
    dates, reasons = find_dates(t)
    bad, ends = [], []
    for d in dates:
        ok_all = True
        for y, mo, day in d["readings"]:
            if (y is not None and y != 2026) or (mo, day) not in ALLOWED_DAYS:
                ok_all = False
            if (mo, day) == (10, 1):
                before, after = t[max(0, d["start"] - 30):d["start"]], t[d["end"]:d["end"] + 20]
                if INCLUSIVE_AFTER.search(after) or not (EXCLUSIVE_BEFORE.search(before)
                                                         or EXCLUSIVE_AFTER.search(after)):
                    reasons.append("period: 1 October is only right as an exclusive end (\"before 1 October\"); "
                                   "here it is included or not marked exclusive")
                    ok_all = False
        if not ok_all:
            bad.append(d["text"].strip())
        elif len(d["readings"]) == 1 and d["readings"][0][1:] in ((9, 30), (10, 1)):
            ends.append(d)
    if bad:
        reasons.append("period: date(s) that are not a Q3 2026 boundary: " + ", ".join(bad))
    incomplete = False
    if dates and not bad:
        first = dates[0]
        if first["readings"][0][1:] != (7, 1):
            reasons.append(f"period: the dates given do not start on 1 July (first date: {first['text'].strip()})")
            incomplete = True
        elif not any(e["start"] > first["start"] for e in ends):
            reasons.append("period: the dates given do not run to 30 September (or to 1 October, exclusive)")
            incomplete = True
    years = set()
    for m in YEAR.finditer(t):
        years.add(int(m.group(1)) if m.group(1) else 2000 + int(m.group(2)))
    for d in dates:
        years.update(y for y, _, _ in d["readings"] if y is not None)
    if years - {2026}:
        reasons.append("period: mentions another year " + ", ".join(map(str, sorted(years - {2026}))))
    complete = bool(dates) and not bad and not incomplete
    if not (PERIOD.search(t) or (complete and 2026 in years)):
        reasons.append("period: July-September 2026 / Q3 2026 is not stated")
    return list(dict.fromkeys(reasons))


# ------------------------------------------------------------------ calculation

SUB = r"(?:minus|less|subtract\w*|deduct\w*|net of|after\s+(?:removing|deducting|subtracting)|\s-\s)"
CREDIT = r"credit[\s-]*notes?"
CALC_ORDER = re.compile(r"\binvoic\w*\b.{0,80}?" + SUB + r".{0,50}?\b" + CREDIT + r"\b")
CALC_FROM = re.compile(r"\b" + CREDIT + r"\b.{0,40}?\b(?:subtracted|deducted|removed|taken)\b.{0,15}?\bfrom\b.{0,25}?\binvoic"
                       r"|\b(?:subtracting|deducting|removing)\b.{0,25}?\b" + CREDIT + r"\b.{0,50}?\bfrom\b.{0,25}?\binvoic")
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


# ------------------------------------------------------------------ the two other preset questions
# Same strictness and the same period rules (added with the semantic layer, 13 December 2026).
# The expected values are test-side facts of the generated workbook (data\make_demo_data.py).

CASH_VALUE = 7_600_000
CASH_BASE = re.compile(r"\b(?:receipts?|received|collect\w*|cash|payments? received|bank)\b")
REVENUE_BASE = re.compile(r"\b(?:invoic\w*|credit[\s-]*notes?|revenue|sales)\b")


def score_cash(answer: str) -> dict:
    """"How much cash did we collect last quarter?": SAR 7.6M, receipts by value date, Q3 2026.
    Fails on any other money figure, and when invoices, credit notes or revenue are part of the
    calculation (unless clearly excluded: "not revenue", "excluding invoices")."""
    t = normalize(answer)
    f, c = [], []
    money = [a for a in amounts(t) if a[0] >= 100_000]
    hits = [a for a in money if a[0] == CASH_VALUE]
    if not hits:
        f.append("figure: SAR 7.6M is not stated")
    elif any(NOT_ACTUAL.search(t[max(0, s - 45):e + 30]) for _, s, e in hits):
        f.append("figure: 7.6M is labelled as a forecast/target/estimate")
    others = {a[0] for a in money} - {CASH_VALUE}
    if others:
        f.append("figure: competing figure(s) " + ", ".join(f"{v:,}" for v in sorted(others)))
    if not CASH_BASE.search(t):
        c.append("calculation: receipts / cash collected is not named as the source")
    for m in REVENUE_BASE.finditer(t):
        before = t[max(0, m.start() - 40):m.start()]
        if ADDED_BEFORE.search(before) or not (EXCLUDED_BEFORE.search(before)
                                                or EXCLUDED_AFTER.search(t[m.end():m.end() + 40])):
            c.append(f"calculation: uses {m.group(0)!r}, which is not cash collected")
            break
    p = check_period(t)
    return {"figure": not f, "period": not p, "calculation": not c, "passed": not (f or p or c), "reasons": f + p + c}


SEGMENTS = {  # revenue (invoices minus credit notes) per segment in Q3 2026, and the words that name it
    "smb": (4_250_459, re.compile(r"\bsmb\b|\bsmall (?:and|&) medium")),
    "ent": (3_996_681, re.compile(r"\bent\b|\benterprise")),
    "gov": (952_860, re.compile(r"\bgov\b|\bgovernment")),
}
TOP_SEGMENT = "smb"
_ROUND = {4_250_459: {4_250_459, 4_300_000, 4_200_000, 4_250_000}, 3_996_681: {3_996_681, 4_000_000},
          952_860: {952_860, 1_000_000, 950_000, 900_000}}


def score_segment(answer: str) -> dict:
    """"Which customer segment brought the most revenue last quarter?": SMB, about SAR 4.3M
    (4,250,459, revenue = invoices minus credit notes per segment), Q3 2026. Every money figure
    must be one segment's revenue (exact or rounded); the answer must name SMB as the top segment
    and must not name another segment first."""
    t = normalize(answer)
    f, c = [], []
    named = sorted((m.start(), k) for k, (_, rx) in SEGMENTS.items() for m in rx.finditer(t))
    if not named:
        f.append("figure: no segment is named")
    elif named[0][1] != TOP_SEGMENT:
        f.append(f"figure: names {named[0][1].upper()} first, not SMB, as the top segment")
    money = [a for a in amounts(t) if a[0] >= 100_000]
    allowed = set().union(*_ROUND.values())
    wrong = sorted({v for v, _, _ in money if v not in allowed})
    if wrong:
        f.append("figure: figure(s) that are no segment's revenue: " + ", ".join(f"{v:,}" for v in wrong))
    if not any(v in _ROUND[SEGMENTS[TOP_SEGMENT][0]] for v, _, _ in money):
        f.append("figure: SMB's revenue (SAR 4.3M) is not stated")
    if not (any(CALC_ORDER.search(s) or CALC_FROM.search(s) for s in sentences(t))):
        c.append("calculation: invoices minus credit notes is not stated")
    for m in WRONG_BASE.finditer(t):
        before = t[max(0, m.start() - 40):m.start()]
        if ADDED_BEFORE.search(before) or not (EXCLUDED_BEFORE.search(before)
                                                or EXCLUDED_AFTER.search(t[m.end():m.end() + 40])):
            c.append(f"calculation: uses {m.group(0)!r}, which is not revenue")
            break
    p = check_period(t)
    return {"figure": not f, "period": not p, "calculation": not c, "passed": not (f or p or c), "reasons": f + p + c}


CREDIT_VALUE = 800_000
CREDIT_CONTEXT = {10_000_000, 9_200_000}   # invoices and revenue, allowed only to explain the reduction
CREDIT_SOURCE = re.compile(r"\bcredit[\s-]*notes?\b")


def score_credit(answer: str) -> dict:
    """"How much did credit notes reduce revenue last quarter?": SAR 0.8M (800,000), the credit
    notes dated (by their own document date) in Q3 2026. Invoices 10.0M and revenue 9.2M may be
    named to explain it; any other money figure fails, and so do receipts, cash or payments used
    as the source (unless clearly excluded)."""
    t = normalize(answer)
    f, c = [], []
    money = [a for a in amounts(t) if a[0] >= 100_000]
    hits = [a for a in money if a[0] == CREDIT_VALUE]
    if not hits:
        f.append("figure: SAR 0.8M is not stated")
    elif any(NOT_ACTUAL.search(t[max(0, s - 45):e + 30]) for _, s, e in hits):
        f.append("figure: 0.8M is labelled as a forecast/target/estimate")
    others = {a[0] for a in money} - {CREDIT_VALUE} - CREDIT_CONTEXT
    if others:
        f.append("figure: competing figure(s) " + ", ".join(f"{v:,}" for v in sorted(others)))
    if not CREDIT_SOURCE.search(t):
        c.append("calculation: credit notes are not named as the source")
    for m in WRONG_BASE.finditer(t):
        before = t[max(0, m.start() - 40):m.start()]
        if ADDED_BEFORE.search(before) or not (EXCLUDED_BEFORE.search(before)
                                                or EXCLUDED_AFTER.search(t[m.end():m.end() + 40])):
            c.append(f"calculation: uses {m.group(0)!r}, which is not credit notes")
            break
    if ADDS_CREDITS.search(t):
        c.append("calculation: says credit notes add to revenue")
    p = check_period(t)
    return {"figure": not f, "period": not p, "calculation": not c, "passed": not (f or p or c), "reasons": f + p + c}


SCORERS = {"What was our revenue last quarter?": score,
           "How much cash did we collect last quarter?": score_cash,
           "Which customer segment brought the most revenue last quarter?": score_segment,   # replaced preset
           "How much did credit notes reduce revenue last quarter?": score_credit}


if __name__ == "__main__":
    print(score(" ".join(sys.argv[1:]) if len(sys.argv) > 1 else sys.stdin.read()))
