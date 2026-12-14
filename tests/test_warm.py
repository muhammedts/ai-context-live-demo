"""app.warm sends each mode's exact first request (config.yaml's first question), one output token only."""
import json

import httpx

import app.warm as warm
from app.server import Demo, load_config


def test_warm_sends_each_modes_first_request_with_the_config_question(monkeypatch):
    cfg = load_config()
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"done": True, "prompt_eval_count": 1, "message": {"role": "assistant", "content": ""}})

    monkeypatch.setattr(warm, "ollama_client",
                        lambda c: httpx.Client(base_url="http://127.0.0.1:1", transport=httpx.MockTransport(handler)))
    out = warm.warm(cfg)
    assert [m for m, _, _ in out] == ["context", "lost"]
    demo = Demo(cfg=cfg, log_dir=None)
    try:
        for body, mode in zip(seen, ("context", "lost")):
            assert body["messages"] == [{"role": "system", "content": demo.system_prompt(mode)},
                                        {"role": "user", "content": cfg["questions"][0]}]
            assert body["options"]["num_predict"] == 1 and body["tools"]
    finally:
        demo.wb.con.close()
