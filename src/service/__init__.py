"""
Production Packaging & SIEM Microservice Package (Phase 12)
"""

from __future__ import annotations

from src.service.app import app, create_app
from src.service.schemas import (
    BatchPredictRequest,
    BatchPredictResponse,
    FlowInputRecord,
    HealthResponse,
    PredictionResponse,
)

__all__ = [
    "app",
    "create_app",
    "FlowInputRecord",
    "BatchPredictRequest",
    "PredictionResponse",
    "BatchPredictResponse",
    "HealthResponse",
]

