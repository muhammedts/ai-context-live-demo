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
