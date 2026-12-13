"""Step 0 speed test.

Sends one prompt of about 1,500 tokens to the local Ollama /api/chat with
streaming, temperature 0 and a fixed seed (all from config.yaml), then prints
the token counts and speeds exactly as Ollama reports them, and the model that
Ollama actually has loaded (/api/ps).

Usage (from live-demo\\):
    .venv\\Scripts\\python.exe tests\\speed_test.py            # one run
    .venv\\Scripts\\python.exe tests\\speed_test.py --runs 3 --cold   # step 0 check: cold run, then 2 warm
    .venv\\Scripts\\python.exe tests\\speed_test.py --model qwen3.5:4b
    .venv\\Scripts\\python.exe tests\\speed_test.py --host http://127.0.0.1:11435   # a second, test-only server
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[1]

# Calibrated against qwen3.5:4b: Ollama reports about 1,500 prompt tokens
# (PLAN.md step 0 asks for 1,500). The real count is always printed from Ollama.
NOTE_COUNT = 25


def load_config() -> dict:
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def require_loopback(url: str) -> str:
    """Refuse any Ollama address that is not on this laptop."""
    host = urlsplit(url).hostname or ""
    if host != "localhost":
        try:
            if not ipaddress.ip_address(host).is_loopback:
                raise ValueError
        except ValueError:
            raise SystemExit(f"refusing non-loopback Ollama host: {url!r} (use 127.0.0.1, ::1 or localhost)")
    return url


def local_client(base_url: str) -> httpx.Client:
    """HTTP client for the local Ollama only.

    trust_env=False makes httpx ignore HTTP_PROXY / HTTPS_PROXY / ALL_PROXY /
    NO_PROXY and similar variables, so an inherited proxy (SOCKS or HTTP) can
    neither break nor intercept a loopback call. Every localhost call in the
    app follows this rule.
    """
    return httpx.Client(base_url=require_loopback(base_url), trust_env=False,
                        timeout=httpx.Timeout(600.0))


def build_prompt() -> str:
    """A fixed, deterministic prompt of about 1,500 tokens.

    It is synthetic filler about a billing system (no demo answers in it), so
    the measurement reflects prompt size, not the demo data.
    """
    parts = [
        "You are reviewing the documentation of a regional billing system. "
        "Read the notes below and then write a short summary of what the system does.\n"
    ]
    regions = ["Central", "Western", "Eastern", "Northern", "Southern"]
    systems = ["order entry", "invoicing", "credit control", "bank reconciliation", "customer master"]
    for i in range(1, NOTE_COUNT + 1):
        r = regions[i % len(regions)]
        s = systems[i % len(systems)]
        parts.append(
            f"Note {i}: The {s} module in the {r} region runs a nightly batch that "
            f"copies records into the reporting area. Each record carries a document "
            f"number, a customer code, a document date and an amount in local currency. "
            f"Operators review exceptions every morning and close them within two days.\n"
        )
    parts.append("\nWrite the summary in at most five sentences.")
    return "".join(parts)


def ns_to_s(ns: int | None) -> float:
    return (ns or 0) / 1e9


def per_second(count: int | None, duration_ns: int | None) -> float | None:
    if not count or not duration_ns:
        return None
    return count / ns_to_s(duration_ns)


def uncached_tokens(final: dict) -> int | None:
    total = final.get("prompt_eval_count")
    cached = final.get("prompt_eval_cached_count")
    if total is None or cached is None:
        return None
    return total - cached


def fmt(x: float | None, unit: str = "") -> str:
    return "n/a" if x is None else f"{x:,.2f}{unit}"


def run_once(client: httpx.Client, cfg: dict, model: str, prompt: str, run_no: int) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],  # fresh conversation every run
        "stream": True,
        "options": cfg["options"],
        "keep_alive": cfg["keep_alive"],
    }
    if "think" in cfg:
        body["think"] = cfg["think"]

    t0 = time.perf_counter()
    first_token_at = None
    text = []
    final = None
    with client.stream("POST", "/api/chat", json=body) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line:
                continue
            chunk = json.loads(line)
            if "error" in chunk:
                raise RuntimeError(chunk["error"])
            piece = chunk.get("message", {}).get("content", "")
            if piece and first_token_at is None:
                first_token_at = time.perf_counter()
            text.append(piece)
            if chunk.get("done"):
                final = chunk
    wall = time.perf_counter() - t0
    if final is None:
        raise RuntimeError("stream ended without a done chunk")

    result = {
        "run": run_no,
        "model_in_reply": final.get("model"),
        "prompt_eval_count": final.get("prompt_eval_count"),
        "eval_count": final.get("eval_count"),
        "prompt_eval_cached_count": final.get("prompt_eval_cached_count"),
        "load_duration_s": ns_to_s(final.get("load_duration")),
        "prompt_eval_duration_s": ns_to_s(final.get("prompt_eval_duration")),
        "eval_duration_s": ns_to_s(final.get("eval_duration")),
        "total_duration_s": ns_to_s(final.get("total_duration")),
        # Only tokens Ollama actually evaluated count toward the speed; cached ones were not.
        # If either counter is missing, the processed count and the speed are unknown, not guessed.
        "uncached_prompt_tokens": uncached_tokens(final),
        "prompt_tps": per_second(uncached_tokens(final), final.get("prompt_eval_duration")),
        "gen_tps": per_second(final.get("eval_count"), final.get("eval_duration")),
        "wall_s": wall,
        "time_to_first_token_s": None if first_token_at is None else first_token_at - t0,
        "done_reason": final.get("done_reason"),
        "answer_preview": "".join(text).strip().replace("\n", " ")[:160],
        "raw_final_fields": {k: v for k, v in final.items() if k != "message"},
    }
    return result


def print_result(r: dict) -> None:
    cached = r["prompt_eval_cached_count"]
    print(f"--- run {r['run']} ---")
    print(f"model (reply)            : {r['model_in_reply']}")
    print(f"input tokens             : {r['prompt_eval_count']}   (prompt_eval_count)")
    print(f"output tokens            : {r['eval_count']}   (eval_count)")
    print(f"cached prompt tokens     : {'not reported by this Ollama' if cached is None else cached}   (prompt_eval_cached_count)")
    print(f"uncached prompt tokens   : {'n/a' if r['uncached_prompt_tokens'] is None else r['uncached_prompt_tokens']}   (prompt_eval_count - prompt_eval_cached_count)")
    print(f"prompt eval speed        : {fmt(r['prompt_tps'], ' tok/s')}   (uncached prompt tokens / prompt_eval_duration)")
    print(f"generation speed         : {fmt(r['gen_tps'], ' tok/s')}   (eval_count / eval_duration)")
    print(f"load / prompt / gen time : {r['load_duration_s']:.2f} s / {r['prompt_eval_duration_s']:.2f} s / {r['eval_duration_s']:.2f} s")
    print(f"total_duration           : {r['total_duration_s']:.2f} s   wall clock {r['wall_s']:.2f} s   first token {fmt(r['time_to_first_token_s'], ' s')}")
    print(f"done_reason              : {r['done_reason']}")
    print(f"answer (first 160 chars) : {r['answer_preview']}")
    print(f"raw final chunk          : {json.dumps(r['raw_final_fields'])}")


def print_loaded(client: httpx.Client) -> None:
    ps = client.get("/api/ps").json()
    print("--- /api/ps (models Ollama has loaded) ---")
    for m in ps.get("models", []):
        size_gb = m.get("size", 0) / 1e9
        vram_gb = m.get("size_vram", 0) / 1e9
        details = m.get("details", {})
        print(
            f"name={m.get('name')} digest={m.get('digest')} size={size_gb:.2f} GB "
            f"size_vram={vram_gb:.2f} GB params={details.get('parameter_size')} "
            f"quant={details.get('quantization_level')} context={m.get('context_length')} "
            f"expires_at={m.get('expires_at')}"
        )
    if not ps.get("models"):
        print("(no model loaded)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--model", help="override the model in config.yaml")
    ap.add_argument("--host", help="override ollama_host in config.yaml; loopback only, e.g. http://127.0.0.1:11435")
    ap.add_argument("--cold", action="store_true", help="unload the model first, so run 1 is a cold start")
    args = ap.parse_args()

    cfg = load_config()
    if args.host:
        cfg["ollama_host"] = args.host
    model = args.model or cfg["model"]
    prompt = build_prompt()

    with local_client(cfg["ollama_host"]) as client:
        version = client.get("/api/version").json().get("version")
        if args.cold:
            client.post("/api/generate", json={"model": model, "keep_alive": 0}).raise_for_status()
        print(f"Ollama {version} at {cfg['ollama_host']}  model={model}  options={cfg['options']}  "
              f"keep_alive={cfg['keep_alive']}  think={cfg.get('think')}  cold_start={args.cold}")
        print(f"prompt length: {len(prompt)} characters, {NOTE_COUNT} notes")
        results = []
        for i in range(1, args.runs + 1):
            r = run_once(client, cfg, model, prompt, i)
            print_result(r)
            results.append(r)
        print_loaded(client)

    gens = [r["gen_tps"] for r in results if r["gen_tps"]]
    if gens:
        print(f"--- summary --- generation tok/s per run: {', '.join(f'{g:.2f}' for g in gens)}   "
              f"min {min(gens):.2f}")


if __name__ == "__main__":
    main()
