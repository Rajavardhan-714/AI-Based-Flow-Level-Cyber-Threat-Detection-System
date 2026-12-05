# Roadmap: AI-Based Flow-Level Cyber Threat Detection System

## Milestones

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
