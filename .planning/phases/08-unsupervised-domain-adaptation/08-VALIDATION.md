---
phase: "8"
slug: "unsupervised-domain-adaptation"
status: draft
nyquist_compliant: true
wave_0_complete: false
created: "2026-11-06"
---

# Phase 8 — Validation Strategy: Unsupervised & Adversarial Domain Adaptation

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.2.2 |
| **Config file** | default discovery / pyproject.toml |
| **Quick run command** | `.\.venv\Scripts\pytest tests/test_coral_adapter.py tests/test_dann_model.py -q` |
| **Full suite command** | `.\.venv\Scripts\pytest tests/test_coral_adapter.py tests/test_dann_model.py tests/test_domain_adaptation_benchmark.py -q` |
| **Estimated runtime** | ~18 seconds |

---

## Sampling Rate

- **After every task commit:** Run quick test suite
- **After every plan wave:** Run full Phase 8 test suite
- **Before phase sign-off:** Full suite must be green
- **Max feedback latency:** 20 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | Fails When | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|------------|-------------|--------|
| 08-01-01 | 01 | 1 | DA-01 | T-08-01 | Analytical CORAL whitening & coloring transforms source covariance to target | unit | `.\.venv\Scripts\pytest tests/test_coral_adapter.py -k test_coral_covariance_alignment -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 08-01-02 | 01 | 1 | DA-01, DA-03 | T-08-02 | Multi-scale Gaussian RBF MMD metric computes valid non-negative discrepancy | unit | `.\.venv\Scripts\pytest tests/test_coral_adapter.py -k test_mmd_discrepancy_calculation -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 08-01-03 | 01 | 1 | DA-01, DA-03 | T-08-01 | CORAL adaptation reduces covariance Frobenius distance and MMD on target data | unit | `.\.venv\Scripts\pytest tests/test_coral_adapter.py -k test_coral_divergence_reduction -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 08-02-01 | 02 | 2 | DA-02 | T-08-03 | Gradient Reversal Layer reverses backward gradient by exact scalar multiplier | unit | `.\.venv\Scripts\pytest tests/test_dann_model.py -k test_grl_gradient_reversal -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 08-02-02 | 02 | 2 | DA-02 | T-08-03 | DANN forward pass produces label logits and domain logits with correct shapes | unit | `.\.venv\Scripts\pytest tests/test_dann_model.py -k test_dann_forward_shapes -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 08-02-03 | 02 | 2 | DA-02 | T-08-04 | DANN trainer executes unsupervised adaptation without consuming target labels | unit | `.\.venv\Scripts\pytest tests/test_dann_model.py -k test_dann_unsupervised_training -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 08-03-01 | 03 | 3 | DA-03 | T-08-05 | Multi-seed adaptation benchmark runs across seeds [42, 123, 456] | integration | `.\.venv\Scripts\pytest tests/test_domain_adaptation_benchmark.py -k test_adaptation_runner_execution -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 08-03-02 | 03 | 3 | DA-03 | T-08-05 | Divergence reduction metrics and zero-shot attack detection verified | integration | `.\.venv\Scripts\pytest tests/test_domain_adaptation_benchmark.py -k test_adaptation_divergence_metrics -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 08-03-03 | 03 | 3 | DA-03 | T-08-06 | Reproducible benchmark artifacts (JSON & Markdown) persisted | integration | `.\.venv\Scripts\pytest tests/test_domain_adaptation_benchmark.py -k test_adaptation_artifacts_integrity -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `src/models/coral_adapter.py` — analytical CORAL transformation and multi-scale MMD discrepancy calculator
- [ ] `src/models/dann_model.py` — PyTorch DANN architecture with Gradient Reversal Layer and unsupervised domain trainer
- [ ] `scripts/run_domain_adaptation_benchmark.py` — multi-seed benchmark runner for statistical & adversarial adaptation
- [ ] `tests/test_coral_adapter.py` — unit tests for CORAL and MMD
- [ ] `tests/test_dann_model.py` — unit tests for DANN and GRL
- [ ] `tests/test_domain_adaptation_benchmark.py` — integration tests for adaptation benchmark and divergence reduction

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify and `<fails_when>`
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 20s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-11-06

