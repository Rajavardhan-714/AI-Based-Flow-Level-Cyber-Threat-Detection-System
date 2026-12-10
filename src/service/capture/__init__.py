"""
Scored-Flow Capture Package (Phase 14 — CAP-01..CAP-04)

Durable SQLite capture of every scored flow: canonical 77-feature vector, raw model
scores, per-row provenance, fail-closed source classification, and retention.
"""

from __future__ import annotations

from src.service.capture.config import CaptureConfig
from src.service.capture.export import (
    EXPORT_CSV_COLUMNS,
    EXPORT_SOURCE_DATASET,
    sanitize_csv_cell,
)
from src.service.capture.labels import CANONICAL_LABEL_CATEGORIES
from src.service.capture.model_id import compute_model_id
from src.service.capture.records import CaptureRecord, build_capture_records
from src.service.capture.source import classify_source
from src.service.capture.store import CaptureStore

__all__ = [
    "CANONICAL_LABEL_CATEGORIES",
    "EXPORT_CSV_COLUMNS",
    "EXPORT_SOURCE_DATASET",
    "CaptureConfig",
    "CaptureStore",
    "CaptureRecord",
    "build_capture_records",
    "classify_source",
    "compute_model_id",
    "sanitize_csv_cell",
]
