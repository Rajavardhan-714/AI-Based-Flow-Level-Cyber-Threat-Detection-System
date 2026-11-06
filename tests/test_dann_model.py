"""
Unit tests for Domain-Adversarial Neural Network (DANN) and Gradient Reversal Layer.

Tests:
- Gradient Reversal Layer (GRL) autograd negation (Task 1).
- Dual-head forward pass and shape contracts (Task 2).
- Unsupervised domain-adversarial trainer on target data without target labels (Task 3).
"""

import numpy as np
import pytest
import torch

from src.models.dann_model import (
    DANNNetwork,
    DANNTrainer,
    GradientReversalLayer,
)


def test_grl_gradient_reversal() -> None:
    """Verify that GradientReversalLayer reverses the gradient direction by alpha."""
    x = torch.tensor([[1.0, -2.0], [3.0, 4.0]], requires_grad=True)
    alpha = 0.75
    grl = GradientReversalLayer(alpha=alpha)

    # Forward pass: identity
    y = grl(x)
    assert torch.equal(y, x)

    # Backward pass: gradient reversed
    loss = (y**2).sum()
    loss.backward()

    # Without GRL, d(loss)/dx would be 2 * x.
    # With GRL, d(loss)/dx should be -alpha * (2 * x).
    expected_grad = -alpha * (2.0 * x)
    assert torch.allclose(x.grad, expected_grad)


def test_dann_forward_shapes() -> None:
    """Verify DANN forward pass produces threat and domain logits with expected dimensions."""
    input_dim = 77
    batch_size = 16
    model = DANNNetwork(input_dim=input_dim, hidden_dim=32, latent_dim=16)

    x = torch.randn(batch_size, input_dim)
    threat_logits, domain_logits = model(x, alpha=1.0)

    assert threat_logits.shape == (batch_size, 1)
    assert domain_logits.shape == (batch_size, 1)

    features = model.extract_features(x)
    assert features.shape == (batch_size, 16)


def test_dann_unsupervised_training() -> None:
    """Verify DANNTrainer fits without target labels and evaluates on target test split."""
    rng = np.random.default_rng(42)
    n_src = 120
    n_tgt = 100
    input_dim = 10

    # Source data with labels
    Xs = rng.standard_normal((n_src, input_dim)).astype(np.float32)
    ys = (Xs[:, 0] + Xs[:, 1] > 0).astype(int)

    # Unlabeled target data (target labels are absent)
    Xt_unlabeled = (rng.standard_normal((n_tgt, input_dim)) + 3.0).astype(np.float32)

    # Held-out target evaluation test data
    Xt_test = (rng.standard_normal((60, input_dim)) + 3.0).astype(np.float32)
    yt_test = (Xt_test[:, 0] + Xt_test[:, 1] > 0).astype(int)

    trainer = DANNTrainer(
        input_dim=input_dim,
        hidden_dim=32,
        latent_dim=16,
        epochs=3,
        batch_size=32,
        random_state=42,
    )
    trainer.fit(Xs, ys, Xt_unlabeled)
    assert trainer.is_fitted

    scores = trainer.predict_risk(Xt_test)
    assert len(scores) == len(Xt_test)
    assert np.all(scores >= 0.0)
    assert np.all(scores <= 1.0)

    eval_res = trainer.evaluate(Xt_test, yt_test)
    assert "f1" in eval_res
    assert "pr_auc" in eval_res
    assert "roc_auc" in eval_res
    assert 0.0 <= eval_res["f1"] <= 1.0

