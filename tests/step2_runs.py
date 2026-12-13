"""Step 2 live runs: the same question in both modes, alternating which mode goes first.

    .venv\\Scripts\\python.exe tests\\step2_runs.py --pairs 10

Each row is appended to audit\\step-2-runs.md the moment the run ends (answers as
they came out, right or wrong), and the full run logs (request bodies and raw
Ollama replies) are in runs\\. Nothing is retried or left out.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app.server import Demo  # noqa: E402
from score import score  # noqa: E402

QUESTION = "What was our revenue last quarter?"


def cell(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--pairs", type=int, default=10)
    p.add_argument("--out", default=str(ROOT / "audit" / "step-2-runs.md"))
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(a.out)
    demo = Demo().start()
    cfg = demo.cfg
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"# Step 2 live runs\n\nStarted {dt.datetime.now().isoformat(timespec='seconds')}. "
                f"Model `{cfg['model']}`, options {json.dumps(cfg['options'])}, think {cfg['think']}, "
                f"step limit {cfg['step_limit']}. Question: \"{QUESTION}\". Pairs alternate which mode runs first. "
                "Rows are written as each run ends; scores come from `tests\\score.py`.\n\n"
                "| # | Mode | Answer (as given) | Figure | Period | Calc | Pass | Steps | Queries | Input | Output | "
                "Cached | Total | Seconds | Stop | Log |\n"
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
    n = 0
    try:
        for i in range(a.pairs):
            order = ["context", "lost"] if i % 2 == 0 else ["lost", "context"]
            for mode in order:
                n += 1
                last = None
                for ev in demo.ask(QUESTION, mode):
                    last = ev
                if last["type"] == "done":
                    s = score(last["answer"])
                    row = (f"| {n} | {mode} | {cell(last['answer'])} | {'yes' if s['figure'] else 'no'} | "
                           f"{'yes' if s['period'] else 'no'} | {'yes' if s['calculation'] else 'no'} | "
                           f"**{'PASS' if s['passed'] else 'fail'}** | {last['steps']} | {last['queries']} | "
                           f"{last['input']} | {last['output']} | {last['cached']} | {last['total']} | "
                           f"{last['seconds']} | {last['stop_reason']} | {Path(last['log']).name} |\n")
                else:
                    row = (f"| {n} | {mode} | ERROR: {cell(last['message'])} | | | | **fail** | {last.get('steps')} | | "
                           f"{last.get('input')} | {last.get('output')} | {last.get('cached')} | {last.get('total')} | "
                           f"{last.get('seconds')} | error | |\n")
                with open(out, "a", encoding="utf-8") as f:
                    f.write(row)
                print(row, end="", flush=True)
    finally:
        demo.close()
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"\nFinished {dt.datetime.now().isoformat(timespec='seconds')}.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
