"""Step 5: every run that reaches an answer is saved by the server, sealed with SHA-256, and can
be replayed without Ollama."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import app.server as server  # noqa: E402
from app import replay  # noqa: E402
from fake_ollama import Scripted, text_reply, tool_reply  # noqa: E402
from test_server import parse_sse  # noqa: E402

SQL = "SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT >= DATE '2026-07-01' AND DOC_DT < DATE '2026-10-01'"
Q = "What was our revenue last quarter?"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    logs = tmp_path / "runs"
    monkeypatch.setattr(server.STATE, "replay_dir", tmp_path / "replay")
    server.STATE.demo_factory = lambda: server.Demo(log_dir=logs)
    with TestClient(server.app) as c:
        yield c
    server.STATE.demo_factory = None


def use(fake):
    server.STATE.demo.client_factory = fake.factory()


def ask(client, mode="context", question=Q):
    r = client.post("/ask", json={"question": question, "mode": mode})
    return parse_sse(r.text)


def saved_files():
    d = Path(server.STATE.replay_dir)
    return sorted(d.glob("*.json")) if d.exists() else []


def test_a_run_with_an_answer_is_saved_exactly_as_streamed(client):
    use(Scripted([tool_reply(SQL, prompt=900, output=30), text_reply("SAR 10.0M in invoices", prompt=200, output=9)]))
    streamed = ask(client)
    (path,) = saved_files()
    rec = json.loads(path.read_text(encoding="utf-8"))
    assert [e["ev"] for e in rec["events"]] == streamed            # the same events, nothing added or changed
    ats = [e["at"] for e in rec["events"]]
    assert ats == sorted(ats) and ats[0] >= 0                       # real timing, in order
    assert rec["question"] == Q and rec["mode"] == "context" and rec["model"] == server.STATE.demo.cfg["model"]
    assert rec["summary"]["answer"] == "SAR 10.0M in invoices" and rec["summary"]["total"] == 1139
    assert rec["config_sha256"] == replay.config_sha256(server.STATE.demo.cfg)
    assert rec["workbook_sha256"] == replay.sha256_file(server.STATE.demo.workbook_path)
    assert rec["prompt_sha256"] == server.STATE.demo.prompt_sha256("context")
    assert rec["run_log"] and rec["run_log_sha256"] == replay.sha256_file(
        Path(streamed[-1]["log"]))                                  # ties the record to the raw Ollama log
    assert rec["seal_sha256"] == replay.seal(rec)


@pytest.mark.parametrize("script", [
    [httpx.ConnectError("refused")],                                # Ollama down
    [text_reply("", prompt=100, output=0)],                          # an empty answer
])
def test_runs_without_an_answer_are_not_saved(client, script):
    use(Scripted(script))
    ask(client)
    assert saved_files() == []


def test_index_lists_current_runs_newest_first_and_load_verifies(client):
    for mode in ("lost", "context"):
        use(Scripted([text_reply(f"answer for {mode}")]))
        ask(client, mode)
    runs = client.get("/recorded").json()["runs"]
    assert [r["mode"] for r in runs] == ["context", "lost"]
    assert all(r["ok"] and r["current"] and r["question"] == Q for r in runs)
    rec = client.get(f"/recorded/{runs[0]['id']}").json()
    assert rec["events"][-1]["ev"]["type"] == "done" and rec["summary"]["answer"] == "answer for context"


def test_a_changed_record_is_refused(client):
    use(Scripted([text_reply("SAR 9.2M")]))
    ask(client)
    (path,) = saved_files()
    rec = json.loads(path.read_text(encoding="utf-8"))
    rec["events"][-1]["ev"]["answer"] = "SAR 1.0M"                 # someone edits the answer
    path.write_text(json.dumps(rec), encoding="utf-8")
    r = client.get(f"/recorded/{path.name}")
    assert r.status_code == 409 and "seal does not match" in r.json()["error"]
    (item,) = client.get("/recorded").json()["runs"]
    assert item["ok"] is False and "seal" in item["reason"]


def test_runs_from_another_setup_are_not_current(client, monkeypatch):
    use(Scripted([text_reply("an answer")]))
    ask(client, "lost")
    monkeypatch.setitem(server.STATE.demo.cfg, "options", {**server.STATE.demo.cfg["options"], "seed": 7})
    (item,) = client.get("/recorded").json()["runs"]
    assert item["ok"] is True and item["current"] is False


def test_replay_needs_no_ollama(client):
    use(Scripted([text_reply("an answer")]))
    ask(client)

    def down(request):
        raise httpx.ConnectError("Ollama is stopped")
    server.STATE.demo.client_factory = lambda: httpx.Client(transport=httpx.MockTransport(down),
                                                            base_url="http://127.0.0.1:11434")
    assert client.get("/health").status_code == 503                # Ollama really is unreachable
    (item,) = client.get("/recorded").json()["runs"]
    rec = client.get(f"/recorded/{item['id']}")
    assert rec.status_code == 200 and rec.json()["summary"]["answer"] == "an answer"
    page = client.get("/")
    assert page.status_code == 200                                  # the page itself is served too


@pytest.mark.parametrize("name", ["..%2F..%2Fconfig.yaml", "x.json", "20261213-120000-000-both.json", "20261213-120000-lost.json"])
def test_only_record_names_can_be_read(client, name):
    assert client.get(f"/recorded/{name}").status_code in (404, 409)


def test_missing_record_is_404(client):
    assert client.get("/recorded/20261213-120000-000-lost.json").status_code == 404


def test_cli_overrides_must_stay_on_loopback():
    with pytest.raises(ValueError):
        server.require_loopback("http://192.168.1.5:11434")

def test_replay_only_mode_refuses_live_questions_and_never_calls_ollama(client, monkeypatch):
    """run_demo starts the app with --replay-only when cloud-off cannot be proven (step 5 audit)."""
    monkeypatch.setattr(server.STATE, "replay_only", "cloud-off not proven")

    def no_ollama(*a, **k):
        raise AssertionError("replay-only mode must not contact Ollama")
    monkeypatch.setattr(server.STATE.demo, "client_factory", no_ollama)
    r = client.post("/ask", json={"question": "What was our revenue last quarter?", "mode": "context"})
    assert r.status_code == 503 and '"code": "replay_only"' in r.text
    h = client.get("/health")
    assert h.status_code == 503 and h.json()["replay_only"] is True and "Replay only" in h.json()["message"]
    assert client.get("/recorded").status_code == 200


def test_recorded_index_reports_replay_coverage_per_preset_and_mode(client):
    """PAGE READY in run_demo and the header need one current recording per preset per mode."""
    body = client.get("/recorded").json()
    presets = server.preset_questions()
    assert presets and len(presets) == 3
    cov = body["coverage"]
    assert cov == {"expected": 6, "ready": 0, "invalid": [], "error": "", "ids": [], "pinned": 0,
                   "missing": [{"question": q, "mode": m} for q in presets for m in ("lost", "context")]}


def test_rehearsal_questions_come_from_config_and_the_header_shows_replay_state():
    import yaml
    cfg = yaml.safe_load((Path(server.ROOT) / "config.yaml").read_text(encoding="utf-8"))
    assert server.preset_questions() == cfg["questions"]
    js = (Path(server.ROOT) / "web" / "app.js").read_text(encoding="utf-8")
    assert "replayNote" in js and "Replay not ready" in js


def test_question_matching_ignores_only_trivial_typing_differences():
    """Tarek types the question: the same cases the page check runs in the browser."""
    from app.replay import normalize_question as n
    cases = json.loads((Path(server.ROOT) / "tests" / "question_match_cases.json").read_text(encoding="utf-8"))
    for g in (cases, cases["apostrophes"]):
        for q in g["match"]:
            assert n(q) == n(g["recorded"]), q
        for q in g["no_match"]:
            assert n(q) != n(g["recorded"]), q


def _take(i, q, mode, pinned_ok=True, complete=True):
    return {"id": f"{i}-{mode}", "ok": True, "current": True, "complete": complete, "question": q, "mode": mode}


def test_a_pinned_take_is_played_and_newer_runs_never_replace_it():
    """Astra review A2: a newer run is history; the pinned take stays what R plays."""
    runs = [_take("3new", Q, "lost"), _take("2pinned", Q, "lost"), _take("1old", Q, "lost")]   # newest first
    replay.select(runs, ["2pinned-lost"])
    assert [r["id"] for r in runs if r["selected"]] == ["2pinned-lost"]
    replay.select(runs, [])
    assert [r["id"] for r in runs if r["selected"]] == ["3new-lost"]        # no pin: newest complete


def test_an_incomplete_take_is_never_selected_even_when_pinned():
    """Astra review A2/A11: a reply cut at the output or step limit can never replace the verified take."""
    runs = [_take("3cut", Q, "context", complete=False), _take("2good", Q, "context")]
    replay.select(runs, ["3cut-context"])
    assert [r["id"] for r in runs if r["selected"]] == ["2good-context"]
    assert replay.is_complete({"stop_reason": "answer", "answer": "x"})
    assert not replay.is_complete({"stop_reason": "output_limit", "answer": "x"})
    assert not replay.is_complete({"stop_reason": "answer", "answer": " "})


def test_the_six_shipped_takes_are_pinned_and_complete():
    """Astra review A2: the verified six are pinned, one per question and mode, all ended with an answer."""
    store = replay.ReplayStore(ROOT / "replay")
    pins = store.pinned()
    assert len(pins) == 6 and len(set(pins)) == 6
    for name in pins:
        rec = store.load(name)
        assert rec["events"][-1]["ev"]["stop_reason"] == "answer", name
    assert {(replay.normalize_question(store.load(n)["question"]), store.load(n)["mode"]) for n in pins} == \
        {(replay.normalize_question(q), m) for q in server.preset_questions() for m in ("lost", "context")}


def test_coverage_counts_a_recording_whose_question_differs_only_trivially(client, monkeypatch):
    qs = ["What's our revenue last quarter?", "How much cash did we collect last quarter?", "Credit notes?"]
    monkeypatch.setitem(server.STATE.demo.cfg, "questions", qs)
    runs = [{"id": "a", "ok": True, "current": True, "complete": True, "question": "  what\u2019s our revenue last quarter ", "mode": "lost"},
            {"id": "b", "ok": True, "current": True, "complete": True, "question": "What is our revenue last quarter?", "mode": "context"}]
    monkeypatch.setattr(server.replay.ReplayStore, "index", lambda self, **k: runs)
    cov = client.get("/recorded").json()["coverage"]
    assert cov["ready"] == 1 and {"question": qs[0], "mode": "context"} in cov["missing"] and cov["error"] == ""


# ---------------------------------------------------------------- Codex re-audit 2 (13 Dec 2026)

@pytest.mark.parametrize("questions,why", [
    (["What was our revenue last quarter?"] * 3, "repeat"),
    (["What was our revenue last quarter?", "what was our revenue last quarter", "How much cash did we collect last quarter?"], "repeat"),
    (["What was our revenue last quarter?"], "exactly 3"),
    (["A?", "B?", "C?", "D?"], "exactly 3"),
    (["A?", "", "C?"], "non-empty"),
    ("What was our revenue last quarter?", "list"),
    (None, "list"),
])
def test_invalid_rehearsal_questions_refuse_replay_readiness(client, monkeypatch, questions, why):
    """Duplicate or missing questions must never count the same two recordings as 6 of 6."""
    monkeypatch.setitem(server.STATE.demo.cfg, "questions", questions)
    one = ["What was our revenue last quarter?"]
    runs = [{"id": f"r{m}", "ok": True, "current": True, "complete": True, "question": one[0], "mode": m} for m in ("lost", "context")]
    monkeypatch.setattr(server.replay.ReplayStore, "index", lambda self, **k: runs)
    cov = client.get("/recorded").json()["coverage"]
    assert cov["ready"] == 0 and cov["expected"] == 6 and why in cov["error"], cov


def test_valid_rehearsal_questions_count_distinct_pairs(client, monkeypatch):
    qs = ["What was our revenue last quarter?", "How much cash did we collect last quarter?",
          "How much did credit notes reduce revenue last quarter?"]
    monkeypatch.setitem(server.STATE.demo.cfg, "questions", qs)
    runs = [{"id": f"r{i}{m}", "ok": True, "current": True, "complete": True, "question": q, "mode": m}
            for i, q in enumerate(qs) for m in ("lost", "context")]
    runs += [dict(runs[0], id="dup")]          # a second recording of a pair counts once
    monkeypatch.setattr(server.replay.ReplayStore, "index", lambda self, **k: runs)
    cov = client.get("/recorded").json()["coverage"]
    assert (cov["ready"], cov["expected"], cov["error"]) == (6, 6, "")


@pytest.mark.parametrize("content", ["[]", "null", "42", '"text"', '{"format": 1}', "{not json", ""])
def test_a_malformed_recording_is_skipped_and_the_rest_still_index(tmp_path, content):
    store = replay.ReplayStore(tmp_path)
    src = [ROOT / "replay" / n for n in replay.ReplayStore(ROOT / "replay").pinned()]   # newer runs are history
    assert len(src) == 6
    for f in src:
        (tmp_path / f.name).write_bytes(f.read_bytes())
    bad = tmp_path / "20261213-235959-000-lost.json"
    bad.write_text(content, encoding="utf-8")
    runs = store.index(model="m", cfg={}, workbook_sha256="", prompts={})
    assert sum(1 for r in runs if r["ok"]) == 6
    broken = [r for r in runs if not r["ok"]]
    assert [r["id"] for r in broken] == [bad.name] and broken[0]["reason"]


def test_coverage_names_a_malformed_recording_and_counts_it_missing(client, monkeypatch, capsys):
    qs = server.preset_questions()
    runs = [{"id": f"r{i}{m}", "ok": True, "current": True, "complete": True, "question": q, "mode": m}
            for i, q in enumerate(qs) for m in ("lost", "context")][1:]
    runs.append({"id": "20261213-235959-000-lost.json", "ok": False, "reason": "ValueError: not a recorded run"})
    monkeypatch.setattr(server.replay.ReplayStore, "index", lambda self, **k: runs)
    cov = client.get("/recorded").json()["coverage"]
    assert cov["ready"] == 5 and cov["invalid"] == [{"id": "20261213-235959-000-lost.json",
                                                     "reason": "ValueError: not a recorded run"}]
    assert "recorded run skipped: 20261213-235959-000-lost.json" in capsys.readouterr().out


def test_a_recording_made_before_r1_gets_its_query_facts_from_its_own_sql(client):
    """Recordings sealed before review item R1 have no tables/periods: the server derives them from the recorded SQL
    with the live parser when serving, and the sealed file stays byte for byte the same."""
    use(Scripted([tool_reply(SQL, prompt=900, output=30), text_reply("SAR 10.0M in invoices", prompt=200, output=9)]))
    ask(client)
    (path,) = saved_files()
    rec = json.loads(path.read_text(encoding="utf-8"))
    for item in rec["events"]:
        if item["ev"]["type"] == "step":
            for k in ("tables", "periods", "periods_complete"):
                item["ev"].pop(k)
    rec["seal_sha256"] = replay.seal(rec)                        # sealed as an older run would have been
    path.write_text(json.dumps(rec), encoding="utf-8")
    before = path.read_bytes()
    served = client.get(f"/recorded/{path.name}").json()
    (step,) = [i["ev"] for i in served["events"] if i["ev"]["type"] == "step"]
    assert step["tables"] == ["INV_HDR"] and step["periods"] == ["DOC_DT from 2026-07-01, before 2026-10-01"]
    assert step["periods_complete"] is True
    assert path.read_bytes() == before
