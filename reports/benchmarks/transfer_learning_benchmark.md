# Multi-Seed Target Transfer Learning Benchmark Report

**Evaluated At:** `2026-11-06T02:39:46.411267+00:00`  
**Seeds:** `[42, 123, 456]` | **Mode:** `Mock Fixtures`  

---

## 1. Executive Summary & Comparative Matrix

Evaluation of supervised target retraining (XFER-01), warm-start booster continuation (XFER-01),
and unsupervised benign-only UEBA adaptation (XFER-02) across all 4 target intrusion domains.

| Dataset | Metric | Zero-Shot Aligned | Benign UEBA Adapted | Fresh Retrained (Scratch) | Warm-Start Fine-Tuned | Transfer Delta (ΔF1) | Transfer Regime |
|---|---|---|---|---|---|---|---|
| **UNSW_NB15** | **F1** | 0.9496 | 0.9453 ± 0.006 | 0.9490 ± 0.006 | 0.9453 ± 0.006 | `-0.0037` | 🟡 Neutral Transfer |
| | **PR-AUC** | 0.8989 | 0.8912 | 0.9060 | 0.8942 | — | — |
| **CIC_IDS2018** | **F1** | 0.9723 | 0.9773 ± 0.000 | 0.9773 ± 0.000 | 0.9773 ± 0.000 | `+0.0000` | 🟡 Neutral Transfer |
| | **PR-AUC** | 0.9447 | 0.9587 | 0.9739 | 0.9694 | — | — |
| **NSL_KDD** | **F1** | 0.9796 | 0.9811 ± 0.005 | 0.9811 ± 0.005 | 0.9811 ± 0.005 | `+0.0000` | 🟡 Neutral Transfer |
| | **PR-AUC** | 0.9600 | 0.9841 | 0.9548 | 0.9724 | — | — |
| **CICIOT2023** | **F1** | 0.9858 | 0.4299 ± 0.165 | 1.0000 ± 0.000 | 0.0000 ± 0.000 | `-1.0000` | 🔴 Negative Transfer |
| | **PR-AUC** | 0.9719 | 0.0000 | 0.0000 | 0.0000 | — | — |

---

## 2. Sample-Efficiency Scaling Trajectory

Detection performance as target training budget scales across $N \in \{10\%, 25\%, 50\%, 100\%\}$ of available data:

### Dataset: `unsw_nb15`

| Budget Fraction | Train Samples | Fresh Retrain F1 | Warm-Start F1 | Delta (Warm - Fresh) |
|---|---|---|---|---|
| 10% | 21 | 0.9412 | 0.9412 | `+0.0000` |
| 25% | 53 | 0.9412 | 0.9412 | `+0.0000` |
| 50% | 105 | 0.9412 | 0.9412 | `+0.0000` |
| 100% | 210 | 0.9524 | 0.9412 | `-0.0112` |

### Dataset: `cic_ids2018`

| Budget Fraction | Train Samples | Fresh Retrain F1 | Warm-Start F1 | Delta (Warm - Fresh) |
|---|---|---|---|---|
| 10% | 22 | 0.9773 | 0.9773 | `+0.0000` |
| 25% | 52 | 0.9773 | 0.9773 | `+0.0000` |
| 50% | 104 | 0.9773 | 0.9773 | `+0.0000` |
| 100% | 210 | 0.9773 | 0.9773 | `+0.0000` |

### Dataset: `nsl_kdd`

| Budget Fraction | Train Samples | Fresh Retrain F1 | Warm-Start F1 | Delta (Warm - Fresh) |
|---|---|---|---|---|
| 10% | 22 | 0.9773 | 0.9773 | `+0.0000` |
| 25% | 53 | 0.9773 | 0.9773 | `+0.0000` |
| 50% | 105 | 0.9773 | 0.9773 | `+0.0000` |
| 100% | 210 | 0.9773 | 0.9773 | `+0.0000` |

### Dataset: `ciciot2023`

| Budget Fraction | Train Samples | Fresh Retrain F1 | Warm-Start F1 | Delta (Warm - Fresh) |
|---|---|---|---|---|
| 10% | 23 | 1.0000 | 0.0000 | `-1.0000` |
| 25% | 54 | 1.0000 | 0.0000 | `-1.0000` |
| 50% | 106 | 1.0000 | 0.0000 | `-1.0000` |
| 100% | 210 | 1.0000 | 0.0000 | `-1.0000` |

---

## 3. Negative Transfer & Domain Divergence Analysis

- **Positive Transfer Domains:** Datasets where warm-start fine-tuning achieves equal or superior F1 with fewer samples, demonstrating that CIC-IDS2017 source representations generalize well.
- **Negative Transfer Domains:** Datasets where domain divergence (e.g. IoT protocol structures or heavily unmapped feature subsets) causes pre-trained source tree weights to act as inductive bias interference, slowing target convergence.
- **Actionable Transition to Phase 8:** For domains exhibiting negative transfer or severe label scarcity, statistical distribution alignment (CORAL covariance alignment, MMD) and adversarial domain adaptation (DANN) are required to extract domain-invariant representations without supervision.
