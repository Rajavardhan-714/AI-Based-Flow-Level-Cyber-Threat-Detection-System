# AI-Based Flow-Level Cyber Threat Detection System

## Current State

**Last shipped:** v1.6 — Frontend & Streaming Limitations Resolution (2026-12-08)

- Bidirectional alert correlation, autonomous `WebSocket /stream` push feed with heartbeats/correlation IDs, operator token authentication (`X-Operator-Token`) with SQLite `operator_id` label auditing, and live collector/block actions all shipped (`329` backend pytest passed / `2` skipped, `220` frontend vitest passed).

## Shipped Milestones

### ✅ v1.6: Frontend & Streaming Limitations Resolution (Shipped: 2026-12-08)

- **Bidirectional Alert Correlation (`CORR-01`):** Canonical endpoint-pair matching in `alertCorrelation.ts` merges responder flows into the same incident.
- **Live WebSocket Streaming (`STREAM-UI-01`, `STREAM-UI-02`):** Backend `StreamBroadcaster` + `/stream?mode=push` heartbeats & `correlation_id`, paired with frontend `streamClient.ts` exponential reconnect/backoff and clean polling fallback.
- **Operator Auth & Live Collector Actions (`AUTH-01`, `ACT-01`):** Constant-time token verification (`require_operator`), `operator_id` label audit column, `/actions/*` collector/block endpoints, and live `Connect` / `AlertDetail` wiring.
- **Archive:** [v1.6-ROADMAP.md](milestones/v1.6-ROADMAP.md) · [v1.6-REQUIREMENTS.md](milestones/v1.6-REQUIREMENTS.md)

### ✅ v1.5: Automated Retraining & Evaluation Loop (Shipped: 2026-12-08)

- **Time/flow-aware splitting:** Deterministic chronological and group-aware train/val/test splitting (`split_captured_temporal`) with automated leakage and class-presence gates (Phase 19).
- **Captured-data retraining:** `retrain_from_captured_csv` + val-only `calibrate_thresholds_on_val` emitting staged `.joblib` artifacts, `threshold_calibration.json`, and `retrain_manifest.json` (Phase 20).
- **Evaluation & gating:** `evaluate_candidate_dir` (clean F1, centroid-directed evasion F1 at $\alpha=0.2$, $p_{95}$ latency) and regression-blocking `check_promotion_gate` (Phase 21).
- **Atomic promotion & rollback:** `promote_candidate` with SHA-256 `active_manifest.json` and `rollback_promotion` backup restore (Phase 22).
- **Archive:** [v1.5-ROADMAP.md](milestones/v1.5-ROADMAP.md) · [v1.5-REQUIREMENTS.md](milestones/v1.5-REQUIREMENTS.md) · [v1.5-MILESTONE-AUDIT.md](milestones/v1.5-MILESTONE-AUDIT.md)

### ✅ v1.4: Labeled Capture & Training Export (Shipped: 2026-12-08)

- **Scored-flow capture:** SQLite WAL store capturing `/predict` and `/stream` flows with 77 canonical features, fail-closed `classify_source`, fault isolation, and retention pruning (Phases 14).
- **Operator triage & labeling API:** `POST /capture/labels` and single-snapshot `GET /capture/stats` with 8 canonical categories and server-enforced `label_source='operator'` (Phase 15).
- **Canonical CSV export:** Streaming 95-column `GET /capture/export.csv` with `409` gating and string-only formula-injection neutralization (Phase 16).
- **Dashboard triage & export UI:** Connect capture stats + gated CSV download, `AlertTriagePanel` on Alerts & AlertDetail, and demo/replay exclusion badges (Phase 17).
- **Training-boundary proof:** `load_captured_export_csv`, `SupervisedModel` smoke train/predict, and 6-invariant `validate_training_export` gates (Phase 18).
- **Archive:** [v1.4-ROADMAP.md](milestones/v1.4-ROADMAP.md) · [v1.4-REQUIREMENTS.md](milestones/v1.4-REQUIREMENTS.md) · [v1.4-MILESTONE-AUDIT.md](milestones/v1.4-MILESTONE-AUDIT.md)

### ✅ v1.3: Sentinel AI Mist & Plum Web Frontend (Shipped: 2026-12-05)

- **Single-phase web frontend:** Phase 13 delivered a Vite/React/TypeScript/Tailwind 3.4.19 dashboard implementing all 7 Stitch screens across 5 dependency-free hash routes.
- **Shared component library:** 10 strict primitives (StatusHero, StatusChip, Gauge, ActionRow, TrafficTable, InfoPopover, AlertSheet, Chart, Button, Card) with 196 passing tests and a Tailwind class-coverage gate.
- **Telemetry & safety:** fail-closed dynamic thresholds from `threshold_calibration.json`, 5s health polling, 60s/15m `src_ip` alert correlation, and an invariant that simulated flows never yield "safe".
- **Motion & accessibility:** one-shot Status Settle, reduced-motion/contrast/transparency media queries, modal focus trap + Escape + restoration, focus-visible rings, and an automated `check:a11y` gate.
- **Visual regression & packaging:** zero-dependency `audit:visual` pixel diff at 1440px/375px with named differences; production build verified with five-file benchmark packaging and no backend leaks.
- **Archive:** [v1.3-ROADMAP.md](milestones/v1.3-ROADMAP.md) · [v1.3-REQUIREMENTS.md](milestones/v1.3-REQUIREMENTS.md) · [v1.3-MILESTONE-AUDIT.md](milestones/v1.3-MILESTONE-AUDIT.md)

### ✅ v1.2: Evasion Hardening & Production Pipeline (Shipped: 2026-11-09)

- **Adversarial Evasion Hardening:** Centroid-directed perturbation generator ($\alpha \in [0.0, 0.5]$) and robust training pipeline. Hardened hybrid detector achieved $F_1 = 0.9822$ at $\alpha = 0.2$ (+0.1322 over $\ge 0.85$ target; unhardened baseline collapsed to $0.0000$). Clean test degradation bounded to $0.0149 \le 0.02$ ($F_1 = 0.9799$).
- **Streaming Telemetry Ingestion:** Pure-Python binary PCAP replay reader, bidirectional sliding-window `FlowAggregator`, and Zeek (`conn.log`) / Suricata (`eve.json`) log ingestion parsers standardizing to canonical 77-column arrays.
- **Sub-Millisecond Inference Pipeline:** Zero-retraining streaming inference pipeline evaluated across XGBoost, UEBA Isolation Forest, and Robust Risk Fuser, achieving $p_{95}$ per-flow inference latency of **0.7928 ms** (98.4% headroom under the $50\text{ ms}$ requirement).
- **Production Packaging & Orchestration:** Multi-stage hardened `Dockerfile` (unprivileged UID 10001, curl healthcheck) and `docker-compose.yml` with read-only model artifact mounts (`./saved_models:/app/saved_models:ro`).
- **High-Performance FastAPI Service:** `GET /health` model readiness probe, `POST /predict` micro-batch flow scoring offloaded to worker threads via AnyIO, and full-duplex `WebSocket /stream` resilient to malformed frames.
- **Enterprise SIEM Integration:** Dual-format `SIEMAlertSerializer` emitting RFC-compliant ArcSight CEF v0.1 strings with strict delimiter escaping and monotonic 1-10 severity scaling alongside Elastic Common Schema (ECS v8.11.0) / Splunk CIM JSON events.
- **Integration Test Suite:** 37 automated tests (36 passed, 1 skipped) validating container composition, API endpoints, WebSocket streaming, and SIEM schema conformance.

### ✅ v1.1: Cross-Dataset Generalization (Shipped: 2026-11-07)

- **Target Datasets Ingested:** UNSW-NB15, CSE-CIC-IDS2018, NSL-KDD, CIC-IoT-2023.
- **Feature Alignment:** 4-tier semantic alignment (`FeatureAligner`) mapping up to 73 features (100% coverage on CIC-IDS2018).
- **Zero-Shot Aligned Generalization:** $F_1 \ge 0.9496$ on enterprise campus LANs (vs $F_1 = 0.0056$ raw v1.0 baseline).
- **Transfer Learning Discovery:** Uncovered the **Inductive Bias Trap** on CICIOT2023 ($\Delta F_1 = -1.0$) under XGBoost warm-start continuation due to gradient dead zones on IoT telemetry.
- **Unsupervised Domain Adaptation:** Closed-form CORAL reduced covariance distance by ~70% and MMD by ~95%. PyTorch DANN with Gradient Reversal Layer achieved $F_1 = 0.9915$ on NSL-KDD (exceeding supervised retraining) and recovered $F_1 = 0.7944$ on CICIOT2023 without target labels.
- **Synthesis Benchmark:** Consolidated 7 paradigms into automated evaluation matrices and published `GENERALIZATION_SYNTHESIS_REPORT.md`.

### ✅ v1.0: AI-Based Threat Detection System (Shipped: 2026-11-03)

- **In-distribution performance:** Fused F1 = 0.9935 (CIC-IDS2017 test set, α=0.0)
- **Augmentation winner:** SMOTE (only augmentor passing quality gate + DCR privacy check)
- **Explainability:** SHAP TreeExplainer + Streamlit dashboard operational
- **Evasion robustness:** F1 collapses at α ≥ 0.2 (centroid-directed perturbation)
- **Cross-dataset zero-shot:** UNSW-NB15 F1 = 0.0056 (domain shift confirmed — feature schema incompatibility)

---

## What This Is

A reproducible ML research and detection system for network intrusion detection across heterogeneous capture environments. It combines an unsupervised anomaly detector (Isolation Forest / UEBA) with a supervised XGBoost classifier, generates per-alert SHAP explanations, utilizes quality-gated synthetic augmentation (SMOTE), and deploys statistical (CORAL) and adversarial (DANN) domain adaptation to generalize across enterprise LAN and IoT networks without target domain labels. In v1.2, it introduces adversarial evasion hardening, PCAP/Zeek streaming inference, and SIEM-ready microservice packaging. In v1.3, it adds the Sentinel AI web dashboard: a React/TypeScript frontend implementing the Stitch Mist & Plum design system over the v1.2 service.

## Core Value

Accurate, low-latency, and explainable detection of rare network intrusion attack vectors through calibrated risk fusion, quality-gated synthetic data augmentation, domain-invariant unsupervised representation learning, and evasion-hardened streaming telemetry inference.

## Out of Scope (v1.3)

- Hardware FPGA/ASIC acceleration
- Deep packet inspection / payload extraction (metadata and statistical flow features only)
- Real-time kernel packet capture driver (operates strictly at flow record/PCAP level)
- Browser WebSocket `/stream` push client (deferred until the backend provides heartbeat, correlation IDs, and an autonomous push feed)

---

## Requirements

### Validated

- ✓ v1.3 Sentinel AI web frontend — 7/7 requirements, shipped 2026-12-05.
- ✓ v1.2 evasion hardening, streaming inference, and SIEM packaging — 12/12, shipped 2026-11-09.
- ✓ v1.1 cross-dataset generalization — 12/12, shipped 2026-11-07.
- ✓ v1.0 detection pipeline and evaluation — 13/13, shipped 2026-11-03.

### Active

- [ ] Capture every scored flow with features, scores, severity, and timestamps; exclude or flag demo/sample traffic.
- [ ] Let an operator triage correlated alerts into Benign/Attack with a canonical category and an audit trail.
- [ ] Export a canonical training CSV from the API and the Connect screen.
- [ ] Prove the CSV loads through the existing pipeline and passes an end-to-end training smoke test.

### Out of Scope (v1.4)

- Automated retraining/fine-tuning — v1.4 proves the CSV is training-ready; a training run is a later milestone.
- Authentication/authorization for the triage UI — single-operator local deployment for now.
- Browser WebSocket `/stream` client — still deferred until the backend has heartbeat and correlation IDs.

### Archived requirement sets

<details>
<summary>v1.3 Requirements (all 7 satisfied — archived)</summary>

- `UI-01`: Scaffold Vite/React/TypeScript/Tailwind v3.4.x app with `design/DESIGN.md` tokens and a WCAG contrast audit
- `UI-02`: Shared atomic component library (10 strict primitives)
- `UI-03`: Telemetry adapters (`ApiSource`, `MockSource`), 60s/15m `src_ip` alert correlation, and the disconnected/simulated safety invariant
- `UI-04`: 7 Stitch screens with no fake controls and dynamic model health
- `UI-05`: One-shot Status Settle, preference media queries, keyboard navigation, and accessibility compliance
- `UI-06`: Automated visual regression pixel diff audit at 1440px and 375px with named differences
- `UI-07`: Production build verification, five-file benchmark packaging, and dynamic thresholds from `threshold_calibration.json`

See: [`.planning/milestones/v1.3-REQUIREMENTS.md`](milestones/v1.3-REQUIREMENTS.md)

</details>

<details>
<summary>v1.2 Requirements (all 12 satisfied — archived)</summary>

- `ADV-01`: Adversarial centroid-directed perturbation generation ($\alpha \in [0.0, 0.5]$) and robust training
- `ADV-02`: Evasion robustness target: Fused model $F_1 \ge 0.85$ at $\alpha = 0.2$ ($F_1 = 0.9822$)
- `ADV-03`: Bound clean degradation: drop $\le 0.02$ vs unperturbed baseline (drop $= 0.0149$, floor $\ge 0.9735$)
- `ADV-04`: Maintain codebase boundary integrity (`FeatureAligner` untouched)
- `STREAM-01`: Pure-Python binary PCAP replay reader with sliding flow aggregation
- `STREAM-02`: Flow log ingestion parsers for Zeek (`conn.log`) and Suricata (`eve.json`)
- `STREAM-03`: Streaming inference pipeline with pre-trained models and zero retraining
- `STREAM-04`: Latency benchmark: $p_{95}$ per-flow inference latency $< 50.0\text{ ms}$ ($0.7928\text{ ms}$)
- `PKG-01`: Multi-stage production `Dockerfile` and `docker-compose.yml`
- `PKG-02`: FastAPI service with `GET /health`, `POST /predict`, and `WebSocket /stream`
- `PKG-03`: Dual-format ArcSight CEF and ECS/Splunk CIM JSON alert serializers
- `PKG-04`: Automated integration test suite validating container, endpoints, and schemas

See: [`.planning/milestones/v1.2-REQUIREMENTS.md`](milestones/v1.2-REQUIREMENTS.md)

</details>

<details>
<summary>v1.1 Requirements (all 12 satisfied — archived)</summary>

- `XDAT-01`: Multi-dataset ingestion loaders with standardized 5-column schema
- `XDAT-02`: Per-dataset schema configurations & documentation in `configs/dataset_schemas/`
- `ALIGN-01`: Common feature set expanded beyond 11 raw features
- `ALIGN-02`: Reusable `FeatureAligner` class for deterministic feature mapping
- `XFER-01`: Supervised XGBoost target retraining & continuation
- `XFER-02`: Benign-only UEBA Isolation Forest adaptation
- `DA-01`: Statistical domain adaptation (CORAL & MMD) without target labels
- `DA-02`: Adversarial domain adaptation with PyTorch DANN
- `DA-03`: Zero-shot attack detection benchmark vs raw baseline ($F_1 = 0.0056$)
- `BENCH-01`: Structured results table comparing 3 approaches across 4 datasets
- `BENCH-02`: Multi-seed experiments (≥ 3 seeds) reporting mean ± std
- `BENCH-03`: Winning approach per dataset documented with interpretable domain shift explanation

See: [`.planning/milestones/v1.1-REQUIREMENTS.md`](milestones/v1.1-REQUIREMENTS.md)

</details>

<details>
<summary>v1.0 Requirements (all 13 satisfied — archived)</summary>

- `DATA-01`: Ingest 8 CIC-IDS2017 parquet files
- `DATA-02`: Enforce 70/15/15 train/val/test stratification on MetricGroup
- `DATA-03`: Verify SHA-256 and row count audit logs in `data/processed/splits/audit.json`
- `MOD-01`: Train unsupervised UEBA Isolation Forest on benign baseline flows
- `MOD-02`: Train supervised XGBoost multi-class classifier with early stopping
- `MOD-03`: Implement synthetic minority oversampling (CTGAN, TVAE, GaussianCopula, SMOTE)
- `MOD-04`: Enforce synthetic quality gate (AUC <= 0.95) and DCR privacy check
- `MOD-05`: Implement weighted late-fusion risk score combining anomaly and threat probabilities
- `UI-01`: Generate per-alert feature attribution using SHAP TreeExplainer
- `UI-02`: Provide Streamlit dashboard displaying live alert queues and waterfalls
- `EVAL-01`: Execute 5-seed statistical ablation reporting mean ± std
- `EVAL-02`: Execute Train-Synthetic-Test-Real (TSTR) evaluation
- `EVAL-03`: Execute evasion robustness benchmark under benign feature perturbation

See: [`.planning/milestones/v1.0-REQUIREMENTS.md`](milestones/v1.0-REQUIREMENTS.md)

</details>

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---

*Last updated: 2026-12-05 after starting milestone v1.4*
