"""app.warm sends each mode's exact first request (config.yaml's first question), one output token only."""
import json

import httpx

import app.warm as warm
from app.server import Demo, load_config


def test_warm_sends_each_modes_first_request_with_the_config_question(monkeypatch, tmp_path):
    cfg = load_config()
    monkeypatch.setattr(warm, "warm_state_path", lambda c: tmp_path / "warm-state.json")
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


def test_warmed_only_after_both_modes_for_this_model_ollama_and_prompts(monkeypatch, tmp_path):
    """Astra review A9: "Model loaded" is not "Warm-up complete"."""
    import time
    import app.server as server
    cfg = load_config()
    path = tmp_path / "warm-state.json"
    monkeypatch.setattr(warm, "warm_state_path", lambda c: path)
    monkeypatch.setattr(server, "warm_state_path", lambda c: path)
    monkeypatch.setattr(warm, "ollama_client", lambda c: httpx.Client(
        base_url="http://127.0.0.1:1", transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"done": True, "prompt_eval_count": 1, "message": {"content": ""}}))))
    demo = Demo(cfg=cfg, log_dir=None)
    try:
        assert not server.warmed(demo)                       # nothing warmed yet
        warm.warm(cfg)
        assert server.warmed(demo)
        state = json.loads(path.read_text(encoding="utf-8"))
        for change in ({"ollama_host": "http://127.0.0.1:9"}, {"model": "other"},
                       {"prompts": {"lost": "x", "context": state["prompts"]["context"]}}):
            path.write_text(json.dumps({**state, **change}), encoding="utf-8")
            assert not server.warmed(demo), change
        path.write_text(json.dumps({**state, "prompts": {"context": state["prompts"]["context"]}}), encoding="utf-8")
        assert not server.warmed(demo)                       # one mode only is not warm
        path.write_text(json.dumps({**state, "ollama_host": cfg["ollama_host"].replace("127.0.0.1", "localhost")}), encoding="utf-8")
        assert server.warmed(demo)                           # localhost and 127.0.0.1 are the same Ollama
        warm.ollama_client = lambda c: (_ for _ in ()).throw(httpx.ConnectError("down"))
        try:
            warm.warm(cfg)
        except httpx.ConnectError:
            pass
        assert not path.exists() and not server.warmed(demo)   # a failed warm-up leaves no "warmed" behind
    finally:
        demo.wb.con.close()


def test_each_ollama_address_has_its_own_warm_record():
    import app.server as server
    a = server.warm_state_path({"ollama_host": "http://127.0.0.1:11435"})
    assert a == server.warm_state_path({"ollama_host": "http://localhost:11435/"})
    assert a != server.warm_state_path({"ollama_host": "http://127.0.0.1:11434"})
