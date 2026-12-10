# Phase 22 Research: Safe Artifact Promotion & Rollback

**Phase:** 22 — Safe Artifact Promotion & Rollback (milestone v1.5)
**Requirements:** ROLL-01, ROLL-02
**Researched:** 2026-12-08

---

## Findings

1. **Staged Candidate Directory:** Produced by `retrain_from_captured_csv()` (Phase 20) + `evaluate_candidate_dir()` (Phase 21) with `supervised_xgb.joblib`, `ueba_isoforest.joblib`, `scaler.joblib`, `threshold_calibration.json`, `retrain_manifest.json`, and optional `evaluation_report.json`.
2. **Atomic Promotion (`ROLL-01`):** Copy candidate files into a hidden `.staging_<id>` directory on the same filesystem as `prod_dir`, write `active_manifest.json` (including SHA-256 hashes, `model_id`, `promoted_at`, and `previous_backup` path), snapshot any existing `prod_dir` into `.backups/`, and swap atomically.
3. **Rollback (`ROLL-02`):** Read `previous_backup` from `active_manifest.json` (or explicit `backup_dir`), stage the backup, and atomically restore `prod_dir`.
