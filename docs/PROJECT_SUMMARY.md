# Sentinel AI — Project Summary

**One line:** an end-to-end AI system that scores network flows for cyber-threat risk, built on CIC-IDS2017, hardened with synthetic data and adversarial training, served by a FastAPI engine, and operated through a React dashboard.

**Last updated:** 2026-12-08 (Phase 14 — Scored-Flow Capture Foundation complete)

> **What "prediction" means here.** A "prediction" is a **per-flow threat
> probability** (with a derived risk tier), not a forecast of future attacks or
> of when an attack will occur.

---

## 1. How it works (end to end)

```
Dataset → Training plane → Saved models → FastAPI service → Dashboard
CIC-IDS2017   synthetic + XGBoost/UEBA   joblib/pickle   /health /predict /stream   Monitor/Alerts/Health/Connect
```

### A. Training plane (offline, Python)

| Stage | What happens |
|---|---|
| **Ingest & split** | 8 CIC-IDS2017 parquet files cleaned, corrupted labels fixed, duplicates dropped; deterministic 70/15/15 stratified split (1.56M train rows), audited with hashes |
| **Synthetic data** | CTGAN, TVAE, GaussianCopula and SMOTE augment mid-sized minority classes; a real-vs-synthetic detector gates quality (held-out AUC ≤ 0.95); TSTR + privacy (DCR) checks |
| **Models** | `xgboost_supervised` (attack-pattern classifier) + `ueba_isolation_forest` (benign-only anomaly baseline) |
| **Risk fusion** | `RobustRiskFuser` combines the two (default weights 0.3 UEBA / 0.7 supervised, `soft_or`) into one `fused_risk` |
| **Calibration** | Thresholds (`decision_threshold`, `suspicious_lower_bound`) fitted on validation only and published as `threshold_calibration.json` |
| **Hardening** | Centroid-directed adversarial augmentation so disguised attacks stay detectable (F1 0.98 at 20% perturbation) |
| **Generalization** | Semantic feature alignment (CORAL/DANN) for zero-shot use on other datasets |

### B. Serving plane (FastAPI)

- **Startup:** loads the three artifacts from `saved_models/`, attaches a model provenance hash, opens the capture store.
- **`POST /predict`:** batch of flows (≤1000) → canonical **77-feature** vector in `CIC_IDS2017_ORDERED_FEATURES` order → XGBoost + UEBA → fusion → `is_threat`, `fused_risk`, `latency_ms`. Runs off the event loop via AnyIO threads.
- **`WebSocket /stream`:** same scoring per frame, with per-connection source authority and malformed-frame resilience.
- **`GET /health`:** engine status, model readiness, uptime, plus a `capture` block (enabled, last write, failure count, row count).
- **Capture store (Phase 14):** every scored flow persisted to SQLite (WAL) with features, scores, provenance and source (`live`/`replay`/`demo`); demo/sample traffic is stored but never training-eligible; retention caps at 100k rows / 30 days. `capture.row_count` in `/health` is maintained exactly on every write and retention pass, so it matches `data/capture/capture.db` without a manual query.

### C. Dashboard plane (React)

- Polls `/health` every 5 s (3 misses → disconnected) and loads the calibration file **fail-closed**.
- Scores traffic through `/predict` (DEV replay / "Send threats" controls).
- **Builds alerts in the browser:** flows are grouped per `src_ip` into ongoing alerts (≥60 s idle gap or 15 min max), with severity `threat` if `is_threat` or `fused_risk ≥ decision_threshold`, `suspicious` above the lower bound.
- Demo Mode is explicit and bannered; sample flows are always chip-labelled and can never claim "safe".

---

## 2. Which page does what

### Global shell (every page)

Header with engine-connection chip, **Demo Mode toggle**, top navigation (Monitor / Alerts / Health / Connect), skip-to-content link.

### Monitor — `#/monitor` (default)

The operational home screen.

- **Status hero** — current posture: idle, active threats, suspicious, or disconnected (with retry).
- **Response speed** — p95 latency gauge against the 50 ms target.
- **Recommended Actions** — "Review the active threat" plus gated demo actions; in dev builds: **Replay research fixture** and **Send threat flows** (1–100).
- **Live Flow of Recent Traffic** — last 50 classified flows, sortable by time/status, each row opens its alert.

### Alerts — `#/alerts`

The triage inbox.

- Alert cards grouped by source IP: severity, flow count, destinations, first/last seen, peak fused risk.
- **Severity filters** with live counts (All / Threat / Suspicious / Safe).
- Investigate → Alert Detail; honest empty states; sample-data labelling.

### Alert Detail — `#/alerts/:id`

One alert, explained.

- Plain-language summary and confidence.
- **Contributing signals:** XGBoost pattern match, UEBA unusual-behavior check, combined risk.
- Contributing flows, encryption/protocol details, CEF payload copy.
- Correctly reports when an alert has aged out of the 100-alert window.

### Health — `#/health`

Engine health + proof from approved benchmarks.

- Live: engine status, models loaded (`3 of 3`), uptime, last verified benchmark date.
- **Detection accuracy** (F1), **disguised attacks caught** vs unhardened baseline, **response speed** gauge (live p95 or benchmark p95).
- **Accuracy vs disguise-strength chart** and **cross-dataset zero-shot F1 table**.
- Says "unavailable" rather than inventing numbers if benchmark files are missing.

### Connect — `#/connect`

Integrations and export.

- **Where Sentinel runs:** engine status, models, uptime, model version, live response speed.
- **Send alerts to your security tools:** copy the newest alert as **JSON or CEF** (local only).
- **Delivery and endpoint:** destination/SIEM rows (demo-gated), health endpoint fact, explicit note that the browser push stream is not connected yet.
- **Example connection-alert** card for the disconnected state.

---

## 3. Run it locally

```powershell
# Backend (from repo root)
.\.venv\Scripts\python.exe -m uvicorn src.service.app:app --host 127.0.0.1 --port 8000

# Frontend (from frontend/)
npm run dev          # http://localhost:5173, proxies /health, /predict, /stream to :8000
```

API docs: `http://127.0.0.1:8000/docs`.

---

## 4. Honest boundaries

- Single-operator local deployment — **no authentication** yet.
- Alerts are correlated **client-side**; the backend scores flows, it does not store alerts.
- No browser `/stream` client; the dashboard uses polling and `/predict`.
- Prediction = **per-flow threat probability**, not forecasting future attacks.
- Labeling/export UI is the current v1.4 milestone work (Phases 15–17).
