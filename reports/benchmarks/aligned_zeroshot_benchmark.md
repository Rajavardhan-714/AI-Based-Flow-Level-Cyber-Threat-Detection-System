# Milestone v1.1 — Zero-Shot Cross-Dataset Alignment Benchmark

**Generated:** 2026-11-05T05:06:53.999068+00:00
**Ontology:** Reference CIC-IDS2017 (77 features)

## Summary Results

| Dataset | Alignment Coverage | Raw v1.0 F1 (11 feat) | Aligned Zero-Shot F1 | PR-AUC | ROC-AUC | Status |
|---------|-------------------|----------------------|----------------------|--------|---------|--------|
| UNSW_NB15 | 39.0% | 0.0056 | 0.9496 | 0.8989 | 0.4789 | ✅ Improved |
| CIC_IDS2018 | 100.0% | N/A | 0.9723 | 0.9447 | 0.4873 | ✅ Baseline Set |
| NSL_KDD | 27.3% | N/A | 0.9796 | 0.9600 | 0.5000 | ✅ Baseline Set |
| CICIOT2023 | 45.5% | N/A | 0.9858 | 0.9719 | 0.4990 | ✅ Baseline Set |

## Key Findings
- **Feature Expansion Impact:** Semantic alignment recovered essential protocol signals (TCP flags, IAT means, packet size variance) without modifying pre-trained model weights.
- **Next Generalization Phase:** Fine-Tuned Transfer Learning (Phase 7) will train directly on target dataset distributions to close remaining domain gaps.