"""Step 5: recorded runs (the fallback when a live answer is too slow).

Every run that ends with a "done" event and a non-empty answer is saved by the server to
``replay\\`` as one JSON file. Nothing here is ever hand-written: the events are the exact server
events the page received, each with the second it was sent (``at``, counted from the start of
the run), so a replay plays them at the recorded speed.

A record also carries what it was made with, so the page never replays a run that came from a
different setup:

- ``model``, ``config_sha256`` (the config that shapes answers: model, options, step limit,
  demo date, think, keep_alive), ``workbook_sha256`` and ``prompt_sha256`` (the system prompt of
  that mode, which includes the schema and, in context mode, the ctx_ sheets);
- ``run_log`` and ``run_log_sha256``: the run log in ``runs\\`` with every request and raw Ollama
  reply of the same run, so the token counts can be checked against Ollama's own fields.

Tamper evidence: ``seal_sha256`` is the SHA-256 of the record's canonical JSON without the seal.
Any edit to the events, the answer or the metadata changes it, and the server refuses to serve a
record whose seal does not match. (Someone who edits a record and recomputes the hash on purpose
is not stopped by this; the run log hash and the run logs kept in ``audit\\`` let an auditor
cross-check.)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path

FORMAT = 1
ANSWER_SHAPING_KEYS = ("model", "options", "step_limit", "demo_date", "think", "keep_alive")


def canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


# The fields index() and the page read from a record, with their types.
REQUIRED = {"question": str, "mode": str, "model": str, "config_sha256": str, "workbook_sha256": str,
            "prompt_sha256": str, "saved_at": str, "summary": dict, "events": list}


def config_sha256(cfg: dict) -> str:
    return sha256_bytes(canonical({k: cfg.get(k) for k in ANSWER_SHAPING_KEYS}))


def normalize_question(q: str) -> str:
    """The same rule as the page (normQuestion in web\\app.js). The question is typed on stage, so
    only trivial typing differences are ignored: case, surrounding or repeated whitespace, trailing
    punctuation, straight or curly apostrophes. Any other difference in wording does not match."""
    q = re.sub(r"[\u2018\u2019\u02bc\u0060\u00b4]", "'", str(q or ""))
    q = re.sub(r"\s+", " ", q).strip()
    return re.sub(r"[\s?.!,;:\u061f\u2026]+$", "", q).lower()


def seal(record: dict) -> str:
    return sha256_bytes(canonical({k: v for k, v in record.items() if k != "seal_sha256"}))


def is_good(done: dict | None) -> bool:
    """A run is saved when it reached a final answer (the model's answer, right or wrong:
    what each mode answers is an observation, not a target)."""
    return bool(done) and done.get("type") == "done" and bool(str(done.get("answer") or "").strip())


class ReplayStore:
    def __init__(self, directory: str | Path):
        self.dir = Path(directory)

    def save(self, *, question: str, mode: str, model: str, cfg: dict, workbook_sha256: str,
             prompt_sha256: str, timed_events: list[tuple[float, dict]], run_log: str | None) -> Path:
        """Write one record. ``timed_events`` are (seconds since start, server event)."""
        self.dir.mkdir(parents=True, exist_ok=True)
        done = timed_events[-1][1]
        saved = dt.datetime.now().astimezone()
        record = {
            "format": FORMAT,
            "saved_at": saved.isoformat(timespec="seconds"),
            "question": question,
            "mode": mode,
            "model": model,
            "config_sha256": config_sha256(cfg),
            "workbook_sha256": workbook_sha256,
            "prompt_sha256": prompt_sha256,
            "run_log": Path(run_log).name if run_log else None,
            "run_log_sha256": sha256_file(run_log) if run_log and Path(run_log).exists() else None,
            "summary": {k: done.get(k) for k in ("answer", "stop_reason", "queries", "input", "output", "total",
                                                 "steps", "seconds")},
            "events": [{"at": round(at, 3), "ev": ev} for at, ev in timed_events],
        }
        record["seal_sha256"] = seal(record)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]  # milliseconds: names sort by time
        path = self.dir / f"{stamp}-{mode}.json"
        n = 1
        while path.exists():
            n += 1
            path = self.dir / f"{stamp}-{mode}-{n}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
        return path

    def load(self, name: str) -> dict:
        """Read and verify one record by file name. Raises ValueError when it is not intact."""
        if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9]{3}-(lost|context)(-[0-9]+)?\.json", name):
            raise ValueError("not a recorded-run file name")
        record = json.loads((self.dir / name).read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            raise ValueError(f"not a recorded run (the file holds a JSON {type(record).__name__})")
        if record.get("format") != FORMAT:
            raise ValueError("unknown record format")
        if record.get("seal_sha256") != seal(record):
            raise ValueError("the record's SHA-256 seal does not match: it was changed after the server saved it")
        missing = [k for k, t in REQUIRED.items() if not isinstance(record.get(k), t)]
        if missing or record.get("mode") not in ("lost", "context"):
            raise ValueError("incomplete record: " + (", ".join(missing) or "mode"))
        return record

    def index(self, *, model: str, cfg: dict, workbook_sha256: str, prompts: dict[str, str]) -> list[dict]:
        """Every intact record, newest first, with ``current`` true when it was made with this
        model, config, workbook and prompt. Broken records are listed with their reason."""
        out = []
        if not self.dir.exists():
            return out
        cfg_hash = config_sha256(cfg)
        for path in sorted(self.dir.glob("*.json"), reverse=True):
            item = {"id": path.name}
            try:
                r = self.load(path.name)
            except Exception as e:  # noqa: BLE001 - one bad file never breaks the index
                item.update(ok=False, reason=f"{e.__class__.__name__}: {e}"[:300])
                out.append(item)
                continue
            current = (r["model"] == model and r["config_sha256"] == cfg_hash
                       and r["workbook_sha256"] == workbook_sha256 and r["prompt_sha256"] == prompts.get(r["mode"]))
            item.update(ok=True, current=current, question=r["question"], mode=r["mode"], model=r["model"],
                        saved_at=r["saved_at"], summary=r["summary"])
            out.append(item)
        return out
