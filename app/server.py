"""Local app: the question loop (step 2) and the streaming API (step 3).

The question loop
-----------------
``Demo.ask(question, mode)`` runs one question as a fresh conversation:
[system prompt for the tab, the question]. It calls Ollama /api/chat (streaming)
with one tool, run_sql, and repeats prompt -> SQL -> result until the model
answers without a tool call or the step limit (config.yaml, 6) is reached. One
step is one model call. On the last allowed step the request carries no tools and
one extra user line asking for the final answer from the results so far, so every
run ends with an answer. Both tabs run this same code with the same config; only
the system prompt differs (app.prompts).

Token totals are the sums of Ollama's own fields over all steps:
prompt_eval_count (input), eval_count (output), prompt_eval_cached_count (cached,
logged when Ollama reports it). Every request body and every raw reply line is
written to a run log in ``runs\\`` (JSON lines), so the totals can be checked
against the raw fields.

The API (bound to 127.0.0.1 only)
---------------------------------
POST /ask      {"question": "...", "mode": "lost" | "context"} -> server-sent events:
               start, text, tokens, query_started, step, done | error. A second question while one
               runs gets HTTP 409 with one "error" event (code "busy").
               If the client disconnects, the Ollama stream is closed at once.
GET  /workbook every sheet of the workbook (data and context) for the workbook view
GET  /health   Ollama reachable, model pulled, model loaded
GET  /recorded every saved run (step 5), newest first, with "current" when it was made with
               this model, config, workbook and prompt
GET  /recorded/{id}  one saved run with its timed events, only if its SHA-256 seal matches

Every run that ends with an answer is saved to replay\\ by the server (app.replay). Replays need
no Ollama: the page plays the saved events at their recorded speed.

Every call to Ollama uses an httpx client with trust_env=False and a loopback
address only (step 0 rule).
"""
from __future__ import annotations

import asyncio
import datetime as dt
import ipaddress
import json
import queue
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Iterator, Literal
from urllib.parse import urlsplit

import httpx
import openpyxl
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import replay
from app.prompts import RUN_SQL_TOOL, system_prompt
from app.sqltool import SqlWorker, sql_facts
from app.workbook import DEFAULT_WORKBOOK, is_context_sheet, load_workbook, render

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"  # the app never listens on any other address
FINAL_STEP_NOTE = "You have reached the query limit. Give your final answer now, from the results you have."
MAX_QUESTION_CHARS = 500
STEP_RESULT_CHARS = 2000  # how much of a query result the page receives (the model gets the full cut result)


# ------------------------------------------------------------------ config and Ollama client

def load_config(path: str | Path = ROOT / "config.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["demo_date"] = str(cfg["demo_date"])
    return cfg


def require_loopback(url: str) -> str:
    """Refuse any Ollama address that is not on this laptop."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    ok = host == "localhost"
    if not ok:
        try:
            ok = ipaddress.ip_address(host).is_loopback
        except ValueError:
            ok = False
    if not ok or parts.scheme != "http":
        raise ValueError(f"refusing non-loopback Ollama host {url!r} (use http://127.0.0.1, ::1 or localhost)")
    return url


def ollama_client(cfg: dict) -> httpx.Client:
    """trust_env=False: inherited proxy variables can neither break nor see a loopback call."""
    read = float(cfg.get("ollama_read_timeout_seconds", 120))
    return httpx.Client(base_url=require_loopback(cfg["ollama_host"]), trust_env=False,
                        timeout=httpx.Timeout(connect=5.0, read=read, write=30.0, pool=5.0))


class OllamaError(RuntimeError):
    """A failure the presenter should see as a clear message. ``code`` is the error code the page
    gets (model_missing, bad_tool_call, ollama_error), set where the failure is recognised."""

    def __init__(self, message: str, code: str = "ollama_error"):
        super().__init__(message)
        self.code = code


def _ollama_http_error(status: int, body: bytes, model: str) -> OllamaError:
    try:
        detail = json.loads(body).get("error", "")
    except (ValueError, AttributeError):
        detail = body[:200].decode("utf-8", "replace")
    if status == 404 and "not found" in detail.lower():
        return OllamaError(f"the model {model} is not pulled in Ollama (run: ollama pull {model})", "model_missing")
    if "tool" in detail.lower() or "pars" in detail.lower():
        return OllamaError(f"the model's reply could not be read as a tool call: {detail}", "bad_tool_call")
    return OllamaError(f"Ollama returned HTTP {status}: {detail or 'no detail'}")


class CancelToken:
    """Set by the API when the client goes away. It closes the open Ollama response and
    the Ollama client itself, which drops the connection in every phase (connecting,
    waiting for response headers, streaming) and makes Ollama stop generating."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._response: httpx.Response | None = None
        self._client: httpx.Client | None = None

    def bind_client(self, client: httpx.Client | None) -> None:
        with self._lock:
            self._client = client
            if client is not None and self._event.is_set():
                client.close()

    def is_set(self) -> bool:
        return self._event.is_set()

    def bind(self, response: httpx.Response | None) -> None:
        with self._lock:
            self._response = response
            if response is not None and self._event.is_set():
                response.close()

    def set(self) -> None:
        self._event.set()
        with self._lock:
            for thing in (self._response, self._client):
                if thing is not None:
                    try:
                        thing.close()  # closing the client closes its sockets, even before headers arrive
                    except Exception:  # noqa: BLE001 - closing from another thread may race
                        pass


class Cancelled(Exception):
    pass


# ------------------------------------------------------------------ the question loop

class RunLog:
    def __init__(self, directory: Path | None, mode: str):
        self.path = None
        self._fh = None
        if directory is not None:
            directory.mkdir(parents=True, exist_ok=True)
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            self.path = directory / f"{stamp}-{mode}.jsonl"
            self._fh = open(self.path, "w", encoding="utf-8")

    def write(self, kind: str, **data) -> None:
        if self._fh:
            self._fh.write(json.dumps({"t": round(time.time(), 3), "kind": kind, **data}, ensure_ascii=False,
                                      default=str) + "\n")
            self._fh.flush()

    def close(self) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None


class Demo:
    """Everything one question needs. The server and the CLI both use this."""

    def __init__(self, cfg: dict | None = None, client_factory=None, workbook_path: str | Path | None = None,
                 log_dir: str | Path | None = "default"):
        self.cfg = cfg or load_config()
        path = workbook_path or self.cfg.get("workbook") or DEFAULT_WORKBOOK
        self.workbook_path = Path(path) if Path(path).is_absolute() else ROOT / path
        self.wb = load_workbook(self.workbook_path)
        # DATE/TIMESTAMP columns: lets the query facts tell "no date filter" from "not read" (Astra A5)
        self.date_columns = frozenset(c for cols in self.wb.columns.values() for c, t in cols
                                      if str(t).upper().startswith(("DATE", "TIMESTAMP")))
        # This process needs only the texts and table list; every query runs in the worker's own copy.
        self.wb.con.close()
        for line in self.wb.unmatched_context:   # a typo in a context sheet must not pass silently
            print(f"context row left out of the semantic layer: {line}", file=sys.stderr, flush=True)
        self.worker = SqlWorker(self.workbook_path, self.wb.tables,
                                timeout=float(self.cfg.get("sql_timeout_seconds", 5)))
        self.client_factory = client_factory or (lambda: ollama_client(self.cfg))
        if log_dir == "default":
            log_dir = ROOT / self.cfg.get("run_log_dir", "runs")
        self.log_dir = Path(log_dir) if log_dir else None
        self.workbook_sha256 = replay.sha256_file(self.workbook_path)

    def prompt_sha256(self, mode: str) -> str:
        return replay.sha256_bytes(self.system_prompt(mode).encode("utf-8"))

    def start(self) -> "Demo":
        self.worker.start()
        return self

    def close(self) -> None:
        self.worker.close()

    def system_prompt(self, mode: str) -> str:
        return system_prompt(mode, self.wb.schema_text, self.cfg["demo_date"], self.wb.semantic_text)

    def request_body(self, messages: list[dict], with_tools: bool) -> dict:
        body = {
            "model": self.cfg["model"],
            "messages": messages,
            "stream": True,
            "think": self.cfg.get("think", False),
            "options": dict(self.cfg.get("options", {})),
            "keep_alive": self.cfg.get("keep_alive", "2h"),
        }
        if with_tools:
            body["tools"] = [RUN_SQL_TOOL]
        return body

    def ask(self, question: str, mode: str, cancel: CancelToken | None = None) -> Iterator[dict]:
        """Run one question; yields events. The last event is "done" or "error"."""
        cfg, model = self.cfg, self.cfg["model"]
        limit = int(cfg["step_limit"])
        cancel = cancel or CancelToken()
        log = RunLog(self.log_dir, mode)
        t0 = time.perf_counter()
        totals = {"input": 0, "output": 0, "total": 0, "cached": None, "new": 0, "steps": 0, "seconds": 0.0}

        def fail(code: str, message: str) -> dict:
            """The one way a run ends with an error: logged, then the page's error event."""
            if code == "cancelled":
                log.write("cancelled", **tick())
            else:
                log.write("error", message=message, **tick())
            return {"type": "error", "code": code, "message": message, **tick()}

        def tick() -> dict:
            totals["total"] = totals["input"] + totals["output"]
            # new tokens: input tokens Ollama had to process (not served from its prompt cache) + output
            totals["new"] = totals["input"] - (totals["cached"] or 0) + totals["output"]
            totals["seconds"] = round(time.perf_counter() - t0, 2)
            return dict(totals)

        # A fresh conversation for every run: nothing from earlier runs is kept.
        messages = [{"role": "system", "content": self.system_prompt(mode)},
                    {"role": "user", "content": question}]
        log.write("start", mode=mode, model=model, question=question, config=cfg)
        yield {"type": "start", "mode": mode, "model": model, "question": question, "step_limit": limit}
        answer, stop_reason, queries = "", "answer", 0
        try:
            with self.client_factory() as client:
                cancel.bind_client(client)
                for step in range(1, limit + 1):
                    last = step == limit
                    if last:
                        messages.append({"role": "user", "content": FINAL_STEP_NOTE})
                    body = self.request_body(messages, with_tools=not last)
                    log.write("request", step=step, body=body)
                    content, tool_calls, final = "", [], None
                    for raw in self._stream(client, body, cancel, model):
                        log.write("reply", step=step, raw=raw)
                        try:
                            chunk = json.loads(raw)
                        except ValueError:
                            raise OllamaError("Ollama sent a reply line that is not valid JSON") from None
                        if chunk.get("error"):
                            detail = str(chunk["error"])
                            if "tool" in detail.lower() or "pars" in detail.lower():
                                raise OllamaError("the model's reply could not be read as a tool call: " + detail,
                                                  "bad_tool_call")
                            raise OllamaError("Ollama error: " + detail)
                        msg = chunk.get("message") or {}
                        if msg.get("content"):
                            content += msg["content"]
                            yield {"type": "text", "step": step, "text": msg["content"]}
                        if msg.get("tool_calls"):
                            tool_calls.extend(msg["tool_calls"])
                        if chunk.get("done"):
                            final = chunk
                    if final is None:
                        raise OllamaError("the Ollama reply ended before it was complete")
                    totals["steps"] = step
                    totals["input"] += int(final.get("prompt_eval_count") or 0)
                    totals["output"] += int(final.get("eval_count") or 0)
                    if final.get("prompt_eval_cached_count") is not None:
                        totals["cached"] = (totals["cached"] or 0) + int(final["prompt_eval_cached_count"])
                    yield {"type": "tokens", **tick()}

                    if not tool_calls or last:
                        answer = content.strip()
                        if last and tool_calls:
                            stop_reason = "step_limit"
                        elif final.get("done_reason") == "length":
                            # Ollama stopped the reply at num_predict: a cut answer, never a normal one
                            stop_reason = "output_limit"
                        break
                    messages.append({"role": "assistant", "content": content, "tool_calls": tool_calls})
                    for call in tool_calls:
                        if cancel.is_set():
                            raise Cancelled()
                        queries += 1
                        # Sent before the SQL runs, so the page can show "Running query N" exactly.
                        yield {"type": "query_started", "step": step, "query_no": queries}
                        ev, tool_text = self._run_tool(call, step, queries)
                        log.write("tool", step=step, query_no=queries, event=ev, result=tool_text)
                        messages.append({"role": "tool", "tool_name": "run_sql", "content": tool_text})
                        yield ev
                done = {"type": "done", "mode": mode, "model": model, "answer": answer, "stop_reason": stop_reason,
                        "queries": queries, **tick(), "log": str(log.path) if log.path else None}
                log.write("done", **done)
                yield done
        except Cancelled:
            yield fail("cancelled", "the question was cancelled")
        except httpx.ConnectError:
            yield fail("ollama_down", f"Ollama is not running at {cfg['ollama_host']}. Start Ollama and ask again.")
        except httpx.TimeoutException:
            yield fail("timeout", f"the model did not answer within {cfg.get('ollama_read_timeout_seconds', 120)} "
                                  "seconds and the question was stopped")
        except OllamaError as e:
            yield fail(e.code, str(e))
        except (httpx.HTTPError, OSError) as e:
            if cancel.is_set():
                yield fail("cancelled", "the question was cancelled")
            else:
                yield fail("ollama_error", f"the connection to Ollama failed: {e.__class__.__name__}")
        finally:
            cancel.bind_client(None)
            log.close()

    def _stream(self, client: httpx.Client, body: dict, cancel: CancelToken, model: str) -> Iterator[str]:
        if cancel.is_set():
            raise Cancelled()
        try:
            resp = client.send(client.build_request("POST", "/api/chat", json=body), stream=True)
        except (httpx.HTTPError, OSError, RuntimeError):
            if cancel.is_set():  # the client was closed while connecting or waiting for headers
                raise Cancelled() from None
            raise
        cancel.bind(resp)
        try:
            if resp.status_code != 200:
                raise _ollama_http_error(resp.status_code, resp.read(), model)
            for line in resp.iter_lines():
                if cancel.is_set():
                    raise Cancelled()
                if line.strip():
                    yield line
        except (httpx.HTTPError, OSError):
            if cancel.is_set():
                raise Cancelled() from None
            raise
        finally:
            cancel.bind(None)
            resp.close()

    def _run_tool(self, call: dict, step: int, query_no: int) -> tuple[dict, str]:
        fn = call.get("function") if isinstance(call, dict) else None
        name = fn.get("name") if isinstance(fn, dict) else None
        args = fn.get("arguments") if isinstance(fn, dict) else None
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = None
        sql = args.get("query") if isinstance(args, dict) else None
        if name != "run_sql" or not isinstance(sql, str):
            err = ('invalid tool call: call run_sql with arguments {"query": "<one SELECT statement>"}'
                   f" (got {json.dumps(call, ensure_ascii=False)[:200]})")
            ev = {"type": "step", "step": step, "query_no": query_no, "sql": None,
                  "summary": "Invalid tool call", "ok": False, "error": err, "result": None, "seconds": 0.0}
            return ev, f"Tool error: {err}"
        result, summary = self.worker.run(sql)
        ev = {"type": "step", "step": step, "query_no": query_no, "sql": sql, "summary": summary,
              **sql_facts(sql, self.wb.tables, self.date_columns),   # from the parser (R1, Astra A4/A5)
              "ok": result.ok, "error": result.error, "result": result.text[:STEP_RESULT_CHARS],
              "seconds": round(result.seconds, 3)}
        return ev, result.text


# ------------------------------------------------------------------ the API

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    mode: Literal["lost", "context"]


def sse(event: dict) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"


class AppState:
    demo: Demo | None = None
    busy = threading.Lock()
    demo_factory = None  # tests replace this
    cfg_overrides: dict = {}  # from the command line (port, Ollama address) for run_demo and tests
    replay_dir: Path = ROOT / "replay"
    # run_demo starts the app replay-only when it cannot prove the serving Ollama has cloud features
    # off: no live question reaches any Ollama, recorded runs still play.
    replay_only: str = ""


STATE = AppState()


@asynccontextmanager
async def lifespan(app: FastAPI):
    factory = STATE.demo_factory or (lambda: Demo(cfg={**load_config(), **STATE.cfg_overrides}))
    STATE.demo = await asyncio.to_thread(lambda: factory().start())
    try:
        yield
    finally:
        await asyncio.to_thread(STATE.demo.close)
        STATE.demo = None


app = FastAPI(title="Live Graduate demo", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.post("/ask")
async def ask(req: AskRequest, request: Request):
    if not req.question.strip():
        return JSONResponse({"error": "the question is empty"}, status_code=422)
    if STATE.replay_only:
        off = {"type": "error", "code": "replay_only", "message": f"live answers are off: {STATE.replay_only}"}
        return Response(sse(off), status_code=503, media_type="text/event-stream")
    if not STATE.busy.acquire(blocking=False):
        busy = {"type": "error", "code": "busy",
                "message": "another question is still running; wait for it to finish, then ask again"}
        return Response(sse(busy), status_code=409, media_type="text/event-stream")
    demo, cancel, events = STATE.demo, CancelToken(), queue.Queue()

    def work() -> None:
        t0 = time.perf_counter()
        timed: list[tuple[float, dict]] = []
        try:
            for ev in demo.ask(req.question.strip(), req.mode, cancel):
                timed.append((time.perf_counter() - t0, ev))
                events.put(ev)
            try:
                save_recorded(demo, req.question.strip(), req.mode, timed)
            except Exception as e:  # noqa: BLE001 - the answer was delivered; a failed save must not break it
                print(f"recorded run not saved: {e.__class__.__name__}: {e}", flush=True)
        except Exception as e:  # noqa: BLE001 - never leave the page hanging
            events.put({"type": "error", "code": "internal", "message": f"internal error: {e.__class__.__name__}: {e}"})
        finally:
            events.put(None)
            STATE.busy.release()  # released only when the Ollama stream is closed

    threading.Thread(target=work, name="ask", daemon=True).start()

    async def stream():
        try:
            while True:
                try:
                    ev = events.get_nowait()
                except queue.Empty:
                    if await request.is_disconnected():
                        break
                    await asyncio.sleep(0.05)
                    continue
                if ev is None:
                    break
                yield sse(ev)
        finally:
            cancel.set()  # no-op when the run already ended; stops Ollama when the client left early

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def save_recorded(demo: Demo, question: str, mode: str, timed: list[tuple[float, dict]]) -> Path | None:
    """Step 5: keep every run that reached an answer, exactly as the page received it."""
    if not timed or not replay.is_good(timed[-1][1]):
        return None
    done = timed[-1][1]
    return replay.ReplayStore(STATE.replay_dir).save(
        question=question, mode=mode, model=done.get("model") or demo.cfg["model"], cfg=demo.cfg,
        workbook_sha256=demo.workbook_sha256, prompt_sha256=demo.prompt_sha256(mode),
        timed_events=timed, run_log=done.get("log"))


REHEARSAL_QUESTIONS = 3   # the demo's three questions, recorded once in each mode for R


def rehearsal_questions(cfg: dict) -> tuple[list[str], str]:
    """(questions, error) from config.yaml `questions:`. Valid: exactly three non-empty questions
    that stay distinct under the matching rule (replay.normalize_question). Otherwise the error
    says why, and replay readiness is refused (no question is counted twice)."""
    qs = cfg.get("questions")
    if not isinstance(qs, list) or not all(isinstance(q, str) and q.strip() for q in qs):
        return [], "config.yaml questions must be a list of non-empty questions"
    norm = [replay.normalize_question(q) for q in qs]
    dup = sorted({q for q in qs if norm.count(replay.normalize_question(q)) > 1})
    if dup:
        return [], "config.yaml questions repeat (after ignoring case, spaces and end punctuation): " + "; ".join(dup)
    if len(qs) != REHEARSAL_QUESTIONS:
        return [], f"config.yaml must list exactly {REHEARSAL_QUESTIONS} questions (it lists {len(qs)})"
    return [str(q) for q in qs], ""


def preset_questions() -> list[str]:
    """The rehearsal questions (config.yaml `questions:`), or [] when the list is invalid. Not shown
    on the page: Tarek types them on stage; replay readiness needs a recording of each in each mode."""
    cfg = STATE.demo.cfg if STATE.demo is not None else load_config()
    return rehearsal_questions(cfg)[0]


@app.get("/recorded")
def recorded_index():
    """Every recording, and the replay coverage: one current, seal-verified recording per rehearsal
    question per mode is needed for the fallback to be ready (run_demo and the header use it).
    Broken recordings are skipped one by one, named in `invalid` and in the server log."""
    demo = STATE.demo
    prompts = {m: demo.prompt_sha256(m) for m in ("lost", "context")}
    store = replay.ReplayStore(STATE.replay_dir)
    runs = store.index(model=demo.cfg["model"], cfg=demo.cfg, workbook_sha256=demo.workbook_sha256, prompts=prompts)
    replay.select(runs, store.pinned())     # the one take per question and mode R plays (Astra A2)
    invalid = [{"id": r["id"], "reason": r.get("reason", "")} for r in runs if not r.get("ok")]
    for bad in invalid:
        key = (bad["id"], bad["reason"])
        if key not in _REPORTED_BAD:
            _REPORTED_BAD.add(key)
            print(f"recorded run skipped: {bad['id']}: {bad['reason']}", flush=True)
    questions, error = rehearsal_questions(demo.cfg)
    expected = REHEARSAL_QUESTIONS * 2
    if error:
        return {"runs": runs, "coverage": {"expected": expected, "ready": 0, "missing": [], "invalid": invalid,
                                           "ids": [], "pinned": 0, "error": error}}
    norm = replay.normalize_question
    have = {(norm(r["question"]), r["mode"]): r for r in runs if r.get("selected")}   # pinned, else newest complete
    need = {(norm(q), m): (q, m) for q in questions for m in ("lost", "context")}   # distinct pairs only
    missing = [{"question": q, "mode": m} for k, (q, m) in need.items() if k not in have]
    ids = [have[k]["id"] for k in need if k in have]
    return {"runs": runs, "coverage": {"expected": len(need), "ready": len(need) - len(missing), "missing": missing,
                                       "ids": ids, "pinned": sum(1 for k in need if k in have and have[k]["pinned"]),
                                       "invalid": invalid, "error": ""}}


_REPORTED_BAD: set = set()


@app.get("/recorded/{name}")
def recorded_one(name: str):
    try:
        record = replay.ReplayStore(STATE.replay_dir).load(name)   # the seal is checked here, on the file as saved
    except FileNotFoundError:
        return JSONResponse({"error": "no such recorded run"}, status_code=404)
    except (ValueError, OSError) as e:
        return JSONResponse({"error": str(e)}, status_code=409)
    # Recordings made before review item R1 have no tables/periods in their query steps. They are derived
    # here from each step's own recorded SQL by the same parser a live run uses; the sealed file is unchanged.
    for item in record.get("events", []):
        ev = item.get("ev") if isinstance(item, dict) else None
        if isinstance(ev, dict) and ev.get("type") == "step" and isinstance(ev.get("sql"), str):
            for key, value in sql_facts(ev["sql"], STATE.demo.wb.tables, STATE.demo.date_columns).items():
                ev.setdefault(key, value)   # only fields the recording does not have; its own fields stay
    return record


@app.get("/health")
def health():
    demo = STATE.demo
    cfg = demo.cfg
    model = cfg["model"]
    out = {"ok": False, "ollama": False, "model": model, "pulled": False, "loaded": False, "message": ""}
    if STATE.replay_only:   # never contacts Ollama
        out.update(replay_only=True, message=f"Replay only: live answers are off ({STATE.replay_only})")
        return JSONResponse(out, status_code=503)
    def models(client: httpx.Client, path: str) -> list[dict]:
        """GET an Ollama list; any bad status or shape becomes a clear message, never a bare 500."""
        r = client.get(path, timeout=3.0)
        if r.status_code != 200:
            raise OllamaError(f"Ollama answered {path} with HTTP {r.status_code}")
        try:
            data = r.json()
        except ValueError:
            raise OllamaError(f"Ollama answered {path} with something that is not JSON") from None
        listed = data.get("models") if isinstance(data, dict) else None
        if not isinstance(listed, list):
            raise OllamaError(f"Ollama answered {path} without a model list")
        return [m for m in listed if isinstance(m, dict)]

    try:
        with demo.client_factory() as client:
            tags = models(client, "/api/tags")
            out["ollama"] = True
            out["pulled"] = any(m.get("name") == model or m.get("model") == model for m in tags)
            ps = models(client, "/api/ps")
            out["loaded"] = any(m.get("name") == model or m.get("model") == model for m in ps)
    except httpx.HTTPError:
        out["message"] = f"Ollama is not running at {cfg['ollama_host']}"
        return JSONResponse(out, status_code=503)
    except OllamaError as e:
        out["message"] = str(e)
        return JSONResponse(out, status_code=503)
    out["ok"] = out["pulled"] and out["loaded"]
    if out["pulled"] and not out["loaded"]:    # unloaded: the warmed prompts are gone with it
        try:
            warm_state_path(cfg).unlink()
        except OSError:
            pass
    out["warmed"] = out["ok"] and warmed(demo)
    out["message"] = (("ready" if out["warmed"] else "loaded; the warm-up of both modes is not complete") if out["ok"] else
                      f"model {model} is not pulled (run: ollama pull {model})" if not out["pulled"] else
                      f"model {model} is pulled but not loaded yet (ask one question to load it)")
    return JSONResponse(out, status_code=200 if out["ok"] else 503)


def ollama_key(url: str) -> str:
    """host_port of a loopback Ollama address, with localhost and 127.0.0.1 the same."""
    parts = urlsplit(str(url))
    host = (parts.hostname or "").lower()
    host = "127.0.0.1" if host in ("localhost", "::1") else host
    return f"{host}_{parts.port or 11434}"


def warm_state_path(cfg: dict) -> Path:
    """One warm-up record per Ollama address: a rehearsal on another Ollama never touches the stage's."""
    return ROOT / cfg.get("run_log_dir", "runs") / f"warm-state-{ollama_key(cfg['ollama_host'])}.json"


def warmed(demo: "Demo") -> bool:
    """True when app.warm finished for this model, this Ollama address and both modes' current prompts
    (Astra review A9). The page shows "Model ready" only then; before, "Model loaded". /health removes the
    record when the model is not loaded (its prompt cache went with it), and app.warm removes it when it starts."""
    try:
        s = json.loads(warm_state_path(demo.cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    prompts = s.get("prompts") or {}
    return (s.get("model") == demo.cfg["model"] and ollama_key(s.get("ollama_host", "")) == ollama_key(demo.cfg["ollama_host"])
            and all(prompts.get(m) == demo.prompt_sha256(m) for m in ("lost", "context")))


@app.get("/workbook")
def workbook():
    """Every sheet as stored, for the "Show the workbook" view (values as the schema text writes them)."""
    demo = STATE.demo
    book = openpyxl.load_workbook(demo.workbook_path, data_only=True, read_only=True)
    try:
        sheets = []
        for ws in book.worksheets:
            rows = [["" if v is None else render(v) for v in r] for r in ws.iter_rows(values_only=True)]
            while rows and not any(rows[-1]):
                rows.pop()
            sheets.append({"name": ws.title, "kind": "context" if is_context_sheet(ws.title) else "data",
                           "columns": rows[0] if rows else [], "rows": rows[1:]})
    finally:
        book.close()
    return {"file": demo.workbook_path.name, "sheets": sheets}


@app.get("/config")
def config():
    """What the page shows that comes from config.yaml (review item C3: one source of truth). The
    rehearsal questions are left out on purpose: the page never suggests a question."""
    cfg = STATE.demo.cfg if STATE.demo is not None else load_config()
    page = cfg.get("page") or {}
    labels = page.get("mode_labels") or {}
    return {"model": cfg["model"], "cutoff_seconds": cfg["stage_cutoff_seconds"],
            "replay_speed": page.get("replay_speed", 1), "placeholder": page.get("placeholder", ""),
            "modes": [{"id": m, "label": labels.get(m, m)} for m in ("lost", "context")]}


@app.get("/prompts")
def prompts():
    """Each mode's exact system prompt, from the same function the question loop uses, and the one
    tool both modes get (review item R6: the page shows what "context" means, and that no answer is given)."""
    demo = STATE.demo
    if demo is None:
        return JSONResponse({"error": "the app is still starting"}, status_code=503)
    return {"modes": [{"mode": m, "system": demo.system_prompt(m)} for m in ("lost", "context")],
            "tool": RUN_SQL_TOOL}


# Step 4: the page (web\index.html, style.css, app.js, assets) at /. Mounted last, so the API
# routes above always win. Local files only.
app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")


def main(argv: list[str] | None = None) -> None:
    import argparse

    import uvicorn
    ap = argparse.ArgumentParser(description="Run the demo app on 127.0.0.1.")
    ap.add_argument("--port", type=int, help="app port (default: config.yaml port)")
    ap.add_argument("--ollama-host", help="loopback Ollama address (default: config.yaml ollama_host)")
    ap.add_argument("--replay-dir", help="folder of the recorded runs (default: replay\\; tests use another)")
    ap.add_argument("--replay-only", metavar="REASON", help="live answers off (recorded runs only), with the reason shown")
    ap.add_argument("--print-config", action="store_true",
                    help="print the settings run_demo needs (model, ports, cutoff) as JSON and exit")
    a = ap.parse_args([] if argv is None else argv)
    if a.print_config:   # C3: run_demo reads config.yaml through the app's own loader, never by regex
        cfg = load_config()
        host = urlsplit(require_loopback(cfg["ollama_host"]))
        print(json.dumps({"model": cfg["model"], "ollama_port": host.port or 11434, "port": int(cfg["port"]),
                          "cutoff_seconds": cfg["stage_cutoff_seconds"]}))
        return
    if a.ollama_host:
        STATE.cfg_overrides["ollama_host"] = require_loopback(a.ollama_host)
    if a.port:
        STATE.cfg_overrides["port"] = a.port
    if a.replay_only:
        STATE.replay_only = a.replay_only
    if a.replay_dir:
        STATE.replay_dir = Path(a.replay_dir)
    cfg = {**load_config(), **STATE.cfg_overrides}
    uvicorn.run(app, host=HOST, port=int(cfg["port"]), log_level="info")


if __name__ == "__main__":
    import sys
    main(sys.argv[1:])
