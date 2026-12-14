"""Step 5 page check: recorded runs (R) in a real headless browser with the internet blocked.

Needs the app (with real saved runs in replay\\) and the demo's own Ollama running, for example
started by run_demo.bat. It checks, in order:

1. With a saved run for the question, the timeout banner offers R (page opened with ?cutoff=6).
2. R during a live answer: the live request is cancelled on the server (its run log ends with
   "cancelled"), the saved run plays at its recorded speed, with "Recorded run" on the message and
   in the header, and the Compare card of that mode is labelled as recorded.
3. The server is free again right after (a new question starts, no "busy"); it is then stopped.
4. With Ollama stopped (``--stop-ollama-pid``, a process this check may stop: the demo's own
   Ollama), a question fails with "ollama_down", and R still plays the saved run.
5. Every request the page made went to 127.0.0.1.

    python tests\\replay_check.py --browser edge --app http://127.0.0.1:8766 --stop-ollama-pid 1234
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_check import BROWSERS, NO_PROXY, OVERFLOW_JS, Cdp  # noqa: E402
import yaml  # noqa: E402


def load_config() -> dict:
    return yaml.safe_load((Path(__file__).resolve().parents[1] / "config.yaml").read_text(encoding="utf-8"))

ROOT = Path(__file__).resolve().parents[1]
Q1 = "What was our revenue last quarter?"
Q2 = "How much cash did we collect last quarter?"
# Typed as a presenter might on stage: case, spacing, no question mark. R must still find the run of Q1.
Q1_TYPED = "what was our  revenue last quarter"
Q_UNRECORDED = "How many customers do we have?"   # no recording of it exists

LAST_MSG_JS = r"""(() => {
  const s = AssistantUI.state, m = s.messages[s.messages.length - 1];
  if (!m) return null;
  return {kind: m.kind, status: m.status, recorded: !!m.recorded, mode: m.mode, question: m.question,
          seconds: m.seconds, stats: m.stats ? m.stats.textContent : null,
          pill: m.node ? !!m.node.querySelector('.msg__tags .recorded') : false,
          pill_title: m.node && m.node.querySelector('.msg__tags .recorded') ? m.node.querySelector('.msg__tags .recorded').title : null,
          header_badge: !document.getElementById('recordedBadge').hidden,
          answer: m.answer || null, error: m.node ? (m.node.querySelector('.msg--error__code') || {}).textContent || null : null};
})()"""


def newest_log(mode: str, since: float) -> list[dict] | None:
    logs = [p for p in glob.glob(str(ROOT / "runs" / f"*-{mode}.jsonl")) if os.path.getmtime(p) >= since]
    if not logs:
        return None
    return [json.loads(x) for x in open(max(logs, key=os.path.getmtime), encoding="utf-8")]


def type_and_send(cdp: Cdp, text: str) -> None:
    cdp.js("document.getElementById('question').focus()")
    cdp.call("Input.insertText", text=text)
    cdp.key("Enter", "Enter", 13, "\r")


def press(cdp: Cdp, key: str) -> None:
    cdp.js("document.activeElement && document.activeElement.blur()")
    code = {"1": ("Digit1", 49), "2": ("Digit2", 50), "r": ("KeyR", 82)}[key]
    cdp.key(key, code[0], code[1], key)


def wait_until(cdp: Cdp, expr: str, limit: float) -> float:
    t0 = time.time()
    while time.time() - t0 < limit:
        cdp.pump(0.25)
        if cdp.js(expr):
            return time.time() - t0
    raise TimeoutError(f"not true after {limit} s: {expr}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser", choices=sorted(BROWSERS), default="edge")
    ap.add_argument("--app", default="http://127.0.0.1:8766")
    ap.add_argument("--out", default=str(ROOT / "runs" / "checks" / "replay"))
    ap.add_argument("--stop-ollama-pid", type=int, help="the demo's own Ollama, stopped for part 4")
    a = ap.parse_args()
    assert a.app.startswith("http://127.0.0.1:"), "loopback only"
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = a.browser
    profile = ROOT / ".browser-profiles" / f"replay-{tag}"
    shutil.rmtree(profile, ignore_errors=True)
    profile.mkdir(parents=True)
    port = 9310 + (0 if tag == "edge" else 1)
    proc = subprocess.Popen([BROWSERS[tag], "--headless=new", f"--remote-debugging-port={port}",
                             "--remote-debugging-address=127.0.0.1", f"--user-data-dir={profile}", "--no-first-run",
                             "--no-default-browser-check", "--disable-background-networking", "--disable-component-update",
                             "--disable-sync", "--disable-extensions", "--disable-default-apps", "--disable-domain-reliability",
                             "--disable-features=OptimizationHints,MediaRouter,Translate,AutofillServerCommunication,EdgeCopilot",
                             "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1", "--proxy-server=127.0.0.1:9",
                             "--proxy-bypass-list=127.0.0.1", "--window-size=1920,1080", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rep: dict = {"browser": tag, "app": a.app, "requests": [], "console": [], "checks": {}}
    try:
        for _ in range(100):
            try:
                ver = json.loads(NO_PROXY.open(f"http://127.0.0.1:{port}/json/version", timeout=1).read())
                break
            except OSError:
                time.sleep(0.2)
        rep["version"] = ver.get("Browser")
        page = next(t for t in json.loads(NO_PROXY.open(f"http://127.0.0.1:{port}/json/list", timeout=5).read())
                    if t["type"] == "page")
        cdp = Cdp(page["webSocketDebuggerUrl"])
        for d in ("Network", "Page", "Runtime", "Log"):
            cdp.call(f"{d}.enable")
        cdp.size(1920, 1080)
        cdp.call("Page.navigate", url=f"{a.app}/?cutoff=6")
        cdp.pump(3)
        rep["checks"]["recorded_known"] = cdp.js(
            "AssistantUI.DEMO.recorded.map(r => [r.mode, r.question, r.saved_at, r.summary.seconds])")

        # R4c: every verified recording is in the page's memory once it has loaded
        wait_until(cdp, "AssistantUI.DEMO.recorded.length > 0 && AssistantUI.DEMO.recorded.every(r => r.events)", 15)
        rep["checks"]["recordings_in_memory"] = cdp.js("AssistantUI.DEMO.recorded.filter(r => r.events).length")
        RECORDED_FETCHES = "performance.getEntriesByType('resource').filter(e => /\\/recorded\\/./.test(e.name)).length"
        fetches_before_r = cdp.js(RECORDED_FETCHES)

        # 1 + 2: live question in mode 1, the banner offers R, R cancels the live run and plays the recording
        press(cdp, "1")
        since = time.time()
        type_and_send(cdp, Q1_TYPED)
        wait_until(cdp, "!document.getElementById('timeoutBanner').hidden", 15)
        rep["checks"]["banner_with_recording"] = cdp.js(
            "({text: document.getElementById('timeoutBanner').innerText.trim(), "
            "button: document.getElementById('playRecordedBtn').offsetParent !== null, "
            "live: document.getElementById('live').textContent})")
        cdp.shot(out / f"{tag}-banner-offers-recording.png")
        press(cdp, "r")
        t_replay = time.time()
        cdp.pump(1.0)
        rep["checks"]["replay_started"] = cdp.js(LAST_MSG_JS)
        rep["checks"]["recorded_fetches_by_r"] = cdp.js(RECORDED_FETCHES) - fetches_before_r
        if rep["checks"]["recorded_fetches_by_r"] != 0:
            raise SystemExit("R fetched the recording instead of playing it from memory")
        cdp.pump(3.0)
        log = newest_log("lost", since)
        rep["checks"]["live_run_log_end"] = log[-1]["kind"] if log else None
        cdp.shot(out / f"{tag}-recorded-run-playing.png")
        wait_until(cdp, "AssistantUI.state.running === null", 400)
        rep["checks"]["replay_wall_seconds"] = round(time.time() - t_replay, 1)
        rep["checks"]["replay_done"] = cdp.js(LAST_MSG_JS)
        rec = next((r for r in cdp.js("AssistantUI.DEMO.recorded") if r["mode"] == "lost" and r["question"] == Q1), None)
        rep["checks"]["recorded_seconds"] = rec and rec["summary"]["seconds"]
        cdp.shot(out / f"{tag}-recorded-run-done.png")
        cdp.js("document.getElementById('compareBtn').click()")
        cdp.pump(0.6)
        rep["checks"]["compare_lost_card_recorded"] = cdp.js(
            "!!document.querySelector('.card[data-mode=\"lost\"] .recorded')")
        # R1 on a recording saved before R1: the card shows the tables and period of the recorded SQL,
        # derived by the server's parser, the same as the live step event would carry.
        sys.path.insert(0, str(ROOT))
        from app.sqltool import sql_facts
        from app.workbook import load_workbook
        wb = load_workbook(lock=False)
        tables = list(wb.tables)
        date_cols = frozenset(c for cols in wb.columns.values() for c, t in cols if str(t).upper().startswith(("DATE", "TIMESTAMP")))
        wb.con.close()
        sqls = [i["ev"]["sql"] for i in json.loads((ROOT / "replay" / rec["id"]).read_text(encoding="utf-8"))["events"]
                if i["ev"]["type"] == "step" and i["ev"].get("ok")]
        sys.path.insert(0, str(ROOT / "tests"))
        from card_facts import card_lines
        want = card_lines([sql_facts(s, tables, date_cols) for s in sqls])
        shown = cdp.js("[...document.querySelectorAll('.card[data-mode=\"lost\"] .card__facts dd')].map(d => d.textContent)")
        rep["checks"]["compare_recorded_facts"] = {"shown": shown, "from_recorded_sql": want}
        if shown != want:
            raise SystemExit(f"the replayed card's facts differ from its recorded SQL: {shown} vs {want}")
        rep["checks"]["overflow_compare"] = cdp.js(OVERFLOW_JS)
        cdp.shot(out / f"{tag}-compare-recorded-label.png")
        cdp.js("document.getElementById('compareBtn').click()")

        # 3: the server is free again: a new question starts at once (no busy), then Stop
        press(cdp, "2")
        type_and_send(cdp, Q2)
        cdp.pump(2.0)
        rep["checks"]["server_free_after_r"] = cdp.js(
            "({toast_hidden: document.getElementById('toast').hidden, running: AssistantUI.state.running !== null})")
        cdp.js("document.getElementById('stopBtn').click()")
        cdp.pump(2.0)

        # 3b: a question with no recording: R lists this mode's recorded questions (R3b, Tarek 14 Dec
        # 2026); clicking one plays it under its own recorded question, with the Recorded run label.
        type_and_send(cdp, Q_UNRECORDED)
        cdp.pump(2.0)
        cdp.js("document.getElementById('stopBtn').click()")
        cdp.pump(1.5)
        press(cdp, "r")
        cdp.pump(0.8)
        picker = cdp.js("(() => { const p = document.getElementById('picker'); return {hidden: p.hidden, "
                        "title: (p.querySelector('.picker__title') || {}).textContent, "
                        "items: [...p.querySelectorAll('.picker__item')].map(b => b.textContent)}; })()")
        rep["checks"]["picker"] = picker
        expected = sorted(load_config()["questions"])
        if picker["hidden"] or sorted(picker["items"]) != expected:
            raise SystemExit(f"R with no recording did not list the recorded questions: {picker}")
        cdp.shot(out / f"{tag}-picker-recorded-questions.png")
        cdp.js(f"[...document.querySelectorAll('.picker__item')].find(b => b.textContent === {json.dumps(Q2)}).click()")
        cdp.pump(1.5)
        rep["checks"]["picker_replay_started"] = cdp.js(LAST_MSG_JS)
        started = rep["checks"]["picker_replay_started"]
        if not (started["recorded"] and started["pill"] and started["question"] == Q2 and started["mode"] == "context"):
            raise SystemExit(f"the picked replay is wrong: {started}")
        cdp.js("document.getElementById('stopBtn').click()")
        cdp.pump(1.5)

        # 4: Ollama stopped: the question fails, R still plays the saved run
        if a.stop_ollama_pid:
            subprocess.run(["taskkill", "/PID", str(a.stop_ollama_pid), "/F"], capture_output=True)
            cdp.pump(2.0)
            cdp.call("Page.reload")
            cdp.pump(3.0)
            rep["checks"]["status_with_ollama_stopped"] = cdp.js("document.getElementById('statusText').textContent")
            press(cdp, "1")
            type_and_send(cdp, Q1_TYPED)
            wait_until(cdp, "AssistantUI.state.running === null", 30)
            rep["checks"]["question_with_ollama_stopped"] = cdp.js(LAST_MSG_JS)
            cdp.shot(out / f"{tag}-ollama-stopped-error.png")
            press(cdp, "r")
            cdp.pump(1.0)
            rep["checks"]["replay_with_ollama_stopped_started"] = cdp.js(LAST_MSG_JS)
            wait_until(cdp, "AssistantUI.state.running === null", 400)
            rep["checks"]["replay_with_ollama_stopped_done"] = cdp.js(LAST_MSG_JS)
            cdp.shot(out / f"{tag}-ollama-stopped-recorded-run.png")
            rep["checks"]["overflow_final"] = cdp.js(OVERFLOW_JS)

        for ev in cdp.events:
            m, p = ev.get("method"), ev.get("params", {})
            if m == "Network.requestWillBeSent":
                rep["requests"].append(f"{p['request']['method']} {p['request']['url'][:120]}")
            elif m == "Runtime.exceptionThrown":
                rep["console"].append("exception: " + json.dumps(p["exceptionDetails"])[:300])
            elif m == "Log.entryAdded" and p["entry"]["level"] in ("error", "warning"):
                rep["console"].append(f"log {p['entry']['level']}: {p['entry'].get('text', '')[:200]}")
    finally:
        # stop the browser and every child process it started (they hold the profile open)
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        # the browser may hand over to a new process; also stop whatever still runs on this test profile
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and "
                        "$_.CommandLine.Contains($env:RC_TEST_PROFILE) } | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                       capture_output=True, env={**os.environ, "RC_TEST_PROFILE": str(profile)})
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(1)
        shutil.rmtree(profile, ignore_errors=True)
    rep["non_local_requests"] = [r for r in rep["requests"] if not r.split(" ", 1)[1].startswith(a.app + "/")
                                 and not r.split(" ", 1)[1].startswith("data:")]
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    (out / f"{tag}-replay-report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
