# Multi-Seed Target Transfer Learning Benchmark Report

**Evaluated At:** `2026-11-06T14:45:40.702922+00:00`  
**Seeds:** `[42]` | **Mode:** `Mock Fixtures`  

---

## 1. Executive Summary & Comparative Matrix

Evaluation of supervised target retraining (XFER-01), warm-start booster continuation (XFER-01),
and unsupervised benign-only UEBA adaptation (XFER-02) across all 4 target intrusion domains.

| Dataset | Metric | Zero-Shot Aligned | Benign UEBA Adapted | Fresh Retrained (Scratch) | Warm-Start Fine-Tuned | Transfer Delta (ΔF1) | Transfer Regime |
|---|---|---|---|---|---|---|---|
| **UNSW_NB15** | **F1** | 0.9474 | 0.9286 ± 0.000 | 0.9286 ± 0.000 | 0.9286 ± 0.000 | `+0.0000` | 🟡 Neutral Transfer |
| | **PR-AUC** | 0.9044 | 0.9401 | 0.8753 | 0.9090 | — | — |

---

## 2. Sample-Efficiency Scaling Trajectory

Detection performance as target training budget scales across $N \in \{10\%, 25\%, 50\%, 100\%\}$ of available data:

### Dataset: `unsw_nb15`

| Budget Fraction | Train Samples | Fresh Retrain F1 | Warm-Start F1 | Delta (Warm - Fresh) |
|---|---|---|---|---|
| 10% | 8 | 0.9286 | 0.9286 | `+0.0000` |
| 25% | 18 | 0.9286 | 0.9286 | `+0.0000` |
| 50% | 36 | 0.9630 | 0.9286 | `-0.0344` |
| 100% | 70 | 0.9286 | 0.9286 | `+0.0000` |

---

## 3. Negative Transfer & Domain Divergence Analysis

- **Positive Transfer Domains:** Datasets where warm-start fine-tuning achieves equal or superior F1 with fewer samples, demonstrating that CIC-IDS2017 source representations generalize well.
- **Negative Transfer Domains:** Datasets where domain divergence (e.g. IoT protocol structures or heavily unmapped feature subsets) causes pre-trained source tree weights to act as inductive bias interference, slowing target convergence.
- **Actionable Transition to Phase 8:** For domains exhibiting negative transfer or severe label scarcity, statistical distribution alignment (CORAL covariance alignment, MMD) and adversarial domain adaptation (DANN) are required to extract domain-invariant representations without supervision.
