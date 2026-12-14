"""Step 5: warm the model before the talk (run_demo.bat calls this).

For each mode it sends Ollama the exact first request of a real run (the same system prompt,
question, tool, options and keep_alive), but asks for one output token only. That loads the model
into memory for keep_alive (2h) and lets Ollama cache the prompt, so the first question on stage is
as fast as a later one. It is not a run: nothing is shown, logged as a run or saved for replay, and
the answer is thrown away. The real runs that follow each start a fresh conversation as always.

Order: context first, then lost, so the prompt Ollama keeps cached is the one asked first on stage
(mode 1, "Data only", after slide 12).

    python -m app.warm [--ollama-host http://127.0.0.1:11434]
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from app.server import Demo, load_config, ollama_client, require_loopback, warm_state_path

def warm(cfg: dict, modes=("context", "lost")) -> list[tuple[str, float, int]]:
    """The question is config.yaml's first rehearsal question (the one asked first on stage)."""
    demo = Demo(cfg=cfg, log_dir=None)  # the SQL worker is not started: no query runs here
    out = []
    try:
        warm_state_path(cfg).unlink()    # a failed or partial warm-up must never leave "warmed" behind
    except OSError:
        pass
    try:
        with ollama_client(cfg) as client:
            for mode in modes:
                body = demo.request_body([{"role": "system", "content": demo.system_prompt(mode)},
                                          {"role": "user", "content": cfg["questions"][0]}], with_tools=True)
                body["stream"] = False
                body["options"] = {**body["options"], "num_predict": 1}
                t = time.perf_counter()
                r = client.post("/api/chat", json=body, timeout=600)
                r.raise_for_status()
                out.append((mode, time.perf_counter() - t, int(r.json().get("prompt_eval_count") or 0)))
        # The page header says "Model ready" only once this exists for this model, Ollama and both prompts
        # (Astra review A9: "loaded" and "warmed" are different things).
        state = {"model": cfg["model"], "ollama_host": cfg["ollama_host"], "question": cfg["questions"][0],
                 "prompts": {m: demo.prompt_sha256(m) for m in modes}, "at": time.time()}
        path = warm_state_path(cfg)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
    finally:
        demo.wb.con.close()
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ollama-host", help="loopback Ollama address (default: config.yaml ollama_host)")
    a = ap.parse_args(argv)
    cfg = load_config()
    if a.ollama_host:
        cfg["ollama_host"] = require_loopback(a.ollama_host)
    try:
        for mode, seconds, prompt_tokens in warm(cfg):
            print(f"warm {mode}: {seconds:.1f} s ({prompt_tokens} prompt tokens processed)", flush=True)
    except Exception as e:  # noqa: BLE001 - run_demo shows this and carries on
        print(f"warm-up failed: {e.__class__.__name__}: {e}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
