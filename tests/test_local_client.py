"""Checks for the localhost-only Ollama client used by tests/speed_test.py.

Run from live-demo\\:  .venv\\Scripts\\python.exe -m pytest tests\\test_local_client.py -q
"""
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import speed_test  # noqa: E402


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:11434", "http://localhost:11434", "http://[::1]:11434", "http://127.0.0.2:11434",
])
def test_loopback_hosts_are_accepted(url):
    assert speed_test.require_loopback(url) == url


@pytest.mark.parametrize("url", [
    "http://10.0.0.5:11434", "http://192.168.1.20:11434", "https://ollama.com",
    "http://127.0.0.1.example.com:11434", "http://0.0.0.0:11434", "http://:11434",
])
def test_non_loopback_hosts_are_refused(url):
    with pytest.raises(SystemExit):
        speed_test.require_loopback(url)


def test_inherited_socks_proxy_is_ignored(monkeypatch):
    for name in ("ALL_PROXY", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "http_proxy", "https_proxy"):
        monkeypatch.setenv(name, "socks5://127.0.0.1:1080")
    # Without trust_env=False this raises ImportError (socksio missing) or routes via the proxy.
    with speed_test.local_client("http://127.0.0.1:11434") as client:
        assert client._trust_env is False
        assert client._mounts == {}  # no proxy transports mounted


def test_missing_cache_counter_gives_unknown_prompt_speed():
    assert speed_test.uncached_tokens({"prompt_eval_count": 1515}) is None
    assert speed_test.uncached_tokens({"prompt_eval_count": 1515, "prompt_eval_cached_count": 1511}) == 4
    assert speed_test.per_second(speed_test.uncached_tokens({"prompt_eval_count": 1515}), 10**9) is None


def test_inherited_proxy_would_break_a_default_client(monkeypatch):
    """Shows the failure the audit found, so the test above is meaningful."""
    monkeypatch.setenv("ALL_PROXY", "socks5://127.0.0.1:1080")
    with pytest.raises(ImportError):
        httpx.Client(base_url="http://127.0.0.1:11434")
