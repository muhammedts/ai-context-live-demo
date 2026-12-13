"""The system prompts of the two tabs, and the run_sql tool definition.

There is ONE template. Tab 1 ("lost") gets the template filled with the demo
date and the schema text. Tab 2 ("context") gets exactly the same text with the
context text appended in a delimited block at the end. Nothing else differs:
the same instructions, the same tool, the same settings (PLAN.md hard rules).

The wording asks both tabs for the same thing: write the exact dates of the
period first, get every figure from run_sql, then answer in one sentence with the
figure, the period and how it was calculated, and name any assumption. It names
no figure, no measure definition, no quarter and no table to prefer. The date is
the demo date from config.yaml, written out in words and as YYYY-MM-DD.

The run_sql description carries SQL dialect help only (one SELECT, names as
listed, date literals, scalar subqueries, UNION ALL column names), with
placeholder names; it says nothing about the business or any column's meaning.
(Speed-up of 13 December 2026, Tarek's choice: shorter answers, fewer failed
first queries, the same text for both tabs.)
"""
from __future__ import annotations

import datetime as dt

SYSTEM_TEMPLATE = """\
You are a data analyst. Answer the user's question from the company data below.
Today is {long_date} ({demo_date}).

Query the data with the run_sql tool: one DuckDB SELECT per call. Let SQL do all arithmetic, and never state a figure that did not come from a run_sql result.
Before your first query, write one line: "Period: <first day> to <last day>" with the exact dates (YYYY-MM-DD) the question is about, worked out from today's date. Then call run_sql.

DATA TABLES
{schema_text}
When you have the result, give your final answer in one sentence: the figure, the period it covers, and how you calculated it. If you had to assume anything, add one short sentence saying what."""

CONTEXT_BLOCK = """

BUSINESS CONTEXT (from the workbook's context sheets)
{context_text}END OF BUSINESS CONTEXT"""

RUN_SQL_TOOL = {
    "type": "function",
    "function": {
        "name": "run_sql",
        "description": "Run one read-only SELECT query (DuckDB SQL dialect) on the data tables and return the result "
                       "(at most 200 rows). SQL tips: write exactly one SELECT statement, on one line. Use table "
                       "and column names exactly as listed under DATA TABLES; double-quote a name only if it has "
                       "spaces or symbols. Write dates as DATE 'YYYY-MM-DD'. To combine totals from different "
                       "tables in one query, use scalar subqueries, for example SELECT (SELECT SUM(x) FROM table_a) "
                       "AS total_a, (SELECT SUM(y) FROM table_b) AS total_b. In a UNION ALL, every column takes "
                       "its name from the first SELECT.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "One DuckDB SELECT statement, on one line."}},
            "required": ["query"],
        },
    },
}

MODES = ("lost", "context")


def long_date(demo_date: str) -> str:
    """'2026-10-15' -> 'Thursday 15 October 2026' (English names, independent of the Windows locale)."""
    d = dt.date.fromisoformat(str(demo_date))
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    months = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
              "October", "November", "December"]
    return f"{days[d.weekday()]} {d.day} {months[d.month - 1]} {d.year}"


def system_prompt(mode: str, schema_text: str, demo_date: str, context_text: str) -> str:
    """The system prompt for one tab. ``context_text`` is used only in context mode."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, not {mode!r}")
    text = SYSTEM_TEMPLATE.format(long_date=long_date(demo_date), demo_date=demo_date, schema_text=schema_text)
    if mode == "context":
        text += CONTEXT_BLOCK.format(context_text=context_text)
    return text
