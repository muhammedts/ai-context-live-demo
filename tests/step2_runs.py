"""Step 2 live runs: the same question in both modes, alternating which mode goes first.

    .venv\\Scripts\\python.exe tests\\step2_runs.py --pairs 10
    .venv\\Scripts\\python.exe tests\\step2_runs.py --pairs 3 --question cash --question segment --out audit\\x.md
    (--ollama-host http://127.0.0.1:11435 uses another loopback Ollama, e.g. the one run_demo starts)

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

from app.server import Demo, load_config, require_loopback  # noqa: E402
from score import SCORERS  # noqa: E402

QUESTIONS = {"revenue": "What was our revenue last quarter?", "cash": "How much cash did we collect last quarter?",
             "segment": "Which customer segment brought the most revenue last quarter?",
             "credit": "How much did credit notes reduce revenue last quarter?"}


def cell(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--pairs", type=int, default=10)
    p.add_argument("--question", action="append", choices=sorted(QUESTIONS), help="default: revenue")
    p.add_argument("--ollama-host")
    p.add_argument("--out", default=str(ROOT / "audit" / "step-2-runs.md"))
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(a.out)
    questions = [QUESTIONS[q] for q in (a.question or ["revenue"])]
    demo = Demo(cfg={**load_config(), "ollama_host": require_loopback(a.ollama_host)} if a.ollama_host else None).start()
    cfg = demo.cfg
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"# Step 2 live runs\n\nStarted {dt.datetime.now().isoformat(timespec='seconds')}. "
                f"Model `{cfg['model']}`, options {json.dumps(cfg['options'])}, think {cfg['think']}, "
                f"step limit {cfg['step_limit']}, Ollama {cfg['ollama_host']}. Questions: "
                + "; ".join(f"\"{q}\"" for q in questions) + ". Pairs alternate which mode runs first. "
                "Rows are written as each run ends; scores come from `tests\\score.py`. New = input tokens not "
                "served from Ollama's prompt cache + output tokens.\n\n"
                "| # | Question | Mode | Answer (as given) | Figure | Period | Calc | Pass | Steps | Queries | Input | "
                "Output | Cached | New | Total | Seconds | Stop | Log |\n"
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
    n = 0
    try:
        for question in questions:
          short = next(k for k, v in QUESTIONS.items() if v == question)
          for i in range(a.pairs):
            order = ["context", "lost"] if i % 2 == 0 else ["lost", "context"]
            for mode in order:
                n += 1
                last, queries = None, []
                for ev in demo.ask(question, mode):
                    last = ev
                    if ev.get("type") == "step" and ev.get("sql"):
                        queries.append({"sql": ev["sql"], "result": ev.get("result"), "ok": ev.get("ok")})
                if last["type"] == "done":
                    s = SCORERS[question](last["answer"], queries)   # the model's own queries prove the calculation
                    row = (f"| {n} | {short} | {mode} | {cell(last['answer'])} | {'yes' if s['figure'] else 'no'} | "
                           f"{'yes' if s['period'] else 'no'} | {'yes' if s['calculation'] else 'no'} | "
                           f"**{'PASS' if s['passed'] else 'fail'}** | {last['steps']} | {last['queries']} | "
                           f"{last['input']} | {last['output']} | {last['cached']} | {last.get('new')} | {last['total']} | "
                           f"{last['seconds']} | {last['stop_reason']} | {Path(last['log']).name} |\n")
                else:
                    row = (f"| {n} | {short} | {mode} | ERROR: {cell(last['message'])} | | | | **fail** | "
                           f"{last.get('steps')} | | {last.get('input')} | {last.get('output')} | {last.get('cached')} | "
                           f"{last.get('new')} | {last.get('total')} | {last.get('seconds')} | error | |\n")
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
