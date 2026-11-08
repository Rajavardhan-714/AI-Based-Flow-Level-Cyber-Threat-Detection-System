---
phase: "7"
slug: "fine-tuned-target-transfer-learning"
status: draft
nyquist_compliant: true
wave_0_complete: false
created: "2026-11-06"
---

# Phase 7 — Validation Strategy: Fine-Tuned Target Transfer Learning

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.2.2 |
| **Config file** | default discovery / pyproject.toml |
| **Quick run command** | `.\.venv\Scripts\pytest tests/test_transfer_trainer.py tests/test_ueba_adapter.py -q` |
| **Full suite command** | `.\.venv\Scripts\pytest tests/test_transfer_trainer.py tests/test_ueba_adapter.py tests/test_transfer_benchmark.py -q` |
| **Estimated runtime** | ~14 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.\.venv\Scripts\pytest tests/test_transfer_trainer.py tests/test_ueba_adapter.py -q`
- **After every plan wave:** Run full Phase 7 test suite
- **Before phase sign-off:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | Fails When | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|------------|-------------|--------|
| 07-01-01 | 01 | 1 | XFER-01 | T-07-01 | Target supervised retrainer fits fresh XGBoost on aligned features | unit | `.\.venv\Scripts\pytest tests/test_transfer_trainer.py -k test_retrain_target_model -v` | non-zero exit code or pytest test failure | ❌ W0 | ⬜ pending |
| 07-01-02 | 01 | 1 | XFER-01 | T-07-01 | Warm-start fine-tuner continues booster with reduced learning rate | unit | `.\.venv\Scripts\pytest tests/test_transfer_trainer.py -k test_warm_start_fine_tuning -v` | non-zero exit code or pytest test failure | ❌ W0 | ⬜ pending |
| 07-01-03 | 01 | 1 | XFER-01 | T-07-02 | Sample efficiency curves evaluate at 10%, 25%, 50%, 100% budgets | unit | `.\.venv\Scripts\pytest tests/test_transfer_trainer.py -k test_sample_efficiency_curve -v` | non-zero exit code or pytest test failure | ❌ W0 | ⬜ pending |
| 07-02-01 | 02 | 2 | XFER-02 | T-07-03 | UEBA adapter isolates benign-only target flows strictly | unit | `.\.venv\Scripts\pytest tests/test_ueba_adapter.py -k test_benign_traffic_isolation -v` | non-zero exit code or pytest test failure | ❌ W0 | ⬜ pending |
| 07-02-02 | 02 | 2 | XFER-02 | T-07-03 | Quantile risk re-calibration normalizes target scores to [0, 1] | unit | `.\.venv\Scripts\pytest tests/test_ueba_adapter.py -k test_risk_recalibration_bounds -v` | non-zero exit code or pytest test failure | ❌ W0 | ⬜ pending |
| 07-02-03 | 02 | 2 | XFER-02 | T-07-04 | End-to-end UEBA adaptation across all 4 datasets completes cleanly | unit | `.\.venv\Scripts\pytest tests/test_ueba_adapter.py -k test_adapt_all_four_datasets -v` | non-zero exit code or pytest test failure | ❌ W0 | ⬜ pending |
| 07-03-01 | 03 | 3 | XFER-01, XFER-02 | T-07-05 | Multi-seed benchmark runner executes over seeds [42, 123, 456] | integration | `.\.venv\Scripts\pytest tests/test_transfer_benchmark.py -k test_multiseed_runner_execution -v` | non-zero exit code or pytest test failure | ❌ W0 | ⬜ pending |
| 07-03-02 | 03 | 3 | XFER-01 | T-07-06 | Negative transfer metrics and delta analysis calculated accurately | integration | `.\.venv\Scripts\pytest tests/test_transfer_benchmark.py -k test_negative_transfer_metrics -v` | non-zero exit code or pytest test failure | ❌ W0 | ⬜ pending |
| 07-03-03 | 03 | 3 | XFER-01, XFER-02 | T-07-05 | Reproducible benchmark artifacts (JSON & Markdown) persisted | integration | `.\.venv\Scripts\pytest tests/test_transfer_benchmark.py -k test_benchmark_artifacts_integrity -v` | non-zero exit code or pytest test failure | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `src/models/transfer_trainer.py` — supervised transfer and sample-efficiency trainer
- [ ] `src/models/ueba_adapter.py` — benign-only behavioral anomaly adapter
- [ ] `scripts/run_transfer_benchmark.py` — multi-seed benchmark evaluation CLI
- [ ] `tests/test_transfer_trainer.py` — supervised transfer unit tests
- [ ] `tests/test_ueba_adapter.py` — unsupervised UEBA adaptation unit tests
- [ ] `tests/test_transfer_benchmark.py` — transfer benchmark integration tests

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify and `<fails_when>`
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 15s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-11-06

