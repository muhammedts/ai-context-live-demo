"""Step 6: tests\\rehearsal.py builds its rows and summary from real run events, with a scripted Ollama."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import rehearsal  # noqa: E402
from app.server import Demo  # noqa: E402
from fake_ollama import Scripted, text_reply, tool_reply  # noqa: E402

Q = "What was our revenue last quarter?"
SQL = ("SELECT (SELECT SUM(AMT_LC) FROM INV_HDR WHERE DOC_DT BETWEEN DATE '2026-07-01' AND DATE '2026-09-30') - "
       "(SELECT SUM(AMT_LC) FROM CN_HDR WHERE DOC_DT BETWEEN DATE '2026-07-01' AND DATE '2026-09-30')")


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    d = Demo(log_dir=tmp_path_factory.mktemp("runs")).start()
    yield d
    d.close()


def test_a_run_becomes_a_row_with_cached_tokens_per_step(demo):
    demo.client_factory = Scripted([tool_reply(SQL, prompt=100, output=10, cached=60),
                                    text_reply("SAR 9.2M, from 1 July to 30 September 2026: invoices minus credit notes.",
                                               prompt=150, output=20, cached=110)]).factory()
    last, passed = rehearsal.run_one(demo, Q, "context")
    r = rehearsal.row(1, Q, "context", last, passed, rehearsal.cached_per_step(last["log"]))
    assert r["per_step"] == [60, 110] and r["cached"] == 170 and r["input"] == 250 and r["output"] == 30
    assert r["ended"] == "answer" and r["steps"] == 2 and r["queries"] == 1
    md = rehearsal.row_md(r)
    assert "| 60, 110 |" in md and "2 Data + Context" in md


@pytest.mark.parametrize("stop_reason", ["output_limit", "step_limit"])
def test_a_cut_answer_never_passes_even_with_the_right_figure(demo, stop_reason, monkeypatch):
    """Astra review A11: a pass needs stop_reason == "answer"."""
    done = {"type": "done", "answer": "Revenue was SAR 9,200,000.", "stop_reason": stop_reason}
    monkeypatch.setattr(demo, "ask", lambda q, m: iter([done]))
    monkeypatch.setitem(rehearsal.SCORERS, Q, lambda answer, queries: {"passed": True})
    assert rehearsal.run_one(demo, Q, "context") == (done, False)
    monkeypatch.setattr(demo, "ask", lambda q, m: iter([dict(done, stop_reason="answer")]))
    assert rehearsal.run_one(demo, Q, "context")[1] is True


def test_rehearsal_uses_the_ollama_run_demo_started(tmp_path, monkeypatch):
    """Astra review A9: not config.yaml's 11434 when the launcher chose another port."""
    import json
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs" / "run_demo-state.json").write_text(
        json.dumps({"app": {"ollama": "http://127.0.0.1:11435"}}), encoding="utf-8-sig")
    monkeypatch.setattr(rehearsal, "ROOT", tmp_path)
    up = {"ok": True}

    class Client:
        def __init__(self, **kw):
            assert kw.get("trust_env") is False
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def get(self, url):
            assert url == "http://127.0.0.1:11435/api/version"
            if not up["ok"]:
                raise rehearsal.httpx.ConnectError("down")
            return rehearsal.httpx.Response(200, request=rehearsal.httpx.Request("GET", url))
    monkeypatch.setattr(rehearsal.httpx, "Client", Client)
    assert rehearsal.launcher_ollama() == "http://127.0.0.1:11435"
    up["ok"] = False
    assert rehearsal.launcher_ollama() is None                       # not running any more
    up["ok"] = True
    (tmp_path / "runs" / "run_demo-state.json").write_text(json.dumps(
        {"app": {"ollama": "http://127.0.0.1:11435", "replay_only": "cloud-off not proven"}}), encoding="utf-8")
    assert rehearsal.launcher_ollama() is None                       # cloud-off not proven
    (tmp_path / "runs" / "run_demo-state.json").unlink()
    assert rehearsal.launcher_ollama() is None


def test_an_error_is_a_failed_row_not_left_out(demo):
    last = {"type": "error", "code": "ollama_down", "message": "Ollama is not running", "seconds": 0.1}
    r = rehearsal.row(2, Q, "lost", last, False, [])
    assert not r["passed"] and r["ended"] == "error: ollama_down" and "**fail**" in rehearsal.row_md(r)


def test_summary_gives_passes_median_worst_and_cutoff():
    rows = [{"question": Q, "mode": "lost", "passed": False, "total": t, "steps": s, "seconds": sec, "ended": e}
            for t, s, sec, e in [(8000, 2, 40.0, "answer"), (8100, 2, 130.0, "answer"), (7900, 6, 50.0, "step limit")]]
    md = rehearsal.summary_md(rows, 120)
    line = md.splitlines()[2]
    assert "| 0 of 3 | 8,000 | 8,100 | 2 | 6 | 50.0 | 130.0 | 1 | 1 |" in line
