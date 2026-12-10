"""
Integration Tests for Operator Auth & Collector Action Endpoints
(Phase 25 — AUTH-01, ACT-01)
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


def test_auth01_rejects_missing_and_invalid_tokens_and_audits_operator_id(
    app_client, monkeypatch
):
    """AUTH-01: Configured OPERATOR_API_TOKENS enforces 401 and records multi-user operator_id."""
    monkeypatch.setenv("OPERATOR_API_TOKENS", "tok-alice:alice,tok-bob:bob")

    assert (
        app_client.post(
            "/predict",
            json={"flow_id": "auth-flow-1", "src_ip": "10.0.0.1", "dst_ip": "10.0.0.2"},
        ).status_code
        == 200
    )

    assert app_client.get("/capture/stats").status_code == 401
    assert (
        app_client.get(
            "/capture/stats", headers={"Authorization": "Bearer wrong-token"}
        ).status_code
        == 401
    )

    r_alice = app_client.post(
        "/capture/labels",
        headers={"Authorization": "Bearer tok-alice"},
        json={"flow_ids": ["auth-flow-1"], "label_binary": 0, "label_multiclass": "Benign"},
    )
    assert r_alice.status_code == 200
    assert r_alice.json()["label"]["operator_id"] == "alice"
    assert app_client.app.state.capture_store.get_label("auth-flow-1")["operator_id"] == "alice"

    r_bob = app_client.post(
        "/capture/labels",
        headers={"Authorization": "Bearer tok-bob"},
        json={"flow_ids": ["auth-flow-1"], "label_binary": 1, "label_multiclass": "DoS_DDoS"},
    )
    assert r_bob.status_code == 200
    assert r_bob.json()["label"]["operator_id"] == "bob"
    assert app_client.app.state.capture_store.get_label("auth-flow-1")["operator_id"] == "bob"


def test_act01_collector_and_block_source_endpoints(app_client, monkeypatch):
    """ACT-01: Collector config, test, secret rotation, and block-source endpoints work end-to-end."""
    monkeypatch.setenv("OPERATOR_API_TOKENS", "tok-sec:secops")
    headers = {"Authorization": "Bearer tok-sec"}

    unconf = app_client.post("/actions/collector/test", headers=headers)
    assert unconf.status_code == 200
    assert unconf.json()["ok"] is False

    conf = app_client.post(
        "/actions/collector",
        headers=headers,
        json={"destination_url": "https://siem.example.local/ingest", "format": "cef"},
    )
    assert conf.status_code == 200
    assert conf.json()["configured"] is True
    assert conf.json()["updated_by"] == "secops"

    tested = app_client.post("/actions/collector/test", headers=headers)
    assert tested.status_code == 200
    assert tested.json()["ok"] is True

    rotated = app_client.post("/actions/collector/rotate-secret", headers=headers)
    assert rotated.status_code == 200
    assert rotated.json()["status"] == "rotated"
    assert rotated.json()["secret_preview"].startswith("****")

    blocked = app_client.post(
        "/actions/block-source",
        headers=headers,
        json={"src_ip": "192.168.1.50", "reason": "Confirmed DoS"},
    )
    assert blocked.status_code == 200
    assert blocked.json()["status"] == "blocked"
    assert blocked.json()["operator_id"] == "secops"

    bad_ip = app_client.post(
        "/actions/block-source",
        headers=headers,
        json={"src_ip": "not-an-ip"},
    )
    assert bad_ip.status_code == 422
