"""
Unit and Integration Tests for FastAPI REST & WebSocket Endpoints
(Phase 12 — PKG-02, D-01, D-02, T-12-03, T-12-04, T-12-05)
"""

from __future__ import annotations

import json
from unittest.mock import patch

import anyio
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.service.app import app
from src.service.schemas import (
    BatchPredictRequest,
    BatchPredictResponse,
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

        # Verify socket is still healthy and accepts subsequent valid frame
        websocket.send_json({"src_ip": "192.168.1.1", "dst_ip": "10.0.0.1", "src_port": 1234, "dst_port": 80})
        valid_response = websocket.receive_json()
        assert isinstance(valid_response, list)
        assert len(valid_response) == 1


def test_websocket_graceful_disconnect(client):
    """Verify client closure cleanly tears down session without exceptions."""
    with client.websocket_connect("/stream") as websocket:
        websocket.close()

