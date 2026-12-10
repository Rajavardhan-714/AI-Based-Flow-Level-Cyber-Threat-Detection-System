"""
Integration Tests for WebSocket /stream Push Mode, Heartbeats & Correlation IDs
(Phase 24 — STREAM-UI-01)
"""

from __future__ import annotations

from importlib import import_module

import pytest
from fastapi.testclient import TestClient

from src.service.app import create_app

service_app = import_module("src.service.app")


@pytest.fixture(scope="session")
def real_pipeline():
    from src.streaming.pipeline import StreamingInferencePipeline

    return StreamingInferencePipeline()


@pytest.fixture
def app_client(real_pipeline, tmp_path, monkeypatch):
    monkeypatch.setattr(
        service_app, "StreamingInferencePipeline", lambda **_: real_pipeline
    )
    monkeypatch.setenv("CAPTURE_DB_PATH", str(tmp_path / "capture.db"))
    with TestClient(create_app()) as client:
        yield client


def test_stream_push_emits_heartbeat_and_correlation_id(app_client):
    """STREAM-UI-01: /stream?mode=push emits periodic heartbeat frames with correlation_id."""
    with app_client.websocket_connect("/stream?mode=push&heartbeat_s=0.05") as ws:
        frame = ws.receive_json()
        assert frame["type"] == "heartbeat"
        assert frame["ts"].endswith("Z")
        assert isinstance(frame["correlation_id"], str) and len(frame["correlation_id"]) > 0


def test_predict_pushes_flow_batch_to_stream_subscribers(app_client):
    """STREAM-UI-01: POST /predict pushes scored flow_batch with X-Correlation-ID to /stream?mode=push."""
    with app_client.websocket_connect("/stream?mode=push&heartbeat_s=5.0") as ws:
        resp = app_client.post(
            "/predict",
            headers={"X-Correlation-ID": "corr-abc-123"},
            json={
                "flow_id": "push-flow-1",
                "src_ip": "10.0.0.1",
                "dst_ip": "10.0.0.2",
                "src_port": 12345,
                "dst_port": 443,
                "protocol": 6,
            },
        )
        assert resp.status_code == 200
        pushed = ws.receive_json()
        assert pushed["type"] == "flow_batch"
        assert pushed["correlation_id"] == "corr-abc-123"
        assert len(pushed["flows"]) == 1
        assert pushed["flows"][0]["flow_id"] == "push-flow-1"


def test_stream_push_ping_pong_preserves_correlation_id(app_client):
    """STREAM-UI-01: ping frame receives pong echoing the caller's correlation_id."""
    with app_client.websocket_connect("/stream?mode=push&heartbeat_s=5.0") as ws:
        ws.send_json({"type": "ping", "correlation_id": "ping-999"})
        pong = ws.receive_json()
        assert pong["type"] == "pong"
        assert pong["correlation_id"] == "ping-999"


def test_legacy_stream_standard_mode_unchanged(app_client):
    """Legacy /stream without mode=push returns a list of prediction dicts."""
    with app_client.websocket_connect("/stream") as ws:
        ws.send_json({"flow_id": "legacy-1", "src_ip": "10.0.0.1", "dst_ip": "10.0.0.2"})
        res = ws.receive_json()
        assert isinstance(res, list)
        assert res[0]["flow_id"] == "legacy-1"
