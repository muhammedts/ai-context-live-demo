"""Step 2: the prompts, the question loop and token totals, with a scripted stand-in for Ollama."""
from __future__ import annotations

import copy
import json
import re
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app import prompts  # noqa: E402
from app.prompts import RUN_SQL_TOOL, SYSTEM_TEMPLATE, long_date  # noqa: E402
from app.server import FINAL_STEP_NOTE, CancelToken, Demo, ollama_client, require_loopback  # noqa: E402
from fake_ollama import SlowServer, Scripted, final, text_reply, tool_reply  # noqa: E402

QUESTION = "What was our revenue last quarter?"
SQL = "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-10-01'"


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    d = Demo(log_dir=tmp_path_factory.mktemp("runs")).start()
    yield d
    d.close()


def run(demo, fake, mode="context", question=QUESTION, cancel=None):
    demo.client_factory = fake.factory()
    return list(demo.ask(question, mode, cancel))


def of(events, kind):
    return [e for e in events if e["type"] == kind]


# ---------------------------------------------------- the two prompts

def test_context_prompt_is_the_lost_prompt_with_the_semantic_layer_in_place_of_the_raw_schema(demo):
    # The fairness rule since 13 December 2026 (Tarek): mode 1 gets the raw schema with sample rows,
    # mode 2 gets the semantic layer built from the ctx_ sheets in its place. Nothing else differs.
    lost, context = demo.system_prompt("lost"), demo.system_prompt("context")
    assert lost.count(demo.wb.schema_text) == 1
    assert context == lost.replace(demo.wb.schema_text, demo.wb.semantic_text)
    assert demo.wb.semantic_text not in lost and demo.wb.schema_text not in context
    assert "SAMPLE ROWS" in lost and "SAMPLE ROWS" not in context


def test_shared_prompt_and_tool_name_no_figure_measure_or_period():
    text = (SYSTEM_TEMPLATE + json.dumps(RUN_SQL_TOOL)).lower()
    for word in ["revenue", "invoice", "credit", "net", "sales", "minus", "subtract", "quarter", "q3",
                 "july", "september", "9.2", "9,2", "million", "sar", "riyal", "inv_hdr", "cn_hdr", "rcpt",
                 "wrong", "vague", "guess", "unsure"]:
        assert not re.search(rf"\b{re.escape(word)}\b", text), word
    # The only number in the instructions: "200 rows" (dates are written as YYYY-MM-DD).
    assert sorted(set(re.findall(r"\d+", text))) == ["200"]
    # The tool's SQL tips use placeholder names only, never a workbook table or column.
    for name in ["amt_lc", "doc_dt", "cust_id", "sts", "inv_no", "seg", "segment"]:
        assert not re.search(rf"\b{name}\b", text), name


def test_both_prompts_get_the_demo_date():
    assert long_date("2026-10-15") == "Thursday 15 October 2026"
    p = prompts.system_prompt("lost", "S", "2026-10-15", "C")
    assert "Today is Thursday 15 October 2026 (2026-10-15)." in p
    assert prompts.system_prompt("context", "S", "2026-10-15", "C") == p.replace("\nS\n", "\nC\n")
    with pytest.raises(ValueError):
        prompts.system_prompt("other", "S", "2026-10-15", "C")


# ---------------------------------------------------- the two raw requests differ only by the data block

def test_raw_requests_differ_only_by_the_data_block(demo):
    script = [tool_reply(SQL), text_reply("SAR 9.2M")]
    fake_lost, fake_ctx = Scripted(script), Scripted(script)
    run(demo, fake_lost, "lost")
    run(demo, fake_ctx, "context")
    assert len(fake_lost.requests) == len(fake_ctx.requests) == 2
    for a, b in zip(fake_lost.requests, fake_ctx.requests):
        a2, b2 = copy.deepcopy(a), copy.deepcopy(b)
        sys_a, sys_b = a2["messages"][0].pop("content"), b2["messages"][0].pop("content")
        assert sys_b == sys_a.replace(demo.wb.schema_text, demo.wb.semantic_text)
        assert a2 == b2  # model, options (temperature, seed, num_predict, num_ctx), think, keep_alive, tools, rest of messages
    first = fake_lost.requests[0]
    assert first["model"] == demo.cfg["model"] and first["options"] == demo.cfg["options"]
    assert first["tools"] == [RUN_SQL_TOOL] and first["stream"] is True and first["think"] is False


def test_every_run_starts_a_fresh_conversation(demo):
    fake = Scripted([tool_reply(SQL), text_reply("first answer"), tool_reply(SQL), text_reply("second answer")])
    run(demo, fake, "context")
    run(demo, fake, "context", question="Second question?")
    starts = [r for r in fake.requests if len(r["messages"]) == 2]
    assert len(starts) == 2
    assert [m["role"] for m in starts[1]["messages"]] == ["system", "user"]
    assert starts[1]["messages"][1]["content"] == "Second question?"
    assert "first answer" not in json.dumps(fake.requests[2])


# ---------------------------------------------------- the loop

def test_tool_result_goes_back_to_the_model_and_answer_streams(demo):
    fake = Scripted([tool_reply(SQL), text_reply("SAR 10.0M of invoices")])
    events = run(demo, fake)
    assert [e["type"] for e in events][:2] == ["start", "tokens"]
    step = of(events, "step")[0]
    assert step["ok"] and step["sql"] == SQL and step["result"].endswith("10000000")
    assert step["summary"].startswith("Sum of AMT_LC from INV_HDR, filtered on DOC_DT")
    tool_msg = fake.requests[1]["messages"][-1]
    assert tool_msg == {"role": "tool", "tool_name": "run_sql", "content": "sum(AMT_LC)\n10000000"}
    assert "".join(e["text"] for e in of(events, "text")) == "SAR 10.0M of invoices"
    done = events[-1]
    assert done["type"] == "done" and done["answer"] == "SAR 10.0M of invoices" and done["steps"] == 2


def test_token_totals_are_the_sums_of_the_raw_ollama_fields(demo):
    fake = Scripted([tool_reply(SQL, prompt=1000, output=40, cached=0),
                     tool_reply(SQL, prompt=300, output=35, cached=1020),
                     text_reply("done", prompt=150, output=22, cached=1360)])
    events = run(demo, fake)
    done = events[-1]
    assert (done["input"], done["output"], done["cached"], done["steps"]) == (1450, 97, 2380, 3)
    assert done["total"] == 1547
    # The same totals, recomputed from the raw reply lines in the run log.
    lines = [json.loads(x) for x in Path(done["log"]).read_text(encoding="utf-8").splitlines()]
    finals = [json.loads(x["raw"]) for x in lines if x["kind"] == "reply" and json.loads(x["raw"]).get("done")]
    assert sum(f["prompt_eval_count"] for f in finals) == done["input"]
    assert sum(f["eval_count"] for f in finals) == done["output"]
    assert sum(f["prompt_eval_cached_count"] for f in finals) == done["cached"]
    assert [x["kind"] for x in lines].count("request") == 3
    tokens = of(events, "tokens")
    assert [t["input"] for t in tokens] == [1000, 1300, 1450]  # the counter climbs after each step


def test_cached_is_unknown_when_ollama_does_not_report_it(demo):
    events = run(demo, Scripted([text_reply("x", prompt=10, output=2)]))
    assert events[-1]["cached"] is None and events[-1]["input"] == 10


def test_step_limit_6_ends_with_an_answer(demo):
    fake = Scripted([tool_reply(SQL)] * 5 + [text_reply("final answer from the results")])
    events = run(demo, fake)
    assert len(fake.requests) == 6
    assert all("tools" in r for r in fake.requests[:5]) and "tools" not in fake.requests[5]
    assert fake.requests[5]["messages"][-1] == {"role": "user", "content": FINAL_STEP_NOTE}
    assert events[-1]["steps"] == 6 and events[-1]["stop_reason"] == "answer"
    assert events[-1]["answer"] == "final answer from the results"


def test_step_limit_is_never_exceeded(demo):
    fake = Scripted([tool_reply(SQL)])  # the model keeps calling the tool, even without tools on the last step
    events = run(demo, fake)
    assert len(fake.requests) == 6 and events[-1]["steps"] == 6 and events[-1]["stop_reason"] == "step_limit"


def test_a_reply_cut_at_the_output_limit_has_its_own_stop_reason(demo):
    cut = text_reply("Revenue last quarter was", output=400)
    cut[-1]["done_reason"] = "length"   # Ollama: the reply reached num_predict
    events = run(demo, Scripted([tool_reply(SQL), cut]))
    assert events[-1]["stop_reason"] == "output_limit" and events[-1]["answer"] == "Revenue last quarter was"


def test_a_complete_reply_stops_with_answer(demo):
    events = run(demo, Scripted([tool_reply(SQL), text_reply("done")]))
    assert events[-1]["stop_reason"] == "answer"


def test_refused_sql_goes_back_to_the_model(demo):
    fake = Scripted([tool_reply("DROP TABLE INV_HDR"), text_reply("ok")])
    events = run(demo, fake)
    step = of(events, "step")[0]
    assert not step["ok"] and "only SELECT" in step["error"]
    assert fake.requests[1]["messages"][-1]["content"].startswith("Query refused: ")


@pytest.mark.parametrize("arguments", [{"sql": SQL}, {"query": 42}, "not json at all", None])
def test_invalid_tool_call_gives_a_clear_step_and_the_run_goes_on(demo, arguments):
    reply = tool_reply(SQL, arguments=arguments if arguments is not None else {})
    if arguments is None:
        reply[0]["message"]["tool_calls"][0]["function"]["name"] = "drop_everything"
    fake = Scripted([reply, text_reply("answer")])
    events = run(demo, fake)
    step = of(events, "step")[0]
    assert not step["ok"] and step["error"].startswith("invalid tool call")
    assert fake.requests[1]["messages"][-1]["content"].startswith("Tool error: invalid tool call")
    assert events[-1]["type"] == "done"


def test_tool_arguments_as_a_json_string_are_accepted(demo):
    fake = Scripted([tool_reply(SQL, arguments=json.dumps({"query": SQL})), text_reply("answer")])
    assert of(run(demo, fake), "step")[0]["ok"]


# ---------------------------------------------------- error paths: one clear "error" event, never a hang

@pytest.mark.parametrize("reply, code, words", [
    (httpx.ConnectError("refused"), "ollama_down", "Ollama is not running at http://127.0.0.1:11434"),
    (httpx.Response(404, json={"error": "model 'qwen3.5:4b' not found"}), "model_missing", "ollama pull qwen3.5:4b"),
    (httpx.Response(500, json={"error": "error parsing tool call: invalid character"}), "bad_tool_call", "tool call"),
    (httpx.ReadTimeout("slow"), "timeout", "did not answer within 120 seconds"),
    (httpx.Response(200, content=b"this is not json\n"), "ollama_error", "not valid JSON"),
    (httpx.Response(200, content=(json.dumps({"error": "failed to parse tool call"}) + "\n").encode()),
     "bad_tool_call", "tool call"),
    (httpx.Response(200, content=b'{"message": {"role": "assistant", "content": "cut"}, "done": false}\n'),
     "ollama_error", "ended before it was complete"),
])
def test_error_paths_end_with_one_clear_error_event(demo, reply, code, words):
    events = run(demo, Scripted([reply]))
    assert events[-1]["type"] == "error" and events[-1]["code"] == code
    assert words in events[-1]["message"]
    assert of(events, "done") == []


def test_cancel_during_streaming_closes_the_ollama_connection(demo):
    with SlowServer(interval=0.2) as srv:
        demo.client_factory = srv.factory()
        cancel, events = CancelToken(), []

        def consume():
            for ev in demo.ask(QUESTION, "lost", cancel):
                events.append(ev)

        t = threading.Thread(target=consume)
        t.start()
        deadline = time.time() + 10
        while not of(events, "text") and time.time() < deadline:
            time.sleep(0.05)
        assert of(events, "text"), "no text arrived"
        t0 = time.time()
        cancel.set()
        t.join(5)
        assert not t.is_alive()
        assert events[-1]["type"] == "error" and events[-1]["code"] == "cancelled"
        assert srv.disconnected.wait(3), "Ollama connection was not closed"
        assert srv.disconnected_at - t0 < 3


def test_cancel_while_waiting_for_the_first_byte_closes_the_connection(demo):
    """Like a cancel during prompt evaluation: Ollama has sent nothing yet."""
    with SlowServer(silence=30) as srv:
        demo.client_factory = srv.factory()
        cancel, events = CancelToken(), []
        t = threading.Thread(target=lambda: events.extend(demo.ask(QUESTION, "context", cancel)))
        t.start()
        assert srv.connected.wait(10)
        time.sleep(0.5)
        t0 = time.time()
        cancel.set()
        t.join(5)
        assert not t.is_alive() and time.time() - t0 < 3
        assert events[-1]["type"] == "error" and events[-1]["code"] == "cancelled"
        assert srv.disconnected.wait(3)


def test_cancel_before_response_headers_closes_the_connection(demo):
    """Steps 2-3 audit: Ollama has not even sent its status line yet (e.g. loading the model)."""
    with SlowServer(header_delay=30) as srv:
        demo.client_factory = srv.factory()
        cancel, events = CancelToken(), []
        t = threading.Thread(target=lambda: events.extend(demo.ask(QUESTION, "context", cancel)))
        t.start()
        assert srv.connected.wait(10)
        time.sleep(0.5)
        t0 = time.time()
        cancel.set()
        t.join(5)
        assert not t.is_alive() and time.time() - t0 < 3, "the loop kept waiting for Ollama's headers"
        assert events[-1]["type"] == "error" and events[-1]["code"] == "cancelled"
        assert srv.disconnected.wait(3), "the Ollama connection stayed open"


def test_cancel_set_before_the_client_exists_still_cancels(demo):
    with SlowServer(header_delay=30) as srv:
        demo.client_factory = srv.factory()
        cancel = CancelToken()
        cancel.set()
        events = list(demo.ask(QUESTION, "lost", cancel))
        assert events[-1]["code"] == "cancelled" and srv.requests == 0


def test_query_started_comes_right_before_each_query(demo):
    events = run(demo, Scripted([tool_reply(SQL), tool_reply(SQL), text_reply("answer")]))
    kinds = [(e["type"], e.get("query_no")) for e in events if e["type"] in ("query_started", "step")]
    assert kinds == [("query_started", 1), ("step", 1), ("query_started", 2), ("step", 2)]
    for i, e in enumerate(events):
        if e["type"] == "query_started":
            assert events[i + 1]["type"] == "step" and events[i + 1]["step"] == e["step"]


# ---------------------------------------------------- localhost only

@pytest.mark.parametrize("url", ["http://10.0.0.5:11434", "https://ollama.com", "http://127.0.0.1.example.com:11434",
                                 "http://0.0.0.0:11434", "https://127.0.0.1:11434"])
def test_non_loopback_ollama_is_refused(url):
    with pytest.raises(ValueError):
        require_loopback(url)


def test_ollama_client_ignores_proxy_variables(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "socks5://10.9.9.9:1080")
    monkeypatch.setenv("ALL_PROXY", "socks5://10.9.9.9:1080")
    client = ollama_client({"ollama_host": "http://127.0.0.1:11434"})
    assert client._trust_env is False and str(client.base_url).startswith("http://127.0.0.1:11434")
    client.close()
