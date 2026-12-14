"""Page check: "Play recording" (header button) and Alt+R work on an empty page, during a live answer and
after one, and plain R still types in the question box (14 Dec 2026: R went to the text box).

The real app runs in-process on 127.0.0.1:8768 with a COPY of the real recordings (replay\\ is untouched).
The model is a stand-in that streams words forever (tests\\fake_ollama.SlowServer), so a live answer is
still running when Alt+R is pressed; what plays is a real recorded run.

    .\\.venv\\Scripts\\python.exe -B tests\\replay_button_check.py --browser edge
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

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import app.server as server  # noqa: E402
from browser_check import BROWSERS, NO_PROXY, OVERFLOW_JS, Cdp, ask_by_keyboard, stop_browser, wait_done  # noqa: E402
from fake_ollama import SlowServer  # noqa: E402

PORT = 8768
APP = f"http://127.0.0.1:{PORT}"

STATE_JS = r"""(() => { const b = document.getElementById('replayBtn');
  const msgs = [...document.querySelectorAll('.msg--bot')];
  const last = msgs[msgs.length - 1];
  return {button_enabled: !b.disabled, button_title: b.title, button_visible: b.offsetParent !== null,
          picker: [...document.querySelectorAll('#picker .picker__item')].map(x => x.textContent),
          picker_title: (document.querySelector('#picker .picker__title') || {}).textContent || null,
          bot_messages: msgs.length, last_recorded: !!(last && last.querySelector('.recorded')),
          question_value: document.getElementById('question').value,
          footer: document.querySelector('.foot').textContent.replace(/\s+/g, ' ').trim()}; })()"""


# Header items that overlap each other (the overflow check only sees the window's edges).
OVERLAP_JS = r"""(() => { const els = [...document.querySelectorAll('.top .brand, .top .recorded, #modeSwitch, .top__right > *')]
  .filter(e => e.offsetParent !== null && !e.hidden);
  const r = els.map(e => [e.id || e.className, e.getBoundingClientRect()]), out = [];
  for (let i = 0; i < r.length; i++) for (let j = i + 1; j < r.length; j++) {
    const a = r[i][1], b = r[j][1];
    if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) out.push(r[i][0] + ' / ' + r[j][0]);
  }
  return out; })()"""


def key(cdp: Cdp, k: str, code: str, vk: int, text: str | None = None, alt: bool = False) -> None:
    down = {"type": "keyDown" if text else "rawKeyDown", "key": k, "code": code, "windowsVirtualKeyCode": vk,
            "modifiers": 1 if alt else 0}
    if text:
        down["text"] = text
    cdp.call("Input.dispatchKeyEvent", **down)
    cdp.call("Input.dispatchKeyEvent", type="keyUp", key=k, code=code, windowsVirtualKeyCode=vk, modifiers=down["modifiers"])
    cdp.pump(0.6)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--browser", choices=sorted(BROWSERS), default="edge")
    ap.add_argument("--out", default=str(ROOT / "runs" / "checks" / "replay-button"))
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="replay-button-"))
    shutil.copytree(ROOT / "replay", tmp / "replay")
    q = server.preset_questions()[0]
    slow = SlowServer(interval=0.3).__enter__()
    server.STATE.replay_dir = tmp / "replay"
    server.STATE.demo_factory = lambda: server.Demo(log_dir=tmp / "runs")
    srv = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.1)
    server.STATE.demo.client_factory = slow.factory()

    profile = ROOT / "runs" / "checks" / f"profile-{a.browser}-replay-button"
    shutil.rmtree(profile, ignore_errors=True)
    profile.mkdir(parents=True)
    port = 9311
    proc = subprocess.Popen([BROWSERS[a.browser], "--headless=new", f"--remote-debugging-port={port}",
                             "--remote-debugging-address=127.0.0.1", f"--user-data-dir={profile}", "--no-first-run",
                             "--no-default-browser-check", "--disable-background-networking", "--disable-sync",
                             "--disable-extensions", "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
                             "--proxy-server=127.0.0.1:9", "--proxy-bypass-list=127.0.0.1", "--window-size=1920,1080",
                             "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rep: dict = {"browser": a.browser, "model": "stand-in that streams forever (tests\\fake_ollama.SlowServer)", "checks": {}}
    c = rep["checks"]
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
        cdp.pump(4)
        c["recordings_loaded"] = cdp.js("(window.AssistantUI && AssistantUI.DEMO ? AssistantUI.DEMO.recorded : []).filter(r => r.events).length")
        c["overflow_1920"] = cdp.js(OVERFLOW_JS)
        c["overlap_1920"] = cdp.js(OVERLAP_JS)
        cdp.shot(out / f"{a.browser}-header.png")

        # 1. empty page: the button lists this mode's recorded questions; so does Alt+R from the question box
        c["empty_before"] = cdp.js(STATE_JS)
        cdp.js("document.getElementById('replayBtn').click()")
        cdp.pump(0.6)
        c["empty_button"] = cdp.js(STATE_JS)
        cdp.shot(out / f"{a.browser}-empty-page-picker.png")
        key(cdp, "Escape", "Escape", 27)
        cdp.js("document.getElementById('question').focus()")
        key(cdp, "r", "KeyR", 82, alt=True)
        c["empty_alt_r_in_box"] = cdp.js(STATE_JS)
        key(cdp, "Escape", "Escape", 27)
        # plain R in the box types an R (nothing is running)
        cdp.js("document.getElementById('question').focus()")
        key(cdp, "r", "KeyR", 82, text="r")
        c["plain_r_types"] = cdp.js(STATE_JS)
        cdp.js("(q => { q.value = ''; q.dispatchEvent(new Event('input')); })(document.getElementById('question'))")

        # 2. during a live answer: Alt+R cancels it (the model connection closes) and plays the recording
        cdp.js("document.querySelector('.seg__btn[data-mode=lost]').click()")
        ask_by_keyboard(cdp, q)
        for _ in range(40):
            cdp.pump(0.25)
            if slow.connected.is_set():
                break
        cdp.pump(1.5)
        c["live_running"] = cdp.js("!!document.querySelector('.msg--bot') && document.getElementById('stopBtn').offsetParent !== null")
        c["during_live"] = cdp.js(STATE_JS)
        key(cdp, "r", "KeyR", 82, alt=True)
        cdp.pump(1.5)
        c["model_connection_closed"] = slow.disconnected.wait(10)
        c["after_alt_r_live"] = cdp.js(STATE_JS)
        c["recorded_badge_header"] = cdp.js("!document.getElementById('recordedBadge').hidden")
        cdp.shot(out / f"{a.browser}-live-replaced-by-recording.png")
        secs = wait_done(cdp, 120)
        c["replay_1_seconds"] = round(secs, 1)

        # 3. after an answer: the button plays the recorded run of the last question in this mode
        before = cdp.js(STATE_JS)["bot_messages"]
        cdp.js("document.getElementById('replayBtn').click()")
        cdp.pump(1)
        c["after_answer_button"] = cdp.js(STATE_JS)
        c["after_answer_new_message"] = c["after_answer_button"]["bot_messages"] == before + 1
        wait_done(cdp, 120)
        c["after_answer_done"] = cdp.js(STATE_JS)
        cdp.shot(out / f"{a.browser}-after-answer-recording.png")
        c["overlap_1920_recorded"] = cdp.js(OVERLAP_JS)
        for w, h in ((1600, 900), (1366, 768), (1280, 720)):
            cdp.size(w, h)
            cdp.pump(0.8)
            c[f"overlap_{w}_recorded"] = cdp.js(OVERLAP_JS)
        c["overflow_1280"] = cdp.js(OVERFLOW_JS)
        cdp.shot(out / f"{a.browser}-header-1280.png")
        c["non_local_requests"] = sorted({e["params"]["request"]["url"] for e in cdp.events
                                          if e.get("method") == "Network.requestWillBeSent"
                                          and not e["params"]["request"]["url"].startswith(("http://127.0.0.1", "data:", "about:"))})
    finally:
        stop_browser(proc, profile)
        srv.should_exit = True
        slow.__exit__(None, None, None)
        time.sleep(1)
        shutil.rmtree(profile, ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)

    problems = []
    if not c.get("recordings_loaded"):
        problems.append("no recordings loaded")
    if not (c.get("empty_before") or {}).get("button_enabled") or not c["empty_before"].get("button_visible"):
        problems.append("Play recording not visible/enabled on the empty page")
    if not (c.get("empty_button") or {}).get("picker"):
        problems.append("button on the empty page shows no recorded questions")
    if not (c.get("empty_alt_r_in_box") or {}).get("picker"):
        problems.append("Alt+R in the question box shows no recorded questions")
    if (c.get("plain_r_types") or {}).get("question_value") != "r":
        problems.append("plain R in the question box does not type an R")
    if not c.get("live_running"):
        problems.append("the live answer was not running")
    if not c.get("model_connection_closed"):
        problems.append("Alt+R did not cancel the live answer")
    if not (c.get("after_alt_r_live") or {}).get("last_recorded") or (c.get("after_alt_r_live") or {}).get("bot_messages") != 1:
        problems.append("Alt+R during the live answer did not replace it with a labelled recording")
    if not c.get("after_answer_new_message") or not (c.get("after_answer_done") or {}).get("last_recorded"):
        problems.append("the button after an answer did not play a labelled recording")
    if "Alt+R: play recording" not in (c.get("empty_before") or {}).get("footer", ""):
        problems.append("footer hint missing")
    for k in [k for k in c if k.startswith(("overflow_", "overlap_"))]:
        if c.get(k):
            problems.append(f"{k}: {c[k]}")
    if c.get("non_local_requests"):
        problems.append("non-local requests")
    rep["problems"] = problems
    (out / f"{a.browser}-replay-button-check.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    print("PASS" if not problems else "FAIL: " + "; ".join(problems))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
