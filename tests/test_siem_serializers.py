"""
Unit Tests for SIEM Alert Serializers (CEF and ECS/Splunk CIM JSON)
(Phase 12 — PKG-03, D-03, T-12-06, T-12-07)
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
import pytest

from src.service.schemas import PredictionResponse
from src.streaming.pipeline import StreamPrediction
from src.service.siem_serializers import (
    SIEMAlertSerializer,
    calculate_cef_severity,
    escape_cef_extension,
    escape_cef_header,
)


@pytest.fixture
def sample_threat_prediction() -> StreamPrediction:
    """Sample high-confidence threat prediction as StreamPrediction."""
    return StreamPrediction(
        flow_id="flow-threat-1234",
        src_ip="192.168.1.50",
        dst_ip="10.0.0.5",
        src_port=44444,
        dst_port=80,
        protocol=6,
        timestamp=1700000000.0,
        duration=2.5,
        xgb_prob=0.88,
        ueba_risk=0.82,
        fused_risk=0.92,
        is_threat=True,
        latency_ms=0.875,
    )


@pytest.fixture
def sample_benign_prediction() -> PredictionResponse:
    """Sample benign telemetry as PredictionResponse."""
    return PredictionResponse(
        flow_id="flow-benign-5678",
        src_ip="192.168.1.100",
        dst_ip="10.0.0.1",
        src_port=54321,
        dst_port=443,
        protocol=6,
        timestamp=1700000010.0,
        duration=0.15,
        xgb_prob=0.05,
        ueba_risk=0.12,
        fused_risk=0.08,
        is_threat=False,
        latency_ms=0.450,
    )


@pytest.fixture
def sample_dict_prediction() -> dict:
    """Sample threat prediction as raw dictionary."""
    return {
        "flow_id": "flow-dict-9999",
        "src_ip": "172.16.0.10",
        "dst_ip": "10.10.10.10",
        "src_port": 50000,
        "dst_port": 53,
        "protocol": 17,
        "timestamp": 1700000020.0,
        "duration": 0.05,
        "xgb_prob": 0.65,
        "ueba_risk": 0.70,
        "fused_risk": 0.68,
        "is_threat": True,
        "latency_ms": 0.620,
    }


# ==============================================================================
# Task 1: CEF Header Structure & Regex Compliance
# ==============================================================================


def test_cef_header_structure_and_regex(sample_threat_prediction, sample_benign_prediction, sample_dict_prediction):
    """Verify CEF strings match regex pattern ^CEF:0\\|AI-IDS\\|HybridThreatDetector\\|1\\.2\\|[^|]+\\|[^|]+\\|\\d{1,2}\\|.+ per D-03."""
    cef_regex = re.compile(r"^CEF:0\|AI-IDS\|HybridThreatDetector\|1\.2\|[^|]+\|[^|]+\|\d{1,2}\|.+")

    # Threat prediction
    cef_threat = SIEMAlertSerializer.to_cef(sample_threat_prediction)
    assert cef_regex.match(cef_threat), f"CEF threat did not match regex: {cef_threat}"
    assert "THREAT-HYBRID" in cef_threat
    assert "High-Confidence Malicious Traffic Flow" in cef_threat
    assert "cs1Label=FusedRisk" in cef_threat
    assert "cs2Label=XGBProb" in cef_threat
    assert "cs3Label=UEBARisk" in cef_threat
    assert "cn1Label=InferenceLatencyMs" in cef_threat
    assert "src=192.168.1.50" in cef_threat
    assert "dst=10.0.0.5" in cef_threat
    assert "spt=44444" in cef_threat
    assert "dpt=80" in cef_threat
    assert "proto=6" in cef_threat
    assert "externalId=flow-threat-1234" in cef_threat

    # Benign prediction
    cef_benign = SIEMAlertSerializer.to_cef(sample_benign_prediction)
    assert cef_regex.match(cef_benign), f"CEF benign did not match regex: {cef_benign}"
    assert "FLOW-BENIGN" in cef_benign
    assert "Normal Flow Telemetry" in cef_benign
    assert "src=192.168.1.100" in cef_benign

    # Dict prediction
    cef_dict = SIEMAlertSerializer.to_cef(sample_dict_prediction)
    assert cef_regex.match(cef_dict), f"CEF dict did not match regex: {cef_dict}"
    assert "proto=17" in cef_dict
    assert "externalId=flow-dict-9999" in cef_dict


# ==============================================================================
# Task 2: CEF Escaping Rules (T-12-06)
# ==============================================================================


def test_cef_escaping_rules():
    """Verify pipe and backslash in headers and equal signs in extensions are escaped per T-12-06."""
    # Test escape_cef_header
    assert escape_cef_header(r"normal_header") == r"normal_header"
    assert escape_cef_header(r"pipe|test") == r"pipe\|test"
    assert escape_cef_header(r"slash\test") == r"slash\\test"
    assert escape_cef_header(r"both\|test") == r"both\\\|test"

    # Test escape_cef_extension
    assert escape_cef_extension(r"normal_ext") == r"normal_ext"
    assert escape_cef_extension(r"equal=sign") == r"equal\=sign"
    assert escape_cef_extension(r"slash\test") == r"slash\\test"
    assert escape_cef_extension("line1\nline2") == r"line1\nline2"
    assert escape_cef_extension(r"mix=\test") == r"mix\=\\test"

    # Test serializer escapes dirty fields
    dirty_pred = {
        "flow_id": "flow=id\\123\n456",
        "src_ip": "10.0.0.1",
        "dst_ip": "10.0.0.2",
        "src_port": 1000,
        "dst_port": 80,
        "protocol": 6,
        "fused_risk": 0.9,
        "xgb_prob": 0.9,
        "ueba_risk": 0.9,
        "is_threat": True,
        "latency_ms": 1.0,
    }
    cef_out = SIEMAlertSerializer.to_cef(dirty_pred)
    assert r"externalId=flow\=id\\123\n456" in cef_out


# ==============================================================================
# Task 3: CEF Severity Mapping
# ==============================================================================


def test_cef_severity_mapping():
    """Verify severity integer scales from 1 to 10 across fused risk thresholds."""
    test_cases = [
        (0.0, 1),
        (0.25, 3),
        (0.5, 5),
        (0.8, 8),
        (1.0, 10),
        (-0.5, 1),   # Out of bounds lower
        (1.5, 10),   # Out of bounds upper
    ]
    for risk, expected_sev in test_cases:
        sev = calculate_cef_severity(risk)
        assert sev == expected_sev, f"Risk {risk} expected severity {expected_sev}, got {sev}"


# ==============================================================================
# Task 4: ECS / Splunk CIM JSON Serialization (T-12-07)
# ==============================================================================


def test_ecs_json_serialization(sample_threat_prediction, sample_benign_prediction):
    """Verify JSON structure conforms to ECS v8.x, containing @timestamp ISO 8601 UTC string and blocks."""
    # Threat serialization
    threat_json = SIEMAlertSerializer.to_json(sample_threat_prediction)

    assert "@timestamp" in threat_json
    # Validate ISO 8601 UTC parsing
    ts = datetime.fromisoformat(threat_json["@timestamp"])
    assert ts.tzinfo is not None

    assert threat_json["ecs"] == {"version": "8.11.0"}

    # Event block
    ev = threat_json["event"]
    assert ev["kind"] == "alert"
    assert ev["category"] == ["network", "intrusion_detection"]
    assert ev["type"] == ["indicator"]
    assert ev["outcome"] == "failure"
    assert ev["duration"] == int(2.5 * 1_000_000_000)
    assert ev["severity"] == calculate_cef_severity(0.92)

    # Source & Destination
    assert threat_json["source"] == {"ip": "192.168.1.50", "port": 44444}
    assert threat_json["destination"] == {"ip": "10.0.0.5", "port": 80}

    # Network
    assert threat_json["network"]["transport"] == "tcp"
    assert threat_json["network"]["iana_number"] == "6"

    # Threat
    assert threat_json["threat"]["indicator"]["confidence"] == "high"
    assert threat_json["threat"]["indicator"]["score"] == 0.92
    assert threat_json["threat"]["tactic"]["name"] == "Evasion-Resilient Defense"

    # AI IDS block
    assert threat_json["ai_ids"]["flow_id"] == "flow-threat-1234"
    assert threat_json["ai_ids"]["is_threat"] is True
    assert threat_json["ai_ids"]["fused_risk"] == 0.92

    # Benign serialization
    benign_json = SIEMAlertSerializer.to_ecs_json(sample_benign_prediction)
    assert benign_json["event"]["kind"] == "event"
    assert benign_json["event"]["type"] == ["info"]
    assert benign_json["event"]["outcome"] == "success"
    assert benign_json["threat"]["indicator"]["confidence"] == "low"
    assert benign_json["ai_ids"]["is_threat"] is False
