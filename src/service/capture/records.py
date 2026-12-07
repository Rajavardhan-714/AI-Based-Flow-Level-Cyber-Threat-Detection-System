"""
Capture Record Model and Row Builder (Phase 14 — CAP-01, CAP-02, D-09, D-10, D-12)

Builds the structured row the store persists from already-computed inference data:
the canonical 77-value feature vector the model consumed, the raw model scores, and
the fail-closed source verdict. No raw request payload or alias-keyed feature map is
retained (D-10); identifiers are length-capped so a hostile flow cannot inflate rows.
"""

from __future__ import annotations

import functools
import hashlib
import logging
from dataclasses import dataclass
from typing import Any, Sequence

from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.service.capture.source import DEFAULT_DEMO_PREFIXES, classify_source

logger = logging.getLogger(__name__)

FEATURE_NAMES: tuple[str, ...] = tuple(CIC_IDS2017_ORDERED_FEATURES)
EXPECTED_FEATURE_COUNT = 77
MAX_FLOW_ID_LENGTH = 256
MAX_IP_LENGTH = 64


@functools.lru_cache(maxsize=8)
def feature_schema_hash(feature_names: tuple[str, ...] = FEATURE_NAMES) -> str:
    """Return a short stable hash of the canonical feature ordering."""
    joined = "|".join(feature_names).encode("utf-8")
    return hashlib.sha256(joined).hexdigest()[:12]


@dataclass(slots=True)
class CaptureRecord:
    """One scored flow prepared for durable persistence."""

    flow_id: str
    first_captured_at: str
    captured_at: str
    source: str
    source_rank: int
    source_reason: str
    is_training_eligible: bool
    model_id: str
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: int
    flow_timestamp: float
    duration: float
    xgb_prob: float
    ueba_risk: float
    fused_risk: float
    is_threat: bool
    latency_ms: float
    features: tuple[float, ...]
    feature_schema_hash: str


def _get_field(source: Any, key: str, default: Any = None) -> Any:
    """Read a field from a mapping-like or attribute-bearing object."""
    if source is None:
        return default
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)


def _as_float(value: Any, default: float = 0.0) -> float:
    """Coerce a value to float, falling back safely."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int = 0) -> int:
    """Coerce a value to int, falling back safely."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _truncate(value: Any, limit: int, field_name: str) -> str:
    """Truncate an identifier to a fixed length, logging when the cap applies."""
    text = "" if value is None else str(value)
    if len(text) > limit:
        logger.warning(
            "capture_%s_truncated length=%d limit=%d", field_name, len(text), limit
        )
        return text[:limit]
    return text


def _coerce_feature_row(raw_row: Any) -> list[float] | None:
    """Convert a feature row to floats; return None when any value is not numeric."""
    try:
        return [float(value) for value in raw_row]
    except (TypeError, ValueError):
        return None


def build_capture_records(
    *,
    records: Sequence[Any],
    predictions: Sequence[Any],
    features: Any,
    baseline: str,
    model_id: str,
    captured_at: str,
    feature_names: tuple[str, ...] = FEATURE_NAMES,
    declared_sources: Sequence[str | None] | None = None,
    prefixes: tuple[str, ...] = DEFAULT_DEMO_PREFIXES,
) -> list[CaptureRecord]:
    """
    Build capture rows from the records, predictions, and model-input matrix.

    Args:
        records: The flow inputs passed to scoring (dicts or objects).
        predictions: The raw scoring results, one per record.
        features: The ``(N, 77)`` matrix the model consumed (array or list of rows).
        baseline: Server source baseline for every row.
        model_id: Provenance identifier written on each row.
        captured_at: Capture timestamp (``YYYY-MM-DDTHH:MM:SS.ffffffZ``).
        feature_names: Canonical feature ordering.
        declared_sources: Optional per-row client source declarations.
        prefixes: Lower-cased fixture flow-id prefixes.

    Returns:
        One CaptureRecord per record with an exact 77-value feature vector. Rows
        whose vector is not exactly 77 values are dropped with a warning.
    """
    built: list[CaptureRecord] = []
    if not records or predictions is None or features is None:
        return built

    feature_rows = features.tolist() if hasattr(features, "tolist") else list(features)
    if len(feature_rows) != len(records) or len(predictions) != len(records):
        logger.warning(
            "capture_row_count_mismatch records=%d predictions=%d features=%d",
            len(records),
            len(predictions),
            len(feature_rows),
        )
        return built

    for index, (record, prediction) in enumerate(zip(records, predictions)):
        values = _coerce_feature_row(feature_rows[index])
        if values is None or len(values) != EXPECTED_FEATURE_COUNT:
            logger.warning(
                "capture_feature_vector_dropped index=%d expected=%d actual=%s",
                index,
                EXPECTED_FEATURE_COUNT,
                "non-numeric" if values is None else len(values),
            )
            continue

        flow_id = _truncate(
            _get_field(prediction, "flow_id", _get_field(record, "flow_id", "")),
            MAX_FLOW_ID_LENGTH,
            "flow_id",
        )
        src_ip = _truncate(
            _get_field(prediction, "src_ip", _get_field(record, "src_ip", "")),
            MAX_IP_LENGTH,
            "src_ip",
        )
        dst_ip = _truncate(
            _get_field(prediction, "dst_ip", _get_field(record, "dst_ip", "")),
            MAX_IP_LENGTH,
            "dst_ip",
        )

        declared: list[str] = []
        row_source = _get_field(record, "source")
        if row_source:
            declared.append(str(row_source))
        if declared_sources is not None and index < len(declared_sources):
            extra_source = declared_sources[index]
            if extra_source:
                declared.append(str(extra_source))

        source, source_rank, source_reason = classify_source(
            baseline=baseline,
            declared=declared,
            flow_id=flow_id,
            src_ip=src_ip,
            dst_ip=dst_ip,
            prefixes=prefixes,
        )

        built.append(
            CaptureRecord(
                flow_id=flow_id,
                first_captured_at=captured_at,
                captured_at=captured_at,
                source=source,
                source_rank=source_rank,
                source_reason=source_reason,
                is_training_eligible=source == "live",
                model_id=model_id,
                src_ip=src_ip,
                dst_ip=dst_ip,
                src_port=_as_int(_get_field(prediction, "src_port", 0)),
                dst_port=_as_int(_get_field(prediction, "dst_port", 0)),
                protocol=_as_int(_get_field(prediction, "protocol", 0)),
                flow_timestamp=_as_float(_get_field(prediction, "timestamp", 0.0)),
                duration=_as_float(_get_field(prediction, "duration", 0.0)),
                xgb_prob=_as_float(_get_field(prediction, "xgb_prob", 0.0)),
                ueba_risk=_as_float(_get_field(prediction, "ueba_risk", 0.0)),
                fused_risk=_as_float(_get_field(prediction, "fused_risk", 0.0)),
                is_threat=bool(_get_field(prediction, "is_threat", False)),
                latency_ms=_as_float(_get_field(prediction, "latency_ms", 0.0)),
                features=tuple(values),
                feature_schema_hash=feature_schema_hash(feature_names),
            )
        )

    return built
