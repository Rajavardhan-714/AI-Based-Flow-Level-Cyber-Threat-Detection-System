"""
Domain-Adversarial Neural Network (DANN) for Unsupervised Threat Detection Adaptation.

Implements deep adversarial domain adaptation (Ganin et al., 2016) featuring:
1. Custom PyTorch autograd Gradient Reversal Layer (GRL)
2. Dual-head neural architecture: Feature Extractor, Threat Classifier, Domain Discriminator
3. Unsupervised adversarial training loop without target domain task labels

Operationalizes requirement DA-02 and decision D-04.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

logger = logging.getLogger(__name__)


class GradientReversalFunction(torch.autograd.Function):
    """
    Autograd function implementing the Gradient Reversal Layer.
    Forward: identity mapping.
    Backward: scales gradient by -alpha.
    """

    @staticmethod
    def forward(ctx: Any, x: torch.Tensor, alpha: float) -> torch.Tensor:
        ctx.alpha = float(alpha)
        return x.view_as(x)

    @staticmethod
    def backward(ctx: Any, grad_output: torch.Tensor) -> tuple[torch.Tensor, None]:
        return grad_output.neg() * ctx.alpha, None


class GradientReversalLayer(nn.Module):
    """PyTorch module wrapper for GradientReversalFunction."""

    def __init__(self, alpha: float = 1.0) -> None:
        super().__init__()
        self.alpha = float(alpha)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return GradientReversalFunction.apply(x, self.alpha)

    def set_alpha(self, alpha: float) -> None:
        self.alpha = float(alpha)


class DANNNetwork(nn.Module):
    """
    Dual-head Domain-Adversarial Neural Network.
    """

    def __init__(
        self,
        input_dim: int = 77,
        hidden_dim: int = 64,
        latent_dim: int = 32,
        dropout: float = 0.2,
    ) -> None:
        super().__init__()
        self.input_dim = input_dim

        # Feature Extractor G_f
        self.feature_extractor = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.BatchNorm1d(hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, latent_dim),
            nn.BatchNorm1d(latent_dim),
            nn.ReLU(),
        )

        # Threat Label Classifier G_y
        self.threat_classifier = nn.Sequential(
            nn.Linear(latent_dim, 16),
            nn.ReLU(),
            nn.Linear(16, 1),
        )

        # Domain Discriminator G_d with GRL
        self.grl = GradientReversalLayer(alpha=1.0)
        self.domain_discriminator = nn.Sequential(
            nn.Linear(latent_dim, 16),
            nn.ReLU(),
            nn.Linear(16, 1),
        )

    def forward(
        self,
        x: torch.Tensor,
        alpha: float = 1.0,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """
        Forward pass producing threat logits and domain logits.
        """
        self.grl.set_alpha(alpha)
        features = self.feature_extractor(x)
        threat_logits = self.threat_classifier(features)
        reversed_features = self.grl(features)
        domain_logits = self.domain_discriminator(reversed_features)
        return threat_logits, domain_logits

    def extract_features(self, x: torch.Tensor) -> torch.Tensor:
        """Extract latent representation f = G_f(x)."""
        return self.feature_extractor(x)


class DANNTrainer:
    """
    Unsupervised adversarial domain adaptation trainer.
    Trains feature extractor to be discriminative on source task while domain-invariant.
    """

    def __init__(
        self,
        input_dim: int = 77,
        hidden_dim: int = 64,
        latent_dim: int = 32,
        lr: float = 1e-3,
        weight_decay: float = 1e-4,
        epochs: int = 15,
        batch_size: int = 64,
        random_state: int = 42,
    ) -> None:
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.latent_dim = latent_dim
        self.lr = lr
        self.weight_decay = weight_decay
        self.epochs = epochs
        self.batch_size = batch_size
        self.random_state = random_state

        torch.manual_seed(random_state)
        np.random.seed(random_state)

        self.model = DANNNetwork(
            input_dim=input_dim,
            hidden_dim=hidden_dim,
            latent_dim=latent_dim,
        )
        self.scaler = StandardScaler()
        self.is_fitted: bool = False

    def _to_numpy(self, X: np.ndarray | pd.DataFrame) -> np.ndarray:
        if isinstance(X, pd.DataFrame):
            num_df = X.select_dtypes(include=np.number)
            arr = num_df.to_numpy(dtype=np.float32)
        else:
            arr = np.asarray(X, dtype=np.float32)
        return np.nan_to_num(arr, nan=0.0, posinf=1e6, neginf=-1e6)

    def fit(
        self,
        X_source: np.ndarray | pd.DataFrame,
        y_source: np.ndarray | pd.Series,
        X_target_unlabeled: np.ndarray | pd.DataFrame,
    ) -> "DANNTrainer":
        """
        Execute unsupervised domain-adversarial training.
        Target labels are strictly neither passed nor used.
        """
        Xs = self._to_numpy(X_source)
        Xt = self._to_numpy(X_target_unlabeled)
        ys = np.asarray(y_source, dtype=np.float32).reshape(-1, 1)

        # Fit scaler on source features and standardize both domains
        Xs_norm = self.scaler.fit_transform(Xs).astype(np.float32)
        Xt_norm = self.scaler.transform(Xt).astype(np.float32)

        # PyTorch DataLoaders
        source_dataset = TensorDataset(torch.from_numpy(Xs_norm), torch.from_numpy(ys))
        target_dataset = TensorDataset(torch.from_numpy(Xt_norm))

        source_loader = DataLoader(
            source_dataset, batch_size=self.batch_size, shuffle=True, drop_last=len(source_dataset) > self.batch_size
        )
        target_loader = DataLoader(
            target_dataset, batch_size=self.batch_size, shuffle=True, drop_last=len(target_dataset) > self.batch_size
        )

        optimizer = torch.optim.AdamW(
            self.model.parameters(),
            lr=self.lr,
            weight_decay=self.weight_decay,
        )
        bce_loss = nn.BCEWithLogitsLoss()

        self.model.train()
        n_batches = min(len(source_loader), len(target_loader))
        if n_batches == 0:
            # Fallback if dataset very small
            source_loader = DataLoader(source_dataset, batch_size=self.batch_size, shuffle=False)
            target_loader = DataLoader(target_dataset, batch_size=self.batch_size, shuffle=False)
            n_batches = 1

        for epoch in range(self.epochs):
            # Dynamic adaptation schedule for GRL alpha: alpha_p = 2 / (1 + exp(-10*p)) - 1
            p = float(epoch) / float(max(1, self.epochs))
            alpha = float(2.0 / (1.0 + np.exp(-10.0 * p)) - 1.0)

            src_iter = iter(source_loader)
            tgt_iter = iter(target_loader)

            for _ in range(n_batches):
                try:
                    x_s, y_s = next(src_iter)
                except StopIteration:
                    src_iter = iter(source_loader)
                    x_s, y_s = next(src_iter)

                try:
                    (x_t,) = next(tgt_iter)
                except StopIteration:
                    tgt_iter = iter(target_loader)
                    (x_t,) = next(tgt_iter)

                batch_s = len(x_s)
                batch_t = len(x_t)

                # Source pass: threat loss + source domain loss (domain=0)
                threat_logits_s, domain_logits_s = self.model(x_s, alpha=alpha)
                loss_threat = bce_loss(threat_logits_s, y_s)
                domain_labels_s = torch.zeros((batch_s, 1), dtype=torch.float32)
                loss_domain_s = bce_loss(domain_logits_s, domain_labels_s)

                # Target pass: unlabeled threat, target domain loss (domain=1)
                _, domain_logits_t = self.model(x_t, alpha=alpha)
                domain_labels_t = torch.ones((batch_t, 1), dtype=torch.float32)
                loss_domain_t = bce_loss(domain_logits_t, domain_labels_t)

                # Total loss
                total_loss = loss_threat + 0.5 * (loss_domain_s + loss_domain_t)

                optimizer.zero_grad()
                total_loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=5.0)
                optimizer.step()

        self.is_fitted = True
        return self

    def predict_risk(self, X_target: np.ndarray | pd.DataFrame) -> np.ndarray:
        """Predict continuous threat risk scores in [0.0, 1.0] on target network flows."""
        if not self.is_fitted:
            raise ValueError("DANNTrainer is not fitted yet.")

        Xt = self._to_numpy(X_target)
        Xt_norm = self.scaler.transform(Xt).astype(np.float32)

        self.model.eval()
        with torch.no_grad():
            x_tensor = torch.from_numpy(Xt_norm)
            threat_logits, _ = self.model(x_tensor, alpha=0.0)
            probs = torch.sigmoid(threat_logits).squeeze(-1).cpu().numpy()

        return np.asarray(probs, dtype=float)

    def evaluate(
        self,
        X_target_test: np.ndarray | pd.DataFrame,
        y_target_test: np.ndarray | pd.Series,
        threshold: float | str = "optimal",
    ) -> dict[str, float]:
        """
        Evaluate zero-shot attack detection performance on held-out target test flows.
        """
        y_test = np.asarray(y_target_test, dtype=int).ravel()
        y_scores = self.predict_risk(X_target_test)

        if isinstance(threshold, str) and threshold.lower() == "optimal":
            if len(np.unique(y_test)) > 1:
                precisions, recalls, thresholds = precision_recall_curve(y_test, y_scores)
                f1_scores = np.where(
                    (precisions + recalls) > 0, 2 * precisions * recalls / (precisions + recalls), 0.0
                )
                best_idx = int(np.argmax(f1_scores))
                effective_threshold = float(thresholds[best_idx]) if best_idx < len(thresholds) else 0.5
            else:
                effective_threshold = 0.5
        else:
            effective_threshold = float(threshold)

        y_pred = (y_scores >= effective_threshold).astype(int)

        f1 = float(f1_score(y_test, y_pred, zero_division=0.0))
        precision = float(precision_score(y_test, y_pred, zero_division=0.0))
        recall = float(recall_score(y_test, y_pred, zero_division=0.0))

        try:
            if len(np.unique(y_test)) > 1:
                pr_auc = float(average_precision_score(y_test, y_scores))
                roc_auc = float(roc_auc_score(y_test, y_scores))
            else:
                pr_auc = 0.0
                roc_auc = 0.5
        except Exception:
            pr_auc = 0.0
            roc_auc = 0.5

        return {
            "f1": f1,
            "precision": precision,
            "recall": recall,
            "pr_auc": pr_auc,
            "roc_auc": roc_auc,
            "threshold": effective_threshold,
            "sample_count": float(len(y_test)),
        }

