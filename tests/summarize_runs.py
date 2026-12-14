"""Summarize run tables written by tests\\step2_runs.py: per question and mode, the number of
correct answers, the median total tokens, new tokens and seconds (error rows count as wrong
and are left out of the medians), and how many runs ended other than with a complete answer
(cut at the output limit, step limit, errors).

    .venv\\Scripts\\python.exe -B tests\\summarize_runs.py audit\\semantic-runs-revenue.md audit\\semantic-runs-cash-segment.md
"""
from __future__ import annotations

import statistics
import sys
from collections import defaultdict


def rows(path: str):
    for line in open(path, encoding="utf-8"):
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if len(cells) == 18 and cells[0].isdigit():
            yield cells


def main(paths: list[str]) -> None:
    groups = defaultdict(list)
    for p in paths:
        for c in rows(p):
            groups[(c[1], c[2])].append(c)
    print("| Question | Mode | Correct | Median total tokens | Median new tokens | Median seconds | Median steps | Not a complete answer |")
    print("|---|---|---|---|---|---|---|---|")
    for (q, mode), rs in sorted(groups.items(), key=lambda kv: (["revenue", "cash", "segment", "credit"].index(kv[0][0]), kv[0][1])):
        ok = sum("PASS" in r[7] for r in rs)
        done = [r for r in rs if not r[3].startswith("ERROR")]

        def med(i):
            vals = [float(r[i]) for r in done if r[i] not in ("", "None")]
            return f"{statistics.median(vals):,.0f}" if i != 15 else f"{statistics.median(vals):.1f}"
        label = "1 Data only" if mode == "lost" else "2 Data + Context"
        ends = defaultdict(int)
        for r in rs:
            stop = "error" if r[3].startswith("ERROR") else r[16]
            if stop != "answer":
                ends[{"output_limit": "cut at output limit", "step_limit": "step limit"}.get(stop, stop)] += 1
        other = ", ".join(f"{n} {k}" for k, n in sorted(ends.items())) or "0"
        print(f"| {q} | {label} | {ok} of {len(rs)} | {med(14)} | {med(13)} | {med(15)} | {med(8)} | {other} |")


if __name__ == "__main__":
    main(sys.argv[1:])
