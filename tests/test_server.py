"""Step 3: the streaming API (FastAPI) with a stand-in for Ollama."""
from __future__ import annotations

import json
import socket
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import app.server as server  # noqa: E402
from fake_ollama import SlowServer, Scripted, text_reply, tool_reply  # noqa: E402

SQL = "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-10-01'"
QUESTION = {"question": "What was our revenue last quarter?", "mode": "context"}


def parse_sse(body: str) -> list[dict]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "data" in lines:
            ev = json.loads(lines["data"])
            assert ev["type"] == lines["event"]
            events.append(ev)
    return events


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    logs = tmp_path_factory.mktemp("runs")
    server.STATE.demo_factory = lambda: server.Demo(log_dir=logs)
    with TestClient(server.app) as c:
        yield c
    server.STATE.demo_factory = None


def use(fake):
    server.STATE.demo.client_factory = fake.factory()
    return fake


@pytest.mark.parametrize("mode", ["lost", "context"])
def test_full_event_stream_for_both_modes(client, mode):
    use(Scripted([tool_reply(SQL, prompt=900, output=30), text_reply("SAR 10.0M in invoices", prompt=200, output=9)]))
    r = client.post("/ask", json={**QUESTION, "mode": mode})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    kinds = [e["type"] for e in events]
    assert kinds[0] == "start" and kinds[-1] == "done"
    assert kinds == ["start", "tokens", "query_started", "step"] + ["text"] * 4 + ["tokens", "done"]
    started, step = events[2], events[3]
    assert started == {"type": "query_started", "step": 1, "query_no": 1}
    assert step["sql"] == SQL and step["summary"].startswith("Sum of AMT_LC from INV_HDR") and step["ok"]
    done = events[-1]
    assert done["mode"] == mode and done["answer"] == "SAR 10.0M in invoices"
    assert (done["input"], done["output"], done["total"], done["steps"]) == (1100, 39, 1139, 2)


def test_second_question_while_one_runs_is_refused(client):
    assert server.STATE.busy.acquire(blocking=False)
    try:
        r = client.post("/ask", json=QUESTION)
    finally:
        server.STATE.busy.release()
    assert r.status_code == 409
    (ev,) = parse_sse(r.text)
    assert ev["type"] == "error" and ev["code"] == "busy" and "another question is still running" in ev["message"]


@pytest.mark.parametrize("body", [{"question": "", "mode": "lost"}, {"question": "x", "mode": "both"},
                                  {"question": "x" * 501, "mode": "lost"}, {"mode": "lost"}, {"question": "   ", "mode": "lost"}])
def test_bad_requests_are_refused(client, body):
    assert client.post("/ask", json=body).status_code == 422


@pytest.mark.parametrize("reply, code", [
    (httpx.ConnectError("refused"), "ollama_down"),
    (httpx.Response(404, json={"error": "model 'qwen3.5:4b' not found"}), "model_missing"),
    (httpx.Response(500, json={"error": "error parsing tool call"}), "bad_tool_call"),
    (httpx.ReadTimeout("slow"), "timeout"),
])
def test_error_paths_send_a_clear_error_event_and_end_the_stream(client, reply, code):
    use(Scripted([reply]))
    r = client.post("/ask", json=QUESTION)
    events = parse_sse(r.text)
    assert [e["type"] for e in events] == ["start", "error"] and events[-1]["code"] == code
    assert events[-1]["message"]
    assert server.STATE.busy.acquire(blocking=False)  # the lock was released
    server.STATE.busy.release()


def test_invalid_tool_json_is_a_clear_step_then_the_answer(client):
    use(Scripted([tool_reply(SQL, arguments="{not json"), text_reply("answer")]))
    events = parse_sse(client.post("/ask", json=QUESTION).text)
    step = next(e for e in events if e["type"] == "step")
    assert not step["ok"] and step["error"].startswith("invalid tool call") and events[-1]["type"] == "done"


def test_prompts_are_the_loops_own_system_prompts(client):
    body = client.get("/prompts").json()
    demo = server.STATE.demo
    assert [p["mode"] for p in body["modes"]] == ["lost", "context"]
    for p in body["modes"]:
        assert p["system"] == demo.system_prompt(p["mode"])
    assert body["tool"] == server.RUN_SQL_TOOL
    lost, context = (p["system"] for p in body["modes"])
    assert context == lost.replace(demo.wb.schema_text, demo.wb.semantic_text)   # only the data block differs


def test_workbook_returns_every_sheet(client):
    data = client.get("/workbook").json()
    assert data["file"] == "demo_data.xlsx"
    names = [s["name"] for s in data["sheets"]]
    estate = ["INV_HDR_BAK", "INV_STG", "INV_LN", "TAX_DTL", "SO_HDR", "QT_HDR", "GL_JRNL", "GL_ACCT", "AR_AGE",
              "RCPT_UNAPP", "CN_TMP", "CUST_OLD", "PRD", "FX_RT", "DEPT", "RGN_MAP"]
    assert names == ["INV_HDR", "CN_HDR", "RCPT", "CUST", *estate, "ctx_metrics", "ctx_tables", "ctx_columns", "ctx_rules"]
    kinds = {s["name"]: s["kind"] for s in data["sheets"]}
    assert kinds["INV_HDR"] == "data" and kinds["ctx_rules"] == "context"
    inv = data["sheets"][0]
    assert inv["columns"] == ["INV_NO", "CUST_ID", "DOC_DT", "AMT_LC", "STS"] and len(inv["rows"]) == 400
    assert inv["rows"][0] == ["I2500001", "C016", "2025-10-02", "148878", "PD"]


def test_health_ready(client):
    use(Scripted([]))
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["ok"] and r.json()["loaded"] and r.json()["pulled"]


def test_health_says_loaded_until_the_warm_up_of_both_modes_is_complete(client, monkeypatch, tmp_path):
    """Astra review A9: ok (model loaded) and warmed (both modes' prompts cached) are reported apart."""
    use(Scripted([]))
    monkeypatch.setattr(server, "warm_state_path", lambda c: tmp_path / "none.json")
    body = client.get("/health").json()
    assert body["ok"] and body["warmed"] is False and "warm-up" in body["message"]
    monkeypatch.setattr(server, "warmed", lambda demo: True)
    body = client.get("/health").json()
    assert body["ok"] and body["warmed"] is True and body["message"] == "ready"


def test_health_forgets_the_warm_up_when_the_model_is_unloaded(client, monkeypatch, tmp_path):
    """An unloaded model lost its prompt cache: the next load is not warm (review of the A9 fix)."""
    record = tmp_path / "warm.json"
    record.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(server, "warm_state_path", lambda c: record)
    use(Scripted([], ps={"models": []}))
    client.get("/health")
    assert not record.exists()


def test_health_model_not_pulled(client):
    use(Scripted([], tags={"models": []}, ps={"models": []}))
    r = client.get("/health")
    assert r.status_code == 503 and "ollama pull qwen3.5:4b" in r.json()["message"]


def test_health_model_not_loaded(client):
    use(Scripted([], ps={"models": []}))
    r = client.get("/health")
    assert r.status_code == 503 and r.json()["pulled"] and not r.json()["loaded"]


@pytest.mark.parametrize("path", ["/api/tags", "/api/ps"])
@pytest.mark.parametrize("reply", [
    httpx.Response(502, text="<html>Bad gateway</html>"),
    httpx.Response(200, text="not json"),
    httpx.Response(200, json=["not", "an", "object"]),
    httpx.Response(500, json={"error": "boom"}),
])
def test_health_bad_upstream_reply_is_a_structured_503(client, path, reply):
    """Steps 2-3 audit: a 502 with a non-JSON body made /health return a bare HTTP 500."""
    good = {"/api/tags": {"models": [{"name": "qwen3.5:4b"}]}, "/api/ps": {"models": [{"name": "qwen3.5:4b"}]}}

    def handler(request):
        return reply if request.url.path == path else httpx.Response(200, json=good[request.url.path])
    server.STATE.demo.client_factory = lambda: httpx.Client(transport=httpx.MockTransport(handler),
                                                            base_url="http://127.0.0.1:11434")
    r = client.get("/health")
    assert r.status_code == 503
    body = r.json()
    assert body["ok"] is False and body["message"] and path in body["message"]


def test_health_ollama_down(client):
    def down(request):
        raise httpx.ConnectError("refused")
    server.STATE.demo.client_factory = lambda: httpx.Client(transport=httpx.MockTransport(down),
                                                            base_url="http://127.0.0.1:11434")
    r = client.get("/health")
    assert r.status_code == 503 and not r.json()["ollama"] and "not running" in r.json()["message"]


# ---------------------------------------------------- real HTTP: client disconnect and a real second request

def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def live(client):
    """The same app served by a real uvicorn on 127.0.0.1 (lifespan off: it reuses the test client's Demo)."""
    port = free_port()
    srv = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=port, lifespan="off", log_level="warning"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    deadline = time.time() + 10
    while not srv.started and time.time() < deadline:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    t.join(5)


def read_until_text(chunks) -> list[dict]:
    """``chunks`` is ``response.iter_text()``, kept by the caller: dropping that iterator makes
    httpx close the connection, which the server rightly treats as a client disconnect."""
    seen, buf = [], ""
    for piece in chunks:
        buf += piece
        while "\n\n" in buf:
            block, buf = buf.split("\n\n", 1)
            seen += parse_sse(block + "\n\n")
            if any(e["type"] == "text" for e in seen):
                return seen
    return seen


def test_client_disconnect_stops_the_ollama_stream(live):
    with SlowServer(interval=0.2) as ollama:
        server.STATE.demo.client_factory = ollama.factory()
        with httpx.Client(base_url=live, trust_env=False, timeout=30) as http:
            with http.stream("POST", "/ask", json=QUESTION) as resp:
                assert resp.status_code == 200
                seen = read_until_text(resp.iter_text())
                assert any(e["type"] == "text" for e in seen)
            t0 = time.time()  # leaving the block closes the connection mid-stream
        assert ollama.disconnected.wait(5), "the server kept the Ollama stream open"
        assert ollama.disconnected_at - t0 < 5
        assert server.STATE.busy.acquire(timeout=5), "the busy lock was not released"
        server.STATE.busy.release()


def read_until_start(chunks) -> list[dict]:
    seen, buf = [], ""
    for piece in chunks:
        buf += piece
        while "\n\n" in buf:
            block, buf = buf.split("\n\n", 1)
            seen += parse_sse(block + "\n\n")
            if any(e["type"] == "start" for e in seen):
                return seen
    return seen


def test_disconnect_before_ollama_headers_releases_the_lock(live):
    """Steps 2-3 audit finding: the page leaves while Ollama has not sent its headers yet.
    The upstream request must stop at once and the next question must not get 409."""
    with SlowServer(header_delay=60) as ollama:
        server.STATE.demo.client_factory = ollama.factory()
        with httpx.Client(base_url=live, trust_env=False, timeout=30) as http:
            with http.stream("POST", "/ask", json=QUESTION) as resp:
                assert resp.status_code == 200
                chunks = resp.iter_text()  # kept: dropping it would close the connection early
                assert any(e["type"] == "start" for e in read_until_start(chunks))
                assert ollama.connected.wait(5)
                time.sleep(0.3)
            t0 = time.time()  # the page goes away before Ollama answered anything
        assert ollama.disconnected.wait(5), "the upstream request was left running"
        assert ollama.disconnected_at - t0 < 5
        assert server.STATE.busy.acquire(timeout=5), "the busy lock was not released"
        server.STATE.busy.release()
        released_after = time.time() - t0
    assert released_after < 5
    # and a new question is accepted (not 409)
    use(Scripted([text_reply("answer")]))
    with httpx.Client(base_url=live, trust_env=False, timeout=30) as http:
        r = http.post("/ask", json=QUESTION)
    assert r.status_code == 200 and parse_sse(r.text)[-1]["type"] == "done"


def test_real_second_question_gets_409_while_the_first_streams(live):
    with SlowServer(interval=0.2) as ollama:
        server.STATE.demo.client_factory = ollama.factory()
        with httpx.Client(base_url=live, trust_env=False, timeout=30) as http:
            with http.stream("POST", "/ask", json=QUESTION) as first:
                chunks = first.iter_text()  # kept open while the second question is sent
                read_until_text(chunks)
                assert server.STATE.busy.locked(), "the first question does not hold the busy lock"
                with httpx.Client(trust_env=False, timeout=15) as other:
                    with other.stream("POST", f"{live}/ask", json={**QUESTION, "mode": "lost"}) as second:
                        assert second.status_code == 409, second.status_code
                        assert parse_sse(second.read().decode())[0]["code"] == "busy"
        assert server.STATE.busy.acquire(timeout=5)
        server.STATE.busy.release()


def test_server_binds_to_127_0_0_1_only(monkeypatch):
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.update(kw))
    server.main()
    assert server.HOST == "127.0.0.1" and seen["host"] == "127.0.0.1" and seen["port"] == 8765


def test_demo_reports_context_rows_that_match_no_data(tmp_path, capsys):
    import openpyxl
    book = openpyxl.Workbook()
    ws = book.active
    ws.title = "T1"
    ws.append(["A_CD", "B_AMT"])
    ws.append(["x", 1])
    ctx = book.create_sheet("ctx_columns")
    ctx.append(["TABLE_NAME", "COLUMN_NAME", "MEANING"])
    ctx.append(["T1", "A_CD", "fine"])
    ctx.append(["T1", "B_AMTX", "a typo"])
    path = tmp_path / "book.xlsx"
    book.save(path)
    demo = server.Demo(workbook_path=path, log_dir=None)
    try:
        err = capsys.readouterr().err
    finally:
        demo.close()
    assert "context row left out of the semantic layer: ctx_columns: column T1.B_AMTX is not in the data" in err


def test_config_serves_the_page_settings_from_config_yaml_and_no_questions(client):
    cfg = server.load_config()
    body = client.get("/config").json()
    assert body["cutoff_seconds"] == cfg["stage_cutoff_seconds"] and body["model"] == cfg["model"]
    assert body["placeholder"] == cfg["page"]["placeholder"] and body["replay_speed"] == cfg["page"]["replay_speed"]
    assert [m["label"] for m in body["modes"]] == ["Data only", "Data + Context"]
    assert not any(q in str(body) for q in cfg["questions"])   # the page never suggests a question
