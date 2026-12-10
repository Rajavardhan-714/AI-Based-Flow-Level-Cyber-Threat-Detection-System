"""
Integration Tests for Safe Artifact Promotion & Rollback (Phase 22 — ROLL-01, ROLL-02)
"""

from __future__ import annotations

import json

import pytest

from src.models.artifact_promoter import (
    PromotionError,
    promote_candidate,
    rollback_promotion,
)
from src.models.captured_retrainer import RetrainConfig, retrain_from_captured_csv
from tests.test_captured_retrainer import _write_captured_csv


def _build_candidate(tmp_path, name: str, seed: int):
    csv_path = tmp_path / f"{name}.csv"
    cdir = tmp_path / f"cand_{name}"
    _write_captured_csv(csv_path, n=30)
    cfg = RetrainConfig(random_state=seed, xgb_n_estimators=10, ueba_n_estimators=10)
    manifest = retrain_from_captured_csv(csv_path, cdir, config=cfg)
    return cdir, manifest


def test_roll01_promote_stages_and_writes_active_manifest(tmp_path):
    """ROLL-01: promote_candidate stages artifacts atomically and writes SHA-256 active_manifest.json."""
    c1_dir, m1 = _build_candidate(tmp_path, "v1", seed=42)
    prod_dir = tmp_path / "prod_models"

    active = promote_candidate(
        c1_dir,
        prod_dir,
        gate_verdict={"passed": True, "reasons": []},
    )
    assert active["model_id"] == m1["model_id"]
    assert active["previous_backup"] is None
    assert (prod_dir / "active_manifest.json").is_file()
    assert (prod_dir / "supervised_xgb.joblib").is_file()
    assert len(active["artifact_hashes"]["supervised_xgb.joblib"]) == 64


def test_roll01_blocked_when_gate_verdict_fails_without_touching_prod(tmp_path):
    """ROLL-01: Failed gate_verdict raises PromotionError and leaves prod_dir untouched."""
    c1_dir, m1 = _build_candidate(tmp_path, "v1", seed=42)
    c2_dir, _ = _build_candidate(tmp_path, "v2", seed=99)
    prod_dir = tmp_path / "prod_models"

    promote_candidate(c1_dir, prod_dir, gate_verdict={"passed": True, "reasons": []})

    with pytest.raises(PromotionError, match="Promotion blocked"):
        promote_candidate(
            c2_dir,
            prod_dir,
            gate_verdict={"passed": False, "reasons": ["clean_f1 dropped"]},
        )

    active = json.loads((prod_dir / "active_manifest.json").read_text(encoding="utf-8"))
    assert active["model_id"] == m1["model_id"]


def test_roll02_rollback_restores_previous_artifacts_and_manifest(tmp_path):
    """ROLL-02: Promoting v2 backs up v1, and rollback_promotion restores v1 cleanly."""
    c1_dir, m1 = _build_candidate(tmp_path, "v1", seed=42)
    c2_dir, m2 = _build_candidate(tmp_path, "v2", seed=99)
    prod_dir = tmp_path / "prod_models"

    promote_candidate(c1_dir, prod_dir, gate_verdict={"passed": True, "reasons": []})
    v2_active = promote_candidate(c2_dir, prod_dir, gate_verdict={"passed": True, "reasons": []})
    assert v2_active["model_id"] == m2["model_id"]
    assert v2_active["previous_backup"] is not None

    restored = rollback_promotion(prod_dir)
    assert restored["model_id"] == m1["model_id"]
    current = json.loads((prod_dir / "active_manifest.json").read_text(encoding="utf-8"))
    assert current["model_id"] == m1["model_id"]


def test_roll02_rollback_without_backup_raises_promotion_error(tmp_path):
    """ROLL-02: Rolling back initial promotion with no backup raises PromotionError."""
    c1_dir, _ = _build_candidate(tmp_path, "v1", seed=42)
    prod_dir = tmp_path / "prod_models"
    promote_candidate(c1_dir, prod_dir, gate_verdict={"passed": True, "reasons": []})

    with pytest.raises(PromotionError, match="No previous backup"):
        rollback_promotion(prod_dir)
