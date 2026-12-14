"""Step 6 rehearsal: the three rehearsal questions (config.yaml `questions:`) in both modes, N runs
each, alternating which mode goes first, on a model warmed the way run_demo warms it.

    .venv\\Scripts\\python.exe -B tests\\rehearsal.py                  # 10 runs per question and mode
    .venv\\Scripts\\python.exe -B tests\\rehearsal.py --runs 3 --out runs\\rehearsal-short.md
    (--ollama-host http://127.0.0.1:11435 uses the demo's own Ollama that run_demo starts)

Writes runs\\rehearsal.md: one row per run the moment it ends (answer as given, scorer verdict,
steps, input, output, cached and total tokens, cached tokens per step, seconds, how it ended), then
per question and mode the number of passes and the median and worst case of tokens, steps and
seconds. Nothing is retried or left out: an error is a row like any other and counts as a fail.
It does not run by itself, and nothing here sets a target: every number is what the model did.
Its "Done when" (PLAN.md step 6) is read from the report: mode 2 passes every run and the worst
warm time is under the cutoff.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
import sys

import httpx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app.server import Demo, load_config, require_loopback  # noqa: E402
from score import SCORERS  # noqa: E402

LABEL = {"lost": "1 Data only", "context": "2 Data + Context"}
HEADER = ("| # | Question | Mode | Answer (as given) | Pass | Steps | Queries | Input | Output | Cached | "
          "Cached per step | Total | Seconds | Ended | Log |\n"
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")


def cell(text) -> str:
    return str("" if text is None else text).replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def cached_per_step(log_path: str | None) -> list[int | None]:
    """Ollama's prompt_eval_cached_count of each step's final reply, read from the run log."""
    out: list[int | None] = []
    if not log_path or not Path(log_path).exists():
        return out
    for line in open(log_path, encoding="utf-8"):
        d = json.loads(line)
        if d.get("kind") != "reply":
            continue
        raw = json.loads(d["raw"])
        if raw.get("done"):
            out.append(raw.get("prompt_eval_cached_count"))
    return out


def ended(last: dict) -> str:
    if last.get("type") != "done":
        return f"error: {last.get('code') or ''}".strip()
    return {"answer": "answer", "step_limit": "step limit", "output_limit": "cut at output limit"}.get(
        last.get("stop_reason"), str(last.get("stop_reason")))


def row(n: int, question: str, mode: str, last: dict, passed: bool, per_step: list) -> dict:
    done = last.get("type") == "done"
    return {"n": n, "question": question, "mode": mode, "answer": last.get("answer") if done else last.get("message"),
            "passed": passed, "steps": last.get("steps"), "queries": last.get("queries"),
            "input": last.get("input"), "output": last.get("output"), "cached": last.get("cached"),
            "per_step": per_step, "total": last.get("total"), "seconds": last.get("seconds"),
            "ended": ended(last), "log": Path(last["log"]).name if done and last.get("log") else ""}


def row_md(r: dict) -> str:
    return (f"| {r['n']} | {cell(r['question'])} | {LABEL[r['mode']]} | {cell(r['answer'])} | "
            f"**{'PASS' if r['passed'] else 'fail'}** | {cell(r['steps'])} | {cell(r['queries'])} | {cell(r['input'])} | "
            f"{cell(r['output'])} | {cell(r['cached'])} | {cell(', '.join('-' if x is None else str(x) for x in r['per_step']))} | "
            f"{cell(r['total'])} | {cell(r['seconds'])} | {r['ended']} | {r['log']} |\n")


def summary_md(rows: list[dict], cutoff: float) -> str:
    """Per question and mode: passes, median and worst of total tokens, steps and seconds."""
    lines = ["| Question | Mode | Passed | Median total tokens | Worst total tokens | Median steps | Worst steps | "
             "Median seconds | Worst seconds | Over the cutoff | Not a complete answer |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    keys = []
    for r in rows:
        if (r["question"], r["mode"]) not in keys:
            keys.append((r["question"], r["mode"]))
    for q, mode in keys:
        rs = [r for r in rows if r["question"] == q and r["mode"] == mode]

        def stat(k, f):
            vals = [float(r[k]) for r in rs if isinstance(r[k], (int, float))]
            return f(vals) if vals else None

        def fmt(v, digits=0):
            return "" if v is None else (f"{v:,.{digits}f}")
        over = sum(1 for r in rs if isinstance(r["seconds"], (int, float)) and r["seconds"] > cutoff)
        other = sum(1 for r in rs if r["ended"] != "answer")
        lines.append(f"| {cell(q)} | {LABEL[mode]} | {sum(r['passed'] for r in rs)} of {len(rs)} | "
                     f"{fmt(stat('total', statistics.median))} | {fmt(stat('total', max))} | "
                     f"{fmt(stat('steps', statistics.median))} | {fmt(stat('steps', max))} | "
                     f"{fmt(stat('seconds', statistics.median), 1)} | {fmt(stat('seconds', max), 1)} | {over} | {other} |")
    return "\n".join(lines) + "\n"


def run_one(demo: Demo, question: str, mode: str) -> tuple[dict, bool]:
    last, queries = None, []
    for ev in demo.ask(question, mode):
        last = ev
        if ev.get("type") == "step" and ev.get("sql"):
            queries.append({"sql": ev["sql"], "result": ev.get("result"), "ok": ev.get("ok")})
    # A pass needs a complete answer (Astra review A11): a reply cut at the output or step limit never passes.
    passed = (last["type"] == "done" and last.get("stop_reason") == "answer"
              and bool(SCORERS[question](last["answer"], queries)["passed"]))
    return last, passed


def launcher_ollama() -> str | None:
    """The Ollama run_demo started and proved cloud-off (runs\\run_demo-state.json), if it is running."""
    path = ROOT / "runs" / "run_demo-state.json"
    try:
        state = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    app_state = (state.get("app") or {}) if isinstance(state, dict) else {}
    url = app_state.get("ollama")
    if not isinstance(url, str) or not url or app_state.get("replay_only"):
        return None                     # cloud-off not proven: never rehearse live on it
    try:                                # still running? (the window may have closed without -Stop)
        with httpx.Client(trust_env=False, timeout=2.0) as c:
            c.get(require_loopback(url) + "/api/version").raise_for_status()
    except Exception:  # noqa: BLE001
        return None
    return url


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=10, help="runs per question and mode (default 10)")
    p.add_argument("--ollama-host", help="default: the Ollama run_demo started (runs\\run_demo-state.json), "
                                         "else config.yaml ollama_host")
    p.add_argument("--no-warm", action="store_true", help="skip the warm-up (run_demo already warmed this Ollama)")
    p.add_argument("--out", default=str(ROOT / "runs" / "rehearsal.md"))
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    host = a.ollama_host or launcher_ollama()   # Astra review A9: rehearse on the stage launcher's Ollama
    if host:
        cfg["ollama_host"] = require_loopback(host)
    print(f"Ollama: {cfg['ollama_host']}", flush=True)
    questions = list(cfg["questions"])
    missing = [q for q in questions if q not in SCORERS]
    if missing:
        raise SystemExit(f"no scorer for: {missing}")
    cutoff = float(cfg["stage_cutoff_seconds"])
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    warm_lines = []
    if not a.no_warm:
        from app.warm import warm   # the same warm-up as run_demo: the model and both modes' prompts
        for mode, seconds, prompt_tokens in warm(cfg):
            warm_lines.append(f"{mode} {seconds:.1f} s ({prompt_tokens} prompt tokens)")

    demo = Demo(cfg=cfg).start()
    rows: list[dict] = []
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"# Rehearsal\n\nStarted {dt.datetime.now().isoformat(timespec='seconds')}. Model `{cfg['model']}`, "
                f"options {json.dumps(cfg['options'])}, think {cfg['think']}, step limit {cfg['step_limit']}, "
                f"Ollama {cfg['ollama_host']} ({'given' if a.ollama_host else 'started by run_demo' if host else 'config.yaml'}), cutoff {cutoff:g} s. {a.runs} runs per question and mode, alternating "
                f"which mode goes first. Warm-up: {'; '.join(warm_lines) if warm_lines else 'skipped (--no-warm)'}. "
                "Scores come from `tests\\score.py`. Rows are written as each run ends.\n\n" + HEADER)
    n = 0
    try:
        for question in questions:
            for i in range(a.runs):
                for mode in (["lost", "context"] if i % 2 == 0 else ["context", "lost"]):
                    n += 1
                    last, passed = run_one(demo, question, mode)
                    r = row(n, question, mode, last, passed, cached_per_step(last.get("log")))
                    rows.append(r)
                    with open(out, "a", encoding="utf-8") as f:
                        f.write(row_md(r))
                    print(row_md(r), end="", flush=True)
    finally:
        demo.close()
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"\nFinished {dt.datetime.now().isoformat(timespec='seconds')}.\n\n## Summary\n\n"
                    + summary_md(rows, cutoff))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
