# Roadmap: AI-Based Flow-Level Cyber Threat Detection System

## Milestones

- ✅ **[v1.0 — Shipped 2026-11-03](milestones/v1.0-ROADMAP.md)** — Data pipeline, hybrid fusion, SHAP explainability, multi-seed ablation, evasion & cross-dataset evaluation (Phases 1–4, all complete)
- ✅ **[v1.1 — Shipped 2026-11-07](milestones/v1.1-ROADMAP.md)** — Cross-dataset generalization: multi-dataset ingestion, semantic feature alignment, transfer learning, unsupervised domain adaptation, and comparative benchmarking (Phases 5–9, all complete)
- 🚧 **v1.2 Evasion Hardening & Production Pipeline** — Adversarial training, streaming flow inference, and SIEM containerized packaging (Phases 10–12, in progress)

## Phases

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

### 🚧 v1.2 Evasion Hardening & Production Pipeline (In Progress)

- [x] **Phase 10: Adversarial Evasion Hardening & Robust Regularization** — Defend hybrid detection engine against centroid-directed evasion perturbations, ensuring $F_1 \ge 0.85$ at $\alpha = 0.2$ with $\le 0.02$ clean drop.
- [ ] **Phase 11: Real-Time Streaming Flow Inference Engine** — Ingest and score PCAP replays and Zeek/Suricata flow logs with $p_{95}$ latency $< 50\text{ ms}$.
- [ ] **Phase 12: Production Packaging & SIEM Integration** — Docker, docker-compose, FastAPI (`/health`, `/predict`, `/stream`), and CEF/JSON alert formatting.

---

## Phase Details (v1.2)

### Phase 10: Adversarial Evasion Hardening & Robust Regularization
**Goal**: Hardens the hybrid threat detection engine (UEBA + XGBoost/DANN fusion) against centroid-directed feature perturbation evasion attacks without altering `FeatureAligner` or prior transfer-learning contracts.  
**Depends on**: Phase 4, Phase 9  
**Requirements**: `ADV-01`, `ADV-02`, `ADV-03`, `ADV-04`  
**Success Criteria** (what must be TRUE):
  1. Adversarial training data generator synthesizes centroid-directed perturbations across $\alpha \in [0.0, 0.5]$ matching `src/evaluation/evasion_test.py`.
  2. XGBoost and robust feature-regularized models train on blended clean + adversarial flow batches.
  3. Fused hybrid model $F_1$ score is measured on held-out test data and remains $\ge 0.85$ at $\alpha = 0.2$ (improving over the v1.0 baseline of $F_1 = 0.0000$).
  4. Clean-data ($\alpha = 0.0$) test $F_1$ drops by at most $0.02$ compared to the unperturbed baseline ($F_1 \ge 0.9735$).
  5. Feature aligner and v1.1 transfer learning code contracts remain unaltered.
**Plans**: 3 plans

Plans:
- [x] 10-01-PLAN.md — Centroid Adversarial Data Augmentation & Perturbation Generator (ADV-01, ADV-04)
- [x] 10-02-PLAN.md — Adversarially Regularized XGBoost & Robust Risk Fusion Retraining (ADV-01, ADV-02)
- [x] 10-03-PLAN.md — Comprehensive Evasion Benchmark Verification & Clean Degradation Audit (ADV-02, ADV-03, ADV-04)

---

### Phase 11: Real-Time Streaming Flow Inference Engine
**Goal**: Build a streaming telemetry ingestion and inference pipeline capable of processing live PCAP replays and Zeek/Suricata flow logs with sub-50ms latency using pre-trained hybrid models.  
**Depends on**: Phase 10  
**Requirements**: `STREAM-01`, `STREAM-02`, `STREAM-03`, `STREAM-04`  
**Success Criteria** (what must be TRUE):
  1. A streaming PCAP reader replays network capture files and extracts flow-level feature tuples with sliding time/packet windows.
  2. A streaming log reader parses Zeek `conn.log` and Suricata `eve.json` events into standardized feature records.
  3. Pre-trained hybrid models run streaming batch inference without retraining or pipeline stalls.
  4. A reproducible benchmark script measures and logs $p_{95}$ per-flow inference latency strictly under $50\text{ ms}$ on PCAP replays.
**Plans**: 3 plans

Plans:
- [x] 11-01-PLAN.md — Streaming PCAP Replay Reader & Micro-Batch Window Aggregator (STREAM-01)
- [x] 11-02-PLAN.md — Zeek / Suricata Event Ingestion Parser & Unified Flow Normalizer (STREAM-02, STREAM-03)
- [x] 11-03-PLAN.md — End-to-End Streaming Inference Pipeline & $p_{95}$ Latency Benchmark (STREAM-03, STREAM-04)

---

### Phase 12: Production Packaging & SIEM Integration
**Goal**: Package the entire system into a containerized microservice running FastAPI with dual-format CEF/JSON alert logging and docker-compose deployment.  
**Depends on**: Phase 11  
**Requirements**: `PKG-01`, `PKG-02`, `PKG-03`, `PKG-04`  
**Success Criteria** (what must be TRUE):
  1. `Dockerfile` and `docker-compose.yml` build cleanly and launch the inference service in an isolated container.
  2. FastAPI application provides `GET /health` (readiness & model status), `POST /predict` (flow scoring), and `WebSocket /stream` (live alert delivery).
  3. Threat alert serializer emits valid notifications in both Common Event Format (CEF) and JSON schema compatible with Splunk, Elastic, and standard SIEMs.
  4. End-to-end integration tests verify container health, endpoint responses, and alert schema conformance.
**Plans**: 3 plans

Plans:
- [ ] 12-01-PLAN.md — Containerization & Environment Isolation with Docker & Docker Compose (PKG-01)
- [ ] 12-02-PLAN.md — High-Throughput FastAPI Service with REST & WebSocket Endpoints (PKG-02, PKG-03)
- [ ] 12-03-PLAN.md — SIEM CEF / JSON Alert Serializers & End-to-End Container Verification (PKG-03, PKG-04)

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
| 12. Production Packaging & SIEM | v1.2 | 0/3 | Ready to plan | - |
