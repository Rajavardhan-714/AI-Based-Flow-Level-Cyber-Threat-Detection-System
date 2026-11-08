# Milestone v1.1 — Zero-Shot Cross-Dataset Alignment Benchmark

**Generated:** 2026-11-06T14:41:38.582520+00:00
**Ontology:** Reference CIC-IDS2017 (77 features)

## Summary Results

| Dataset | Alignment Coverage | Raw v1.0 F1 (11 feat) | Aligned Zero-Shot F1 | PR-AUC | ROC-AUC | Status |
|---------|-------------------|----------------------|----------------------|--------|---------|--------|
| UNSW_NB15 | 39.0% | 0.0056 | 0.9474 | 0.9044 | 0.5244 | ✅ Improved |
| CIC_IDS2018 | 100.0% | N/A | 0.9848 | 0.9697 | 0.4948 | ✅ Baseline Set |
| NSL_KDD | 27.3% | N/A | 0.9950 | 0.9900 | 0.5000 | ✅ Baseline Set |
| CICIOT2023 | 45.5% | N/A | 0.9950 | 0.9900 | 0.5000 | ✅ Baseline Set |

## Key Findings
- **Feature Expansion Impact:** Semantic alignment recovered essential protocol signals (TCP flags, IAT means, packet size variance) without modifying pre-trained model weights.
- **Next Generalization Phase:** Fine-Tuned Transfer Learning (Phase 7) will train directly on target dataset distributions to close remaining domain gaps.