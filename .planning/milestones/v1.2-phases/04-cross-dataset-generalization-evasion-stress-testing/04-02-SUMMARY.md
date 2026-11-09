---
phase: 04-cross-dataset-generalization-evasion-stress-testing
plan: 02
subsystem: evaluation
tags: [cross-dataset, generalization, zero-shot, unsw-nb15, cic-ids2017, domain-shift]
provides:
  - Common flow feature space alignment (11 features) across CIC-IDS2017 and UNSW-NB15
  - Zero-shot transfer evaluation metrics comparing D1 test performance with D2 target distribution
  - cross_dataset_results.json artifact
affects:
  - EVAL-03 requirement verification
actuals:
  tasks: 1
  commits: 1
tech-stack:
  added: []
  patterns: [feature-space-mapping, zero-shot-cross-dataset-evaluation]
key-files:
  created:
    - evaluation_results/cross_dataset_results.json
  modified:
    - src/features/cross_dataset_split.py
key-decisions:
  - Aligned 11 common flow features: duration_s, fwd_pkts, bwd_pkts, packets_per_sec, fwd_pkt_share, no_reply, mean_iat_s, and one-hot proto_mapped (tcp, udp, icmp, other).
  - Evaluated zero-shot transfer without target fine-tuning to establish the lower bound under dataset shift.
duration: 3min
completed: 2026-11-03
status: complete
---

# Plan 04-02 Summary: Cross-Dataset Generalization on UNSW-NB15

**Evaluated cross-dataset transferability by testing models trained on CIC-IDS2017 against mapped features from the UNSW-NB15 benchmark dataset.**

## Accomplishments
- Aligned 11 common flow features across 2,231,184 filtered rows from CIC-IDS2017 (D1) and 257,673 filtered rows from UNSW-NB15 (D2).
- Normalized feature representations using log1p transforms and standard scaling fitted on D1 train.
- Trained XGBoost on D1 mapped features and verified zero-shot transfer performance on D2.
- Produced `evaluation_results/cross_dataset_results.json`.
- Quantified domain shift degradation: D1 test achieves F1 of 0.9271 (ROC-AUC 0.9934, PR-AUC 0.9683), whereas zero-shot transfer on UNSW-NB15 collapses to F1 of 0.0056 (ROC-AUC 0.3743, PR-AUC 0.5774), demonstrating that flow-level statistical features without domain adaptation do not readily generalize across disparate network capture environments.

## Verification
- `evaluation_results/cross_dataset_results.json` records precision, recall, F1, and AUC for both source and target sets.
- Feature mapping executed with zero schema misalignment.

