"""Check run logs: token totals must equal the sums of the raw Ollama fields.

    .venv\\Scripts\\python.exe tests\\check_run_logs.py runs\\*.jsonl

For each log it recomputes input (prompt_eval_count), output (eval_count) and
cached (prompt_eval_cached_count) from the raw final reply line of every step,
compares them with the "done" record, and checks that the first request of the
run holds only [system, user] (a fresh conversation).
"""
from __future__ import annotations

import glob
import json
import sys


def check(path: str) -> tuple[bool, str]:
    rows = [json.loads(x) for x in open(path, encoding="utf-8")]
    done = next((r for r in rows if r["kind"] == "done"), None)
    if done is None:
        return False, "no done record (error or cancelled run)"
    finals = [json.loads(r["raw"]) for r in rows if r["kind"] == "reply" and json.loads(r["raw"]).get("done")]
    requests = [r for r in rows if r["kind"] == "request"]
    inp = sum(f.get("prompt_eval_count", 0) for f in finals)
    out = sum(f.get("eval_count", 0) for f in finals)
    cached_vals = [f["prompt_eval_cached_count"] for f in finals if "prompt_eval_cached_count" in f]
    cached = sum(cached_vals) if cached_vals else None
    fresh = [m["role"] for m in requests[0]["body"]["messages"]] == ["system", "user"]
    new = inp - (cached or 0) + out
    ok = (inp, out, cached, len(finals), len(requests)) == (done["input"], done["output"], done["cached"],
                                                            done["steps"], done["steps"]) and fresh
    if "new" in done:  # logs from 13 Dec 2026 on (semantic layer) also carry new tokens
        ok = ok and done["new"] == new
    return ok, (f"raw sums in={inp} out={out} cached={cached} steps={len(finals)} | done in={done['input']} "
                f"out={done['output']} cached={done['cached']} new={done.get('new', '-')} (raw {new}) steps={done['steps']} | fresh start={fresh}")


if __name__ == "__main__":
    paths = sorted(p for arg in sys.argv[1:] for p in glob.glob(arg))
    bad = 0
    for p in paths:
        ok, msg = check(p)
        bad += not ok
        print(f"{'OK  ' if ok else 'BAD '} {p.split(chr(92))[-1]}  {msg}")
    print(f"{len(paths) - bad} of {len(paths)} logs match")
    raise SystemExit(1 if bad else 0)
