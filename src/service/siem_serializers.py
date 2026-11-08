"""
Enterprise SIEM Alert Serializers (ArcSight CEF & Elastic/Splunk CIM JSON)
(Phase 12 — PKG-03, D-03, T-12-06, T-12-07, T-12-SC)

Emits RFC/ArcSight-compliant Common Event Format (CEF v0.1) strings with strict delimiter
escaping and risk severity quantization, alongside Elastic Common Schema (ECS v8.11.0) and
Splunk Common Information Model (CIM) compliant JSON event representations.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from src.service.schemas import PredictionResponse
from src.streaming.pipeline import StreamPrediction


def escape_cef_header(val: Any) -> str:
    """
    Escape backslashes and pipe delimiters in CEF header fields per ArcSight specification.

    Backslash (`\\`) MUST be escaped as `\\\\`, and Pipe (`|`) MUST be escaped as `\\|`.
    (T-12-06)
    """
    s = str(val) if val is not None else ""
    return s.replace("\\", "\\\\").replace("|", "\\|")


def escape_cef_extension(val: Any) -> str:
    """
    Escape backslashes, equal signs, and newlines in CEF extension values per ArcSight specification.

    Backslash (`\\`) MUST be escaped as `\\\\`, Equal sign (`=`) MUST be escaped as `\\=`,
    and newline (`\\n`) MUST be escaped as `\\n`.
    (T-12-06)
    """
    s = str(val) if val is not None else ""
    return s.replace("\\", "\\\\").replace("=", "\\=").replace("\n", "\\n")


def calculate_cef_severity(fused_risk: float) -> int:
    """
    Map continuous threat fused risk score in [0.0, 1.0] to CEF integer severity [1, 10].
    Applies standard half-up quantization:
    - [0.0, 0.1) -> 1
    - [0.1, 0.3) -> 2 - 3 (e.g. 0.25 -> 3)
    - [0.3, 0.6) -> 4 - 6 (e.g. 0.50 -> 5)
    - [0.6, 0.85) -> 7 - 8 (e.g. 0.80 -> 8)
    - [0.85, 1.0] -> 9 - 10 (e.g. 1.0 -> 10)
    Clamped strictly to integer [1, 10].
    """
    try:
        val = float(fused_risk)
    except (TypeError, ValueError):
        val = 0.0
    clamped = max(0.0, min(1.0, val))
    return min(10, max(1, int(round(clamped * 10.0 + 1e-9))))


def _extract_prediction_fields(pred: StreamPrediction | PredictionResponse | dict[str, Any]) -> dict[str, Any]:
    """Uniformly unpack threat prediction fields across dataclass, Pydantic model, or dict."""
    def get_attr(key: str, default: Any, alt_key: str | None = None) -> Any:
        if isinstance(pred, dict):
            val = pred.get(key)
            if val is None and alt_key:
                val = pred.get(alt_key)
            return val if val is not None else default
        val = getattr(pred, key, None)
        if val is None and alt_key:
            val = getattr(pred, alt_key, None)
        return val if val is not None else default

    return {
        "flow_id": str(get_attr("flow_id", "")),
        "src_ip": str(get_attr("src_ip", "127.0.0.1")),
        "dst_ip": str(get_attr("dst_ip", "127.0.0.1")),
        "src_port": int(get_attr("src_port", 0)),
        "dst_port": int(get_attr("dst_port", 0)),
        "protocol": int(get_attr("protocol", 6, alt_key="proto")),
        "timestamp": float(get_attr("timestamp", 0.0)),
        "duration": float(get_attr("duration", 0.0)),
        "xgb_prob": float(get_attr("xgb_prob", 0.0)),
        "ueba_risk": float(get_attr("ueba_risk", 0.0)),
        "fused_risk": float(get_attr("fused_risk", 0.0)),
        "is_threat": bool(get_attr("is_threat", False)),
        "latency_ms": float(get_attr("latency_ms", 0.0)),
    }


class SIEMAlertSerializer:
    """Enterprise SIEM alert serializer supporting ArcSight CEF and Elastic Common Schema JSON."""

    @classmethod
    def to_cef(cls, pred: StreamPrediction | PredictionResponse | dict[str, Any]) -> str:
        """
        Format prediction record into ArcSight Common Event Format (CEF v0.1) string.

        Format:
        CEF:0|AI-IDS|HybridThreatDetector|1.2|{sig_id}|{name}|{severity}|{extensions}
        """
        fields = _extract_prediction_fields(pred)
        severity = calculate_cef_severity(fields["fused_risk"])

        sig_id = "THREAT-HYBRID" if fields["is_threat"] else "FLOW-BENIGN"
        name = (
            "High-Confidence Malicious Traffic Flow"
            if fields["is_threat"]
            else "Normal Flow Telemetry"
        )

        h_vendor = escape_cef_header("AI-IDS")
        h_product = escape_cef_header("HybridThreatDetector")
        h_version = escape_cef_header("1.2")
        h_sig = escape_cef_header(sig_id)
        h_name = escape_cef_header(name)
        h_sev = escape_cef_header(str(severity))

        header = f"CEF:0|{h_vendor}|{h_product}|{h_version}|{h_sig}|{h_name}|{h_sev}|"

        ext_pairs = [
            f"src={escape_cef_extension(fields['src_ip'])}",
            f"dst={escape_cef_extension(fields['dst_ip'])}",
            f"spt={fields['src_port']}",
            f"dpt={fields['dst_port']}",
            f"proto={escape_cef_extension(str(fields['protocol']))}",
            f"cs1={fields['fused_risk']:.4f}",
            "cs1Label=FusedRisk",
            f"cs2={fields['xgb_prob']:.4f}",
            "cs2Label=XGBProb",
            f"cs3={fields['ueba_risk']:.4f}",
            "cs3Label=UEBARisk",
            f"cn1={fields['latency_ms']:.3f}",
            "cn1Label=InferenceLatencyMs",
            f"externalId={escape_cef_extension(fields['flow_id'])}",
        ]

        return f"{header}{' '.join(ext_pairs)}"

    @classmethod
    def to_json(cls, pred: StreamPrediction | PredictionResponse | dict[str, Any]) -> dict[str, Any]:
        """
        Format prediction record into Elastic Common Schema (ECS v8.11.0) and Splunk CIM dictionary.

        Formats UTC timestamps in ISO 8601 format per T-12-07.
        """
        fields = _extract_prediction_fields(pred)
        severity = calculate_cef_severity(fields["fused_risk"])

        # Timestamp in ISO 8601 UTC
        ts_val = fields["timestamp"]
        if ts_val > 0.0:
            dt = datetime.fromtimestamp(ts_val, tz=timezone.utc)
        else:
            dt = datetime.now(timezone.utc)
        iso_timestamp = dt.isoformat()

        # Protocol mapping
        proto_num = fields["protocol"]
        if proto_num == 6:
            transport = "tcp"
        elif proto_num == 17:
            transport = "udp"
        else:
            transport = str(proto_num)

        # Threat confidence band
        fused = fields["fused_risk"]
        if fused >= 0.8:
            confidence = "high"
        elif fused >= 0.5:
            confidence = "medium"
        else:
            confidence = "low"

        return {
            "@timestamp": iso_timestamp,
            "ecs": {
                "version": "8.11.0",
            },
            "event": {
                "kind": "alert" if fields["is_threat"] else "event",
                "category": ["network", "intrusion_detection"],
                "type": ["indicator"] if fields["is_threat"] else ["info"],
                "outcome": "failure" if fields["is_threat"] else "success",
                "duration": int(fields["duration"] * 1_000_000_000),
                "severity": severity,
            },
            "source": {
                "ip": fields["src_ip"],
                "port": fields["src_port"],
            },
            "destination": {
                "ip": fields["dst_ip"],
                "port": fields["dst_port"],
            },
            "network": {
                "transport": transport,
                "iana_number": str(proto_num),
            },
            "threat": {
                "indicator": {
                    "confidence": confidence,
                    "score": round(fused, 4),
                },
                "tactic": {
                    "name": "Evasion-Resilient Defense",
                },
            },
            "ai_ids": {
                "flow_id": fields["flow_id"],
                "fused_risk": round(fused, 4),
                "xgb_prob": round(fields["xgb_prob"], 4),
                "ueba_risk": round(fields["ueba_risk"], 4),
                "is_threat": fields["is_threat"],
                "latency_ms": round(fields["latency_ms"], 3),
            },
        }

    @classmethod
    def to_ecs_json(cls, pred: StreamPrediction | PredictionResponse | dict[str, Any]) -> dict[str, Any]:
        """Convenience alias for to_json matching Elastic Common Schema naming convention."""
        return cls.to_json(pred)

