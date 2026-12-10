# Roadmap: AI-Based Flow-Level Cyber Threat Detection System

## Milestones

- ✅ **v1.6 — Shipped 2026-12-08** — Frontend & Streaming Limitations Resolution: bidirectional alert correlation, live WebSocket `/stream` push feed, and authenticated operator/collector actions (Phases 23–25, 5/5 plans complete)
- ✅ **[v1.5 — Shipped 2026-12-08](milestones/v1.5-ROADMAP.md)** — Automated Retraining & Evaluation Loop: temporal/group splitting, captured-data retraining, regression-blocking gates, and atomic promotion/rollback (Phases 19–22, 4/4 plans complete)
- ✅ **[v1.4 — Shipped 2026-12-08](milestones/v1.4-ROADMAP.md)** — Labeled Capture & Training Export: durable scored-flow capture, alert-level operator triage, canonical CSV export, dashboard UI, and training-boundary proof (Phases 14–18, 10/10 plans complete)
- ✅ **[v1.3 — Shipped 2026-12-05](milestones/v1.3-ROADMAP.md)** — Sentinel AI Mist & Plum Web Frontend: 7 Stitch screens, shared component library, telemetry streaming adapter, WCAG 2.x accessibility, and visual diff audit (Phase 13, 6/6 plans complete)
- ✅ **[v1.2 — Shipped 2026-11-09](milestones/v1.2-ROADMAP.md)** — Adversarial evasion hardening, real-time streaming flow inference, and SIEM containerized packaging (Phases 10–12, all complete)
- ✅ **[v1.1 — Shipped 2026-11-07](milestones/v1.1-ROADMAP.md)** — Cross-dataset generalization: multi-dataset ingestion, semantic feature alignment, transfer learning, unsupervised domain adaptation, and comparative benchmarking (Phases 5–9, all complete)
- ✅ **[v1.0 — Shipped 2026-11-03](milestones/v1.0-ROADMAP.md)** — Data pipeline, hybrid fusion, SHAP explainability, multi-seed ablation, evasion & cross-dataset evaluation (Phases 1–4, all complete)

## Phases

<details>
<summary>✅ v1.3 Sentinel AI Mist & Plum Web Frontend (Phase 13) — SHIPPED 2026-12-05</summary>

- [x] **Phase 13: Sentinel AI Mist & Plum Web Frontend** — Production web dashboard implementing the 7 Google Stitch screens (`design/DESIGN.md`) consuming the v1.2 FastAPI service with explicit Demo Mode, strict WCAG 2.x accessibility, and zero backend modifications (6/6 plans)
  - [x] 13-01-PLAN.md — Scaffolding, Tailwind v3.4.x Tokens, Benchmark Data Packaging (5 JSON files) & WCAG Contrast Verification Script (UI-01, UI-07)
  - [x] 13-02-PLAN.md — Shared Component Library (10 Strict Primitives) (UI-02)
  - [x] 13-03-PLAN.md — Telemetry Adapters (`ApiSource`, `MockSource`), 60s/15m Alert Grouping & Disconnected Safety Invariant (UI-03)
  - [x] 13-04-PLAN.md — 7 Stitch Screen Implementations with No Fake Controls & Dynamic Model Health (UI-04)
  - [x] 13-05-PLAN.md — Motion Hardening (Status Settle once), Keyboard Navigation & Accessibility (UI-05)
  - [x] 13-06-PLAN.md — Visual Regression Pixel Diff Audit (1440px & 375px) & Production Build Verification (UI-06, UI-07)

</details>

<details>
<summary>✅ v1.0 AI-Based Threat Detection System (Phases 1–4) — SHIPPED 2026-11-03</summary>

- [x] **Phase 1: Ingestion & Splitting** — Ingest 8 CIC-IDS2017 parquet files with 70/15/15 stratified split and audit logs
- [x] **Phase 2: Hybrid Detection Engine** — UEBA Isolation Forest, XGBoost classifier, synthetic augmentation, and SHAP explainability
- [x] **Phase 3: Multi-Seed Statistical Ablations & Augmentation Study** — 5-seed statistical ablation across baseline and synthetic augmentations
- [x] **Phase 4: Cross-Dataset Generalization & Evasion Stress-Testing** — Evasion robustness curve and UNSW-NB15 zero-shot baseline evaluation

</details>

<details>
<summary>✅ v1.1 Cross-Dataset Generalization (Phases 5–9) — SHIPPED 2026-11-07</summary>

- [x] **Phase 5: Multi-Dataset Ingestion & Schema Standardization** — Ingest UNSW-NB15, CIC-IDS2018, NSL-KDD, and CICIOT2023 with unified flow record schema and documentation (3/3 plans)
- [x] **Phase 6: Semantic Feature Alignment Engine** — Expand common feature set with semantic equivalents and implement flexible `FeatureAligner` (3/3 plans)
- [x] **Phase 7: Fine-Tuned Target Transfer Learning** — Retrain XGBoost and fine-tune UEBA Isolation Forest on target dataset distributions (3/3 plans)
- [x] **Phase 8: Unsupervised & Adversarial Domain Adaptation** — Align CIC-IDS2017 source distributions to target domains via CORAL/MMD and DANN (gradient reversal) without target labels (3/3 plans)
- [x] **Phase 9: Multi-Dataset Generalization Benchmark & Evaluation Synthesis** — Cross-dataset comparative benchmark table, multi-seed runs, and synthesis analysis (3/3 plans)

</details>

<details>
<summary>✅ v1.2 Evasion Hardening & Production Pipeline (Phases 10–12) — SHIPPED 2026-11-09</summary>

- [x] **Phase 10: Adversarial Evasion Hardening & Robust Regularization** — Defend hybrid detection engine against centroid-directed evasion perturbations, ensuring $F_1 \ge 0.85$ at $\alpha = 0.2$ with $\le 0.02$ clean drop (3/3 plans)
- [x] **Phase 11: Real-Time Streaming Flow Inference Engine** — Ingest and score PCAP replays and Zeek/Suricata flow logs with $p_{95}$ latency $< 50\text{ ms}$ (3/3 plans)
- [x] **Phase 12: Production Packaging & SIEM Integration** — Docker, docker-compose, FastAPI (`/health`, `/predict`, `/stream`), and CEF/JSON alert formatting (3/3 plans)

</details>

<details>
<summary>✅ v1.6 Frontend & Streaming Limitations Resolution (Phases 23–25) — SHIPPED 2026-12-08</summary>

- [x] **Phase 23: Bidirectional Alert Correlation** — Merge responder flows with initiator flows using canonical endpoint-pair correlation (`CORR-01`)
  - [x] 23-01-PLAN.md — Bidirectional responder-flow matching in `alertCorrelation.ts` and unit tests (`CORR-01`)
- [x] **Phase 24: Live WebSocket Streaming & Push Feed** — Backend `/stream` heartbeats, correlation IDs, and autonomous push feed + frontend `streamClient.ts` (`STREAM-UI-01`, `STREAM-UI-02`)
  - [x] 24-01-PLAN.md — Backend `StreamBroadcaster`, `/stream?mode=push` heartbeats, `correlation_id`, and push tests (`STREAM-UI-01`)
  - [x] 24-02-PLAN.md — Frontend `streamClient.ts` with reconnect/backoff, `TelemetryContext` wiring, and Vitest suite (`STREAM-UI-02`)
- [x] **Phase 25: Operator Auth & Collector Action Endpoints** — Operator token auth, `operator_id` label auditing, and live `/actions/*` collector & containment endpoints (`AUTH-01`, `ACT-01`)
  - [x] 25-01-PLAN.md — Operator token auth, `operator_id` label auditing, `/actions/*` endpoints, and pytest suite (`AUTH-01`, `ACT-01`)
  - [x] 25-02-PLAN.md — Frontend auth headers, live collector/block actions on Connect & AlertDetail, and full frontend gates (`AUTH-01`, `ACT-01`)

</details>

### ✅ v1.5 Automated Retraining & Evaluation Loop (Shipped 2026-12-08)

**Milestone Goal:** Close the loop from operator-labeled captures to safely evaluated model updates — time/flow-aware splitting, retraining/fine-tuning, evaluation gating, and atomic promotion/rollback.

#### Phase 19: Time/Flow-Aware Splitting & Leakage Gates
**Goal**: Partition validated captured CSVs into train/val/test splits with temporal ordering and automated leakage gates.
**Depends on**: Phase 18
**Requirements**: SPLIT-01, SPLIT-02
**Plans**: 1/1 plans complete
**Wave 1**
  - [x] 19-01-PLAN.md — `split_captured_temporal()`, `validate_split_leakage()`, and `SPLIT-01`/`SPLIT-02` unit suite

#### Phase 20: Captured-Data Retraining & Fine-Tuning Pipeline
**Goal**: Reproducible retraining/fine-tuning of XGBoost + UEBA Isolation Forest + val-only threshold calibration with provenance.
**Depends on**: Phase 19
**Requirements**: RETRAIN-01, RETRAIN-02
**Plans**: 1/1 plans complete
**Wave 1**
  - [x] 20-01-PLAN.md — `retrain_from_captured_csv()`, `calibrate_thresholds_on_val()`, and `RETRAIN-01`/`RETRAIN-02` unit suite

#### Phase 21: Evaluation, Calibration & Model-Refresh Gating
**Goal**: Evaluate candidate models on clean + evasion + latency metrics and block promotion on regression.
**Depends on**: Phase 20
**Requirements**: GATE-01, GATE-02
**Plans**: 1/1 plans complete
**Wave 1**
  - [x] 21-01-PLAN.md — `evaluate_candidate_dir()`, `check_promotion_gate()`, and `GATE-01`/`GATE-02` unit suite

#### Phase 22: Safe Artifact Promotion & Rollback
**Goal**: Stage, atomically promote, and safely roll back production model artifacts with versioned manifests.
**Depends on**: Phase 21
**Requirements**: ROLL-01, ROLL-02
**Plans**: 1/1 plans complete
**Wave 1**
  - [x] 22-01-PLAN.md — `promote_candidate()`, `rollback_promotion()`, and `ROLL-01`/`ROLL-02` integration suite

### ✅ v1.4 Labeled Capture & Training Export (Shipped 2026-12-08)

**Milestone Goal:** Turn Sentinel's own scored traffic into a trustworthy training dataset — capture scored flows, let an operator confirm labels per alert, and export a CSV the existing training pipeline ingests and validates.

#### Phase 14: Scored-Flow Capture Foundation
**Goal**: Durable, non-blocking capture of every scored flow with the canonical feature vector, model scores, provenance, and a retention policy.
**Depends on**: Phase 13
**Requirements**: CAP-01, CAP-02, CAP-03, CAP-04
**Success Criteria** (what must be TRUE):
  1. A scored flow from `/predict` (and `/stream`) is queryable by `flow_id` with all required fields and exactly 77 canonical features.
  2. Demo/replay flows are stored but excluded from training-eligible data by default, server-side.
  3. With the store forced to fail, `/predict` and `/stream` still succeed unchanged.
  4. Exceeding the retention cap or age limit prunes old rows to bounds.
**Plans**: 4/4 plans complete
**Wave 1**
  - [x] 14-01-PLAN.md — Capture package, source classifier, record builder, `process_batch(with_features=True)`, and Wave 0 store/unit tests (CAP-01, CAP-02)

**Wave 2** *(blocked on Wave 1 completion)*
  - [x] 14-02-PLAN.md — Model provenance, lifespan wiring, `/predict` capture hook, and additive `/health` capture block (CAP-01, CAP-02, CAP-03)

**Wave 3** *(blocked on Wave 2 completion)*
  - [x] 14-03-PLAN.md — `/stream` capture parity and connection-level source authority (CAP-01, CAP-02, CAP-03)
  - [x] 14-04-PLAN.md — Retention pruning (row/age caps, unlabeled-first, hard delete) and retention tests (CAP-04)

#### Phase 15: Operator Triage & Labeling API
**Goal**: Alert-level operator labels (Benign / Attack + canonical category) applied to contributing flows with auditable provenance.
**Depends on**: Phase 14
**Requirements**: LBL-01, LBL-02, LBL-03, LBL-04
**Success Criteria** (what must be TRUE):
  1. Valid alert-level verdicts persist for all contributing flow ids.
  2. Invalid category or binary/category mismatch is rejected with a clear message and writes nothing.
  3. Relabeling replaces the prior label and updates `labeled_at`; `label_source` is always `operator`.
  4. The status endpoint reports captured/labeled/unlabeled/per-class/excluded counts exactly.
**Plans**: 2/2 plans complete
**Wave 1**
  - [x] 15-01-PLAN.md — End-to-end `POST /capture/labels` tracer slice, `LabelStoreMixin`, Pydantic schemas, and store-level unit tests (LBL-01, LBL-02, LBL-03)

**Wave 2** *(blocked on Wave 1 completion)*
  - [x] 15-02-PLAN.md — Single-snapshot `label_status()`, `GET /capture/stats`, and full LBL-01..LBL-04 API integration gates (LBL-01, LBL-02, LBL-03, LBL-04)

#### Phase 16: Canonical CSV Export API
**Goal**: Stream a training-ready, canonical-schema CSV of confirmed-labeled, non-demo flows with gating and injection safety.
**Depends on**: Phase 15
**Requirements**: EXP-01, EXP-02, EXP-03, EXP-04
**Success Criteria** (what must be TRUE):
  1. Export streams `text/csv` with a downloadable filename and no full-result buffering.
  2. Header carries the loader metadata contract, provenance, and all 77 features in canonical order.
  3. No confirmed labels yields an explicit non-success/empty outcome; exported rows are operator-only.
  4. Formula-injection payloads are neutralized and numeric columns round-trip as numbers.
**Plans**: 1/1 plans complete
**Wave 1**
  - [x] 16-01-PLAN.md — `ExportStoreMixin`, canonical 95-column streaming CSV serializer, `GET /capture/export.csv` gated endpoint, and `EXP-01`–`EXP-04` gates

#### Phase 17: Dashboard Triage & Export UI
**Goal**: Operator-facing triage controls and a gated training-export download on the existing dashboard, with no new dependencies and no fake controls.
**Depends on**: Phase 16
**Requirements**: UI-01, UI-02, UI-03
**Success Criteria** (what must be TRUE):
  1. Connect shows capture counts and a CSV download that stays disabled with a reason until confirmed labels exist.
  2. An operator can label a correlated alert and the UI posts its contributing flow ids, reflecting success/failure truthfully.
  3. Demo/replay traffic is visibly marked and can never originate an enabled training export; the v1.3 safety invariant holds.
**Plans**: 2/2 plans complete
**Wave 1**
  - [x] 17-01-PLAN.md — Capture/label API client, native CSV blob download, context state, and Connect capture status + gated export card (UI-01, UI-03)

**Wave 2** *(blocked on Wave 1 completion)*
  - [x] 17-02-PLAN.md — `AlertTriagePanel` on Alerts & AlertDetail, demo/replay exclusion badges, and full frontend gates (UI-02, UI-03)

#### Phase 18: Training-Boundary Proof & Gates
**Goal**: Prove the exported CSV is training-usable through the real loader/aligner and guard the boundary with automated gates.
**Depends on**: Phase 16
**Requirements**: TRN-01, TRN-02, TRN-03
**Success Criteria** (what must be TRUE):
  1. A generated export loads through the existing loader/aligner without reshaping.
  2. An end-to-end smoke train/predict step completes with finite metrics.
  3. Gates catch demo/replay, unlabeled rows, predicted-label leakage, invalid label domains, duplicate flows, and feature-order drift.
**Plans**: 1/1 plans complete
**Wave 1**
  - [x] 18-01-PLAN.md — Canonical export loader/validator (`src/data/captured_export.py`), `SupervisedModel` smoke train/predict proof, and 6-invariant `TRN-03` gates

---

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|---|---|---|---|---|
| 1. Ingestion & Splitting | v1.0 | Pre-GSD | Complete | 2026-11-03 |
| 2. Hybrid Detection Engine | v1.0 | Pre-GSD | Complete | 2026-11-03 |
| 3. Multi-Seed Statistical Ablations | v1.0 | 2/2 | Complete | 2026-11-03 |
| 4. Cross-Dataset & Evasion Stress-Testing | v1.0 | 2/2 | Complete | 2026-11-03 |
| 5. Multi-Dataset Ingestion & Standardization | v1.1 | 3/3 | Complete | 2026-11-04 |
| 6. Semantic Feature Alignment Engine | v1.1 | 3/3 | Complete | 2026-11-05 |
| 7. Fine-Tuned Target Transfer Learning | v1.1 | 3/3 | Complete | 2026-11-06 |
| 8. Unsupervised Domain Adaptation | v1.1 | 3/3 | Complete | 2026-11-06 |
| 9. Multi-Dataset Benchmark & Synthesis | v1.1 | 3/3 | Complete | 2026-11-06 |
| 10. Adversarial Evasion Hardening | v1.2 | 3/3 | Complete | 2026-11-08 |
| 11. Streaming Flow Inference Engine | v1.2 | 3/3 | Complete | 2026-11-08 |
| 12. Production Packaging & SIEM | v1.2 | 3/3 | Complete | 2026-11-09 |
| 13. Sentinel AI Mist & Plum Web Frontend | v1.3 | 6/6 | Complete | 2026-12-05 |
| 14. Scored-Flow Capture Foundation | v1.4 | 4/4 | Complete | 2026-12-08 |
| 15. Operator Triage & Labeling API | v1.4 | 2/2 | Complete | 2026-12-08 |
| 16. Canonical CSV Export API | v1.4 | 1/1 | Complete | 2026-12-08 |
| 17. Dashboard Triage & Export UI | v1.4 | 2/2 | Complete | 2026-12-08 |
| 18. Training-Boundary Proof & Gates | v1.4 | 1/1 | Complete | 2026-12-08 |
| 19. Time/Flow-Aware Splitting & Leakage Gates | v1.5 | 1/1 | Complete | 2026-12-08 |
| 20. Captured-Data Retraining & Fine-Tuning Pipeline | v1.5 | 1/1 | Complete | 2026-12-08 |
| 21. Evaluation, Calibration & Model-Refresh Gating | v1.5 | 1/1 | Complete | 2026-12-08 |
| 22. Safe Artifact Promotion & Rollback | v1.5 | 1/1 | Complete | 2026-12-08 |
| 23. Bidirectional Alert Correlation | v1.6 | 1/1 | Complete | 2026-12-08 |
| 24. Live WebSocket Streaming & Push Feed | v1.6 | 2/2 | Complete | 2026-12-08 |
| 25. Operator Auth & Collector Action Endpoints | v1.6 | 2/2 | Complete | 2026-12-08 |
