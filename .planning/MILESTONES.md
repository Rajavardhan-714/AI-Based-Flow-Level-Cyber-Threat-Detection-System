# Milestones

## v1.3 — Sentinel AI Mist & Plum Web Frontend

**Shipped:** 2026-12-05  
**Phases:** 13 (1 total)  
**GSD Plans:** 6 (6 complete, 100% verified)  
**Closeout type:** `verified_closeout` (phase verified, milestone audit passed)  

### Accomplishments

- Scaffolded `frontend/` (Vite + React 18 + TypeScript + Tailwind 3.4.19) with the `design/DESIGN.md` token set and an automated WCAG contrast audit (0 failures).
- Shipped a 10-primitive shared component library (StatusHero, StatusChip, Gauge, ActionRow, TrafficTable, InfoPopover, AlertSheet, Chart, Button, Card) with 196 passing tests and a Tailwind class-coverage gate.
- Built the telemetry layer: fail-closed dynamic thresholds from `threshold_calibration.json`, 5s health polling, 60s/15m `src_ip` alert correlation, and a "safe" invariant that simulated flows can never satisfy.
- Implemented all 7 Stitch screens across 5 dependency-free hash routes (`#/monitor`, `#/alerts`, `#/alerts/:id`, `#/health`, `#/connect`) with honest action gating (endpoint-less controls disabled outside Demo Mode).
- Hardened motion and accessibility: one-shot Status Settle, reduced-motion/contrast/transparency media queries, modal focus trap + Escape + focus restoration, focus-visible rings, and an automated `check:a11y` gate.
- Added a zero-dependency visual regression audit (`audit:visual`) comparing 1440px/375px captures against the Stitch references with named differences in `design/VISUAL-AUDIT.md`; confirmed production build, five-file benchmark packaging, and zero backend leaks.

### Archive Files

- [v1.3-ROADMAP.md](milestones/v1.3-ROADMAP.md) — Full phase details, decisions, and closeout notes
- [v1.3-REQUIREMENTS.md](milestones/v1.3-REQUIREMENTS.md) — All 7 requirements with outcome notes
- [v1.3-MILESTONE-AUDIT.md](milestones/v1.3-MILESTONE-AUDIT.md) — Milestone audit verification report

---

## v1.2 — Evasion Hardening & Production Pipeline

**Shipped:** 2026-11-09  
**Phases:** 10–12 (3 total)  
**GSD Plans:** 9 (9 complete, 100% verified)  
**Closeout type:** `verified_closeout` (all 3 phases fully verified, audit passed)  

### Accomplishments

- Implemented centroid-directed adversarial data generator ($\alpha \in [0.0, 0.5]$) and robust training pipeline, achieving hardened $F_1 = 0.9822$ at $\alpha = 0.2$ (+0.1322 over target; unhardened baseline $0.0000$) while bounding clean performance degradation to $0.0149 \le 0.02$.
- Developed high-performance pure-Python binary PCAP replay reader and sliding-window `FlowAggregator` capturing bidirectional 5-tuples, byte distributions, and TCP flag dynamics.
- Implemented Zeek (`conn.log`) and Suricata (`eve.json`) streaming flow log parsers with canonical 77-column feature normalizer for live telemetry ingestion.
- Engineered zero-retraining `StreamingInferencePipeline` delivering sub-millisecond per-flow inference ($p_{95} = 0.7928\text{ ms}$, 98.4% headroom below $50\text{ ms}$ threshold) and over 54,000 packets/sec throughput.
- Authored production multi-stage `Dockerfile` (Python 3.12-slim, non-root UID 10001, curl healthcheck) and `docker-compose.yml` with read-only model artifact mounts (`./saved_models:/app/saved_models:ro`).
- Built production FastAPI microservice providing `GET /health` model readiness probes, `POST /predict` micro-batch flow scoring offloaded via AnyIO threadpools, and full-duplex `WebSocket /stream` resilient to malformed frames.
- Implemented enterprise `SIEMAlertSerializer` emitting ArcSight CEF v0.1 format with strict delimiter escaping and monotonic 1-10 severity scaling alongside Elastic Common Schema (ECS v8.11.0) and Splunk CIM JSON events.
- Created automated integration test suite (37 tests total, 36 passed, 1 skipped) validating container composition, REST/WebSocket routes, SIEM schemas, and end-to-end telemetry flows.

### Archive Files

- [v1.2-ROADMAP.md](milestones/v1.2-ROADMAP.md) — Full phase details, decisions, and closeout notes
- [v1.2-REQUIREMENTS.md](milestones/v1.2-REQUIREMENTS.md) — All 12 requirements with outcome notes
- [v1.2-MILESTONE-AUDIT.md](v1.2-MILESTONE-AUDIT.md) — Full milestone audit verification report

---

## v1.1 — Cross-Dataset Generalization

**Shipped:** 2026-11-07  
**Phases:** 5–9 (5 total)  
**GSD Plans:** 15 (15 complete, 100% verified)  
**Closeout type:** `verified_closeout` (all 5 phases fully verified, audit passed)  

### Accomplishments

- Standardized ingestion pipeline across UNSW-NB15, CSE-CIC-IDS2018, NSL-KDD, and CIC-IoT-2023 with unified 5-column contract (`flow_id`, `timestamp`, `label_binary`, `label_category`, `source_dataset`) and 8 canonical cyber meta-categories.
- Engineered 4-tier semantic alignment hierarchy (`FeatureAligner`) expanding common feature overlap from 11 raw features to up to 73 features (100% coverage on CIC-IDS2018).
- Zero-shot attack detection increased from raw v1.0 baseline of $F_1 = 0.0056$ to $F_1 \ge 0.9496$ across enterprise campus LANs.
- Evaluated supervised target retraining and booster continuation; discovered the **Inductive Bias Trap** on IoT traffic where tree split lock-in caused complete negative transfer ($\Delta F_1 = -1.0$).
- Implemented unsupervised closed-form CORAL covariance alignment, reducing Frobenius covariance discrepancy by ~70% and MMD divergence by ~95% without target labels.
- Developed PyTorch Domain-Adversarial Neural Network (DANN with Gradient Reversal Layer), achieving $F_1 = 0.9915 \pm 0.0069$ on NSL-KDD (surpassing supervised transfer) and $F_1 = 0.7944 \pm 0.2789$ on CICIOT2023, overcoming the IoT negative transfer collapse without labels.
- Published unified comparative generalization matrix and synthesis report detailing domain shift failure modes and operational deployment guidance.

### Archive Files

- [v1.1-ROADMAP.md](milestones/v1.1-ROADMAP.md) — Full phase details, decisions, and closeout notes
- [v1.1-REQUIREMENTS.md](milestones/v1.1-REQUIREMENTS.md) — All 12 requirements with outcome notes
- [v1.1-MILESTONE-AUDIT.md](v1.1-MILESTONE-AUDIT.md) — Full milestone audit verification report

---

## v1.0 — AI-Based Flow-Level Cyber Threat Detection System

**Shipped:** 2026-11-03  
**Phases:** 1–4 (4 total)  
**GSD Plans:** 4 (Phases 3–4; Phases 1–2 were pre-GSD onboarding work)  
**Closeout type:** `override_closeout` (Phases 1–2 have no GSD phase directories — pre-existed GSD installation)  

### Accomplishments

- Built end-to-end ML intrusion detection pipeline on CIC-IDS2017 dataset
- UEBA Isolation Forest + XGBoost late-fusion achieves Fused F1=0.9935 on in-distribution test set
- SHAP TreeExplainer provides per-alert feature attribution; Streamlit dashboard for interactive review
- SMOTE is the only augmentor to pass the synthetic quality gate (discriminator AUC ≤ 0.95) and DCR privacy check; GAN-based augmentors rejected
- 5-seed statistical ablation confirms augmentation benefit with mean ± std reporting
- Evasion robustness: F1 degrades at α=0.1 and collapses at α≥0.2 (adversarial sensitivity confirmed)
- Cross-dataset: UNSW-NB15 zero-shot F1=0.0056 (domain shift confirmed; feature schema incompatibility documented)

### Archive Files

- [v1.0-ROADMAP.md](milestones/v1.0-ROADMAP.md) — Full phase details, decisions, and closeout notes
- [v1.0-REQUIREMENTS.md](milestones/v1.0-REQUIREMENTS.md) — All 13 requirements with outcome notes

---

_Next milestone: run `/gsd-new-milestone` to begin planning v1.3_
