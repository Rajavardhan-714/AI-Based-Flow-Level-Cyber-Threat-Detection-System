"""
Unit Tests for Candidate Evaluation & Promotion Gating (Phase 21 — GATE-01, GATE-02)
"""

from __future__ import annotations

import json

from src.data.captured_export import load_captured_export_csv
from src.data.temporal_splitter import split_captured_temporal
from src.models.captured_retrainer import RetrainConfig, retrain_from_captured_csv
from src.models.promotion_gate import (
    PromotionTolerances,
    check_promotion_gate,
    evaluate_candidate_dir,
)
from tests.test_captured_retrainer import _write_captured_csv


def test_gate01_evaluates_candidate_and_writes_report(tmp_path):
    """GATE-01: evaluate_candidate_dir emits evaluation_report.json with clean/evasion/latency."""
    csv_path = tmp_path / "captured.csv"
    staged_dir = tmp_path / "staged"
    _write_captured_csv(csv_path, n=30)

    cfg = RetrainConfig(random_state=42, xgb_n_estimators=10, ueba_n_estimators=10)
    manifest = retrain_from_captured_csv(csv_path, staged_dir, config=cfg)

    df, _, _ = load_captured_export_csv(csv_path)
    _, _, test_df = split_captured_temporal(df)

    report = evaluate_candidate_dir(staged_dir, test_df)
    assert (staged_dir / "evaluation_report.json").exists()
    saved = json.loads((staged_dir / "evaluation_report.json").read_text(encoding="utf-8"))
    assert saved == report
    assert report["model_id"] == manifest["model_id"]
    assert 0.0 <= report["clean_f1"] <= 1.0
    assert 0.0 <= report["evasion_f1"] <= 1.0
    assert report["p95_latency_ms"] >= 0.0


def test_gate02_passes_non_regressing_candidate():
    candidate = {"clean_f1": 0.96, "evasion_f1": 0.92, "p95_latency_ms": 2.5}
    baseline = {"clean_f1": 0.97, "evasion_f1": 0.93, "p95_latency_ms": 2.0}
    verdict = check_promotion_gate(candidate, baseline)
    assert verdict["passed"] is True
    assert verdict["reasons"] == []


def test_gate02_blocks_evasion_f1_below_floor_without_baseline():
    """A first promotion must not pass when the evasion score collapses."""
    candidate = {"clean_f1": 0.95, "evasion_f1": 0.05, "p95_latency_ms": 2.0}
    verdict = check_promotion_gate(candidate)
    assert verdict["passed"] is False
    assert any(
        "evasion_f1" in reason and "minimum floor" in reason
        for reason in verdict["reasons"]
    )


def test_gate02_blocks_clean_f1_evasion_f1_and_latency_regressions():
    baseline = {"clean_f1": 0.97, "evasion_f1": 0.94, "p95_latency_ms": 2.0}
    regressed = {"clean_f1": 0.65, "evasion_f1": 0.80, "p95_latency_ms": 75.0}
    verdict = check_promotion_gate(
        regressed,
        baseline,
        tolerances=PromotionTolerances(
            max_clean_f1_drop=0.02,
            max_evasion_f1_drop=0.03,
            max_p95_latency_ms=50.0,
            min_clean_f1=0.70,
        ),
    )
    assert verdict["passed"] is False
    assert len(verdict["reasons"]) == 4
    joined = " ".join(verdict["reasons"])
    assert "minimum floor" in joined
    assert "exceeds ceiling" in joined
    assert "clean_f1 dropped" in joined
    assert "evasion_f1 dropped" in joined
