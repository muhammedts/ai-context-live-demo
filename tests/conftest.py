"""Shared test set-up: no test may write recorded runs into the real replay\\ folder."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True, scope="session")
def _replay_dir_in_temp(tmp_path_factory):
    import app.server as server
    server.STATE.replay_dir = tmp_path_factory.mktemp("replay")
    yield