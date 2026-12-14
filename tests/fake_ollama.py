"""Stand-ins for Ollama, used only by the tests (no model, no network beyond 127.0.0.1).

- ``Scripted``: an httpx.MockTransport that answers /api/chat calls from a script
  of replies and records every request body (to compare the two tabs' requests).
- ``SlowServer``: a real HTTP server on 127.0.0.1 that streams an endless reply
  slowly (optionally after a long silent wait, like prompt evaluation) and records
  when its client hangs up. Used to prove a cancel or a client disconnect really
  closes the connection to Ollama.
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

BASE = "http://127.0.0.1:11434"


def chunk(content: str = "", tool_calls=None, done: bool = False, **extra) -> dict:
    msg = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = tool_calls
    d = {"model": "fake", "created_at": "2026-12-13T00:00:00Z", "message": msg, "done": done}
    d.update(extra)
    return d


def final(prompt: int, output: int, cached: int | None = None, done_reason: str = "stop") -> dict:
    extra = {"done_reason": done_reason, "prompt_eval_count": prompt, "eval_count": output, "total_duration": 1}
    if cached is not None:
        extra["prompt_eval_cached_count"] = cached
    return chunk(done=True, **extra)


def tool_reply(sql, prompt=100, output=10, cached=None, arguments=None) -> list[dict]:
    args = {"query": sql} if arguments is None else arguments
    return [chunk(tool_calls=[{"function": {"name": "run_sql", "arguments": args}}]), final(prompt, output, cached)]


def text_reply(text, prompt=120, output=20, cached=None) -> list[dict]:
    words = text.split(" ")
    parts = [chunk(w + (" " if i < len(words) - 1 else "")) for i, w in enumerate(words)]
    return parts + [final(prompt, output, cached)]


class Scripted:
    """replies: a list; each item is a list of chunks, or an httpx.Response, or an exception to raise.
    The last reply repeats when the script runs out."""

    def __init__(self, replies, tags=None, ps=None):
        self.replies = list(replies)
        self.requests: list[dict] = []
        self.tags = tags if tags is not None else {"models": [{"name": "qwen3.5:4b", "model": "qwen3.5:4b"}]}
        self.ps = ps if ps is not None else {"models": [{"name": "qwen3.5:4b", "model": "qwen3.5:4b"}]}

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json=self.tags)
        if request.url.path == "/api/ps":
            return httpx.Response(200, json=self.ps)
        assert request.url.path == "/api/chat", request.url.path
        self.requests.append(json.loads(request.content))
        reply = self.replies[min(len(self.requests) - 1, len(self.replies) - 1)]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, httpx.Response):
            return reply
        body = "".join(json.dumps(c) + "\n" for c in reply)
        return httpx.Response(200, content=body.encode(), headers={"content-type": "application/x-ndjson"})

    def factory(self):
        return lambda: httpx.Client(transport=httpx.MockTransport(self.handler), base_url=BASE, trust_env=False)


class SlowServer:
    """Real loopback HTTP server: /api/chat waits ``header_delay`` seconds before it sends
    the response headers (like Ollama loading a model), then ``silence`` seconds, then
    streams one text chunk every ``interval`` seconds, forever, until the client hangs up."""

    def __init__(self, silence: float = 0.0, interval: float = 0.2, header_delay: float = 0.0):
        self.silence, self.interval, self.header_delay = silence, interval, header_delay
        self.requests = 0
        self.connected = threading.Event()
        self.disconnected = threading.Event()
        self.disconnected_at: float | None = None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a):  # quiet
                pass

            def do_GET(self):
                body = json.dumps({"models": [{"name": "qwen3.5:4b"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                outer.requests += 1
                outer.connected.set()

                def wait_watching(seconds):
                    """Send nothing for ``seconds``, but notice at once if the client hangs up."""
                    end = time.time() + seconds
                    while time.time() < end:
                        time.sleep(0.05)
                        self.connection.settimeout(0.01)
                        try:
                            if self.connection.recv(1, 2) == b"":  # MSG_PEEK: b"" means the client closed
                                raise ConnectionResetError
                        except (TimeoutError, BlockingIOError, OSError) as e:
                            if isinstance(e, ConnectionResetError) or getattr(e, "winerror", None) in (10053, 10054):
                                raise ConnectionResetError from None
                    self.connection.settimeout(None)

                try:
                    wait_watching(outer.header_delay)  # no status line, no headers yet
                    self.send_response(200)
                    self.send_header("Content-Type", "application/x-ndjson")
                    self.end_headers()
                    self.wfile.flush()
                    wait_watching(outer.silence)  # like prompt evaluation: headers sent, no body yet
                    while True:
                        self.wfile.write((json.dumps(chunk("word ")) + "\n").encode())
                        self.wfile.flush()
                        time.sleep(outer.interval)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    outer.disconnected_at = time.time()
                    outer.disconnected.set()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()

    def factory(self):
        return lambda: httpx.Client(base_url=self.url, trust_env=False,
                                    timeout=httpx.Timeout(connect=5.0, read=60.0, write=5.0, pool=5.0))
