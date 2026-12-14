"""The Compare card's fact lines, built in Python from the parser's facts of a run's successful queries,
the same way web/app.js builds them (Astra review A1/A4/A5). The page checks compare what the card shows
with this, so the card can never state more than the run's own SQL holds."""
from __future__ import annotations

NO_PERIOD = "No period extracted — see the SQL"


def unique(items):
    return list(dict.fromkeys(items))


def card_lines(facts: list[dict]) -> list[str]:
    """facts: sql_facts(...) of each query that ran successfully, in order. Returns the <dd> texts.
    A query that read no workbook table does not back a figure (the page shows the no-query box)."""
    facts = [f for f in facts if f["tables"]]
    if not facts:
        return ["none: no query ran successfully"]
    periods = unique(p for f in facts for p in f["periods"])
    complete = all(f["periods_complete"] for f in facts)
    period = ("; ".join(periods) + ("" if complete else " · and other date conditions: see the SQL")) if periods else NO_PERIOD
    tables = unique(t for f in facts for t in f["tables"])
    lines = []
    calcs = unique(f.get("calculation") for f in facts if f.get("calculation"))
    if calcs and all(f.get("calculation") for f in facts):
        lines.append("; ".join(calcs))
    lines.append((", ".join(tables) if tables else "no table") + " · " + period)
    filters = unique(x for f in facts for x in f.get("filters") or [])
    if filters:
        lines.append(" and ".join(filters))
    return lines
