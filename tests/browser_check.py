"""Step 4 check: drive the page in headless Edge or Chrome, log every request, take screenshots.

    .venv\\Scripts\\python.exe tests\\browser_check.py --browser edge
    .venv\\Scripts\\python.exe tests\\browser_check.py --browser chrome --no-ask   # layout only

The app must already run on http://127.0.0.1:8765 (python -m app.server).

What it does, in a fresh temporary browser profile (inside live-demo\\, deleted afterwards):
- Starts the browser so that it cannot reach the internet: every host name except
  127.0.0.1 fails to resolve (--host-resolver-rules), and any proxied request goes to a
  dead local port (--proxy-server=127.0.0.1:9). Background services are switched off.
- Logs every request the page makes (Chrome DevTools Protocol, Network domain), plus
  console errors and page exceptions.
- At 1920x1080: Stop on a real question; busy (another client holds the server); an error
  (a question over 500 characters, HTTP 422); mode 1 and mode 2 asked by keyboard, with the
  timeout banner (?cutoff=) and R without a saved run at 30 s. Reads the page's numbers for
  each mode and compares them with the "done" record of that run's log in runs\\.
- Takes screenshots (1920x1080 and 1280x720, both tabs and the workbook view) and checks
  each for content that overflows the window.

It uses a tiny WebSocket client written here (standard library only).
"""
from __future__ import annotations

import argparse
import base64
import glob
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
APP = "http://127.0.0.1:8765"
import yaml  # noqa: E402
QUESTIONS = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))["questions"]  # typed, as on stage
BROWSERS = {
    "edge": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
}
NO_PROXY = build_opener(ProxyHandler({}))


# ---------------------------------------------------------------- minimal WebSocket client (RFC 6455)
class WebSocket:
    def __init__(self, url: str):
        assert url.startswith("ws://127.0.0.1:"), url
        hostport, path = url[5:].split("/", 1)
        host, port = hostport.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            head += self.sock.recv(1)
        assert b" 101 " in head.split(b"\r\n")[0], head

    def send(self, text: str) -> None:
        data = text.encode()
        mask = os.urandom(4)
        n = len(data)
        header = bytes([0x81])
        if n < 126:
            header += bytes([0x80 | n])
        elif n < 65536:
            header += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            header += bytes([0x80 | 127]) + struct.pack(">Q", n)
        self.sock.sendall(header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("websocket closed")
            buf += chunk
        return buf

    def recv(self) -> str:
        parts = []
        while True:
            b1, b2 = self._exact(2)
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._exact(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._exact(8))[0]
            payload = self._exact(n)
            if (b1 & 0x0F) == 0x9:  # ping
                continue
            parts.append(payload)
            if b1 & 0x80:
                return b"".join(parts).decode("utf-8", "replace")


class Cdp:
    def __init__(self, ws_url: str):
        self.ws = WebSocket(ws_url)
        self.next_id = 0
        self.events: list[dict] = []

    def call(self, method: str, **params):
        self.next_id += 1
        my = self.next_id
        self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == my:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})
            self.events.append(msg)

    def pump(self, seconds: float) -> None:
        """Read events for a while (requests, console) without sending anything."""
        end = time.time() + seconds
        self.ws.sock.settimeout(0.2)
        try:
            while time.time() < end:
                try:
                    self.events.append(json.loads(self.ws.recv()))
                except (socket.timeout, TimeoutError):
                    pass
        finally:
            self.ws.sock.settimeout(30)

    def js(self, expr: str):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS error in {expr!r}: {r['exceptionDetails']}")
        return r["result"].get("value")

    def key(self, key: str, code: str, keycode: int, text: str | None = None) -> None:
        down = {"type": "keyDown", "key": key, "code": code, "windowsVirtualKeyCode": keycode}
        if text:
            down["text"] = text
        self.call("Input.dispatchKeyEvent", **down)
        self.call("Input.dispatchKeyEvent", type="keyUp", key=key, code=code, windowsVirtualKeyCode=keycode)

    def size(self, w: int, h: int) -> None:
        self.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        self.pump(0.5)

    def shot(self, path: Path) -> None:
        data = self.call("Page.captureScreenshot", format="png")["data"]
        path.write_bytes(base64.b64decode(data))



OVERFLOW_JS = r"""
(() => {
  const W = innerWidth, H = innerHeight, out = [];
  if (document.documentElement.scrollWidth > W + 1) out.push(`page is ${document.documentElement.scrollWidth}px wide`);
  if (document.documentElement.scrollHeight > H + 1) out.push(`page is ${document.documentElement.scrollHeight}px tall`);
  // scroll areas (their content may extend past their own box) and text that is clamped on purpose
  const inner = '.tabs, .chat__scroll, .sheet__body, .table-wrap, .compare__cards, .compare, .tool__list, .card__answer, .sql, pre';
  for (const e of document.querySelectorAll('body *')) {
    if (!e.offsetParent && getComputedStyle(e).position !== 'fixed') continue;
    const r = e.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    if (e.closest('svg') || e.closest('.sr-only')) continue;  // icons; screen-reader-only text is clipped on purpose
    const inScroll = e.parentElement && e.parentElement.closest(inner);
    if (!inScroll && (r.right > W + 1 || r.bottom > H + 1 || r.left < -1))
      out.push(`${e.tagName.toLowerCase()}.${e.className}: ${Math.round(r.left)},${Math.round(r.top)} ${Math.round(r.width)}x${Math.round(r.height)}`);
    const cs = getComputedStyle(e);
    if (!inScroll && !e.matches(inner) && ['hidden', 'clip'].includes(cs.overflowX) && e.scrollWidth > e.clientWidth + 1 && cs.textOverflow !== 'ellipsis')
      out.push(`clipped content in ${e.tagName.toLowerCase()}.${e.className}`);
  }
  return out.slice(0, 20);
})()
"""

# The page's own record of the last run in a mode (built only from server events) plus what is drawn.
PAGE_RUN_JS = r"""
((mode) => {
  const s = AssistantUI.state;
  const runs = s.messages.filter(m => m.kind === 'run' && m.mode === mode && m.status === 'done');
  const m = runs[runs.length - 1];
  if (!m) return null;
  const last = s.last[mode];
  return {answer: m.answer, input: m.tokens.input, output: m.tokens.output, total: m.tokens.total, steps: m.modelSteps,
          queries: m.steps.length, page_seconds: Number(m.seconds.toFixed(1)), stats_line: m.stats.textContent,
          tool_label: m.toolLabel.textContent, mode_tag: m.node.querySelector('.tag').textContent,
          compare: {total: last.total, steps: last.steps, seconds: Number(last.seconds.toFixed(1))}};
})
"""


def newest_done(mode: str, since: float) -> dict | None:
    logs = [p for p in glob.glob(str(ROOT / "runs" / f"*-{mode}.jsonl")) if os.path.getmtime(p) >= since]
    if not logs:
        return None
    rows = [json.loads(x) for x in open(max(logs, key=os.path.getmtime), encoding="utf-8")]
    return next((r for r in rows if r["kind"] == "done"), None)


def idle(cdp: Cdp) -> bool:
    return bool(cdp.js("AssistantUI.state.running === null"))


def ask_by_keyboard(cdp: Cdp, question: str) -> None:
    """Type in the composer and press Enter, as the presenter would."""
    cdp.js("document.getElementById('question').focus()")
    cdp.call("Input.insertText", text=question)
    cdp.key("Enter", "Enter", 13, "\r")


def wait_done(cdp: Cdp, limit: float = 400, at30=None) -> float:
    t0 = time.time()
    fired = False
    while time.time() - t0 < limit:
        cdp.pump(1.0)
        if at30 and not fired and time.time() - t0 > 30:
            at30()
            fired = True
        if idle(cdp):
            return time.time() - t0
    raise TimeoutError(f"no final event after {limit} s")


def stop_browser(proc: subprocess.Popen, profile: Path) -> None:
    """Stop the browser this check started and every process it spawned. Stopping only the main
    process leaves Edge's child processes holding the profile and the debugging port, and the next
    check would then talk to that old browser."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        # the browser may hand over to a new process; also stop whatever still runs on this test profile
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and "
                        "$_.CommandLine.Contains($env:RC_TEST_PROFILE) } | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                       capture_output=True, env={**os.environ, "RC_TEST_PROFILE": str(profile)})
    else:
        proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()
    time.sleep(1)


def main() -> int:
    global APP
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser", choices=sorted(BROWSERS), required=True)
    ap.add_argument("--app", default=APP, help="the app's loopback address (default %(default)s)")
    ap.add_argument("--out", default=str(ROOT / "runs" / "checks" / "browser"))
    ap.add_argument("--no-ask", action="store_true", help="layout and requests only, no model runs")
    ap.add_argument("--cutoff", type=int, default=20, help="timeout banner after this many seconds (page ?cutoff=)")
    a = ap.parse_args()
    if not a.app.startswith(("http://127.0.0.1:", "http://localhost:")):
        raise SystemExit("--app must be a loopback address")
    APP = a.app.rstrip("/")
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = a.browser
    profile = ROOT / ".browser-profiles" / tag
    shutil.rmtree(profile, ignore_errors=True)
    profile.mkdir(parents=True)
    port = 9300 + (0 if tag == "edge" else 1)
    args = [BROWSERS[tag], "--headless=new", f"--remote-debugging-port={port}", "--remote-debugging-address=127.0.0.1",
            f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
            "--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-extensions",
            "--disable-default-apps", "--disable-domain-reliability", "--metrics-recording-only",
            "--disable-features=OptimizationHints,MediaRouter,Translate,AutofillServerCommunication,EdgeCopilot",
            "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
            "--proxy-server=127.0.0.1:9", "--proxy-bypass-list=127.0.0.1",
            "--window-size=1920,1080", "about:blank"]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    report = {"browser": tag, "version": None, "requests": [], "console": [], "overflow": {}, "runs": {}, "states": {}}
    q = "What was our revenue last quarter?"
    try:
        for _ in range(100):
            try:
                ver = json.loads(NO_PROXY.open(f"http://127.0.0.1:{port}/json/version", timeout=1).read())
                break
            except OSError:
                time.sleep(0.2)
        report["version"] = ver.get("Browser")
        page = next(t for t in json.loads(NO_PROXY.open(f"http://127.0.0.1:{port}/json/list", timeout=5).read())
                    if t["type"] == "page")
        cdp = Cdp(page["webSocketDebuggerUrl"])
        for domain in ("Network", "Page", "Runtime", "Log"):
            cdp.call(f"{domain}.enable")
        cdp.size(1920, 1080)
        cdp.call("Page.navigate", url=f"{APP}/?cutoff={a.cutoff}")
        cdp.pump(3)
        report["internet_probe"] = cdp.js(
            "fetch('https://example.com/', {mode: 'no-cors'}).then(() => 'REACHED', e => 'blocked: ' + e.message)")
        # Settings come from GET /config (config.yaml); ?cutoff= still overrides the banner time for this check.
        served = json.loads(NO_PROXY.open(APP + "/config", timeout=10).read())
        report["states"]["config"] = cdp.js("[AssistantUI.DEMO.config.placeholder, document.getElementById('question').placeholder, "
                                            "AssistantUI.DEMO.config.cutoffSeconds, AssistantUI.DEMO.config.replaySpeed, "
                                            "[...document.querySelectorAll('.seg__btn')].map(b => b.firstChild.nodeValue.trim())]")
        if report["states"]["config"] != [served["placeholder"], served["placeholder"], a.cutoff, served["replay_speed"],
                                          [m["label"] for m in served["modes"]]]:
            raise SystemExit(f"the page did not take its settings from /config: {report['states']['config']}")
        report["states"]["health"] = cdp.js("[document.getElementById('statusText').textContent, document.getElementById('modelName').textContent, document.getElementById('sampleNote') === null]")
        report["states"]["empty"] = cdp.js("[document.querySelectorAll('.chip').length, document.querySelector('.empty__hint') && document.querySelector('.empty__hint').textContent]")
        cases = json.loads((ROOT / "tests" / "question_match_cases.json").read_text(encoding="utf-8"))
        report["states"]["question_match_wrong"] = cdp.js(
            "(() => { const c = " + json.dumps(cases) + "; const n = AssistantUI.normQuestion; const bad = [];"
            " for (const g of [c, c.apostrophes]) { for (const q of g.match) if (n(q) !== n(g.recorded)) bad.push('should match: ' + q);"
            " for (const q of g.no_match) if (n(q) === n(g.recorded)) bad.push('should not match: ' + q); } return bad; })()")
        cdp.shot(out / f"{tag}-1920x1080-empty.png")
        # Answers: `code` and **bold** become elements; anything else, markup included, stays text.
        report["states"]["rich_text"] = cdp.js("""(() => { const d = document.createElement('div');
          AssistantUI.setRichText(d, 'Sum of `AMT_LC` is **9,200,000** <b>x</b> `a` ** **');
          return d.innerHTML; })()""")
        if report["states"]["rich_text"] != ("Sum of <code>AMT_LC</code> is <strong>9,200,000</strong> "
                                             "&lt;b&gt;x&lt;/b&gt; <code>a</code> ** **"):
            raise SystemExit(f"answer rendering is wrong: {report['states']['rich_text']}")
        report["overflow"]["1920 empty"] = cdp.js(OVERFLOW_JS)

        since = time.time()
        if not a.no_ask:
            # Stop: a real question, stopped after 4 s. The server must release the lock (next steps prove it).
            ask_by_keyboard(cdp, QUESTIONS[0])
            cdp.pump(4)
            cdp.js("document.getElementById('stopBtn').click()")
            cdp.pump(2)
            report["states"]["stop"] = cdp.js("(() => { const m = AssistantUI.state.messages.slice(-1)[0]; return [m.status, m.stats.textContent, AssistantUI.state.running === null]; })()")
            cdp.shot(out / f"{tag}-1920x1080-stopped.png")
            # Arrow Up in the empty box brings back the last question; in a box with text it does nothing.
            cdp.js("document.getElementById('question').value = ''; document.getElementById('question').focus()")
            cdp.key("ArrowUp", "ArrowUp", 38)
            recalled = cdp.js("document.getElementById('question').value")
            cdp.call("Input.insertText", text=" more")
            cdp.key("ArrowUp", "ArrowUp", 38)
            kept = cdp.js("document.getElementById('question').value")
            report["states"]["arrow_up"] = [recalled, kept]
            if recalled != QUESTIONS[0] or kept != QUESTIONS[0] + " more":
                raise SystemExit(f"Arrow Up recall is wrong: {report['states']['arrow_up']}")
            cdp.js("document.getElementById('question').value = ''; 'cleared'")
            # Busy: another client holds the server (a real POST /ask), then the page asks.
            cdp.js("window.__other = new AbortController(); fetch('/ask', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({question: 'What was our revenue last quarter?', mode: 'context'}), signal: window.__other.signal}).catch(() => {}); 'sent'")
            cdp.pump(1.5)
            ask_by_keyboard(cdp, q)
            cdp.pump(1.0)
            report["states"]["busy"] = cdp.js("[document.getElementById('toast').hidden, document.getElementById('toastText').textContent, document.getElementById('question').value]")
            if report["states"]["busy"][2] != q:
                raise SystemExit(f"a busy reply did not give the question back: {report['states']['busy']}")
            cdp.js("document.getElementById('question').value = ''; 'cleared'")
            cdp.shot(out / f"{tag}-1920x1080-busy.png")
            cdp.js("window.__other.abort(); 'aborted'")
            cdp.pump(2.5)
            # Error: a question over 500 characters is refused by the server (HTTP 422).
            ask_by_keyboard(cdp, "x" * 600)
            cdp.pump(1.5)
            report["states"]["error"] = cdp.js("(() => { const e = [...document.querySelectorAll('.msg--error')].slice(-1)[0]; return e ? e.textContent.trim() : null; })()")
            cdp.shot(out / f"{tag}-1920x1080-error.png")

            # Mode 1 (key 1, typed question, Enter). At 30 s: timeout banner (cutoff) and R with no saved run.
            cdp.js("document.activeElement && document.activeElement.blur()")
            cdp.key("1", "Digit1", 49, "1")

            def at30_lost():
                cdp.shot(out / f"{tag}-1920x1080-running-timeout-banner.png")
                report["states"]["timeout_banner_visible"] = cdp.js("!document.getElementById('timeoutBanner').hidden")
                # With no saved run for this question and mode, the banner must not offer one (audit 2-3-4).
                report["states"]["timeout_banner"] = cdp.js("(() => { const b = document.getElementById('timeoutBanner'); const btn = document.getElementById('playRecordedBtn'); return {text: b.innerText.trim(), replay_offered: btn.offsetParent !== null || document.getElementById('bannerReplay').offsetParent !== null, recorded_runs_known: AssistantUI.DEMO.recorded.length, live: document.getElementById('live').textContent}; })()")
                report["states"]["tool_label_running"] = cdp.js("AssistantUI.state.running && AssistantUI.state.running.toolLabel.textContent")
                if report["states"]["timeout_banner"]["replay_offered"]:
                    # A pinned recording exists for this question: R would rightly replace the live run, and this
                    # check needs the live run. R with a recording is covered by tests\replay_check.py.
                    report["states"]["r_without_saved_run"] = "skipped: a recorded run exists for this question"
                    return
                cdp.js("document.activeElement && document.activeElement.blur()")
                cdp.key("r", "KeyR", 82, "r")
                cdp.pump(0.4)
                report["states"]["r_without_saved_run"] = cdp.js("[document.getElementById('toast').hidden, document.getElementById('toastText').textContent, AssistantUI.state.running !== null]")
                cdp.shot(out / f"{tag}-1920x1080-r-no-recorded-run.png")

            ask_by_keyboard(cdp, q)
            secs = wait_done(cdp, at30=at30_lost)
            report["runs"]["lost"] = {"page": cdp.js(PAGE_RUN_JS + "('lost')"), "server_log_done": newest_done("lost", since), "wall": round(secs, 1)}
            cdp.shot(out / f"{tag}-1920x1080-lost-done.png")
            report["overflow"]["1920 lost done"] = cdp.js(OVERFLOW_JS)
            cdp.js("(() => { const m = AssistantUI.state.messages.filter(x => x.kind === 'run').slice(-1)[0]; m.toolHead.click(); const s = m.list.querySelector('.step__head'); if (s) s.click(); })()")
            cdp.pump(0.4)
            cdp.shot(out / f"{tag}-1920x1080-lost-queries-open.png")

            # Mode 2 (key 2, typed question, Enter).
            cdp.js("document.activeElement && document.activeElement.blur()")
            cdp.key("2", "Digit2", 50, "2")
            ask_by_keyboard(cdp, q)
            secs = wait_done(cdp, at30=lambda: cdp.shot(out / f"{tag}-1920x1080-context-running.png"))
            report["runs"]["context"] = {"page": cdp.js(PAGE_RUN_JS + "('context')"), "server_log_done": newest_done("context", since), "wall": round(secs, 1)}
            cdp.shot(out / f"{tag}-1920x1080-context-done.png")
            report["overflow"]["1920 context done"] = cdp.js(OVERFLOW_JS)
        # Compare and Data views.
        cdp.js("document.getElementById('compareBtn').click()")
        cdp.pump(0.6)
        cdp.shot(out / f"{tag}-1920x1080-compare.png")
        report["overflow"]["1920 compare"] = cdp.js(OVERFLOW_JS)
        # R1: each card's period and tables equal the tables and date filters of that run's own SQL, as the
        # server's parser logged them in the run's tool events.
        facts = {}
        for mode in (() if a.no_ask else ("lost", "context")):   # --no-ask (layout only) asks nothing
            logs = [p for p in glob.glob(str(ROOT / "runs" / f"*-{mode}.jsonl")) if os.path.getmtime(p) >= since]
            ev = [json.loads(x)["event"] for x in open(max(logs, key=os.path.getmtime), encoding="utf-8")
                  if json.loads(x)["kind"] == "tool"] if logs else []
            from card_facts import card_lines   # the card's lines, built from the logged facts (Astra A1/A4/A5)
            want = card_lines([e for e in ev if e.get("ok")])
            shown = cdp.js(f"[...document.querySelectorAll('.card[data-mode=\"{mode}\"] .card__facts dd')].map(d => d.textContent)")
            facts[mode] = {"shown": shown, "from_log": want}
            if shown != want:
                raise SystemExit(f"Compare card facts for {mode} differ from the run's SQL: {facts[mode]}")
        report["states"]["compare_facts"] = facts
        # New tokens stay in logs and reports, never on screen (Tarek, 14 Dec 2026, review item R7).
        report["states"]["new_tokens_on_screen"] = cdp.js("/\\bnew (tokens|\\(not from cache\\))/i.test(document.body.innerText)")
        if report["states"]["new_tokens_on_screen"]:
            raise SystemExit("the page shows new tokens")
        cdp.js("document.getElementById('dataBtn').click()")
        cdp.pump(1.0)
        report["states"]["data_view"] = cdp.js("[document.getElementById('dataFile').textContent, document.querySelectorAll('#sheetTabs .tab').length, document.getElementById('sheetFoot').textContent]")
        # Many sheets (the data estate): the tab strip scrolls sideways, and the page itself does not.
        report["states"]["sheet_tabs"] = cdp.js("""(() => { const t = document.getElementById('sheetTabs'), cs = getComputedStyle(t);
          return {first: [...t.querySelectorAll('.tab')].slice(0, 4).map(x => x.textContent.trim()), overflow_x: cs.overflowX,
                  scrolls: t.scrollWidth > t.clientWidth, page_wider: document.documentElement.scrollWidth > innerWidth}; })()""")
        # Prompt view (R6): both modes' exact system prompts, as the server builds them for the loop.
        cdp.js("document.getElementById('dataClose').click()")
        cdp.js("document.getElementById('promptBtn').click()")
        cdp.pump(1.5)
        shown = cdp.js("[...document.querySelectorAll('#promptPanel pre')].map(p => [p.dataset.mode, p.textContent])")
        served = json.loads(NO_PROXY.open(APP + "/prompts", timeout=10).read())["modes"]
        report["states"]["prompt_view"] = [[m, len(t)] for m, t in shown]
        if shown != [[p["mode"], p["system"]] for p in served]:
            raise SystemExit(f"the prompt view does not show the server's prompts: {report['states']['prompt_view']}")
        cdp.shot(out / f"{tag}-1920x1080-prompts.png")
        report["overflow"]["1920 prompts"] = cdp.js(OVERFLOW_JS)
        cdp.key("Escape", "Escape", 27)
        cdp.pump(0.4)
        if not cdp.js("document.getElementById('promptOverlay').hidden"):
            raise SystemExit("Escape did not close the prompt view")
        cdp.js("document.getElementById('dataBtn').click()")
        cdp.pump(0.6)
        st = report["states"]["sheet_tabs"]
        if st["overflow_x"] not in ("auto", "scroll") or st["page_wider"]:
            raise SystemExit(f"sheet tabs do not scroll inside their strip: {st}")
        cdp.shot(out / f"{tag}-1920x1080-data.png")
        report["overflow"]["1920 data"] = cdp.js(OVERFLOW_JS)
        cdp.key("Escape", "Escape", 27)
        cdp.pump(0.3)
        cdp.js("document.getElementById('compareBtn').getAttribute('aria-pressed') === 'true' && document.getElementById('compareBtn').click()")
        # 1280 x 720.
        cdp.size(1280, 720)
        cdp.shot(out / f"{tag}-1280x720-chat.png")
        report["overflow"]["1280 chat"] = cdp.js(OVERFLOW_JS)
        cdp.js("document.getElementById('compareBtn').click()")
        cdp.pump(0.6)
        cdp.shot(out / f"{tag}-1280x720-compare.png")
        report["overflow"]["1280 compare"] = cdp.js(OVERFLOW_JS)
        cdp.js("document.getElementById('compareBtn').click()")
        cdp.js("document.getElementById('dataBtn').click()")
        cdp.pump(0.8)
        cdp.shot(out / f"{tag}-1280x720-data.png")
        report["overflow"]["1280 data"] = cdp.js(OVERFLOW_JS)
        cdp.pump(0.5)

        for ev in cdp.events:
            m, p = ev.get("method"), ev.get("params", {})
            if m == "Network.requestWillBeSent":
                report["requests"].append(f"{p['request']['method']} {p['request']['url'][:120]}")
            elif m == "Runtime.exceptionThrown":
                report["console"].append("exception: " + json.dumps(p["exceptionDetails"])[:300])
            elif m == "Runtime.consoleAPICalled" and p.get("type") in ("error", "warning"):
                report["console"].append(f"{p['type']}: " + " ".join(str(x.get('value', x.get('description', ''))) for x in p["args"])[:300])
            elif m == "Log.entryAdded" and p["entry"]["level"] in ("error", "warning"):
                report["console"].append(f"log {p['entry']['level']}: {p['entry'].get('text', '')[:200]} {p['entry'].get('url', '')}")
    finally:
        stop_browser(proc, profile)
        shutil.rmtree(profile, ignore_errors=True)

    probe = "GET https://example.com/"  # the check's own deliberate internet probe, not a page request
    non_local = [r for r in report["requests"] if r != probe and not (
        r.split(" ", 1)[1].startswith(APP + "/") or r.split(" ", 1)[1].startswith("data:"))]
    report["non_local_requests"] = non_local
    print(json.dumps(report, indent=2, ensure_ascii=False))
    (out / f"{tag}-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())