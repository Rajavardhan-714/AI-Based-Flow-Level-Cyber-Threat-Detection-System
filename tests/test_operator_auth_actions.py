"""
Integration Tests for Operator Auth & Collector Action Endpoints
(Phase 25 — AUTH-01, ACT-01)
"""

from __future__ import annotations

from importlib import import_module

import httpx
import pytest
from fastapi.testclient import TestClient

from src.service import action_routes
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


def test_auth_malformed_json_tokens_raise_clear_error(monkeypatch):
    """Malformed OPERATOR_API_TOKENS must fail with a clear config error, not JSONDecodeError."""
    from src.service.auth import load_operator_tokens

    monkeypatch.setenv("OPERATOR_API_TOKENS", '{"tok": "ops"')
    with pytest.raises(RuntimeError, match="not valid JSON"):
        load_operator_tokens()


def test_act01_collector_and_block_source_endpoints(app_client, monkeypatch):
    """ACT-01: Collector config, test, secret rotation, and block-source endpoints work end-to-end."""
    monkeypatch.setenv("OPERATOR_API_TOKENS", "tok-sec:secops")
    headers = {"Authorization": "Bearer tok-sec"}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://siem.example.local/ingest"
        return httpx.Response(204)

    original_client = httpx.AsyncClient
    monkeypatch.setattr(
        action_routes.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(
            transport=httpx.MockTransport(handler), **kwargs
        ),
    )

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
    assert tested.json()["status"] == "reachable"
    assert tested.json()["status_code"] == 204

    rotated = app_client.post("/actions/collector/rotate-secret", headers=headers)
    assert rotated.status_code == 200
    assert rotated.json()["status"] == "rotated"
    assert rotated.json()["secret_preview"].startswith("****")

    blocked = app_client.post(
        "/actions/block-source",
        headers=headers,
        json={
            "src_ip": "192.168.1.50",
            "alert_id": "alert-42",
            "reason": "Confirmed DoS",
        },
    )
    assert blocked.status_code == 200
    assert blocked.json()["status"] == "blocked"
    assert blocked.json()["operator_id"] == "secops"
    assert blocked.json()["alert_id"] == "alert-42"
    assert app_client.app.state.action_registry.blocked_sources[-1]["alert_id"] == "alert-42"

    bad_ip = app_client.post(
        "/actions/block-source",
        headers=headers,
        json={"src_ip": "not-an-ip"},
    )
    assert bad_ip.status_code == 422


def test_act01_collector_test_reports_unreachable_destination(app_client, monkeypatch):
    """ACT-01: /actions/collector/test must fail when the destination cannot be reached."""
    monkeypatch.setenv("OPERATOR_API_TOKENS", "tok-sec:secops")
    headers = {"Authorization": "Bearer tok-sec"}

    original_client = httpx.AsyncClient
    conf = app_client.post(
        "/actions/collector",
        headers=headers,
        json={"destination_url": "https://siem.example.local/ingest", "format": "json"},
    )
    assert conf.status_code == 200

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    monkeypatch.setattr(
        action_routes.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(
            transport=httpx.MockTransport(handler), **kwargs
        ),
    )

    tested = app_client.post("/actions/collector/test", headers=headers)
    assert tested.status_code == 200
    assert tested.json()["ok"] is False
    assert tested.json()["status"] == "unreachable"
    assert tested.json()["status_code"] is None


def test_act01_collector_test_reports_error_status_for_non_2xx(app_client, monkeypatch):
    """ACT-01: an HTTP response is not success unless the collector accepts the probe."""
    monkeypatch.setenv("OPERATOR_API_TOKENS", "tok-sec:secops")
    headers = {"Authorization": "Bearer tok-sec"}

    original_client = httpx.AsyncClient
    monkeypatch.setattr(
        action_routes.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(
            transport=httpx.MockTransport(lambda _: httpx.Response(500)), **kwargs
        ),
    )

    app_client.post(
        "/actions/collector",
        headers=headers,
        json={"destination_url": "https://siem.example.local/ingest", "format": "json"},
    )
    tested = app_client.post("/actions/collector/test", headers=headers)
    assert tested.status_code == 200
    assert tested.json()["ok"] is False
    assert tested.json()["status"] == "error"
    assert tested.json()["status_code"] == 500


def test_act01_collector_test_blocks_link_local_probe_target(app_client, monkeypatch):
    """ACT-01: the probe must not dial cloud metadata or link-local addresses."""
    monkeypatch.setenv("OPERATOR_API_TOKENS", "tok-sec:secops")
    headers = {"Authorization": "Bearer tok-sec"}

    def fail_if_called(**_kwargs):
        raise AssertionError("probe must not open a connection to a blocked target")

    monkeypatch.setattr(action_routes.httpx, "AsyncClient", fail_if_called)

    app_client.post(
        "/actions/collector",
        headers=headers,
        json={
            "destination_url": "http://169.254.169.254/latest/meta-data",
            "format": "json",
        },
    )
    tested = app_client.post("/actions/collector/test", headers=headers)
    assert tested.status_code == 200
    assert tested.json()["ok"] is False
    assert tested.json()["status"] == "blocked"
    assert tested.json()["status_code"] is None
