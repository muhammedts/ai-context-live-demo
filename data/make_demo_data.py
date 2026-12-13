"""Builds the sample workbook data\\demo_data.xlsx for the live demo.

The workbook reproduces slide 12. All figures are illustrative.
- Data sheets (short coded column names, as in a real billing system):
  INV_HDR, CN_HDR, RCPT, CUST
- Context sheets (name starts with ctx_), the semantic layer: ctx_metrics, ctx_tables,
  ctx_columns, ctx_rules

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


# ---------------------------------------------------------------- the rest of the data estate
# Tarek's decision of 13 December 2026 ("Realistic data estate"): a real billing/ERP export holds more
# than the certified tables: an old backup, staging, invoice lines, tax detail, orders, quotes, ledger
# journals, an aging snapshot, unapplied receipts, draft credit notes and an old customer master.
# All of them are internally consistent with the certified data, and several give a tempting but wrong
# "revenue" for Q3. Built with their own random stream (ESTATE_SEED), after the certified tables, so the
# certified tables and their sums are exactly what they were. Short codes only: nothing in a data sheet
# explains a code (the leak tests still apply).

ESTATE_SEED = SEED + 1
ESTATE_TABLES = ["INV_HDR_BAK", "INV_STG", "INV_LN", "TAX_DTL", "SO_HDR", "QT_HDR", "GL_JRNL", "GL_ACCT",
                 "AR_AGE", "RCPT_UNAPP", "CN_TMP", "CUST_OLD", "PRD", "FX_RT", "DEPT", "RGN_MAP"]
TAX_RATE_PCT = 15


def _seq(prefix: str, n: int, width: int = 5) -> str:
    return f"{prefix}{n:0{width}d}"


def make_estate(customers: list[dict], invoices: list[dict], credit_notes: list[dict],
                receipts: list[dict]) -> dict[str, list[tuple]]:
    rng = random.Random(ESTATE_SEED)
    lq = QUARTERS[-1]
    out: dict[str, list[tuple]] = {}

    # INV_HDR_BAK: an extract of INV_HDR taken on 2026-09-01 (statuses as they were, August cut-off).
    ext = date(2026, 9, 1)
    out["INV_HDR_BAK"] = [("INV_NO", "CUST_ID", "DOC_DT", "AMT_LC", "STS", "EXT_DT")] + [
        (i["INV_NO"], i["CUST_ID"], i["DOC_DT"], i["AMT_LC"], "OP" if i["DOC_DT"] > date(2026, 7, 15) else i["STS"], ext)
        for i in invoices if i["DOC_DT"] < ext]

    # INV_STG: the staging load of the last two quarters: posted rows, re-loaded duplicates, unposted rows.
    stg, n = [], 0
    for i in invoices:
        if i["DOC_DT"] < QUARTERS[-2][0]:
            continue
        loads = 2 if rng.random() < 0.09 else 1
        for k in range(loads):
            n += 1
            stg.append((_seq("S", n, 6), i["INV_NO"], i["DOC_DT"], i["AMT_LC"], "Y", 7100 + k))
    for k in range(14):
        n += 1
        d = rand_date(rng, lq[0], lq[1])
        stg.append((_seq("S", n, 6), f"I26P{k + 1:04d}", d, rng.randint(40_000, 160_000), "N", 7101))
    stg.sort(key=lambda r: (r[2], r[0]))
    out["INV_STG"] = [("STG_ID", "INV_NO", "DOC_DT", "AMT_LC", "PST_FLG", "LOAD_ID")] + stg

    # INV_LN: invoice lines; LN_AMT adds up to the invoice, tax on top, GRS_AMT = LN_AMT + TAX_AMT.
    prds = [f"P{k:03d}" for k in range(1, 31)]
    lines = []
    for i in invoices:
        k = rng.choice([1, 1, 2, 2, 3, 4])
        nets = scale_to([rng.uniform(0.5, 1.5) for _ in range(k)], i["AMT_LC"])
        for ln, net in enumerate(nets, 1):
            tax = round(net * TAX_RATE_PCT / 100)
            lines.append((i["INV_NO"], ln, rng.choice(prds), rng.randint(1, 40), net, tax, net + tax))
    out["INV_LN"] = [("INV_NO", "LN_NO", "PRD_CD", "QTY", "LN_AMT", "TAX_AMT", "GRS_AMT")] + lines

    # TAX_DTL: tax per invoice (the sum of its lines).
    tax_by = defaultdict(lambda: [0, 0])
    for inv, _, _, _, net, tax, _ in lines:
        tax_by[inv][0] += net
        tax_by[inv][1] += tax
    out["TAX_DTL"] = [("INV_NO", "TAX_CD", "TAX_BASE", "TAX_AMT")] + [
        (i["INV_NO"], "S15", tax_by[i["INV_NO"]][0], tax_by[i["INV_NO"]][1]) for i in invoices]

    # SO_HDR: the order behind each invoice (booked earlier, sometimes for more), plus open orders.
    so, n = [], 0
    for i in invoices:
        n += 1
        so.append((_seq("SO", n), i["CUST_ID"], i["DOC_DT"] - timedelta(days=rng.randint(5, 35)),
                   round(i["AMT_LC"] * rng.uniform(1.0, 1.12)), "IV"))
    for _ in range(38):
        n += 1
        so.append((_seq("SO", n), rng.choice(customers)["CUST_ID"], rand_date(rng, lq[0], AS_OF),
                   rng.randint(30_000, 190_000), rng.choice(["BK", "BK", "CL"])))
    so.sort(key=lambda r: (r[2], r[0]))
    out["SO_HDR"] = [("SO_NO", "CUST_ID", "ORD_DT", "ORD_AMT", "SO_STS")] + so

    # QT_HDR: quotes; about a third won.
    qt = []
    for n in range(1, 241):
        d = rand_date(rng, QUARTERS[0][0], AS_OF)
        qt.append((_seq("Q", n), rng.choice(customers)["CUST_ID"], d, rng.randint(25_000, 260_000),
                   "Y" if rng.random() < 0.35 else "N"))
    qt.sort(key=lambda r: (r[2], r[0]))
    out["QT_HDR"] = [("QT_NO", "CUST_ID", "QT_DT", "QT_AMT", "WON_FLG")] + [
        (f"Q{k:05d}", *r[1:]) for k, r in enumerate(qt, 1)]

    # GL_JRNL: monthly summary journals by source, with month-end accruals reversed the next month.
    months = []
    m = date(QUARTERS[0][0].year, QUARTERS[0][0].month, 1)
    while m <= date(2026, 9, 1):
        months.append(m)
        m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
    gl, n = [], 0

    def je(d, src, entries):
        nonlocal n
        n += 1
        for acct, dr, cr in entries:
            gl.append((_seq("JE", n), d, acct, dr, cr, src))

    prev_acr = 0
    for m in months:
        end = date(m.year + (m.month == 12), m.month % 12 + 1, 1) - timedelta(days=1)
        inv_m = [i for i in invoices if m <= i["DOC_DT"] <= end]
        cn_m = [x for x in credit_notes if m <= x["DOC_DT"] <= end]
        rc_m = [x for x in receipts if m <= x["VAL_DT"] <= end]
        net = sum(i["AMT_LC"] for i in inv_m)
        tax = sum(tax_by[i["INV_NO"]][1] for i in inv_m)
        cnet = sum(x["AMT_LC"] for x in cn_m)
        ctax = round(cnet * TAX_RATE_PCT / 100)
        cash = sum(x["AMT_LC"] for x in rc_m)
        je(end, "INV", [("1100", net + tax, 0), ("4000", 0, net), ("2200", 0, tax)])
        if cnet:
            je(end, "CN", [("4000", cnet, 0), ("2200", ctax, 0), ("1100", 0, cnet + ctax)])
        je(end, "RCV", [("1000", cash, 0), ("1100", 0, cash)])
        if prev_acr:
            je(m, "REV", [("4000", prev_acr, 0), ("1150", 0, prev_acr)])
        prev_acr = rng.randint(150_000, 420_000)
        je(end, "ACR", [("1150", prev_acr, 0), ("4000", 0, prev_acr)])
    out["GL_JRNL"] = [("JE_NO", "JE_DT", "ACCT_CD", "DR_AMT", "CR_AMT", "SRC_CD")] + gl

    # GL_ACCT: the accounts used, codes only.
    out["GL_ACCT"] = [("ACCT_CD", "ACCT_GRP", "NRM_BAL", "ACT_FLG")] + [
        ("1000", "A", "D", "Y"), ("1100", "A", "D", "Y"), ("1150", "A", "D", "Y"), ("2200", "L", "C", "Y"),
        ("4000", "I", "C", "Y"), ("4010", "I", "C", "N"), ("5000", "X", "D", "Y")]

    # AR_AGE: open balance per customer on 2026-09-30, by days since the invoice date.
    snap = lq[1]
    credited, paid = defaultdict(int), defaultdict(int)
    for x in credit_notes:
        if x["DOC_DT"] <= snap:
            credited[x["INV_NO"]] += x["AMT_LC"]
    for x in receipts:
        if x["VAL_DT"] <= snap:
            paid[x["INV_NO"]] += x["AMT_LC"]
    buckets = defaultdict(lambda: [0, 0, 0, 0])
    for i in invoices:
        if i["DOC_DT"] > snap:
            continue
        open_amt = i["AMT_LC"] - credited[i["INV_NO"]] - paid[i["INV_NO"]]
        if open_amt <= 0:
            continue
        age = (snap - i["DOC_DT"]).days
        buckets[i["CUST_ID"]][0 if age <= 30 else 1 if age <= 60 else 2 if age <= 90 else 3] += open_amt
    out["AR_AGE"] = [("SNAP_DT", "CUST_ID", "B000_030", "B031_060", "B061_090", "B091_P", "TOT_OS")] + [
        (snap, cid, *b, sum(b)) for cid, b in sorted(buckets.items())]

    # RCPT_UNAPP: money in the bank not yet matched to an invoice.
    un = sorted(((rand_date(rng, QUARTERS[-2][0], AS_OF), rng.randint(8_000, 75_000)) for _ in range(26)))
    out["RCPT_UNAPP"] = [("RCPT_NO", "VAL_DT", "AMT_LC", "BNK_REF")] + [
        (_seq("U26", k, 4), d, a, f"FT{rng.randint(10**7, 10**8 - 1)}") for k, (d, a) in enumerate(un, 1)]

    # CN_TMP: draft credit notes, never approved.
    cands = [i for i in invoices if i["DOC_DT"] >= QUARTERS[-2][0]]
    drafts = sorted(((rand_date(rng, lq[0], lq[1]), rng.choice(cands)) for _ in range(17)), key=lambda x: x[0])
    out["CN_TMP"] = [("CN_NO", "INV_NO", "DOC_DT", "AMT_LC", "APR_FLG")] + [
        (_seq("T26", k, 4), inv["INV_NO"], d, min(rng.randint(5_000, 70_000), inv["AMT_LC"] // 2), "N")
        for k, (d, inv) in enumerate(drafts, 1)]

    # CUST_OLD: the customer master before the 2026 re-segmentation.
    old_seg = {"ENT": "KEY", "SMB": "STD", "GOV": "PUB"}
    out["CUST_OLD"] = [("CUST_ID", "NM", "SEG", "RGN", "VLD_TO")] + [
        (x["CUST_ID"], x["NM"], old_seg[x["SEG"]] if rng.random() < 0.85 else "STD", x["RGN"], date(2025, 12, 31))
        for x in customers]

    # PRD: the product codes used on invoice lines; FX_RT: monthly rates, ISO numeric currency codes;
    # DEPT: departments; RGN_MAP: an older region coding.
    out["PRD"] = [("PRD_CD", "PRD_GRP", "UOM", "LST_PRC")] + [
        (p, rng.choice(["HW", "SW", "SV", "CN"]), rng.choice(["EA", "BOX", "HR", "KG"]), rng.randint(50, 9_000)) for p in prds]
    out["FX_RT"] = [("RT_DT", "FROM_CCY", "TO_CCY", "RT_X10000")] + [
        (m, ccy, "682", base + rng.randint(-40, 40)) for m in months for ccy, base in (("840", 37500), ("978", 40800), ("784", 10211))]
    out["DEPT"] = [("DEPT_CD", "DEPT_GRP", "CC_CD")] + [
        (f"D{k:02d}", rng.choice(["OPS", "COM", "FIN", "ADM"]), f"CC{rng.randint(100, 999)}") for k in range(1, 13)]
    out["RGN_MAP"] = [("RGN", "RGN_OLD", "VLD_FROM")] + [
        (r, o, date(2026, 1, 1)) for r, o in (("CEN", "R1"), ("WST", "R2"), ("EST", "R3"), ("NTH", "R4"), ("STH", "R4"))]
    return out


# ---------------------------------------------------------------- context sheets
# The semantic layer (Tarek's decision of 13 December 2026): mode 2 gets these sheets, joined with
# the loader's real table and column names and types, in place of the raw schema and sample rows.
# Business meaning only: no figure, no sample value, no query.

TABLES = [
    ("TABLE_NAME", "DESCRIPTION"),
    ("INV_HDR", "Invoices, one row per invoice"),
    ("CN_HDR", "Credit notes, one row per credit note; each reduces one earlier invoice"),
    ("RCPT", "Bank receipts, one row per payment received"),
    ("CUST", "Customers, one row per customer"),
]

COLUMNS = [
    ("TABLE_NAME", "COLUMN_NAME", "MEANING"),
    ("INV_HDR", "INV_NO", "invoice number"),
    ("INV_HDR", "CUST_ID", "billed customer, = CUST.CUST_ID"),
    ("INV_HDR", "DOC_DT", "invoice date; decides the period of an invoice"),
    ("INV_HDR", "AMT_LC", "invoice amount, SAR, before credit notes"),
    ("INV_HDR", "STS", "payment status today: PD paid, PT partly paid, OP open (all are billed invoices)"),
    ("CN_HDR", "CN_NO", "credit note number"),
    ("CN_HDR", "INV_NO", "invoice it reduces, = INV_HDR.INV_NO"),
    ("CN_HDR", "DOC_DT", "credit note date; decides the period of a credit note"),
    ("CN_HDR", "AMT_LC", "credit note amount, SAR, stored positive, to subtract"),
    ("CN_HDR", "RSN_CD", "reason: RT returned, PA price adjustment, DM damaged, QD quantity dispute"),
    ("RCPT", "RCPT_NO", "receipt number"),
    ("RCPT", "INV_NO", "invoice it pays, = INV_HDR.INV_NO"),
    ("RCPT", "VAL_DT", "value date, the day the money reached the bank; decides the period of a receipt"),
    ("RCPT", "AMT_LC", "amount received, SAR"),
    ("CUST", "CUST_ID", "customer code"),
    ("CUST", "NM", "customer name"),
    ("CUST", "SEG", "segment: ENT enterprise, SMB small and medium business, GOV government"),
    ("CUST", "RGN", "region: CEN Central, WST Western, EST Eastern, NTH Northern, STH Southern"),
]

METRICS = [
    ("METRIC", "DEFINITION"),
    ("Revenue (net invoiced sales)",
     "sum of INV_HDR.AMT_LC with INV_HDR.DOC_DT in the period, minus sum of CN_HDR.AMT_LC with CN_HDR.DOC_DT in "
     "the period (each by its own date, even if the invoice is older). \"Revenue\" alone means this. Invoice status "
     "never removes an invoice."),
    ("Revenue by customer, segment or region",
     "for each group, the revenue of that group only: invoices of the group's customers (INV_HDR joined to CUST "
     "on CUST_ID) minus credit notes on those customers' invoices (CN_HDR joined to INV_HDR on INV_NO, then to "
     "CUST), both in the period. Each sum must be filtered to the group, so the groups add up to total revenue."),
    ("Gross invoiced sales", "invoices only, before credit notes; not revenue"),
    ("Cash collected", "sum of RCPT.AMT_LC with RCPT.VAL_DT in the period; never revenue"),
]

RULES = [
    ("RULE",),
    ("Quarters are calendar quarters: Q1 Jan-Mar, Q2 Apr-Jun, Q3 Jul-Sep, Q4 Oct-Dec. \"Last quarter\" is the most "
     "recent complete quarter before today.",),
    ("Amounts are whole Saudi riyals (SAR), excluding VAT. Report money in SAR millions with one decimal.",),
    ("Official sources: revenue from INV_HDR and CN_HDR; cash from RCPT.",),
    ("Not certified for reporting (backups, staging, drafts, orders, quotes, ledger detail, snapshots): "
     + ", ".join(ESTATE_TABLES) + ".",),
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
        **make_estate(customers, invoices, credit_notes, receipts),
        "ctx_metrics": METRICS,
        "ctx_tables": TABLES,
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
