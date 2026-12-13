"""Re-score recorded runs from their raw run logs with tests\\score.py, giving each scorer the
model's own queries (sql, result) from the log, so the calculation and date basis are checked
against what the model actually ran.

    .\\.venv\\Scripts\\python.exe -B tests\\rescore_runs.py audit\\semantic-runs-revenue.md audit\\semantic-runs-cash-segment.md audit\\semantic-runs-credit.md

Reads the log names from the tables (last column), loads runs\\<log>, and prints one line per run
and a count per question and mode.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import SCORERS  # noqa: E402

LOG = re.compile(r"(\d{8}-\d{6}-\d+-(?:lost|context)\.jsonl)")


def read_log(path: Path) -> dict:
    run = {"queries": []}
    for line in path.read_text(encoding="utf-8").splitlines():
        o = json.loads(line)
        if o["kind"] == "start":
            run["question"], run["mode"] = o["question"], o["mode"]
        elif o["kind"] == "tool":
            ev = o["event"]
            run["queries"].append({"sql": ev.get("sql"), "result": ev.get("result"), "ok": ev.get("ok")})
        elif o["kind"] == "done":
            run["answer"] = o.get("answer") or ""
    return run


def main(tables: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    counts = defaultdict(lambda: [0, 0, 0])
    for table in tables:
        for name in dict.fromkeys(LOG.findall(Path(table).read_text(encoding="utf-8"))):
            path = ROOT / "runs" / name
            if not path.exists():
                path = next(ROOT.glob(f"runs/**/{name}"), path)
            run = read_log(path)
            scorer = SCORERS[run["question"]]
            text_only = scorer(run["answer"])
            with_sql = scorer(run["answer"], run["queries"])
            k = (run["question"], run["mode"])
            counts[k][0] += 1
            counts[k][1] += text_only["passed"]
            counts[k][2] += with_sql["passed"]
            print(f"{name} | {run['mode']:7} | text {'PASS' if text_only['passed'] else 'fail'} | "
                  f"text+SQL {'PASS' if with_sql['passed'] else 'fail'} | {'; '.join(with_sql['reasons'])[:160]}")
    print("\n| Question | Mode | Runs | Pass (text only) | Pass (text + the model's SQL) |\n|---|---|---|---|---|")
    for (q, mode), (n, a, b) in sorted(counts.items()):
        print(f"| {q} | {mode} | {n} | {a} | {b} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
