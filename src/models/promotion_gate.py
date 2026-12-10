"""
Candidate Model Evaluation & Promotion Gating (Phase 21 — GATE-01, GATE-02)

Evaluates staged candidate artifacts on held-out test data across clean F1,
centroid-directed adversarial evasion F1 (alpha = 0.2), and p95 per-flow
inference latency, and blocks promotion if any metric regresses.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.models.fusion_model import RiskFuser


@dataclass(frozen=True)
class PromotionTolerances:
    """Acceptable metric floors and maximum allowed regression vs. baseline."""

    max_clean_f1_drop: float = 0.02
    max_evasion_f1_drop: float = 0.03
    max_p95_latency_ms: float = 50.0
    min_clean_f1: float = 0.70
    min_evasion_f1: float = 0.70


def _apply_centroid_evasion(
    X_scaled: np.ndarray,
    y: np.ndarray,
    alpha: float,
) -> np.ndarray:
    """Move attack rows toward the benign centroid in scaled space by factor alpha."""
    if alpha <= 0.0:
        return X_scaled
    benign_mask = y == 0
    attack_mask = y == 1
    if not np.any(benign_mask) or not np.any(attack_mask):
        return X_scaled
    centroid = np.mean(X_scaled[benign_mask], axis=0)
    X_adv = X_scaled.copy()
    X_adv[attack_mask] = X_adv[attack_mask] + alpha * (centroid - X_adv[attack_mask])
    return X_adv


def evaluate_candidate_dir(
    candidate_dir: str | Path,
    test_df: pd.DataFrame,
    *,
    alpha: float = 0.2,
    write_report: bool = True,
) -> dict[str, Any]:
    """
    Evaluate staged candidate artifacts on held-out test_df and optionally write
    ``evaluation_report.json`` in ``candidate_dir``.
    """
    cdir = Path(candidate_dir)
    sup_model = joblib.load(cdir / "supervised_xgb.joblib")
    ueba_model = joblib.load(cdir / "ueba_isoforest.joblib")
    scaler = joblib.load(cdir / "scaler.joblib")
    calibration = json.loads(
        (cdir / "threshold_calibration.json").read_text(encoding="utf-8")
    )
    manifest = json.loads(
        (cdir / "retrain_manifest.json").read_text(encoding="utf-8")
    )

    threshold = float(calibration["decision_threshold"])
    X_test = test_df[CIC_IDS2017_ORDERED_FEATURES].to_numpy(dtype=np.float32)
    y_test = test_df["label_binary"].to_numpy(dtype=np.int64)
    if len(X_test) == 0:
        raise ValueError("test_df must be non-empty for candidate evaluation.")

    fuser = RiskFuser()
    X_scaled = scaler.transform(X_test)

    # Measure per-flow inference latency across single-row samples
    latencies_ms: list[float] = []
    for idx in range(len(X_scaled)):
        row_x = X_scaled[idx : idx + 1]
        t0 = time.perf_counter()
        _ = fuser.fuse(ueba_model.predict_risk(row_x), sup_model.predict_risk(row_x))
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    p95_latency_ms = float(np.percentile(latencies_ms, 95))

    clean_scores = fuser.fuse(
        ueba_model.predict_risk(X_scaled),
        sup_model.predict_risk(X_scaled),
    )
    clean_preds = (clean_scores >= threshold).astype(np.int64)
    clean_f1 = float(f1_score(y_test, clean_preds, zero_division=0))

    X_adv = _apply_centroid_evasion(X_scaled, y_test, alpha=alpha)
    adv_scores = fuser.fuse(
        ueba_model.predict_risk(X_adv),
        sup_model.predict_risk(X_adv),
    )
    adv_preds = (adv_scores >= threshold).astype(np.int64)
    evasion_f1 = float(f1_score(y_test, adv_preds, zero_division=0))

    report = {
        "model_id": manifest["model_id"],
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "test_rows": int(len(test_df)),
        "alpha": float(alpha),
        "decision_threshold": threshold,
        "clean_f1": round(clean_f1, 6),
        "evasion_f1": round(evasion_f1, 6),
        "p95_latency_ms": round(p95_latency_ms, 4),
    }
    if write_report:
        (cdir / "evaluation_report.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
    return report


def check_promotion_gate(
    candidate_metrics: dict[str, Any],
    baseline_metrics: dict[str, Any] | None = None,
    *,
    tolerances: PromotionTolerances | None = None,
) -> dict[str, Any]:
    """
    Compare candidate metrics against absolute floors and optional baseline
    metrics; return ``{"passed": bool, "reasons": list[str], ...}``.
    """
    tol = tolerances or PromotionTolerances()
    reasons: list[str] = []

    clean_f1 = float(candidate_metrics["clean_f1"])
    evasion_f1 = float(candidate_metrics["evasion_f1"])
    p95_ms = float(candidate_metrics["p95_latency_ms"])

    if clean_f1 < tol.min_clean_f1:
        reasons.append(
            f"clean_f1 {clean_f1:.4f} is below minimum floor {tol.min_clean_f1:.4f}."
        )
    if evasion_f1 < tol.min_evasion_f1:
        reasons.append(
            f"evasion_f1 {evasion_f1:.4f} is below minimum floor {tol.min_evasion_f1:.4f}."
        )
    if p95_ms > tol.max_p95_latency_ms:
        reasons.append(
            f"p95_latency_ms {p95_ms:.4f} exceeds ceiling {tol.max_p95_latency_ms:.4f}."
        )

    if baseline_metrics is not None:
        base_clean = float(baseline_metrics["clean_f1"])
        base_evasion = float(baseline_metrics["evasion_f1"])
        clean_drop = base_clean - clean_f1
        evasion_drop = base_evasion - evasion_f1
        if clean_drop > tol.max_clean_f1_drop:
            reasons.append(
                f"clean_f1 dropped by {clean_drop:.4f} > max_clean_f1_drop {tol.max_clean_f1_drop:.4f}."
            )
        if evasion_drop > tol.max_evasion_f1_drop:
            reasons.append(
                f"evasion_f1 dropped by {evasion_drop:.4f} > max_evasion_f1_drop {tol.max_evasion_f1_drop:.4f}."
            )

    return {
        "passed": len(reasons) == 0,
        "reasons": reasons,
        "candidate": candidate_metrics,
        "baseline": baseline_metrics,
    }
