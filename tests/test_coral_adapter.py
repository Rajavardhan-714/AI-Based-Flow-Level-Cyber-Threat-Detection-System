"""
Unit tests for Statistical Domain Adaptation Engine (CORAL & MMD).

Tests:
- Analytical CORAL covariance alignment and whitening/coloring (Task 1).
- Multi-scale Gaussian RBF MMD calculation (Task 2).
- Downstream CORAL threat classifier and divergence reduction (Task 3).
"""

import numpy as np
import pytest

from src.models.coral_adapter import CORALAdapter, CORALThreatClassifier, compute_mmd


def test_coral_covariance_alignment() -> None:
    """Verify CORAL transforms source features to match target covariance."""
    rng = np.random.default_rng(42)
    n_samples = 200
    n_features = 10

    # Source: isotropic standard normal
    Xs = rng.standard_normal((n_samples, n_features))
    # Target: stretched covariance along first dimensions
    A_target = rng.standard_normal((n_features, n_features))
    Xt = rng.standard_normal((n_samples, n_features)) @ A_target + 5.0

    adapter = CORALAdapter(reg_lambda=1.0)
    adapter.fit(Xs, Xt)
    assert adapter.is_fitted

    dist_before = adapter.compute_covariance_distance(Xs, Xt)
    Xs_adapted = adapter.transform_source(Xs)
    dist_after = adapter.compute_covariance_distance(Xs_adapted, Xt)

    # Covariance distance should decrease significantly
    assert dist_after < dist_before
    assert (dist_before - dist_after) / dist_before > 0.4


def test_mmd_discrepancy_calculation() -> None:
    """Verify multi-scale MMD correctly measures distribution discrepancy."""
    rng = np.random.default_rng(123)
    X1 = rng.standard_normal((100, 8))
    X1_clone = X1 + rng.normal(0, 0.01, size=X1.shape)
    X2_distant = rng.standard_normal((100, 8)) + 10.0

    mmd_near = compute_mmd(X1, X1_clone)
    mmd_far = compute_mmd(X1, X2_distant)

    assert mmd_near >= 0.0
    assert mmd_far > mmd_near
    assert mmd_near < 0.1
    assert mmd_far > 0.5


def test_coral_divergence_reduction() -> None:
    """Verify CORALThreatClassifier trains on source and evaluates target test flows."""
    rng = np.random.default_rng(456)
    n_src = 150
    n_tgt = 100
    n_features = 12

    Xs = rng.standard_normal((n_src, n_features))
    ys = (Xs[:, 0] + Xs[:, 1] > 0).astype(int)

    # Unlabeled target data with different covariance & shift
    A_tgt = rng.standard_normal((n_features, n_features)) * 0.5
    Xt_unlabeled = rng.standard_normal((n_tgt, n_features)) @ A_tgt + 2.0

    # Held-out target test split with true labels
    Xt_test = rng.standard_normal((80, n_features)) @ A_tgt + 2.0
    yt_test = (Xt_test[:, 0] + Xt_test[:, 1] > 0).astype(int)

    clf = CORALThreatClassifier(
        reg_lambda=1.0,
        n_estimators=25,
        max_depth=4,
        random_state=42,
    )
    clf.fit(Xs, ys, Xt_unlabeled)
    assert clf.is_fitted

    stats = clf.divergence_stats
    assert "cov_reduction_pct" in stats
    assert "mmd_reduction_pct" in stats
    assert stats["cov_dist_after"] < stats["cov_dist_before"]

    eval_res = clf.evaluate(Xt_test, yt_test)
    assert "f1" in eval_res
    assert "pr_auc" in eval_res
    assert 0.0 <= eval_res["f1"] <= 1.0
    assert 0.0 <= eval_res["pr_auc"] <= 1.0
    assert len(clf.predict_risk(Xt_test)) == len(Xt_test)

