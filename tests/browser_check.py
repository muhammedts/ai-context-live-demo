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
- At 1920x1080: asks the first preset question in tab 1 (keys "1" then Enter) and in
  tab 2 (key "2", then a click on the preset), waits for the "done" event, and reads the
  numbers shown on the page. Compares them with the "done" record of the newest run log
  in runs\\ for that mode.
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
  for (const e of document.querySelectorAll('body *')) {
    if (!e.offsetParent && getComputedStyle(e).position !== 'fixed') continue;
    const r = e.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    if (e.closest('.answer, .did-list, .wb-table-wrap, .compare-answer, .did-detail')) continue; // scroll or ellipsis areas
    if (r.right > W + 1 || r.bottom > H + 1 || r.left < -1) out.push(`${e.tagName.toLowerCase()}.${e.className}: ${Math.round(r.left)},${Math.round(r.top)} ${Math.round(r.width)}x${Math.round(r.height)}`);
    const cs = getComputedStyle(e);
    if (['hidden', 'clip'].includes(cs.overflowX) && e.scrollWidth > e.clientWidth + 1 && !e.closest('.compare-answer')) out.push(`clipped text in ${e.tagName.toLowerCase()}.${e.className}`);
  }
  return out.slice(0, 20);
})()
"""

PAGE_NUMBERS_JS = r"""
((mode) => {
  const p = document.getElementById('panel-' + mode);
  const num = (k) => Number(p.querySelector(`[data-c="${k}"]`).textContent.replace(/,/g, ''));
  return {answer: p.querySelector('.answer').textContent, input: num('input'), output: num('output'), total: num('total'),
          steps: num('steps'), page_seconds: num('seconds'), steps_listed: p.querySelectorAll('.did-item').length,
          run_state: p.querySelector('.run-state').textContent, error: p.querySelector('.error').hidden ? null : p.querySelector('.error').textContent,
          compare: [...document.querySelectorAll('#cmp-' + mode + ' [data-k]')].map(e => e.textContent)};
})
"""


def newest_done(mode: str, since: float) -> dict | None:
    logs = [p for p in glob.glob(str(ROOT / "runs" / f"*-{mode}.jsonl")) if os.path.getmtime(p) >= since]
    if not logs:
        return None
    rows = [json.loads(x) for x in open(max(logs, key=os.path.getmtime), encoding="utf-8")]
    return next((r for r in rows if r["kind"] == "done"), None)


def wait_done(cdp: Cdp, mode: str, limit: float = 400, mid_shot: Path | None = None) -> float:
    t0 = time.time()
    shot_taken = False
    while time.time() - t0 < limit:
        cdp.pump(1.0)
        if mid_shot and not shot_taken and time.time() - t0 > 30:
            cdp.shot(mid_shot)
            shot_taken = True
        if cdp.js("state.running === null"):
            return time.time() - t0
    raise TimeoutError(f"{mode}: no final event after {limit} s")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser", choices=sorted(BROWSERS), required=True)
    ap.add_argument("--out", default=str(ROOT / "audit" / "step-4-screens"))
    ap.add_argument("--no-ask", action="store_true", help="layout and requests only, no model runs")
    a = ap.parse_args()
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
    report = {"browser": tag, "version": None, "requests": [], "console": [], "overflow": {}, "runs": {}}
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
        cdp.call("Page.navigate", url=APP + "/")
        cdp.pump(3)
        # Remote access proof: the browser itself cannot reach the internet.
        report["internet_probe"] = cdp.js(
            "fetch('https://example.com/', {mode: 'no-cors'}).then(() => 'REACHED', e => 'blocked: ' + e.message)")
        cdp.shot(out / f"{tag}-1920x1080-tab1-start.png")
        report["overflow"]["1920 tab1 start"] = cdp.js(OVERFLOW_JS)

        since = time.time()
        if not a.no_ask:
            # Tab 1: keys "1" then Enter (the box holds the first preset question).
            cdp.key("1", "Digit1", 49, "1")
            cdp.js("document.activeElement && document.activeElement.blur()")
            cdp.key("Enter", "Enter", 13, "\r")
            secs = wait_done(cdp, "lost", mid_shot=out / f"{tag}-1920x1080-tab1-running.png")
            page_nums = cdp.js(PAGE_NUMBERS_JS + "('lost')")
            report["runs"]["lost"] = {"page": page_nums, "server_log_done": newest_done("lost", since), "wall": round(secs, 1)}
            cdp.shot(out / f"{tag}-1920x1080-tab1-done.png")
            report["overflow"]["1920 tab1 done"] = cdp.js(OVERFLOW_JS)
            # Expand the first step to show its SQL.
            cdp.js("document.querySelector('#panel-lost .did-line') && document.querySelector('#panel-lost .did-line').click()")
            cdp.pump(0.3)
            cdp.shot(out / f"{tag}-1920x1080-tab1-sql-open.png")
            # Tab 2: key "2", then a click on the first preset.
            cdp.key("2", "Digit2", 50, "2")
            cdp.js("document.querySelector('#panel-context .preset').click()")
            secs = wait_done(cdp, "context", mid_shot=out / f"{tag}-1920x1080-tab2-running.png")
            page_nums = cdp.js(PAGE_NUMBERS_JS + "('context')")
            report["runs"]["context"] = {"page": page_nums, "server_log_done": newest_done("context", since), "wall": round(secs, 1)}
            cdp.shot(out / f"{tag}-1920x1080-tab2-done.png")
            report["overflow"]["1920 tab2 done"] = cdp.js(OVERFLOW_JS)
        else:
            cdp.key("2", "Digit2", 50, "2")
            cdp.pump(0.3)
            cdp.shot(out / f"{tag}-1920x1080-tab2-start.png")
            report["overflow"]["1920 tab2 start"] = cdp.js(OVERFLOW_JS)
        # Workbook view.
        cdp.js("document.getElementById('show-workbook').click()")
        cdp.pump(1.5)
        cdp.shot(out / f"{tag}-1920x1080-workbook.png")
        report["overflow"]["1920 workbook"] = cdp.js(OVERFLOW_JS)
        cdp.key("Escape", "Escape", 27)
        # 1280 x 720.
        cdp.size(1280, 720)
        for k, name in (("1", "tab1"), ("2", "tab2")):
            cdp.key(k, f"Digit{k}", 48 + int(k), k)
            cdp.pump(0.4)
            cdp.shot(out / f"{tag}-1280x720-{name}.png")
            report["overflow"][f"1280 {name}"] = cdp.js(OVERFLOW_JS)
        cdp.js("document.getElementById('show-workbook').click()")
        cdp.pump(1)
        cdp.shot(out / f"{tag}-1280x720-workbook.png")
        report["overflow"]["1280 workbook"] = cdp.js(OVERFLOW_JS)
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
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(1)
        shutil.rmtree(profile, ignore_errors=True)

    probe = "GET https://example.com/"  # the check's own deliberate internet probe, not a page request
    non_local = [r for r in report["requests"] if r != probe and not (
        r.split(" ", 1)[1].startswith("http://127.0.0.1:8765/") or r.split(" ", 1)[1].startswith("data:"))]
    report["non_local_requests"] = non_local
    print(json.dumps(report, indent=2, ensure_ascii=False))
    (out / f"{tag}-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
