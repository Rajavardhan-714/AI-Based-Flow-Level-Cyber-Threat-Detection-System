# Requirements: Sentinel AI — Flow-Level Cyber Threat Detection

**Defined:** 2026-12-05
**Milestone:** v1.4 — Labeled Capture & Training Export
**Core Value:** Accurate, low-latency, and explainable detection of rare network intrusion attack vectors through calibrated risk fusion, quality-gated synthetic data augmentation, domain-invariant unsupervised representation learning, and evasion-hardened streaming telemetry inference.

---

## v1.4 Requirements

Requirements for the labeled-capture and training-export milestone. Each maps to a roadmap phase and a verifiable automated gate.

### Capture & Persistence

- [x] **CAP-01**: The service persists every scored flow from `POST /predict` and the `/stream` path to a durable local store (SQLite via stdlib `sqlite3`, WAL mode) capturing: `flow_id`, capture timestamp, `src_ip`, `dst_ip`, `src_port`, `dst_port`, `protocol`, `duration`, `xgb_prob`, `ueba_risk`, `fused_risk`, `is_threat`, `latency_ms`, and the full canonical 77-feature vector produced by `StreamFeatureNormalizer` / `CIC_IDS2017_ORDERED_FEATURES`.
  - _Acceptance:_ After a `/predict` (and a `/stream` frame), the flow is queryable by `flow_id` with all required fields and exactly 77 feature keys. Capture is idempotent — re-scoring the same `flow_id` does not create a duplicate row.
  - _Verification:_ Automated test asserts row presence, field completeness, feature count = 77, and idempotent re-insert.

- [x] **CAP-02**: Capture records a `source` classification for every flow — `live`, `demo`, or `replay` — and the export layer treats `demo`/`replay` as ineligible for training data by default. The server-side default is the authority; client-declared sample/demo flags alone must not be able to cause demo traffic to be exported as training truth.
  - _Acceptance:_ A flow ingested as demo/replay is stored with its `source` and is excluded from any default export query. An export with only demo/replay rows produces zero training rows.
  - _Verification:_ Automated test seeds `live` + `demo` + `replay` rows and asserts the default export contains only `live` rows.

- [x] **CAP-03**: Capture never blocks or fails inference. Any store error (lock, disk, serialization) is caught, logged, and counted; the `/predict` and `/stream` responses remain successful and unchanged.
  - _Acceptance:_ With a deliberately failing store injected, `/predict` still returns HTTP 200 with valid scores and `/stream` continues to emit frames; the failure is observable in logs/metrics.
  - _Verification:_ Fault-injection test asserts response success and a non-zero capture-failure counter.

- [x] **CAP-04**: The store enforces a configurable retention policy (`CAPTURE_MAX_ROWS`, `CAPTURE_MAX_AGE_DAYS`) that prunes the oldest rows opportunistically without blocking request handling, and exposes current row counts.
  - _Acceptance:_ Inserting beyond the configured cap prunes to the cap; rows older than the age limit are removed; counts are queryable.
  - _Verification:_ Automated test inserts past the cap and asserts pruning to bounds and age-based deletion.

### Triage & Labeling

- [ ] **LBL-01**: A `POST /capture/labels` endpoint accepts an alert-level verdict — `{flow_ids: [...], label_binary, label_multiclass, label_raw?, operator_note?}` — and applies it to every listed contributing flow. `label_multiclass` must be one of the 8 canonical categories (`Benign`, `DoS_DDoS`, `Recon_Probe`, `Brute_Force`, `Exploit_Infiltration`, `Botnet`, `Web_Attack`, `Other_Attack`), and `label_binary` must be `0` for `Benign` and `1` otherwise; invalid combinations are rejected with a clear error.
  - _Acceptance:_ Valid verdicts persist for all listed flow ids; invalid category or binary/category mismatch returns a 4xx with a specific message and writes nothing.
  - _Verification:_ Automated tests cover valid multi-flow apply, invalid category, and binary/category mismatch.

- [ ] **LBL-02**: Every label records provenance — `label_source='operator'`, `labeled_at`, and optional `operator_note` — and labels are idempotent/replaceable so an operator can correct a mistake (last write wins, auditable by timestamp).
  - _Acceptance:_ Re-submitting a verdict for the same flow replaces the prior label and updates `labeled_at`; the applied label is returned in the response.
  - _Verification:_ Automated test asserts replacement, updated timestamp, and `label_source='operator'`.

- [ ] **LBL-03**: The label endpoint never invents rows: a request containing an unknown `flow_id` is reported (partial success or 404 detail) and no phantom flow/label row is created.
  - _Acceptance:_ Mixed known/unknown ids apply labels only to known flows and report the unknown ids; the store row count is unchanged for unknown ids.
  - _Verification:_ Automated test asserts applied count, reported unknown ids, and no phantom rows.

- [ ] **LBL-04**: A read endpoint exposes capture/label status for the UI — total captured, labeled, unlabeled, per-category counts, and demo/replay excluded counts — so the export control can be gated on confirmed labels.
  - _Acceptance:_ Counts match seeded data exactly, including per-category tallies and exclusion counts.
  - _Verification:_ Automated test compares endpoint output to a known seeded dataset.

### CSV Export & Schema

- [ ] **EXP-01**: `GET /capture/export.csv` streams (not buffers) a CSV of confirmed-labeled, non-demo/non-replay flows as `text/csv` with a downloadable filename.
  - _Acceptance:_ Response is streamed `text/csv`; row count equals labeled eligible flows; a large seeded export does not load the full result set into memory.
  - _Verification:_ Automated test asserts media type, disposition, row count, and that the generator is lazily consumed.

- [ ] **EXP-02**: The exported CSV contains the training-loader metadata contract exactly — `label_raw`, `label_binary`, `label_multiclass`, `protocol_standard`, `source_dataset` — plus provenance (`flow_id`, `captured_at`, `labeled_at`, `label_source`, `src_ip`, `dst_ip`, `src_port`, `dst_port`, `protocol`, `xgb_prob`, `ueba_risk`, `fused_risk`, `is_threat`) and the canonical 77 feature columns in `CIC_IDS2017_ORDERED_FEATURES` order. `source_dataset` is a fixed captured-data lineage value (e.g. `sentinel_captured_v1`).
  - _Acceptance:_ Header contains every required metadata/provenance column and all 77 feature columns in canonical order; label domains are valid; `label_binary` is integer `0/1`.
  - _Verification:_ Automated schema test reads the header and validates names, order, and label domains against the contract.

- [ ] **EXP-03**: Export is gated — when no confirmed-labeled eligible flow exists, the export returns an explicit empty/409 result with a reason, and the UI control stays disabled. The endpoint never exports unlabeled or model-predicted rows as training truth (`label_source` must be `operator`).
  - _Acceptance:_ Empty case returns a clear non-success/no-rows outcome; exported rows all have `label_source='operator'`.
  - _Verification:_ Automated tests for the empty case and for operator-only export.

- [ ] **EXP-04**: Export is CSV-injection safe and type-stable: string cells starting with `=`, `+`, `-`, or `@` are neutralized, `label_binary`/counts are integers, and scores/features are emitted as numeric with stable formatting.
  - _Acceptance:_ A crafted field beginning with `=HYPERLINK(...)` is neutralized; round-tripped numeric columns parse as numbers.
  - _Verification:_ Automated test with a formula-injection payload and dtype assertions on read-back.

### Training Validation

- [ ] **TRN-01**: The exported CSV loads through the existing dataset-loader path (`BaseDatasetLoader` contract / metadata standardization) and through the feature aligner without manual reshaping.
  - _Acceptance:_ A generated export is accepted by the loader/aligner; required metadata columns and label domains are present; feature matrix has 77 columns in canonical order.
  - _Verification:_ Automated integration test runs the real loader/aligner on a temp export file.

- [ ] **TRN-02**: An end-to-end smoke test proves the export is training-usable: load the CSV, align features, and run a minimal train/predict step (or equivalent model-fit smoke) that completes without error and produces finite metrics.
  - _Acceptance:_ Smoke test completes and asserts finite loss/metric values and non-empty predictions.
  - _Verification:_ Automated test in the suite (skippable only with an explicit marker if model binaries are absent, and then documented).

- [ ] **TRN-03**: Training-boundary gates assert: no demo/replay rows, no unlabeled rows, no predicted-label leakage into `label_*`, valid label domains, `flow_id` uniqueness (no duplicate flows), and canonical feature count/order.
  - _Acceptance:_ Each gate has a dedicated failing case that the gate catches and a passing case.
  - _Verification:_ Automated gate tests enumerated one per invariant.

### UI Integration

- [ ] **UI-01**: The Connect screen shows capture status (captured, labeled, unlabeled, per-class counts, demo excluded) and a “Training export (CSV)” download that is disabled with a plain-language reason until at least one confirmed-labeled eligible flow exists; the download uses the API and a native blob/anchor save (no new frontend dependency).
  - _Acceptance:_ Disabled state and reason render when no labels exist; enabling after labels exist downloads the CSV; no new `package.json` dependency.
  - _Verification:_ Component test for disabled/enabled states and download invocation; dependency diff check.

- [ ] **UI-02**: An operator can triage a correlated alert from the Alerts inbox and Alert Detail — choose Benign or an Attack category from the 8 canonical values — and the action submits all contributing `flow_ids` to the label endpoint. The UI reflects labeled state and surfaces errors truthfully.
  - _Acceptance:_ Triage control submits the alert’s contributing flow ids, shows success/failure accurately, and marks the alert labeled; the “no fake controls” rule is preserved.
  - _Verification:_ Component test asserts the POST payload and rendered labeled/error states.

- [ ] **UI-03**: Demo/sample and replayed traffic are visibly marked in the dashboard and are never presented as exportable training truth; the v1.3 “simulated must never claim safe” invariant is preserved.
  - _Acceptance:_ Demo/replay rows carry a visible badge and cannot originate an enabled training export; status hero behavior from v1.3 is unchanged.
  - _Verification:_ Component/invariant tests covering demo marking and export exclusion.

---

## Future Requirements

Deferred to a later milestone. Tracked but not in the current roadmap.

### Training Automation

- **TRN-F1**: Automated retraining/fine-tuning from the exported labeled CSV with evaluation and model-refresh gating.
- **TRN-F2**: Time/flow-aware train/val/test split policy for captured data with leakage detection.

### Capture Hardening

- **CAP-F1**: Multi-source `/predict` refinement and autonomous background capture workers.
- **CAP-F2**: Operator authentication/authorization and multi-user label auditing.

### Streaming

- **UI-F1**: Browser WebSocket `/stream` client once the backend provides heartbeat, request correlation IDs, and an autonomous push feed.

---

## Out of Scope (v1.4)

- Automated retraining / fine-tuning — v1.4 proves the CSV is training-ready; a training run is a later milestone.
- Authentication/authorization for triage — single-operator local deployment.
- Browser WebSocket `/stream` client — still deferred.
- New runtime dependencies (backend or frontend) beyond stdlib/pandas/pyarrow/FastAPI and the existing React stack.
- Client-only CSV generation from the in-memory reducer (capped, lossy, unauditable).

---

## Traceability

| Requirement | Category | Roadmap phase | Status |
|---|---|---|---|
| CAP-01 | Capture & Persistence | Phase 14 | Complete |
| CAP-02 | Capture & Persistence | Phase 14 | Complete |
| CAP-03 | Capture & Persistence | Phase 14 | Complete |
| CAP-04 | Capture & Persistence | Phase 14 | Complete |
| LBL-01 | Triage & Labeling | Phase 15 | Pending |
| LBL-02 | Triage & Labeling | Phase 15 | Pending |
| LBL-03 | Triage & Labeling | Phase 15 | Pending |
| LBL-04 | Triage & Labeling | Phase 15 | Pending |
| EXP-01 | CSV Export & Schema | Phase 16 | Pending |
| EXP-02 | CSV Export & Schema | Phase 16 | Pending |
| EXP-03 | CSV Export & Schema | Phase 16 | Pending |
| EXP-04 | CSV Export & Schema | Phase 16 | Pending |
| TRN-01 | Training Validation | Phase 18 | Pending |
| TRN-02 | Training Validation | Phase 18 | Pending |
| TRN-03 | Training Validation | Phase 18 | Pending |
| UI-01 | UI Integration | Phase 17 | Pending |
| UI-02 | UI Integration | Phase 17 | Pending |
| UI-03 | UI Integration | Phase 17 | Pending |
