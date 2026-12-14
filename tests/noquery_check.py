"""Astra review A1/A6 page check: an answer with no successful workbook query is flagged on the message
and on its Compare card, live AND replayed, and asking clears that mode's card.

The model is a SCRIPTED STAND-IN (tests\\fake_ollama.Scripted): its replies say "SCRIPTED TEST REPLY" and
are never shown as real answers. Everything else is the real app (server, SSE events, saving, sealing,
/recorded, the page) on 127.0.0.1:8767, with a temporary replay folder, so the real recordings are untouched.

    .\\.venv\\Scripts\\python.exe -B tests\\noquery_check.py --browser edge
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import app.server as server  # noqa: E402
from browser_check import BROWSERS, NO_PROXY, OVERFLOW_JS, Cdp, ask_by_keyboard, stop_browser, wait_done  # noqa: E402
from fake_ollama import Scripted, text_reply, tool_reply  # noqa: E402

PORT = 8767
APP = f"http://127.0.0.1:{PORT}"
NO_QUERY = "No workbook query: this figure was not computed from the data"


def press(cdp: Cdp, ch: str) -> None:
    cdp.js("document.activeElement && document.activeElement.blur()")
    code = {"1": ("Digit1", 49), "2": ("Digit2", 50), "r": ("KeyR", 82)}[ch]
    cdp.key(ch, code[0], code[1], ch)
    cdp.pump(0.5)


MSG_JS = r"""(() => { const m = [...document.querySelectorAll('.msg--bot')].pop();
  const nq = m && m.querySelector('.noquery');
  const tool = m && m.querySelector('.tool');
  return {noquery: nq && !nq.hidden ? nq.textContent : null,
          noquery_box: nq && !nq.hidden ? (r => [Math.round(r.width), Math.round(r.height)])(nq.getBoundingClientRect()) : null,
          tool_label: tool && !tool.hidden ? m.querySelector('.tool__label, .tool__head span').textContent : null,
          recorded: !!(m && m.querySelector('.recorded'))}; })()"""
CARDS_JS = r"""[...document.querySelectorAll('.card')].map(c => ({mode: c.dataset.mode,
  empty: !!c.querySelector('.card__empty'), noquery: (c.querySelector('.noquery') || {}).textContent || null,
  facts: [...c.querySelectorAll('.card__facts dd')].map(d => d.textContent)}))"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--browser", choices=sorted(BROWSERS), default="edge")
    ap.add_argument("--out", default=str(ROOT / "runs" / "checks" / "noquery"))
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="noquery-", dir=ROOT / ".browser-profiles" if (ROOT / ".browser-profiles").exists() else None))
    q, q2, q_other = server.preset_questions()[0], server.preset_questions()[1], "Which customer paid the most?"
    fake = Scripted([
        text_reply("SCRIPTED TEST REPLY (no query): revenue was SAR 1,234."),                 # 1: Data only, Q
        tool_reply("SELECT NO_SUCH_COLUMN FROM INV_HDR"),                                     # 2: Data + Context, Q: a failed query
        text_reply("SCRIPTED TEST REPLY (its only query failed): revenue was SAR 5,678."),    # 3:   then an answer
        httpx.ConnectError("scripted: Ollama down"),                                          # 4: Data only, other question
        text_reply("SCRIPTED TEST REPLY (no query): cash was SAR 9."),                        # 5: Data + Context, Q2
    ])
    server.STATE.replay_dir = tmp / "replay"
    server.STATE.demo_factory = lambda: server.Demo(log_dir=tmp / "runs")
    srv = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.1)
    server.STATE.demo.client_factory = fake.factory()

    profile = ROOT / ".browser-profiles" / f"{a.browser}-noquery"
    shutil.rmtree(profile, ignore_errors=True)
    profile.mkdir(parents=True)
    port = 9310
    proc = subprocess.Popen([BROWSERS[a.browser], "--headless=new", f"--remote-debugging-port={port}",
                             "--remote-debugging-address=127.0.0.1", f"--user-data-dir={profile}", "--no-first-run",
                             "--no-default-browser-check", "--disable-background-networking", "--disable-sync",
                             "--disable-extensions", "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
                             "--proxy-server=127.0.0.1:9", "--proxy-bypass-list=127.0.0.1", "--window-size=1920,1080",
                             "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rep: dict = {"browser": a.browser, "model": "SCRIPTED stand-in (tests\\fake_ollama.Scripted)", "checks": {}}
    try:
        for _ in range(100):
            try:
                NO_PROXY.open(f"http://127.0.0.1:{port}/json/version", timeout=1).read()
                break
            except OSError:
                time.sleep(0.2)
        page = next(t for t in json.loads(NO_PROXY.open(f"http://127.0.0.1:{port}/json/list", timeout=5).read())
                    if t["type"] == "page")
        cdp = Cdp(page["webSocketDebuggerUrl"])
        for domain in ("Network", "Page", "Runtime"):
            cdp.call(f"{domain}.enable")
        cdp.size(1920, 1080)
        cdp.call("Page.navigate", url=f"{APP}/")
        cdp.pump(3)
        c = rep["checks"]
        c["header_before_warm_up"] = cdp.js("document.getElementById('status').dataset.state")

        # 1. live, Data only: the model answers without any query
        press(cdp, "1")
        ask_by_keyboard(cdp, q)
        wait_done(cdp, 60)
        cdp.pump(1)
        c["live_no_query"] = cdp.js(MSG_JS)
        cdp.shot(out / f"{a.browser}-no-query-answer.png")

        # 2. live, Data + Context, same question: its only query fails, then it answers
        press(cdp, "2")
        ask_by_keyboard(cdp, q)
        wait_done(cdp, 60)
        cdp.pump(1)
        c["live_failed_query_only"] = cdp.js(MSG_JS)
        cdp.js("document.getElementById('compareBtn').click()")
        cdp.pump(0.8)
        c["compare_both_no_query"] = cdp.js(CARDS_JS)
        c["compare_mismatch_shown"] = cdp.js("(n => !!n && !n.hidden)(document.querySelector('.compare__mismatch'))")
        c["overflow_compare"] = cdp.js(OVERFLOW_JS)
        cdp.shot(out / f"{a.browser}-compare-no-query.png")

        # 3. A6: asking clears that side's card; Ollama down gives an error, R replays the saved no-query run
        press(cdp, "1")
        ask_by_keyboard(cdp, q_other)
        wait_done(cdp, 60)
        cdp.pump(1.5)
        c["lost_card_after_failed_ask"] = cdp.js(CARDS_JS)[0]
        cdp.js("AssistantUI.loadRecorded()")
        cdp.pump(2)
        press(cdp, "r")
        cdp.pump(0.5)
        c["picker"] = cdp.js("[...document.querySelectorAll('#picker .picker__item')].map(b => b.textContent)")
        cdp.js("document.querySelector('#picker .picker__item').click()")
        wait_done(cdp, 60)
        cdp.pump(1)
        c["replayed_no_query"] = cdp.js(MSG_JS)
        cdp.pump(0.5)
        c["compare_after_replay"] = cdp.js(CARDS_JS)
        cdp.shot(out / f"{a.browser}-compare-replayed-no-query.png")

        # 4. A6: two cards for two different questions are flagged
        press(cdp, "2")
        ask_by_keyboard(cdp, q2)
        wait_done(cdp, 60)
        cdp.pump(1)
        c["compare_mismatch_after_other_question"] = cdp.js("(n => !!n && !n.hidden)(document.querySelector('.compare__mismatch'))")
        cdp.shot(out / f"{a.browser}-compare-different-questions.png")
    finally:
        stop_browser(proc, profile)
        srv.should_exit = True
        time.sleep(1)
        shutil.rmtree(profile, ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)

    c = rep["checks"]
    problems = []
    if c.get("header_before_warm_up") != "loaded":
        problems.append("header is not 'loaded' before any warm-up")
    for key in ("live_no_query", "live_failed_query_only", "replayed_no_query"):
        if not (c.get(key) or {}).get("noquery") or NO_QUERY not in c[key]["noquery"]:
            problems.append(f"{key}: no-query box missing")
    if (c.get("live_no_query") or {}).get("tool_label") != "Ran 0 queries":
        problems.append("the tool line does not say Ran 0 queries")
    if not (c.get("replayed_no_query") or {}).get("recorded"):
        problems.append("the replay is not labelled as recorded")
    if not all(card["noquery"] and NO_QUERY in card["noquery"] for card in c.get("compare_both_no_query", [])):
        problems.append("a Compare card lacks the no-query box")
    if c.get("compare_mismatch_shown"):
        problems.append("mismatch note shown for the same question")
    if not (c.get("lost_card_after_failed_ask") or {}).get("empty"):
        problems.append("the Data only card was not cleared on submit")
    if not c.get("compare_mismatch_after_other_question"):
        problems.append("mismatch note not shown for different questions")
    rep["problems"] = problems
    (out / f"{a.browser}-noquery-check.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    print("PASS" if not problems else "FAIL: " + "; ".join(problems))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
