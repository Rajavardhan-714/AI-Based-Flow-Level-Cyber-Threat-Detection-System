"""
Integration Tests for /predict and /stream Capture, Source Authority, and Health Surface
(Phase 14 — CAP-01, CAP-02, CAP-03, D-01, D-02, D-10, D-11, D-12)

Every app is built from ``create_app()`` and shares one session-scoped real
pipeline so the whole matrix runs inside a single model load. Capture rows are
read only through ``client.app.state.capture_store`` so tests exercise the same
read path later phases consume.
"""

from __future__ import annotations

import sqlite3
from importlib import import_module

import pytest
from fastapi.testclient import TestClient

from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.service.app import create_app
from src.service.schemas import FlowInputRecord

# ``src.service`` re-exports the FastAPI instance as ``app``, so a string
# monkeypatch target resolves to that instance instead of the module. Keep a
# direct reference to the module object for attribute patching.
service_app = import_module("src.service.app")
# ``routes`` holds the mutable MAX_WS_FRAME_BYTES limit that the oversized-frame
# test lowers, mirroring the style used by tests/test_service_api.py.
service_routes = import_module("src.service.routes")

DISABLED_CAPTURE = {
    "enabled": False,
    "last_write_at": None,
    "failure_count": 0,
    "row_count": 0,
}

PREDICTION_KEYS = {
    "flow_id",
    "src_ip",
    "dst_ip",
    "src_port",
    "dst_port",
    "protocol",
    "timestamp",
    "duration",
    "xgb_prob",
    "ueba_risk",
    "fused_risk",
    "is_threat",
    "latency_ms",
}


@pytest.fixture(scope="session")
def real_pipeline():
    """Load the real model artifacts once for the whole module."""
    from src.streaming.pipeline import StreamingInferencePipeline

    return StreamingInferencePipeline()


@pytest.fixture
def make_client(real_pipeline, tmp_path, monkeypatch):
    """Return a factory that builds a lifespan-managed client from create_app()."""
    monkeypatch.setattr(
        service_app, "StreamingInferencePipeline", lambda **_: real_pipeline
    )
    monkeypatch.setenv("CAPTURE_DB_PATH", str(tmp_path / "capture.db"))
    monkeypatch.setenv("CAPTURE_PRUNE_INTERVAL", "1")

    def _make() -> TestClient:
        return TestClient(create_app())

    return _make


@pytest.fixture
def app_client(make_client):
    """Yield a client with the session pipeline and an isolated capture database."""
    with make_client() as client:
        yield client


@pytest.fixture
def live_flow() -> dict:
    """Return a minimal live-looking flow payload."""
    return _flow("live-flow-001")


def _flow(flow_id: str, src_ip: str = "192.168.1.100", dst_ip: str = "10.0.0.1") -> dict:
    """Build a minimal live-looking flow payload."""
    return {
        "flow_id": flow_id,
        "src_ip": src_ip,
        "dst_ip": dst_ip,
        "src_port": 54321,
        "dst_port": 80,
        "protocol": 6,
        "duration": 1.5,
        "features": {"Total Fwd Packets": 10.0, "Total Backward Packets": 8.0},
    }


def test_predict_single_flow_is_captured(app_client, live_flow):
    """Verify one /predict request lands a queryable row with structured fields."""
    response = app_client.post("/predict", json=live_flow)
    assert response.status_code == 200

    store = app_client.app.state.capture_store
    row = store.get_flow("live-flow-001")
    assert row is not None
    assert row["source"] == "live"
    assert row["model_id"].startswith("m1-")
    assert row["captured_at"].endswith("Z")
    assert row["src_ip"] == "192.168.1.100"
    assert row["dst_port"] == 80
    assert store.count() == 1


def test_capture_has_exactly_77_canonical_features(app_client, live_flow):
    """Verify captured features match the canonical order and the model matrix."""
    app_client.post("/predict", json=live_flow)
    store = app_client.app.state.capture_store
    row = store.get_flow("live-flow-001")

    assert len(row["features"]) == 77
    assert list(row["features"]) == CIC_IDS2017_ORDERED_FEATURES

    record = FlowInputRecord(**live_flow).to_record_dict()
    expected = app_client.app.state.pipeline.normalizer.to_feature_matrix([record])[0]
    actual = [row["features"][name] for name in CIC_IDS2017_ORDERED_FEATURES]
    assert actual == pytest.approx([float(value) for value in expected], abs=1e-6)
    assert row["feature_schema_hash"] == store.feature_schema_hash


def test_predict_batch_captures_every_flow(app_client):
    """Verify every flow of a micro-batch is persisted."""
    flows = [_flow(f"batch-flow-{index}") for index in range(3)]
    response = app_client.post("/predict", json={"flows": flows})
    assert response.status_code == 200
    assert response.json()["count"] == 3

    store = app_client.app.state.capture_store
    assert store.count() == 3
    for index in range(3):
        assert store.get_flow(f"batch-flow-{index}") is not None


def test_predict_cef_and_json_formats_are_captured(app_client):
    """Verify the early CEF and JSON returns still run the capture hook."""
    cef_response = app_client.post("/predict?format=cef", json=_flow("cef-flow-001"))
    json_response = app_client.post("/predict?format=json", json=_flow("json-flow-001"))

    assert cef_response.status_code == 200
    assert "cef-flow-001" in cef_response.text
    assert json_response.status_code == 200

    store = app_client.app.state.capture_store
    assert store.get_flow("cef-flow-001") is not None
    assert store.get_flow("json-flow-001") is not None


def test_query_param_source_downgrades_predict(app_client, live_flow):
    """Verify ?source=demo stores demo and removes the row from eligible reads."""
    response = app_client.post("/predict?source=demo", json=live_flow)
    assert response.status_code == 200

    store = app_client.app.state.capture_store
    assert store.get_flow("live-flow-001")["source"] == "demo"
    assert store.query_training_eligible() == []


def test_per_record_source_downgrades_only_that_record(app_client):
    """Verify a record-level source downgrades only its own row."""
    live = _flow("record-live-001")
    demo = _flow("record-demo-001")
    demo["source"] = "demo"

    response = app_client.post("/predict", json={"flows": [live, demo]})
    assert response.status_code == 200

    store = app_client.app.state.capture_store
    assert store.get_flow("record-live-001")["source"] == "live"
    assert store.get_flow("record-demo-001")["source"] == "demo"
    assert {row["flow_id"] for row in store.query_training_eligible()} == {"record-live-001"}


def test_configured_demo_prefixes_are_applied(make_client, monkeypatch):
    """Verify CAPTURE_DEMO_FLOW_PREFIXES replaces the default fixture prefixes."""
    monkeypatch.setenv("CAPTURE_DEMO_FLOW_PREFIXES", "custom-prefix-")
    with make_client() as client:
        response = client.post("/predict", json=_flow("custom-prefix-001"))
        assert response.status_code == 200

        row = client.app.state.capture_store.get_flow("custom-prefix-001")
        assert row["source"] == "demo"
        assert row["source_reason"] == "auto:fixture_flow_id"

        # The configured list replaces the defaults: a default-prefixed id stays live.
        response = client.post("/predict", json=_flow("sample-001"))
        assert response.status_code == 200
        assert client.app.state.capture_store.get_flow("sample-001")["source"] == "live"


def test_baseline_demo_cannot_be_promoted(make_client, monkeypatch):
    """Verify a live declaration cannot beat a demo server baseline."""
    monkeypatch.setenv("CAPTURE_SOURCE_BASELINE", "demo")
    with make_client() as client:
        response = client.post("/predict?source=live", json=_flow("promote-attempt"))
        assert response.status_code == 200
        row = client.app.state.capture_store.get_flow("promote-attempt")
        assert row is not None
        assert row["source"] == "demo"


def test_live_declaration_with_testnet_ips_is_stored_demo(app_client):
    """Verify RFC 5737 endpoints downgrade a live declaration to demo."""
    payload = _flow("testnet-attempt", src_ip="192.0.2.10", dst_ip="203.0.113.9")
    response = app_client.post("/predict?source=live", json=payload)
    assert response.status_code == 200

    row = app_client.app.state.capture_store.get_flow("testnet-attempt")
    assert row is not None
    assert row["source"] == "demo"


def test_predict_rescore_upserts_single_row(app_client):
    """Verify re-scoring a flow updates one row and preserves first_captured_at."""
    payload = _flow("rescore-001")
    app_client.post("/predict", json=payload)

    store = app_client.app.state.capture_store
    first = store.get_flow("rescore-001")
    assert first is not None

    payload["features"] = {"Total Fwd Packets": 50.0}
    response = app_client.post("/predict", json=payload)
    assert response.status_code == 200

    second = store.get_flow("rescore-001")
    assert store.count() == 1
    assert second["first_captured_at"] == first["first_captured_at"]
    assert second["captured_at"] != first["captured_at"]
    assert second["features"]["Total Fwd Packets"] == pytest.approx(50.0)


def test_predict_survives_store_write_failure(app_client, live_flow, monkeypatch):
    """Verify a write failure leaves the /predict body unchanged and counts once."""
    store = app_client.app.state.capture_store

    def _boom(_rows):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(store, "record_batch", _boom)
    response = app_client.post("/predict", json=live_flow)
    assert response.status_code == 200
    assert set(response.json()) == PREDICTION_KEYS

    health = app_client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"
    assert health.json()["capture"]["failure_count"] >= 1


def test_unopenable_store_disables_capture_not_service(make_client, tmp_path, monkeypatch):
    """Verify an unopenable database path yields the disabled block and keeps /predict alive."""
    blocked = tmp_path / "blocked"
    blocked.write_text("not a directory")
    monkeypatch.setenv("CAPTURE_DB_PATH", str(blocked / "capture.db"))

    with make_client() as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["capture"] == DISABLED_CAPTURE
        assert client.post("/predict", json=_flow("blocked-store-flow")).status_code == 200


def test_capture_disabled_config_reports_disabled_block(make_client, tmp_path, monkeypatch):
    """Verify CAPTURE_ENABLED=0 reports the disabled block and creates no database."""
    monkeypatch.setenv("CAPTURE_ENABLED", "0")
    db_path = tmp_path / "disabled-capture" / "capture.db"
    monkeypatch.setenv("CAPTURE_DB_PATH", str(db_path))

    with make_client() as client:
        assert client.app.state.capture_store is None
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["capture"] == DISABLED_CAPTURE
        assert client.post("/predict", json=_flow("disabled-capture-flow")).status_code == 200

    assert not db_path.parent.exists()


def test_health_capture_block(app_client, live_flow):
    """Verify /health adds a live capture block without changing the five fields."""
    app_client.post("/predict", json=live_flow)
    response = app_client.get("/health")
    assert response.status_code == 200

    body = response.json()
    assert set(body) == {
        "status",
        "model_readiness",
        "models_loaded",
        "uptime_seconds",
        "timestamp",
        "capture",
    }
    capture = body["capture"]
    assert set(capture) == {"enabled", "last_write_at", "failure_count", "row_count"}
    assert capture["enabled"] is True
    assert capture["failure_count"] == 0
    assert capture["last_write_at"] is not None
    assert isinstance(capture["row_count"], int)


def test_health_capture_failure_does_not_change_status(app_client, live_flow, monkeypatch):
    """Verify capture failure counters never flip /health to degraded."""
    store = app_client.app.state.capture_store

    def _boom(_rows):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(store, "record_batch", _boom)
    app_client.post("/predict", json=live_flow)

    response = app_client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["model_readiness"] is True
    assert body["capture"]["enabled"] is True
    assert body["capture"]["failure_count"] >= 1


def test_health_503_preserves_capture_detail(app_client):
    """Verify the degraded 503 body still carries a non-null capture block."""
    app_client.app.state.ready = False
    try:
        response = app_client.get("/health")
    finally:
        app_client.app.state.ready = True

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["status"] == "degraded"
    assert detail["capture"] is not None
    assert detail["capture"]["enabled"] is True


def test_health_existing_fields_unchanged(app_client):
    """Verify the existing five top-level health fields keep their shape."""
    body = app_client.get("/health").json()
    assert body["status"] == "healthy"
    assert body["model_readiness"] is True
    assert set(body["models_loaded"]) == {
        "xgboost_supervised",
        "ueba_isolation_forest",
        "robust_risk_fuser",
    }
    assert body["uptime_seconds"] >= 0.0
    assert isinstance(body["timestamp"], str)


def test_captured_scores_match_response_within_tolerance(app_client, live_flow):
    """Verify captured raw scores match the rounded response within 1e-5."""
    response = app_client.post("/predict", json=live_flow)
    assert response.status_code == 200
    body = response.json()

    row = app_client.app.state.capture_store.get_flow("live-flow-001")
    assert row["xgb_prob"] == pytest.approx(body["xgb_prob"], abs=1e-5)
    assert row["ueba_risk"] == pytest.approx(body["ueba_risk"], abs=1e-5)
    assert row["fused_risk"] == pytest.approx(body["fused_risk"], abs=1e-5)
    assert row["is_threat"] == body["is_threat"]


def test_stream_frame_is_captured(app_client):
    """Verify one /stream frame is persisted with the canonical vector and fields."""
    with app_client.websocket_connect("/stream") as websocket:
        websocket.send_json(_flow("stream-frame-001"))
        frame = websocket.receive_json()

    assert isinstance(frame, list) and len(frame) == 1
    store = app_client.app.state.capture_store
    row = store.get_flow("stream-frame-001")
    assert row is not None
    assert row["source"] == "live"
    assert row["model_id"].startswith("m1-")
    assert row["captured_at"].endswith("Z")
    assert row["src_ip"] == "192.168.1.100"
    assert row["dst_port"] == 80
    assert len(row["features"]) == 77
    assert list(row["features"]) == CIC_IDS2017_ORDERED_FEATURES


def test_stream_connection_source_cannot_be_promoted(app_client):
    """Verify a replay connection stays replay when frames and records claim live."""
    live_record = _flow("stream-no-promote-001")
    live_record["source"] = "live"

    with app_client.websocket_connect("/stream?source=replay") as websocket:
        websocket.send_json({"source": "live", "flows": [live_record]})
        websocket.receive_json()

    store = app_client.app.state.capture_store
    row = store.get_flow("stream-no-promote-001")
    assert row is not None
    assert row["source"] == "replay"
    assert store.query_training_eligible() == []


def test_stream_unknown_connection_source_fails_closed(app_client):
    """Verify ?source=demoo on connect resolves to demo and cannot be promoted."""
    with app_client.websocket_connect("/stream?source=demoo") as websocket:
        websocket.send_json({**_flow("stream-unknown-001"), "source": "live"})
        websocket.receive_json()

    row = app_client.app.state.capture_store.get_flow("stream-unknown-001")
    assert row is not None
    assert row["source"] == "demo"


def test_stream_frame_source_stripped_from_features(app_client):
    """Verify a frame-level source never becomes a stored flow feature."""
    with app_client.websocket_connect("/stream") as websocket:
        websocket.send_json({**_flow("stream-strip-001"), "source": "demo"})
        frame = websocket.receive_json()

    assert isinstance(frame, list) and len(frame) == 1
    row = app_client.app.state.capture_store.get_flow("stream-strip-001")
    assert row is not None
    assert "source" not in row["features"]
    assert set(row["features"]) == set(CIC_IDS2017_ORDERED_FEATURES)
    assert row["source"] == "demo"


def test_stream_record_source_downgrades_single_record(app_client):
    """Verify a record-level source downgrades only that row inside a streamed batch."""
    live = _flow("stream-record-live-001")
    demo = _flow("stream-record-demo-001")
    demo["source"] = "demo"

    with app_client.websocket_connect("/stream") as websocket:
        websocket.send_json({"flows": [live, demo]})
        assert len(websocket.receive_json()) == 2

    store = app_client.app.state.capture_store
    assert store.get_flow("stream-record-live-001")["source"] == "live"
    assert store.get_flow("stream-record-demo-001")["source"] == "demo"
    assert {row["flow_id"] for row in store.query_training_eligible()} == {
        "stream-record-live-001"
    }


def test_stream_survives_store_write_failure(app_client, monkeypatch):
    """Verify a store failure leaves the frame unchanged and keeps the socket usable."""
    store = app_client.app.state.capture_store

    def _boom(_rows):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(store, "record_batch", _boom)
    with app_client.websocket_connect("/stream") as websocket:
        websocket.send_json(_flow("stream-broken-store-001"))
        first = websocket.receive_json()
        websocket.send_json(_flow("stream-broken-store-002"))
        second = websocket.receive_json()

        assert isinstance(first, list) and len(first) == 1
        assert set(first[0]) == PREDICTION_KEYS
        assert isinstance(second, list) and len(second) == 1
        assert set(second[0]) == PREDICTION_KEYS

    assert store.health_snapshot()["failure_count"] >= 2
    assert store.count() == 0


def test_stream_rejected_frame_writes_nothing(app_client, monkeypatch):
    """Verify schema, JSON, and size rejections never write a capture row."""
    monkeypatch.setattr(service_routes, "MAX_WS_FRAME_BYTES", 64)
    store = app_client.app.state.capture_store

    with app_client.websocket_connect("/stream") as websocket:
        websocket.send_json({"flows": [{"src_port": 70000}]})
        assert websocket.receive_json()["status"] == 422
        websocket.send_text("{bad json")
        assert websocket.receive_json()["status"] == 400
        websocket.send_text("x" * 200)
        assert websocket.receive_json()["status"] == 413

    assert store.count() == 0


def test_stream_rescore_keeps_single_row(app_client):
    """Verify re-sending one flow_id upserts one row with a new captured_at."""
    store = app_client.app.state.capture_store
    payload = _flow("stream-rescore-001")

    with app_client.websocket_connect("/stream") as websocket:
        websocket.send_json(payload)
        websocket.receive_json()
        first = store.get_flow("stream-rescore-001")
        payload["features"] = {"Total Fwd Packets": 42.0}
        websocket.send_json(payload)
        websocket.receive_json()
        second = store.get_flow("stream-rescore-001")

    assert first is not None and second is not None
    assert store.count() == 1
    assert second["first_captured_at"] == first["first_captured_at"]
    assert second["captured_at"] != first["captured_at"]
    assert second["features"]["Total Fwd Packets"] == pytest.approx(42.0)
