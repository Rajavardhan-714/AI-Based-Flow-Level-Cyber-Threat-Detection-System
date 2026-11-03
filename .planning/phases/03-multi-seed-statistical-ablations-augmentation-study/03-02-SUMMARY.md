---
phase: 03-multi-seed-statistical-ablations-augmentation-study
plan: 02
subsystem: evaluation
tags: [quality-gate, tstr, statistical-synthesis, ablation-summary]
provides:
  - 5-seed mean ± std aggregation table in ablation_summary_table.csv
  - Discriminator AUC quality gate evaluations across SMOTE, CTGAN, TVAE, and GaussianCopula
  - Clear empirical verdict comparing classical vs deep generative augmentation
affects:
  - Phase 3 completion and Phase 4 cross-dataset planning
actuals:
  tokens: 1800
  tasks: 2
  commits: 0
tech-stack:
  added: []
  patterns: [real-vs-synthetic discriminator, Kolmogorov-Smirnov distribution check, empirical ablation synthesis]
key-files:
  created:
    - reports/aug_checkpoints/ablation_summary_table.csv
  modified: []
key-decisions:
  - Confirmed SMOTE passes the synthetic quality gate (discriminator AUC 0.51–0.69 <= 0.95, KS < 0.025).
  - Documented that CTGAN, TVAE, and GaussianCopula fail the synthetic discriminator gate (AUC ~1.00), demonstrating significant distribution shift that does not beat Random Oversampling or SMOTE in 5-seed macro-F1.
duration: 2min
completed: 2026-11-03
status: complete
---

# Plan 03-02 Summary: Synthetic Quality Gate Verification & Statistical Synthesis

**Aggregated 5-seed statistical ablation tables and evaluated synthetic quality gate criteria across all generators.**

## Key Findings & Accomplishments

### 1. 5-Seed Statistical Benchmark Synthesis (`ablation_summary_table.csv`)
- **Random Forest (RF):**
  - **C6 (Real + ROS):** Macro-F1 = **0.8999 ± 0.0006** (Binary FPR = 0.0012)
  - **C2 (Real + SMOTE):** Macro-F1 = **0.8965 ± 0.0013** (Binary FPR = 0.0012)
  - **C1 (Real + CappedWeights):** Macro-F1 = **0.8853 ± 0.0031** (Binary FPR = 0.0015)
  - **C0 (Real Unweighted Baseline):** Macro-F1 = **0.8853 ± 0.0022** (Binary FPR = 0.0012)
- **XGBoost (XGB):**
  - **C0 (Real Unweighted):** Macro-F1 = **0.8886 ± 0.0081**
  - **C1 (Capped Weights):** Macro-F1 = **0.8859 ± 0.0028**
  - **C2 (SMOTE):** Macro-F1 = **0.8809 ± 0.0023**
  - **C6 (ROS):** Macro-F1 = **0.8762 ± 0.0191**

### 2. Synthetic Quality Gate Evaluation (`synth_quality_fresh.json`)
- **SMOTE:** Passed discriminator gate with **AUC 0.509–0.698** (well below the 0.95 threshold) and low mean KS divergence (**0.005–0.024**).
- **Deep Generative Models (CTGAN, TVAE, GaussianCopula):** Failed discriminator gate (**AUC $\approx$ 0.999–1.000**, mean KS 0.15–0.46), explaining why complex generative tabular sampling does not outperform disciplined sampling (SMOTE/ROS) for flow-level intrusion detection.

## Files Created
- `reports/aug_checkpoints/ablation_summary_table.csv` — CSV summary of 5-seed mean ± std metrics across all conditions and models.

