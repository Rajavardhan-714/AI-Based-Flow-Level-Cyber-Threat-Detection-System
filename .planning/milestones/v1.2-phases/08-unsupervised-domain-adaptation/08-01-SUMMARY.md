# Plan 08-01 Summary: Statistical Domain Adaptation (CORAL & MMD)

**Phase:** 08-unsupervised-domain-adaptation
**Plan:** 01
**Status:** Complete ✅
**Completed:** 2026-11-06

---

## What Was Done

1. **Analytical CORAL Whitening & Coloring Transformation (`src/models/coral_adapter.py`):**
   - Implemented `CORALAdapter` with closed-form covariance alignment.
   - Solves $C_S = \text{Cov}(X_S) + \lambda I$ and $C_T = \text{Cov}(X_T) + \lambda I$ using Tikhonov identity regularization ($\lambda = 1.0$) and symmetric eigendecomposition.
   - Computes transformation operator $A = C_S^{-1/2} C_T^{1/2}$ and maps source feature vectors into target covariance space: $X_S^* = (X_S - \mu_S) A + \mu_T$.
   - Strictly unsupervised: target labels are neither required nor accessed during fitting.

2. **Multi-Scale Gaussian RBF Maximum Mean Discrepancy (MMD) (`src/models/coral_adapter.py`):**
   - Implemented `compute_multiscale_rbf_kernel` and `compute_mmd`.
   - Uses a mixture of 5 RBF kernels across bandwidth multipliers $\sigma \in \{0.1, 0.5, 1.0, 2.0, 5.0\} \times \sigma_{\text{median}}$ with pooled base bandwidth estimation.
   - Accurately measures RKHS distribution divergence between source and target datasets.

3. **Downstream Threat Classifier & Divergence Reduction (`src/models/coral_adapter.py`):**
   - Built `CORALThreatClassifier` combining CORAL feature transformation with an XGBoost threat classifier.
   - Computes Frobenius covariance distance reduction and MMD reduction before vs after adaptation.
   - Evaluates zero-shot threat detection directly on held-out target test splits.

4. **Automated Unit Tests (`tests/test_coral_adapter.py`):**
   - Unit tests covering covariance alignment, MMD discrepancy calculation, and end-to-end classifier training with divergence reduction.
   - All 3 tests passed in 4.99s.

---

## Verification

```bash
.\.venv\Scripts\pytest tests/test_coral_adapter.py -v
```
Output:
```
======================== 3 passed, 1 warning in 4.99s =========================
```

---

## Artifacts Created / Modified

- `src/models/coral_adapter.py`: Analytical CORAL whitening/coloring transformer, multi-scale MMD metric engine, and `CORALThreatClassifier`.
- `tests/test_coral_adapter.py`: Unit test suite verifying covariance alignment, MMD calculations, and zero-shot evaluation.

