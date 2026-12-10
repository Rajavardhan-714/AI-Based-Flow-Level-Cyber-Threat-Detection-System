"""
Pydantic v2 Request, Response, and Health Schemas for Threat Detection Microservice
(Phase 12 — PKG-02, D-02)
"""

from __future__ import annotations

import time
import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from src.service.capture.labels import (
    MAX_FLOW_ID_LENGTH,
    MAX_FLOW_IDS_PER_REQUEST,
    MAX_LABEL_RAW_LENGTH,
    MAX_OPERATOR_NOTE_LENGTH,
)


class FlowDict(dict):
    """Dictionary supporting attribute access for pipeline compatibility."""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError:
            raise AttributeError(f"'FlowDict' object has no attribute '{name}'")


class FlowInputRecord(BaseModel):
    """Single network flow event representation for REST & WebSocket scoring."""

    model_config = ConfigDict(extra="allow")

    flow_id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Unique identifier for this network flow",
    )
    src_ip: str = Field(default="127.0.0.1", description="Source IPv4 address")
    dst_ip: str = Field(default="127.0.0.1", description="Destination IPv4 address")
    src_port: int = Field(default=0, ge=0, le=65535, description="Source port number")
    dst_port: int = Field(default=0, ge=0, le=65535, description="Destination port number")
    protocol: int = Field(default=6, ge=0, le=255, description="IANA Protocol (6=TCP, 17=UDP)")
    timestamp: float = Field(
        default_factory=time.time,
        description="Epoch timestamp in seconds",
    )
    duration: float = Field(
        default=0.0,
        ge=0.0,
        description="Flow duration in seconds",
    )
    features: dict[str, float] = Field(
        default_factory=dict,
        description="Optional dictionary of raw or canonical flow features",
    )

    @model_validator(mode="before")
    @classmethod
    def check_not_batch(cls, data: Any) -> Any:
        """Prevent greedy union matching on batch payloads with 'flows'."""
        if isinstance(data, dict) and "flows" in data:
            raise ValueError("Payload with 'flows' key must be processed as a batch request.")
        return data

    def to_record_dict(self) -> FlowDict:
        """Merge 5-tuple metrics and features dictionary for pipeline normalization."""
        rec: dict[str, Any] = {
            "flow_id": self.flow_id,
            "src_ip": self.src_ip,
            "dst_ip": self.dst_ip,
            "src_port": self.src_port,
            "dst_port": self.dst_port,
            "protocol": self.protocol,
            "timestamp": self.timestamp,
            "duration": self.duration,
        }
        # Overlay explicitly provided flow features if present
        if self.features:
            rec.update(self.features)
        # Overlay any extra top-level flow features provided
        if self.__pydantic_extra__:
            rec.update(self.__pydantic_extra__)
        return FlowDict(rec)


class BatchPredictRequest(BaseModel):
    """Request payload containing a micro-batch of flow records."""

    model_config = ConfigDict(extra="forbid")

    flows: list[FlowInputRecord] = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="List of flow records to score (1 to 1000 items)",
    )


class PredictionResponse(BaseModel):
    """Enriched scoring and threat verdict for an individual flow."""

    flow_id: str
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: int
    timestamp: float
    duration: float
    xgb_prob: float
    ueba_risk: float
    fused_risk: float
    is_threat: bool
    latency_ms: float


class BatchPredictResponse(BaseModel):
    """Enriched response for a batch of scored flows."""

    predictions: list[PredictionResponse]
    count: int
    batch_latency_ms: float


class CaptureHealth(BaseModel):
    """Operational counters for the scored-flow capture store."""

    enabled: bool
    last_write_at: str | None = None
    failure_count: int = 0
    row_count: int = 0


class HealthResponse(BaseModel):
    """Microservice health, model readiness, and operational status payload."""

    status: str
    model_readiness: bool
    models_loaded: dict[str, bool]
    uptime_seconds: float
    timestamp: str
    capture: CaptureHealth | None = None


LabelCategory = Literal[
    "Benign",
    "DoS_DDoS",
    "Recon_Probe",
    "Brute_Force",
    "Exploit_Infiltration",
    "Botnet",
    "Web_Attack",
    "Other_Attack",
]


class LabelRequest(BaseModel):
    """Operator triage verdict applied to one or more contributing flows."""

    model_config = ConfigDict(extra="forbid")

    flow_ids: list[
        Annotated[str, Field(min_length=1, max_length=MAX_FLOW_ID_LENGTH)]
    ] = Field(
        ...,
        min_length=1,
        max_length=MAX_FLOW_IDS_PER_REQUEST,
    )
    label_binary: StrictInt = Field(..., ge=0, le=1)
    label_multiclass: LabelCategory
    label_raw: str | None = Field(default=None, max_length=MAX_LABEL_RAW_LENGTH)
    operator_note: str | None = Field(default=None, max_length=MAX_OPERATOR_NOTE_LENGTH)

    @model_validator(mode="after")
    def binary_matches_category(self) -> "LabelRequest":
        """Enforce Benign <-> 0 and attack categories <-> 1 before any DB write."""
        expected = 0 if self.label_multiclass == "Benign" else 1
        if self.label_binary != expected:
            raise ValueError("label_binary must be 0 for Benign and 1 for attack categories.")
        return self


class LabelVerdict(BaseModel):
    """Persisted operator verdict returned after labeling."""

    label_binary: int
    label_multiclass: LabelCategory
    label_raw: str
    labeled_at: str
    label_source: Literal["operator"] = "operator"
    operator_id: str = "operator"
    operator_note: str | None = None


class LabelApplyResponse(BaseModel):
    """Response payload for POST /capture/labels."""

    applied: int
    applied_flow_ids: list[str]
    unknown_flow_ids: list[str]
    label: LabelVerdict


class CaptureExcludedCounts(BaseModel):
    """Counts of non-eligible captured flows excluded from training export."""

    demo: int = 0
    replay: int = 0


class CaptureStatusResponse(BaseModel):
    """Aggregate capture and operator-labeling status counts (GET /capture/stats)."""

    captured: int
    labeled: int
    unlabeled: int
    eligible: int
    eligible_labeled: int
    per_category: dict[str, int]
    excluded: CaptureExcludedCounts

