"""Ask one question from the command line (step 2).

    .venv\\Scripts\\python.exe -m app.ask --mode lost "What was our revenue last quarter?"
    .venv\\Scripts\\python.exe -m app.ask --mode context "What was our revenue last quarter?"

Prints the answer as it streams, each query the model ran, and the token totals
from Ollama. The full run (requests and raw replies) is logged in runs\\.
Add --json to print the final "done" event as JSON instead.
"""
from __future__ import annotations

import argparse
import json
import sys

from app.server import Demo, load_config, require_loopback


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.ask")
    p.add_argument("--mode", choices=["lost", "context"], required=True)
    p.add_argument("--json", action="store_true", help="print only the final event as JSON")
    p.add_argument("--ollama-host", help="another loopback Ollama, e.g. http://127.0.0.1:11435")
    p.add_argument("question")
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = {**load_config(), "ollama_host": require_loopback(a.ollama_host)} if a.ollama_host else None
    demo = Demo(cfg=cfg).start()
    last = None
    try:
        for ev in demo.ask(a.question, a.mode):
            last = ev
            if a.json:
                continue
            if ev["type"] == "text":
                print(ev["text"], end="", flush=True)
            elif ev["type"] == "step":
                print(f"\n[step {ev['step']}] {ev['summary']}\n  SQL: {ev['sql']}\n  "
                      + (ev["result"] or ev["error"] or "").replace("\n", "\n  "), flush=True)
            elif ev["type"] == "tokens":
                print(f"\n[tokens] input {ev['input']}  output {ev['output']}  total {ev['total']}  new {ev['new']}  "
                      f"cached {ev['cached']}  steps {ev['steps']}  {ev['seconds']} s", flush=True)
            elif ev["type"] == "error":
                print(f"\nERROR: {ev['message']}", flush=True)
    finally:
        demo.close()
    if a.json:
        print(json.dumps(last, ensure_ascii=False))
    elif last and last["type"] == "done":
        print(f"\n\nDONE ({last['stop_reason']}): {last['steps']} steps, {last['total']} tokens, {last['new']} new "
              f"({last['input']} in, {last['output']} out, cached {last['cached']}), {last['seconds']} s\n"
              f"log: {last['log']}")
    return 0 if last and last["type"] == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())
