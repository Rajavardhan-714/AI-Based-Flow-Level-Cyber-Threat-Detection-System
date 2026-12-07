"""
Real-Time Streaming Flow Inference Pipeline (Phase 11 — STREAM-03, D-01, D-02, D-04, D-05)

Orchestrates micro-batching and low-latency inference across pre-trained detection models
(adversarially hardened XGBoost, unsupervised UEBA Isolation Forest, and RobustRiskFuser)
without model retraining. Transforms streaming flow records and log events into calibrated
threat prediction events in sub-millisecond per-flow latency.
"""

from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Generator, Iterable, Sequence

import joblib
import numpy as np

from src.models.robust_fusion import RobustRiskFuser
from src.streaming.feature_normalizer import StreamFeatureNormalizer
from src.streaming.flow_aggregator import FlowRecord
from src.streaming.log_parser import RawFlowEvent

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class StreamPrediction:
    """
    Enriched streaming threat prediction result for an individual flow.
    """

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

    def to_dict(self) -> dict[str, object]:
        """Serialize prediction record to dictionary."""
        return asdict(self)


class StreamingInferencePipeline:
    """
    Production-grade streaming inference pipeline connecting network telemetry
    ingestion with pre-trained ML/UEBA models and evasion-resilient risk fusion.
    """

    def __init__(
        self,
        model_dir: str | Path = "saved_models",
        batch_size: int = 50,
        max_buffer_latency_ms: float = 10.0,
        fusion_method: str = "soft_or",
        threshold: float | None = None,
    ) -> None:
        """
        Initialize pipeline and load pre-trained model artifacts with zero retraining per D-01.

        Args:
            model_dir: Directory containing serialized model artifacts.
            batch_size: Number of flow records grouped per vectorized inference run.
            max_buffer_latency_ms: Maximum buffering time before triggering batch scoring.
            fusion_method: Fallback combination method if fusion model not loaded.
            threshold: Optional threshold override for threat classification.
        """
        self.model_dir = Path(model_dir)
        self.batch_size = max(1, int(batch_size))
        self.max_buffer_latency_ms = float(max_buffer_latency_ms)
        self.fusion_method = fusion_method
        self.threshold_override = threshold

        self.normalizer = StreamFeatureNormalizer()
        self._load_models()

    def _load_models(self) -> None:
        """Load pre-trained supervised, unsupervised, and fusion models."""
        # 1. Supervised Model (prefer adversarially regularized XGBoost)
        xgb_path = self.model_dir / "xgb_adversarial_model.joblib"
        if not xgb_path.exists():
            xgb_path = self.model_dir / "xgb_model.joblib"

        if not xgb_path.exists():
            raise FileNotFoundError(
                f"No pre-trained XGBoost model found in {self.model_dir}. "
                "Expected 'xgb_adversarial_model.joblib' or 'xgb_model.joblib'."
            )
        self.xgb_model = joblib.load(xgb_path)
        logger.info("Loaded supervised model from %s", xgb_path)

        # 2. Unsupervised UEBA Model
        ueba_path = self.model_dir / "ueba_model.joblib"
        if not ueba_path.exists():
            raise FileNotFoundError(
                f"No pre-trained UEBA model found in {self.model_dir}. Expected 'ueba_model.joblib'."
            )
        self.ueba_model = joblib.load(ueba_path)
        logger.info("Loaded UEBA model from %s", ueba_path)

        # 3. Robust Risk Fuser
        fusion_path = self.model_dir / "robust_fusion_model.pkl"
        if not fusion_path.exists():
            fusion_path = self.model_dir / "fusion_model.pkl"

        # Record the artifacts actually loaded so provenance hashes real bytes
        # once at startup; never recompute per row (D-04).
        self.artifact_paths: dict[str, str | None] = {
            "xgb": str(xgb_path),
            "ueba": str(ueba_path),
            "fusion": str(fusion_path) if fusion_path.exists() else None,
        }

        if fusion_path.exists():
            try:
                self.fuser = RobustRiskFuser.load(fusion_path)
                logger.info("Loaded serialized RobustRiskFuser from %s", fusion_path)
            except Exception as exc:
                logger.warning(
                    "Failed to load fuser from %s (%s); creating fresh RobustRiskFuser",
                    fusion_path,
                    exc,
                )
                self.fuser = RobustRiskFuser(
                    fusion_method=self.fusion_method,
                    threshold=0.5 if self.threshold_override is None else self.threshold_override,
                )
        else:
            logger.info(
                "No serialized fuser found; initializing RobustRiskFuser(method=%s)",
                self.fusion_method,
            )
            self.fuser = RobustRiskFuser(
                fusion_method=self.fusion_method,
                threshold=0.5 if self.threshold_override is None else self.threshold_override,
            )

        if self.threshold_override is not None:
            self.fuser.threshold = float(self.threshold_override)

    def process_batch(
        self,
        flow_records: Sequence[FlowRecord | RawFlowEvent],
        *,
        with_features: bool = False,
    ) -> list[StreamPrediction] | tuple[list[StreamPrediction], np.ndarray]:
        """
        Score a micro-batch of flow records using vectorized feature extraction and model inference.

        Args:
            flow_records: Sequence of FlowRecord or RawFlowEvent objects.
            with_features: When true, also return the exact (N, 77) matrix the
                models consumed so capture can persist it without re-normalizing.

        Returns:
            List of StreamPrediction objects with latency and threat metrics, or a
            ``(predictions, feat_matrix)`` tuple when ``with_features`` is true.
        """
        if not flow_records:
            if with_features:
                return [], np.empty((0, 77), dtype=np.float32)
            return []

        t_start = time.perf_counter_ns()

        # Step 1: Canonical Feature Normalization into (N, 77) matrix
        feat_matrix = self.normalizer.to_feature_matrix(flow_records)

        # Step 2: Vectorized Supervised Model Inference (XGBoost probabilities)
        if hasattr(self.xgb_model, "predict_proba"):
            xgb_probs = self.xgb_model.predict_proba(feat_matrix)[:, 1]
        elif hasattr(self.xgb_model, "predict"):
            xgb_probs = self.xgb_model.predict(feat_matrix).astype(float)
        else:
            raise TypeError("Loaded XGBoost model has neither predict_proba nor predict.")

        # Step 3: Vectorized UEBA Anomaly Scoring
        if hasattr(self.ueba_model, "predict_risk"):
            ueba_scores = self.ueba_model.predict_risk(feat_matrix)
        elif hasattr(self.ueba_model, "decision_function"):
            raw = -self.ueba_model.decision_function(feat_matrix)
            ueba_scores = 1.0 / (1.0 + np.exp(-raw * 5.0))
        elif hasattr(self.ueba_model, "predict"):
            preds = self.ueba_model.predict(feat_matrix)
            ueba_scores = (preds == -1).astype(float)
        else:
            ueba_scores = np.zeros(len(flow_records), dtype=np.float32)

        # Step 4: Evasion-Resilient Fusion and Binary Threat Classification
        fused_scores = self.fuser.fuse(ueba_scores, xgb_probs)
        binary_threats = self.fuser.predict(fused_scores)

        t_end = time.perf_counter_ns()
        total_latency_ms = (t_end - t_start) / 1_000_000.0
        per_flow_latency_ms = total_latency_ms / len(flow_records)

        # Step 5: Construct enriched StreamPrediction objects
        predictions: list[StreamPrediction] = []
        for i, rec in enumerate(flow_records):
            if isinstance(rec, dict):
                flow_id = str(rec.get("flow_id", f"unknown-{i}"))
                src_ip = str(rec.get("src_ip", "0.0.0.0"))
                dst_ip = str(rec.get("dst_ip", "0.0.0.0"))
                src_port = int(rec.get("src_port", 0))
                dst_port = int(rec.get("dst_port", 0))
                protocol = int(rec.get("protocol", 6))
                timestamp = float(rec.get("timestamp", 0.0) or 0.0)
                duration = float(rec.get("duration", 0.0) or 0.0)
            elif isinstance(rec, FlowRecord):
                flow_id = rec.flow_id
                src_ip = rec.src_ip
                dst_ip = rec.dst_ip
                src_port = rec.src_port
                dst_port = rec.dst_port
                protocol = rec.protocol
                timestamp = rec.start_time
                duration = rec.duration
            elif isinstance(rec, RawFlowEvent):
                flow_id = rec.flow_id
                src_ip = rec.src_ip
                dst_ip = rec.dst_ip
                src_port = rec.src_port
                dst_port = rec.dst_port
                protocol = rec.protocol
                timestamp = rec.timestamp
                duration = rec.duration
            else:
                flow_id = str(getattr(rec, "flow_id", f"unknown-{i}"))
                src_ip = str(getattr(rec, "src_ip", "0.0.0.0"))
                dst_ip = str(getattr(rec, "dst_ip", "0.0.0.0"))
                src_port = int(getattr(rec, "src_port", 0))
                dst_port = int(getattr(rec, "dst_port", 0))
                protocol = int(getattr(rec, "protocol", 6))
                timestamp = float(getattr(rec, "timestamp", 0.0))
                duration = float(getattr(rec, "duration", 0.0))

            pred = StreamPrediction(
                flow_id=flow_id,
                src_ip=src_ip,
                dst_ip=dst_ip,
                src_port=src_port,
                dst_port=dst_port,
                protocol=protocol,
                timestamp=timestamp,
                duration=duration,
                xgb_prob=float(xgb_probs[i]),
                ueba_risk=float(ueba_scores[i]),
                fused_risk=float(fused_scores[i]),
                is_threat=bool(binary_threats[i]),
                latency_ms=per_flow_latency_ms,
            )
            predictions.append(pred)

        if with_features:
            return predictions, feat_matrix
        return predictions

    def process_stream(
        self, flow_stream: Iterable[FlowRecord | RawFlowEvent]
    ) -> Generator[StreamPrediction, None, None]:
        """
        Stream generator yielding individual predictions with micro-batch buffering.

        Args:
            flow_stream: Iterable stream of FlowRecord or RawFlowEvent telemetry objects.

        Yields:
            StreamPrediction objects as micro-batches complete scoring.
        """
        buffer: list[FlowRecord | RawFlowEvent] = []

        for record in flow_stream:
            buffer.append(record)
            if len(buffer) >= self.batch_size:
                scored_batch = self.process_batch(buffer)
                yield from scored_batch
                buffer.clear()

        # Flush any remaining items in buffer upon stream completion
        if buffer:
            scored_batch = self.process_batch(buffer)
            yield from scored_batch
            buffer.clear()

