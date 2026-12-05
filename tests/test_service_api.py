"""
Unit and Integration Tests for FastAPI REST & WebSocket Endpoints
(Phase 12 — PKG-02, D-01, D-02, T-12-03, T-12-04, T-12-05)
"""

from __future__ import annotations

from unittest.mock import patch

import anyio
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.service import routes as service_routes
from src.service.app import app, get_cors_config
from src.service.schemas import (
    BatchPredictRequest,
    FlowInputRecord,
    HealthResponse,
    PredictionResponse,
)


@pytest.fixture
def client() -> TestClient:
    """Create a TestClient instance managing app lifespan."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def sample_flow_dict() -> dict:
    """Sample valid flow telemetry input record."""
    return {
        "flow_id": "test_flow_001",
        "src_ip": "192.168.1.100",
        "dst_ip": "10.0.0.1",
        "src_port": 54321,
        "dst_port": 80,
        "protocol": 6,
        "duration": 1.5,
        "features": {
            "Total Fwd Packets": 10.0,
            "Total Backward Packets": 8.0,
            "Total Length of Fwd Packets": 1500.0,
            "Total Length of Bwd Packets": 4000.0,
        },
    }


# ==============================================================================
# Task 1: Pydantic Schema Validation Tests
# ==============================================================================


def test_flow_input_record_validation(sample_flow_dict):
    """Verify FlowInputRecord validates fields and merges into record dictionary."""
    record = FlowInputRecord(**sample_flow_dict)
    assert record.flow_id == "test_flow_001"
    assert record.src_port == 54321
    assert record.protocol == 6

    merged = record.to_record_dict()
    assert merged["src_ip"] == "192.168.1.100"
    assert merged["Total Fwd Packets"] == 10.0


def test_batch_predict_request_bounds(sample_flow_dict):
    """Verify BatchPredictRequest enforces min 1 and max 1000 items."""
    # Min length failure
    with pytest.raises(ValidationError):
        BatchPredictRequest(flows=[])

    # Valid batch
    valid_batch = BatchPredictRequest(flows=[FlowInputRecord(**sample_flow_dict)])
    assert len(valid_batch.flows) == 1

    # Max length failure
    oversized = [FlowInputRecord(**sample_flow_dict)] * 1001
    with pytest.raises(ValidationError):
        BatchPredictRequest(flows=oversized)


def test_prediction_response_serialization():
    """Verify PredictionResponse validates required threat metrics."""
    resp = PredictionResponse(
        flow_id="f1",
        src_ip="1.1.1.1",
        dst_ip="2.2.2.2",
        src_port=123,
        dst_port=80,
        protocol=6,
        timestamp=1000.0,
        duration=0.5,
        xgb_prob=0.85,
        ueba_risk=0.72,
        fused_risk=0.91,
        is_threat=True,
        latency_ms=1.2,
    )
    d = resp.model_dump()
    assert d["is_threat"] is True
    assert d["fused_risk"] == 0.91


def test_health_response_structure():
    """Verify HealthResponse structure and status indicators."""
    health = HealthResponse(
        status="healthy",
        model_readiness=True,
        models_loaded={"xgboost_supervised": True, "ueba_isolation_forest": True},
        uptime_seconds=120.5,
        timestamp="2026-11-08T12:00:00Z",
    )
    assert health.model_readiness is True
    assert health.status == "healthy"


# ==============================================================================
# Task 2: FastAPI REST Endpoint Tests
# ==============================================================================


def test_health_endpoint_healthy(client):
    """Verify GET /health returns HTTP 200 with model readiness flags per PKG-02."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["model_readiness"] is True
    assert data["models_loaded"]["xgboost_supervised"] is True
    assert data["models_loaded"]["ueba_isolation_forest"] is True
    assert data["models_loaded"]["robust_risk_fuser"] is True
    assert data["uptime_seconds"] >= 0.0


def test_predict_single_flow(client, sample_flow_dict):
    """Verify POST /predict scores an individual flow and returns PredictionResponse."""
    response = client.post("/predict", json=sample_flow_dict)
    assert response.status_code == 200
    data = response.json()
    assert data["flow_id"] == "test_flow_001"
    assert "fused_risk" in data
    assert "xgb_prob" in data
    assert "ueba_risk" in data
    assert "is_threat" in data
    assert isinstance(data["is_threat"], bool)
    assert data["latency_ms"] > 0.0


def test_predict_batch_flows(client, sample_flow_dict):
    """Verify POST /predict scores a batch of flows and returns BatchPredictResponse."""
    batch_payload = {"flows": [sample_flow_dict, sample_flow_dict, sample_flow_dict]}
    response = client.post("/predict", json=batch_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 3
    assert len(data["predictions"]) == 3
    assert data["batch_latency_ms"] > 0.0


def test_predict_threadpool_offloading(client, sample_flow_dict):
    """Verify POST /predict executes CPU inference via anyio.to_thread.run_sync."""
    with patch("anyio.to_thread.run_sync", wraps=anyio.to_thread.run_sync) as spy_run_sync:
        response = client.post("/predict", json=sample_flow_dict)
        assert response.status_code == 200
        assert spy_run_sync.called


def test_predict_invalid_payload_returns_422(client):
    """Verify POST /predict rejects invalid or empty payloads with 422."""
    # Empty batch violates min_length=1 constraint
    response = client.post("/predict", json={"flows": []})
    assert response.status_code == 422

    # Malformed port number violates le=65535 constraint
    response = client.post("/predict", json={"src_port": 99999})
    assert response.status_code == 422


def test_predict_top_level_raw_features(client):
    """Verify POST /predict accepts raw top-level feature dictionaries per 12-CONTEXT.md."""
    flat_payload = {
        "flow_id": "flat_flow_01",
        "src_ip": "10.0.0.1",
        "dst_ip": "10.0.0.2",
        "src_port": 5000,
        "dst_port": 80,
        "protocol": 6,
        "Destination Port": 80.0,
        "Total Fwd Packets": 12.0,
        "Total Backward Packets": 10.0,
    }
    response = client.post("/predict", json=flat_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["flow_id"] == "flat_flow_01"
    assert "fused_risk" in data



# ==============================================================================
# Task 3: WebSocket Streaming Endpoint Tests
# ==============================================================================


def test_websocket_connect_and_stream(client, sample_flow_dict):
    """Verify client can connect to WebSocket /stream and stream flow frames."""
    with client.websocket_connect("/stream") as websocket:
        websocket.send_json(sample_flow_dict)
        data = websocket.receive_json()
        assert isinstance(data, list)
        assert len(data) == 1
        prediction = data[0]
        assert prediction["flow_id"] == "test_flow_001"
        assert "fused_risk" in prediction
        assert "is_threat" in prediction


def test_websocket_prediction_response(client, sample_flow_dict):
    """Verify WebSocket responds with scored threat alerts for batch flow frames."""
    batch_payload = [sample_flow_dict, sample_flow_dict]
    with client.websocket_connect("/stream") as websocket:
        websocket.send_json(batch_payload)
        data = websocket.receive_json()
        assert isinstance(data, list)
        assert len(data) == 2
        for pred in data:
            assert 0.0 <= pred["fused_risk"] <= 1.0
            assert isinstance(pred["is_threat"], bool)


def test_websocket_malformed_json_resilience(client):
    """Verify sending malformed text does not disconnect WebSocket session per T-12-05."""
    with client.websocket_connect("/stream") as websocket:
        # Send raw non-JSON text
        websocket.send_text("NOT_VALID_JSON{{{")
        error_frame = websocket.receive_json()
        assert error_frame["status"] == 400
        assert "Invalid JSON" in error_frame["error"]
        assert error_frame["error"] == "Invalid JSON payload."

        # Verify socket is still healthy and accepts subsequent valid frame
        websocket.send_json({"src_ip": "192.168.1.1", "dst_ip": "10.0.0.1", "src_port": 1234, "dst_port": 80})
        valid_response = websocket.receive_json()
        assert isinstance(valid_response, list)
        assert len(valid_response) == 1


def test_websocket_invalid_item_boundary_validation(client):
    """Verify WebSocket validates frame items against boundary schema returning 422 without dropping socket."""
    with client.websocket_connect("/stream") as websocket:
        # Invalid port number
        websocket.send_json({"src_port": 99999})
        error_frame = websocket.receive_json()
        assert error_frame["status"] == 422
        assert "Validation failed" in error_frame["error"]
        assert "99999" not in error_frame["error"]
        assert "Input should be" not in error_frame["error"]

        # Socket still alive and accepts subsequent valid frame
        websocket.send_json({"src_port": 80})
        valid_res = websocket.receive_json()
        assert isinstance(valid_res, list)
        assert len(valid_res) == 1


def test_websocket_graceful_disconnect(client):
    """Verify client closure cleanly tears down session without exceptions."""
    with client.websocket_connect("/stream") as websocket:
        websocket.close()


# ==============================================================================
# Task 4: SIEM Export Format Switching Tests (PKG-03, D-03)
# ==============================================================================


def test_predict_cef_format_query_param(client, sample_flow_dict):
    """Verify POST /predict?format=cef returns text/plain media type containing CEF strings."""
    # Single flow with CEF format
    response = client.post("/predict?format=cef", json=sample_flow_dict)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "CEF:0|AI-IDS|HybridThreatDetector|1.2|" in response.text
    assert "cs1Label=FusedRisk" in response.text
    assert "externalId=test_flow_001" in response.text

    # Batch flows with CEF format
    batch_payload = {"flows": [sample_flow_dict, sample_flow_dict]}
    batch_resp = client.post("/predict?format=cef", json=batch_payload)
    assert batch_resp.status_code == 200
    lines = [line for line in batch_resp.text.strip().split("\n") if line.strip()]
    assert len(lines) == 2
    for line in lines:
        assert line.startswith("CEF:0|AI-IDS|HybridThreatDetector|1.2|")


def test_predict_json_siem_format_query_param(client, sample_flow_dict):
    """Verify POST /predict?format=json (or format=siem) returns ECS-formatted alert events."""
    # Test format=json
    response_json = client.post("/predict?format=json", json=sample_flow_dict)
    assert response_json.status_code == 200
    assert response_json.headers["content-type"].startswith("application/json")
    records = response_json.json()
    assert isinstance(records, list)
    assert len(records) == 1
    assert "@timestamp" in records[0]
    assert records[0]["ecs"] == {"version": "8.11.0"}
    assert records[0]["ai_ids"]["flow_id"] == "test_flow_001"

    # Test format=siem
    response_siem = client.post("/predict?format=siem", json=sample_flow_dict)
    assert response_siem.status_code == 200
    records_siem = response_siem.json()
    assert isinstance(records_siem, list)
    assert records_siem[0]["threat"]["tactic"]["name"] == "Evasion-Resilient Defense"


def test_websocket_stream_cef_format(client, sample_flow_dict):
    """Verify WebSocket client requesting CEF format receives streamed CEF text frames."""
    # 1. Via query param /stream?format=cef
    with client.websocket_connect("/stream?format=cef") as websocket:
        websocket.send_json(sample_flow_dict)
        raw_cef = websocket.receive_text()
        assert raw_cef.startswith("CEF:0|AI-IDS|HybridThreatDetector|1.2|")
        assert "cs1Label=FusedRisk" in raw_cef
        assert "externalId=test_flow_001" in raw_cef

    # 2. Via frame payload format override
    with client.websocket_connect("/stream") as websocket:
        websocket.send_json({"format": "cef", "flows": [sample_flow_dict]})
        raw_cef = websocket.receive_text()
        assert raw_cef.startswith("CEF:0|AI-IDS|HybridThreatDetector|1.2|")


def test_websocket_stream_json_format(client, sample_flow_dict):
    """Verify WebSocket client requesting JSON SIEM format receives streamed ECS JSON frames."""
    # 1. Via query param /stream?format=json
    with client.websocket_connect("/stream?format=json") as websocket:
        websocket.send_json(sample_flow_dict)
        data = websocket.receive_json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert "@timestamp" in data[0]
        assert data[0]["ecs"] == {"version": "8.11.0"}

    # 2. Via frame payload format override (siem)
    with client.websocket_connect("/stream") as websocket:
        websocket.send_json({"format": "siem", "flows": [sample_flow_dict]})
        data = websocket.receive_json()
        assert isinstance(data, list)
        assert data[0]["ai_ids"]["flow_id"] == "test_flow_001"


# ==============================================================================
# Task 5: Production Hardening (CORS, frame limits, error sanitization)
# ==============================================================================


def test_cors_config_uses_explicit_origins(monkeypatch):
    """Verify CORS origins come from CORS_ALLOW_ORIGINS as an explicit list."""
    monkeypatch.setenv(
        "CORS_ALLOW_ORIGINS",
        "https://soc.example.com, https://ops.example.com",
    )
    origins, credentials = get_cors_config()
    assert origins == ["https://soc.example.com", "https://ops.example.com"]
    assert credentials is True


def test_cors_config_wildcard_disables_credentials(monkeypatch):
    """Verify a wildcard origin never enables credentialed CORS."""
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "*")
    origins, credentials = get_cors_config()
    assert origins == ["*"]
    assert credentials is False


def test_cors_config_defaults_to_local_origins(monkeypatch):
    """Verify the default configuration is a safe local-development allowlist."""
    monkeypatch.delenv("CORS_ALLOW_ORIGINS", raising=False)
    origins, credentials = get_cors_config()
    assert "*" not in origins
    assert credentials is True
    assert all(
        origin.startswith(("http://localhost", "http://127.0.0.1"))
        for origin in origins
    )


def test_websocket_oversized_frame_rejected(client, monkeypatch):
    """Verify frames above MAX_WS_FRAME_BYTES are rejected with 413."""
    monkeypatch.setattr(service_routes, "MAX_WS_FRAME_BYTES", 64)
    with client.websocket_connect("/stream") as websocket:
        websocket.send_text("x" * 65)
        error_frame = websocket.receive_json()
        assert error_frame["status"] == 413
        assert "maximum allowed size" in error_frame["error"]


def test_websocket_batch_size_limit(client, sample_flow_dict, monkeypatch):
    """Verify streamed batches respect MAX_STREAM_BATCH without dropping the socket."""
    monkeypatch.setattr(service_routes, "MAX_STREAM_BATCH", 2)
    with client.websocket_connect("/stream") as websocket:
        websocket.send_json([sample_flow_dict] * 3)
        error_frame = websocket.receive_json()
        assert error_frame["status"] == 422
        assert "exceeds maximum allowed limit" in error_frame["error"]

        # Socket remains usable for a valid frame.
        websocket.send_json(sample_flow_dict)
        data = websocket.receive_json()
        assert isinstance(data, list)
        assert len(data) == 1


def test_websocket_inference_error_is_sanitized(client, sample_flow_dict, monkeypatch):
    """Verify internal exception details are not returned to WebSocket clients."""
    pipeline = client.app.state.pipeline

    def _boom(_records):
        raise RuntimeError("internal-secret-detail")

    monkeypatch.setattr(pipeline, "process_batch", _boom)
    with client.websocket_connect("/stream") as websocket:
        websocket.send_json(sample_flow_dict)
        error_frame = websocket.receive_json()
        assert error_frame["status"] == 500
        assert error_frame["error"] == "Inference execution error."
        assert "internal-secret-detail" not in error_frame["error"]


