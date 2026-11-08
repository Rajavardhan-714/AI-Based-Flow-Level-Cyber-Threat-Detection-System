"""
Tests for src/features/adversarial_generator.py (Phase 10 — ADV-01, ADV-04)
"""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.features.adversarial_generator import (
    blend_adversarial_dataset,
    compute_benign_centroid,
    generate_centroid_perturbations,
)


@pytest.fixture
def synthetic_flow_df():
    """Create a minimal synthetic flow dataframe with benign and attack classes."""
    rng = np.random.default_rng(100)
    n_benign = 100
    n_attack = 50

    # Benign flows clustered around mean = 10.0
    benign_features = rng.normal(loc=10.0, scale=1.0, size=(n_benign, 5))
    benign_df = pd.DataFrame(benign_features, columns=[f"f_{i}" for i in range(5)])
    benign_df["Label"] = "Benign"
    benign_df["is_attack"] = 0

    # Attack flows clustered around mean = 50.0
    attack_features = rng.normal(loc=50.0, scale=2.0, size=(n_attack, 5))
    attack_df = pd.DataFrame(attack_features, columns=[f"f_{i}" for i in range(5)])
    attack_df["Label"] = "DDoS"
    attack_df["is_attack"] = 1

    df = pd.concat([benign_df, attack_df], ignore_index=True)
    return df


def test_compute_benign_centroid(synthetic_flow_df):
    """compute_benign_centroid should compute the accurate mean across benign flows."""
    feature_cols = [f"f_{i}" for i in range(5)]
    centroid = compute_benign_centroid(synthetic_flow_df, feature_cols)

    assert centroid.shape == (5,)
    # Centroid should be very close to 10.0
    np.testing.assert_allclose(centroid, 10.0, atol=0.5)


def test_generate_centroid_perturbations():
    """generate_centroid_perturbations should interpolate points towards the centroid."""
    attacks = np.array([[50.0, 50.0], [60.0, 60.0]])
    centroid = np.array([10.0, 10.0])

    # Fixed alpha = 0.2: (1 - 0.2) * 50 + 0.2 * 10 = 40 + 2 = 42.0
    perturbed = generate_centroid_perturbations(
        attacks_X=attacks,
        centroid=centroid,
        alpha_range=(0.2, 0.2),
        rng=np.random.default_rng(42),
        jitter_std=0.0,
    )

    expected = np.array([[42.0, 42.0], [50.0, 50.0]])
    np.testing.assert_allclose(perturbed, expected, atol=1e-5)


def test_perturbation_moves_closer_to_centroid():
    """Higher alpha values should place perturbed samples closer to centroid."""
    attacks = np.array([[100.0, 0.0]])
    centroid = np.array([0.0, 0.0])

    p_low = generate_centroid_perturbations(attacks, centroid, alpha_range=(0.1, 0.1), jitter_std=0.0)
    p_high = generate_centroid_perturbations(attacks, centroid, alpha_range=(0.4, 0.4), jitter_std=0.0)

    dist_low = np.linalg.norm(p_low - centroid)
    dist_high = np.linalg.norm(p_high - centroid)

    assert dist_high < dist_low
    assert np.isclose(dist_low, 90.0)
    assert np.isclose(dist_high, 60.0)


def test_blend_adversarial_dataset(synthetic_flow_df):
    """blend_adversarial_dataset should append perturbed attack samples with labels intact."""
    feature_cols = [f"f_{i}" for i in range(5)]
    original_len = len(synthetic_flow_df)
    n_attacks = (synthetic_flow_df["is_attack"] == 1).sum()

    blended = blend_adversarial_dataset(
        synthetic_flow_df,
        feature_cols=feature_cols,
        blend_ratio=0.5,
        alpha_range=(0.1, 0.3),
        random_state=42,
    )

    expected_len = original_len + int(n_attacks * 0.5)
    assert len(blended) == expected_len

    # All generated samples must maintain is_attack == 1
    adv_samples = blended[blended["is_adversarial_sample"] == 1]
    assert len(adv_samples) == int(n_attacks * 0.5)
    assert (adv_samples["is_attack"] == 1).all()


def test_v11_codebase_integrity():
    """Verify FeatureAligner and v1.1 transfer code remain untouched (ADV-04)."""
    import shutil

    # Check that FeatureAligner file exists and git diff on it is empty
    feature_aligner_path = Path("src/features/feature_aligner.py")
    assert feature_aligner_path.exists()

    git_bin = shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"
    git_cmd = [git_bin, "diff", "--name-only", "HEAD", "--", "src/features/feature_aligner.py", "src/models/transfer_trainer.py"]
    res = subprocess.run(git_cmd, capture_output=True, text=True)
    assert res.returncode == 0
    # Output should not list feature_aligner or transfer_trainer
    diff_files = res.stdout.strip().splitlines()
    assert "src/features/feature_aligner.py" not in diff_files
    assert "src/models/transfer_trainer.py" not in diff_files
