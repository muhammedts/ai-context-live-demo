"""Review item R2: what Ollama's prompt cache really reuses, measured with real runs.

Each scenario first primes Ollama (one request, one output token, nothing shown or saved), then does
one real run through the app's own loop, and reports the run's cached and processed prompt tokens per
step and its seconds. What Ollama reuses is measured here, not assumed.

    .venv\\Scripts\\python.exe -B tests\\cache_probe.py [--ollama-host http://127.0.0.1:11435] [--out audit\\cache-probe.md]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app.server import Demo, load_config, ollama_client, require_loopback  # noqa: E402

REV = "What was our revenue last quarter?"
REV_NO_MARK = "What was our revenue last quarter"
CASH = "How much cash did we collect last quarter?"
CREDIT = "How much did credit notes reduce revenue last quarter?"
OTHER = "Say OK."   # an unrelated prompt: replaces whatever the single cache slot held


def prime(demo: Demo, mode: str | None, question: str, system_only: bool = False) -> float:
    """One request with num_predict 1, exactly like app.warm (mode None: no system prompt)."""
    messages = [] if mode is None else [{"role": "system", "content": demo.system_prompt(mode)}]
    if not system_only:
        messages.append({"role": "user", "content": question})
    body = demo.request_body(messages, with_tools=mode is not None)
    body["stream"] = False
    body["options"] = {**body["options"], "num_predict": 1}
    t = time.perf_counter()
    with ollama_client(demo.cfg) as client:
        client.post("/api/chat", json=body, timeout=600).raise_for_status()
    return time.perf_counter() - t


def per_step(log_path: str) -> list[tuple[int, int]]:
    """(prompt tokens, cached prompt tokens) of each step's final reply, from the run log."""
    out = []
    for line in open(log_path, encoding="utf-8"):
        d = json.loads(line)
        if d.get("kind") == "reply":
            raw = json.loads(d["raw"])
            if raw.get("done"):
                out.append((raw.get("prompt_eval_count") or 0, raw.get("prompt_eval_cached_count") or 0))
    return out


SCENARIOS = [
    ("exact repeat", [("lost", REV, False)], "lost", REV),
    ("same question, no question mark", [("lost", REV, False)], "lost", REV_NO_MARK),
    ("another question, same mode", [("lost", REV, False)], "lost", CASH),
    ("system prompt only primed", [("lost", "", True)], "lost", REV),
    ("other mode primed last (run_demo order: context, then lost)", [("context", REV, False), ("lost", REV, False)],
     "context", REV),
    ("cache displaced by an unrelated prompt", [(None, OTHER, False)], "lost", REV),
    ("all three questions primed, run the first", [("lost", REV, False), ("lost", CASH, False), ("lost", CREDIT, False)],
     "lost", REV),
    ("all three questions primed, run the second", [("lost", REV, False), ("lost", CASH, False), ("lost", CREDIT, False)],
     "lost", CASH),
]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ollama-host")
    ap.add_argument("--out", default=str(ROOT / "audit" / "cache-probe.md"))
    ap.add_argument("--only", help="run only the scenarios whose name contains this text")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    if a.ollama_host:
        cfg["ollama_host"] = require_loopback(a.ollama_host)
    demo = Demo(cfg=cfg).start()
    lines = [f"# Prompt cache probe (review item R2)\n",
             f"Run {dt.datetime.now().isoformat(timespec='seconds')}, model `{cfg['model']}`, Ollama {cfg['ollama_host']}, "
             f"options {json.dumps(cfg['options'])}. Each scenario primes Ollama, then makes one real run. "
             "Per step: prompt tokens / of which served from the cache.\n",
             "| Scenario | Primed with | Run | Step 1 prompt / cached | Later steps | Run seconds | Answer (start) |",
             "|---|---|---|---|---|---|---|"]
    try:
        for name, primes, mode, question in [s for s in SCENARIOS if not a.only or a.only in s[0]]:
            for p_mode, p_q, sys_only in primes:
                prime(demo, p_mode, p_q, sys_only)
            last = None
            for ev in demo.ask(question, mode):
                last = ev
            steps = per_step(last["log"]) if last.get("log") else []
            first = f"{steps[0][0]:,} / {steps[0][1]:,}" if steps else ""
            later = "; ".join(f"{p:,} / {c:,}" for p, c in steps[1:])
            primed = ", then ".join(("no system prompt" if pm is None else pm) + (" (system only)" if so else f": {pq}")
                                    for pm, pq, so in primes)
            row = (f"| {name} | {primed} | {mode}: {question} | {first} | {later} | {last.get('seconds')} | "
                   f"{str(last.get('answer') or last.get('message') or '')[:70].replace('|', '/')} |")
            lines.append(row)
            print(row, flush=True)
            Path(a.out).write_text("\n".join(lines) + "\n", encoding="utf-8")   # each row is kept as it ends
    finally:
        demo.close()
    Path(a.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
