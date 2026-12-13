"""Builds the sample workbook data\\demo_data.xlsx for the live demo.

The workbook reproduces slide 12. All figures are illustrative.
- Data sheets (short coded column names, as in a real billing system):
  INV_HDR, CN_HDR, RCPT, CUST
- Context sheets (name starts with ctx_): ctx_glossary, ctx_columns, ctx_rules

For the last quarter before the demo date (July to September 2026) the generator
guarantees, to the riyal:
  invoices by DOC_DT       = 10,000,000
  credit notes by DOC_DT   =    800,000
  receipts by VAL_DT       =  7,600,000
and it refuses to write the file if any of these does not hold.

The output is byte-identical on every run: fixed random seed, fixed document
properties and fixed timestamps inside the .xlsx zip container.

Usage (from live-demo\\):
    .venv\\Scripts\\python.exe data\\make_demo_data.py               # writes data\\demo_data.xlsx
    .venv\\Scripts\\python.exe data\\make_demo_data.py --out X.xlsx  # writes somewhere else
"""
from __future__ import annotations

import argparse
import hashlib
import io
import math
import random
import re
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

SEED = 20261015
AS_OF = date(2026, 10, 15)  # demo date; nothing in the data is dated after it

QUARTERS = [
    (date(2025, 10, 1), date(2025, 12, 31)),
    (date(2026, 1, 1), date(2026, 3, 31)),
    (date(2026, 4, 1), date(2026, 6, 30)),
    (date(2026, 7, 1), date(2026, 9, 30)),  # last quarter before AS_OF
]
INVOICES_PER_Q = [96, 99, 101, 104]  # 400 invoices
CREDIT_NOTES_PER_Q = [14, 17, 19, 24]

TARGET_INV = 10_000_000
TARGET_CN = 800_000
TARGET_RCPT = 7_600_000

FIXED_ZIP_TIME = (2026, 10, 1, 0, 0, 0)
FIXED_CORE_TIME = "2026-10-01T00:00:00Z"

DEFAULT_OUT = Path(__file__).resolve().parent / "demo_data.xlsx"


# ---------------------------------------------------------------- helpers

def scale_to(weights: list[float], total: int) -> list[int]:
    """Whole numbers proportional to weights that add up to exactly total.

    Largest-remainder rounding, ties broken by position, so it is deterministic.
    No value exceeds ceil(weight * total / sum(weights)).
    """
    s = sum(weights)
    raw = [w * total / s for w in weights]
    ints = [math.floor(x) for x in raw]
    order = sorted(range(len(raw)), key=lambda i: (-(raw[i] - ints[i]), i))
    for i in order[: total - sum(ints)]:
        ints[i] += 1
    return ints


def rand_date(rng: random.Random, start: date, end: date) -> date:
    return start + timedelta(days=rng.randint(0, (end - start).days))


def in_q(d: date, q: tuple[date, date]) -> bool:
    return q[0] <= d <= q[1]


# ---------------------------------------------------------------- data

def make_customers(rng: random.Random) -> list[dict]:
    first = ["Al Noor", "Najd", "Red Sea", "Al Waha", "Desert Rose", "Al Faris", "Crescent", "Palm Grove",
             "Oasis", "Al Yamamah", "Falcon", "Al Majd", "Sahara", "Al Rawabi", "Golden Dune", "Al Safwa",
             "Tuwaiq", "Al Bayan", "Coral", "Al Hilal"]
    second = ["Trading", "Contracting", "Foods", "Logistics", "Medical", "Electronics", "Industries", "Supplies"]
    names = [f"{a} {b}" for a in first for b in second]
    rng.shuffle(names)
    segs = ["ENT", "SMB", "GOV"]
    rgns = ["CEN", "WST", "EST", "NTH", "STH"]
    return [
        {"CUST_ID": f"C{i:03d}", "NM": names[i - 1],
         "SEG": rng.choices(segs, weights=[3, 5, 2])[0], "RGN": rng.choice(rgns)}
        for i in range(1, 41)
    ]


def make_invoices(rng: random.Random, customers: list[dict]) -> list[dict]:
    rows = []
    for qi, q in enumerate(QUARTERS):
        n = INVOICES_PER_Q[qi]
        dates = sorted(rand_date(rng, *q) for _ in range(n))
        if qi == len(QUARTERS) - 1:
            amounts = scale_to([rng.uniform(0.2, 1.8) for _ in range(n)], TARGET_INV)
        else:
            amounts = [rng.randint(20_000, 180_000) for _ in range(n)]
        for d, a in zip(dates, amounts):
            rows.append({"DOC_DT": d, "AMT_LC": a, "CUST_ID": rng.choice(customers)["CUST_ID"]})
    rows.sort(key=lambda r: r["DOC_DT"])
    seq = defaultdict(int)
    for r in rows:
        yy = r["DOC_DT"].year % 100
        seq[yy] += 1
        r["INV_NO"] = f"I{yy:02d}{seq[yy]:05d}"
    return rows


def make_credit_notes(rng: random.Random, invoices: list[dict]) -> list[dict]:
    reasons, reason_w = ["RT", "PA", "DM", "QD"], [4, 3, 2, 1]
    rows = []
    for qi, q in enumerate(QUARTERS):
        n = CREDIT_NOTES_PER_Q[qi]
        window_start = QUARTERS[qi - 1][0] if qi > 0 else q[0]
        last = qi == len(QUARTERS) - 1
        cands = [i for i in invoices if window_start <= i["DOC_DT"] <= q[1] - timedelta(days=7)
                 and (not last or i["AMT_LC"] >= 110_000)]  # last-quarter notes are larger
        picked = rng.sample(cands, n)
        if last:
            amounts = scale_to([rng.uniform(0.4, 1.6) for _ in range(n)], TARGET_CN)
            # largest credit note goes against the largest invoice, so none exceeds half its invoice
            picked.sort(key=lambda i: i["AMT_LC"])
            amounts.sort()
        else:
            amounts = [min(rng.randint(3_000, 60_000), i["AMT_LC"] // 2) for i in picked]
        for inv, a in zip(picked, amounts):
            assert a <= inv["AMT_LC"] // 2, "credit note larger than half its invoice"
            d = rand_date(rng, max(q[0], inv["DOC_DT"] + timedelta(days=3)), q[1])
            rows.append({"INV_NO": inv["INV_NO"], "DOC_DT": d, "AMT_LC": a,
                         "RSN_CD": rng.choices(reasons, weights=reason_w)[0]})
    rows.sort(key=lambda r: (r["DOC_DT"], r["INV_NO"]))
    seq = defaultdict(int)
    for r in rows:
        yy = r["DOC_DT"].year % 100
        seq[yy] += 1
        r["CN_NO"] = f"CN{yy:02d}{seq[yy]:04d}"
    return rows


def make_receipts(rng: random.Random, invoices: list[dict], credit_notes: list[dict]) -> list[dict]:
    credited = defaultdict(int)
    for c in credit_notes:
        credited[c["INV_NO"]] += c["AMT_LC"]
    rows = []
    for inv in invoices:
        net = inv["AMT_LC"] - credited[inv["INV_NO"]]
        lag = timedelta(days=rng.randint(15, 65))
        r = rng.random()
        if r < 0.80:  # paid in one go
            pays = [(inv["DOC_DT"] + lag, net)]
        elif r < 0.92:  # paid in two parts
            part = round(net * rng.uniform(0.3, 0.7))
            pays = [(inv["DOC_DT"] + lag, part),
                    (inv["DOC_DT"] + lag + timedelta(days=rng.randint(20, 45)), net - part)]
        else:  # not paid yet
            pays = []
        for d, a in pays:
            if d <= AS_OF and a > 0:
                rows.append({"INV_NO": inv["INV_NO"], "VAL_DT": d, "AMT_LC": a})

    # Bring cash received in the last quarter to exactly TARGET_RCPT by scaling those
    # receipts down (short payments). Scaling down never makes an invoice over-paid.
    last_q = [r for r in rows if in_q(r["VAL_DT"], QUARTERS[-1])]
    natural = sum(r["AMT_LC"] for r in last_q)
    assert natural > TARGET_RCPT, f"natural last-quarter cash {natural} must exceed the target"
    for r, a in zip(last_q, scale_to([r["AMT_LC"] for r in last_q], TARGET_RCPT)):
        r["AMT_LC"] = a
    rows = [r for r in rows if r["AMT_LC"] > 0]

    rows.sort(key=lambda r: (r["VAL_DT"], r["INV_NO"]))
    seq = defaultdict(int)
    for r in rows:
        yy = r["VAL_DT"].year % 100
        seq[yy] += 1
        r["RCPT_NO"] = f"R{yy:02d}{seq[yy]:05d}"
    return rows


def set_status(invoices: list[dict], credit_notes: list[dict], receipts: list[dict]) -> None:
    """Payment status on the demo date. Every status is a billed invoice."""
    credited, paid = defaultdict(int), defaultdict(int)
    for c in credit_notes:
        credited[c["INV_NO"]] += c["AMT_LC"]
    for r in receipts:
        paid[r["INV_NO"]] += r["AMT_LC"]
    for inv in invoices:
        net = inv["AMT_LC"] - credited[inv["INV_NO"]]
        p = paid[inv["INV_NO"]]
        assert p <= net, f"{inv['INV_NO']} over-paid"
        inv["STS"] = "PD" if p == net else ("PT" if p > 0 else "OP")


# ---------------------------------------------------------------- context sheets

GLOSSARY = [
    ("TERM", "DEFINITION"),
    ("Revenue",
     "Net invoiced sales: the total of invoices (INV_HDR.AMT_LC) in the period by invoice document date "
     "(INV_HDR.DOC_DT), minus the total of credit notes (CN_HDR.AMT_LC) in the period by the credit note's own "
     "document date (CN_HDR.DOC_DT). When someone asks for revenue without saying more, they mean net invoiced sales."),
    ("Net invoiced sales", "Same as revenue: invoices minus credit notes, each by its own document date."),
    ("Gross invoiced sales", "Total of invoices by document date before credit notes. It is not revenue."),
    ("Credit note",
     "A document that reduces an earlier invoice because of a return, a price adjustment, damaged goods or a "
     "quantity dispute. Its amount is stored as a positive number and is subtracted. It counts in the period of "
     "its own document date, even when the original invoice is from an earlier period."),
    ("Cash collected",
     "Money received from customers: total of RCPT.AMT_LC by value date (RCPT.VAL_DT). It is a different measure "
     "from revenue and must never be reported as revenue."),
    ("Last quarter", "The most recent complete fiscal quarter before today's date."),
    ("Invoice status",
     "Payment state of an invoice on today's date. Every status is a valid billed invoice, so status never removes "
     "an invoice from revenue."),
]

COLUMNS = [
    ("TABLE_NAME", "COLUMN_NAME", "MEANING", "UNIT", "ALLOWED_VALUES"),
    ("INV_HDR", "INV_NO", "Invoice number", "", ""),
    ("INV_HDR", "CUST_ID", "Customer who was billed; links to CUST.CUST_ID", "", ""),
    ("INV_HDR", "DOC_DT", "Invoice document date; decides the period for revenue", "date", ""),
    ("INV_HDR", "AMT_LC", "Invoice amount in local currency, before credit notes", "SAR", ""),
    ("INV_HDR", "STS", "Payment status on today's date", "",
     "PD = paid in full; PT = partly paid; OP = open, nothing paid yet"),
    ("CN_HDR", "CN_NO", "Credit note number", "", ""),
    ("CN_HDR", "INV_NO", "Invoice that the credit note reduces; links to INV_HDR.INV_NO", "", ""),
    ("CN_HDR", "DOC_DT", "Credit note document date; decides the period", "date", ""),
    ("CN_HDR", "AMT_LC", "Credit note amount, stored positive, to be subtracted", "SAR", ""),
    ("CN_HDR", "RSN_CD", "Reason for the credit note", "",
     "RT = goods returned; PA = price adjustment; DM = damaged goods; QD = quantity dispute"),
    ("RCPT", "RCPT_NO", "Bank receipt number", "", ""),
    ("RCPT", "INV_NO", "Invoice that the receipt pays; links to INV_HDR.INV_NO", "", ""),
    ("RCPT", "VAL_DT", "Value date: the day the money reached the bank", "date", ""),
    ("RCPT", "AMT_LC", "Amount received", "SAR", ""),
    ("CUST", "CUST_ID", "Customer code", "", ""),
    ("CUST", "NM", "Customer name", "", ""),
    ("CUST", "SEG", "Customer segment", "",
     "ENT = enterprise; SMB = small and medium business; GOV = government"),
    ("CUST", "RGN", "Sales region", "",
     "CEN = Central; WST = Western; EST = Eastern; NTH = Northern; STH = Southern"),
]

RULES = [
    ("RULE_ID", "RULE"),
    ("R1", "The fiscal year is the calendar year: Q1 is January to March, Q2 April to June, Q3 July to September, "
           "Q4 October to December."),
    ("R2", "All amounts (AMT_LC) are in Saudi riyals (SAR), whole riyals, excluding VAT."),
    ("R3", "Official source for revenue: INV_HDR minus CN_HDR. Official source for cash collected: RCPT. "
           "Never use RCPT to report revenue."),
    ("R4", "Periods are decided by document date for invoices and credit notes, and by value date for receipts."),
    ("R5", "Report revenue as net invoiced sales in SAR millions with one decimal (for example SAR 4.5M), and state "
           "the period and how it was calculated."),
]


# ---------------------------------------------------------------- workbook

def build() -> tuple[dict[str, list[tuple]], dict[str, int]]:
    rng = random.Random(SEED)
    customers = make_customers(rng)
    invoices = make_invoices(rng, customers)
    credit_notes = make_credit_notes(rng, invoices)
    receipts = make_receipts(rng, invoices, credit_notes)
    set_status(invoices, credit_notes, receipts)

    lq = QUARTERS[-1]
    sums = {
        "invoices": sum(i["AMT_LC"] for i in invoices if in_q(i["DOC_DT"], lq)),
        "credit_notes": sum(c["AMT_LC"] for c in credit_notes if in_q(c["DOC_DT"], lq)),
        "receipts": sum(r["AMT_LC"] for r in receipts if in_q(r["VAL_DT"], lq)),
    }
    expected = {"invoices": TARGET_INV, "credit_notes": TARGET_CN, "receipts": TARGET_RCPT}
    if sums != expected:
        raise SystemExit(f"last-quarter sums {sums} do not match {expected}; workbook not written")
    assert max(i["DOC_DT"] for i in invoices) <= AS_OF
    assert max(r["VAL_DT"] for r in receipts) <= AS_OF

    def table(cols, rows):
        return [tuple(cols)] + [tuple(r[c] for c in cols) for r in rows]

    sheets = {
        "INV_HDR": table(["INV_NO", "CUST_ID", "DOC_DT", "AMT_LC", "STS"], invoices),
        "CN_HDR": table(["CN_NO", "INV_NO", "DOC_DT", "AMT_LC", "RSN_CD"], credit_notes),
        "RCPT": table(["RCPT_NO", "INV_NO", "VAL_DT", "AMT_LC"], receipts),
        "CUST": table(["CUST_ID", "NM", "SEG", "RGN"], customers),
        "ctx_glossary": GLOSSARY,
        "ctx_columns": COLUMNS,
        "ctx_rules": RULES,
    }
    return sheets, sums


def to_xlsx_bytes(sheets: dict[str, list[tuple]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(list(r))
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for col in ws.iter_cols(min_row=2):
            for cell in col:
                if isinstance(cell.value, date):
                    cell.number_format = "yyyy-mm-dd"
        for col in ws.columns:
            width = max(len(str(c.value)) for c in col if c.value is not None)
            ws.column_dimensions[col[0].column_letter].width = min(max(width + 2, 8), 80)
    wb.properties.creator = "make_demo_data.py"
    wb.properties.lastModifiedBy = "make_demo_data.py"
    wb.properties.created = datetime(2026, 10, 1)
    wb.properties.modified = datetime(2026, 10, 1)
    buf = io.BytesIO()
    wb.save(buf)
    return normalize_zip(buf.getvalue())


def normalize_zip(data: bytes) -> bytes:
    """Rewrite the .xlsx container with fixed timestamps so the bytes never depend on the clock."""
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            content = src.read(info.filename)
            if info.filename == "docProps/core.xml":
                content = re.sub(rb"(<dcterms:(?:created|modified)[^>]*>)[^<]*(</dcterms:)",
                                 rb"\g<1>" + FIXED_CORE_TIME.encode() + rb"\g<2>", content)
            zi = zipfile.ZipInfo(info.filename, date_time=FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            dst.writestr(zi, content)
    return out.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    sheets, sums = build()
    data = to_xlsx_bytes(sheets)
    args.out.write_bytes(data)
    counts = {k: len(v) - 1 for k, v in sheets.items()}
    print(f"wrote {args.out} ({len(data):,} bytes) sha256={hashlib.sha256(data).hexdigest()}")
    print(f"rows: {counts}")
    print("last quarter (2026-07-01 to 2026-09-30): "
          f"invoices {sums['invoices']:,}  credit notes {sums['credit_notes']:,}  receipts {sums['receipts']:,}")


if __name__ == "__main__":
    main()
