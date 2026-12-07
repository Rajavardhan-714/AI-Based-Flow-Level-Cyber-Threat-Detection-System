"""
Shared pytest fixtures for the project test suite (Phase 14 — CAP-01..CAP-04).

The capture store defaults to ``data/capture/capture.db``; without isolation every
suite that builds an app would write into the repository. The autouse fixture points
every test at its own ``tmp_path`` database instead.
"""

from __future__ import annotations

import pytest

from src.service.capture.config import CaptureConfig
from src.service.capture.store import CaptureStore


@pytest.fixture(autouse=True)
def _isolate_capture_env(monkeypatch, tmp_path):
    """Point every test's capture database at tmp_path so no suite writes data/capture/."""
    monkeypatch.setenv("CAPTURE_DB_PATH", str(tmp_path / "capture.db"))
    monkeypatch.setenv("CAPTURE_PRUNE_INTERVAL", "1")
    monkeypatch.setenv("CAPTURE_ENABLED", "1")
    monkeypatch.setenv("CAPTURE_SOURCE_BASELINE", "live")
    monkeypatch.delenv("CAPTURE_MODEL_ID", raising=False)


@pytest.fixture
def capture_store(_isolate_capture_env):
    """Build a CaptureStore against the isolated tmp_path database and close it after."""
    config = CaptureConfig.from_env()
    store = CaptureStore(config, "m1-test")
    yield store
    store.close()
