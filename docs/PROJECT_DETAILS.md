# Sentinel AI — Complete Project Reference

> Single-file catalogue of every material detail of the project: purpose, layout,
> data contracts, architecture, endpoints, UI, ML artifacts, milestones,
> configuration, test gates, and operating rules. Companion to
> [`PROJECT_SUMMARY.md`](PROJECT_SUMMARY.md) (short user-facing overview) and
> `.planning/PROJECT.md` (milestone ledger).
>
> Last rebuilt: 2026-12-10.

---

## 1. Identity

| Field | Value |
|---|---|
| Name | Sentinel AI — AI-Based Flow-Level Cyber Threat Detection System |
| Domain | Network intrusion detection (flow metadata + statistical features, **no payload/D PI**) |
| Base dataset | CIC-IDS2017 (8 no-metadata parquet files) |
| Detection model | Hybrid: unsupervised Isolation Forest (UEBA) + supervised XGBoost, late-fusion risk |
| Explainability | SHAP `TreeExplainer` per alert + Streamlit research dashboard |
| Serving | FastAPI (`/health`, `/predict`, `WebSocket /stream`, `/capture/*`, `/actions/*`) |
| Frontend | Vite + React 18 + TypeScript + Tailwind 3.4.19 (Sentinel "Mist & Plum" design) |
| Packaging | Multi-stage hardened Dockerfile (UID 10001) + docker-compose |
| Latest shipped milestone | **v1.6** — Frontend & Streaming Limitations Resolution (2026-12-08) |
| Test status at v1.6 | **329 backend pytest passed / 2 skipped**, **220 frontend vitest passed** |
| Git branch (working) | `ui/phase-13` |

**What "prediction" means:** the system assigns each already-observed flow a
**per-flow threat probability**, converted to a risk tier/alert. It does **not**
forecast future attacks, attacker intent, or timing.

---

## 2. Repository Layout

```
.
├── src/
│   ├── data/               # ingestion, alignment, splitting, captured export
│   │   ├── loaders/        # base.py, cic_ids2018, nsl_kdd, unsw_nb15, ciciot2023
│   │   ├── audit.py, splitters.py, temporal_splitter.py, synthetic.py
│   │   ├── captured_export.py        # load/validate exported training CSV
│   │   └── metadata_dataset_loader.py, cross_dataset_split.py
│   ├── data_generation/    # load_real_data, audit_and_split, rare_class_handler,
│   │                       # synthetic_augmentor
│   ├── features/           # feature_aligner, alignment engine, adversarial_generator,
│   │                       # split, cross_dataset_split
│   ├── models/             # baseline/adversarial/transfer trainers, promotion,
│   │                       # artifact_promoter, augmentation_ablation, UEBA adapter
│   ├── evaluation/         # metrics, ablation, tstr_eval, evasion_test,
│   │                       # generalization_synthesis, quality_checks
│   ├── explain/            # shap_explainer.py
│   ├── streaming/          # PCAP replay, flow aggregation, Zeek/Suricata ingestion
│   ├── retraining/         # captured-data retrainer, calibration, gate, promoter
│   ├── service/            # FastAPI app + capture package
│   │   ├── app.py          # lifespan, CORS, router registration
│   │   ├── routes.py       # /health, /predict, /stream
│   │   ├── label_routes.py # /capture/labels, /capture/stats, /capture/export.csv
│   │   ├── action_routes.py# /actions/collector*, /actions/block-source
│   │   ├── auth.py         # operator token verification
│   │   ├── schemas.py      # Pydantic request/response models
│   │   ├── siem_serializers.py
│   │   ├── stream_bus.py   # StreamBroadcaster pub/sub
│   │   └── capture/        # config, store, labels, export, records, source, model_id
│   └── dashboard/          # Streamlit research dashboard
├── frontend/               # Vite/React/TS app (see §6)
├── tests/                  # 40 pytest modules (see §9)
├── configs/                # data_config.yaml, dataset_schemas/, feature_alignments/
├── saved_models/           # xgb, ueba, fusion, scalers, feature-col manifests
├── evaluation_results/     # ablation/evasion/cross-dataset JSON & CSV
├── data/                   # raw/processed splits + capture/capture.db
├── design/                 # DESIGN.md, architecture.html, VISUAL-AUDIT.md, MANIFEST.md
├── docs/                   # PROJECT_SUMMARY.md, PROJECT_DETAILS.md (this file)
├── scripts/                # maintenance & data-prep utilities
├── .planning/              # GSD: PROJECT, ROADMAP, STATE, milestones, phases
├── Dockerfile, docker-compose.yml, Makefile
├── requirements.txt, requirements-service.txt, requirements_frozen.txt
├── pytest.ini, ruff.toml, CODING_STANDARDS.md
├── README.md, REPRODUCE.md
```

---

## 3. Data Layer

### 3.1 Ingestion & preprocessing (v1.0)
- Loads **8 CIC-IDS2017 no-metadata parquet files**, cleans corrupted labels, drops duplicates.
- **70/15/15** stratified train/val/test split on `MetricGroup`.
- SHA-256 + row-count audit log at `data/processed/splits/audit.json` (`src/data/audit.py`).
- Config: `configs/data_config.yaml` (seed 42, paths, split ratios, rare/mid classes).

### 3.2 Canonical feature contract
- **77 canonical features**, ordered by `CIC_IDS2017_ORDERED_FEATURES` in `src/data/loaders/base.py`.
- Produced by `StreamFeatureNormalizer` for live/stream traffic and by the loader for batch.
- **8 canonical categories** (`STANDARD_META_CATEGORIES`):
  `Benign`, `DoS_DDoS`, `Recon_Probe`, `Brute_Force`, `Exploit_Infiltration`,
  `Botnet`, `Web_Attack`, `Other_Attack`.

### 3.3 Multi-dataset generalization (v1.1)
- Target datasets: **UNSW-NB15, CSE-CIC-IDS2018, NSL-KDD, CIC-IoT-2023**.
- `FeatureAligner` 4-tier semantic alignment; up to **73 features (100% coverage on CIC-IDS2018)**.
- Zero-shot aligned F1 **≥ 0.9496** on campus LAN vs raw baseline **0.0056**.
- Discovered the **Inductive Bias Trap** on CIC-IoT-2023 (ΔF1 = −1.0 under XGBoost warm-start).
- Domain adaptation: closed-form **CORAL** (covariance distance ↓ ~70%, MMD ↓ ~95%) and
  **PyTorch DANN** with Gradient Reversal Layer (F1 = 0.9915 NSL-KDD; 0.7944 CIC-IoT-2023, no target labels).
- Per-dataset schema/alignment YAML in `configs/dataset_schemas/` and `configs/feature_alignments/`.
- Synthesis report: `GENERALIZATION_SYNTHESIS_REPORT.md`.

### 3.4 Synthetic augmentation (v1.0)
- Augmentors: **CTGAN, TVAE, GaussianCopula, SMOTE**.
- Quality gate: synthetic-vs-real AUC **≤ 0.95**; **DCR** privacy check.
- Winner: **SMOTE** (only augmentor passing both gates).

### 3.5 Captured-data export contract (v1.4)
- `src/data/captured_export.py`:
  - `load_captured_export_csv(path)` loads a Sentinel export as a training frame.
  - `validate_training_export(df)` enforces **6 invariants**: no demo/replay, no unlabeled rows,
    no predicted-label leakage, valid label domains, unique `flow_id`, canonical feature count/order.
- Export schema: **95 columns** = 13 provenance (`flow_id`, `captured_at`, `labeled_at`,
  `label_source`, `src_ip`, `dst_ip`, `src_port`, `dst_port`, `protocol`, `xgb_prob`,
  `ueba_risk`, `fused_risk`, `is_threat`) + 5 metadata (`label_raw`, `label_binary`,
  `label_multiclass`, `protocol_standard`, `source_dataset`) + **77 features**
  (`source_dataset = sentinel_captured_v1`).

---

## 4. Models & Evaluation

### 4.1 Artifacts (`saved_models/`)
| File | Role |
|---|---|
| `xgb_model.joblib` | Baseline supervised multi-class classifier |
| `xgb_adversarial_model.joblib` | Evasion-hardened XGBoost (v1.2) |
| `ueba_model.joblib` | Benign-only Isolation Forest anomaly detector |
| `fusion_model.pkl` / `robust_fusion_model.pkl` | Weighted late-fusion risk scorers |
| `scaler_full_d1.joblib`, `scaler_cross_dataset.joblib` | Feature scalers |
| `full_feature_cols.joblib`, `cross_feature_cols.joblib` | Feature-order manifests |

### 4.2 Measured results (`evaluation_results/`)
- **In-distribution fused F1 = 0.9935** (CIC-IDS2017 test, α = 0.0).
- **Evasion (v1.2):** fused F1 **0.9822** at α = 0.2 (target ≥ 0.85; unhardened baseline → 0.0000);
  clean-data drop **0.0149** (≤ 0.02 bound; F1 = 0.9799).
- **Streaming latency:** p95 per-flow **0.7928 ms** (target < 50 ms → 98.4% headroom).
- Files: `baseline_val_results.json`, `evasion_robustness.json`, `evasion_results.csv`,
  `cross_dataset_results.json`, `cross_dataset_unsw_results.{json,csv}`, `fused_5seed_summary.csv`.
- Ablations: 5-seed mean ± std, TSTR, and evasion benchmark.

### 4.3 Streaming inference (v1.2)
- Pure-Python binary **PCAP replay** reader + bidirectional sliding-window `FlowAggregator`.
- Log ingestion: **Zeek `conn.log`** and **Suricata `eve.json`** → canonical 77-feature arrays.
- Zero-retraining inference across XGBoost + UEBA + Robust Risk Fuser.

---

## 5. Backend Service

### 5.1 Endpoints
| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/health` | Model readiness (3/3), exact capture row count | none |
| POST | `/predict` | Micro-batch flow scoring (AnyIO threadpool offload) | none |
| WS | `/stream` | Full-duplex scoring; `?mode=push` autonomous feed + heartbeats + `correlation_id` | none |
| POST | `/capture/labels` | Apply alert-level operator verdict to contributing flows | `X-Operator-Token` |
| GET | `/capture/stats` | Single-snapshot capture/label status (total, labeled, unlabeled, per-category, demo excluded) | `X-Operator-Token` |
| GET | `/capture/export.csv` | Streaming, gated canonical training CSV (409 when no eligible labels) | `X-Operator-Token` |
| GET | `/actions/collector` | Read SIEM collector config (secret redacted) | `X-Operator-Token` |
| POST | `/actions/collector` | Update destination/format (URL validated) | `X-Operator-Token` |
| POST | `/actions/collector/test` | Connection test | `X-Operator-Token` |
| POST | `/actions/collector/rotate-secret` | Rotate API secret | `X-Operator-Token` |
| POST | `/actions/block-source` | Audited source-IP containment (validated IP, no-op truthful status) | `X-Operator-Token` |

Router registration in `src/service/app.py` (`include_router(router|label_router|action_router)`, CORS middleware, lifespan attaches `app.state.capture_store`).

### 5.2 Capture store (`src/service/capture/`)
| Module | Responsibility |
|---|---|
| `config.py` | Builds config from `CAPTURE_*` env vars |
| `store.py` | SQLite **WAL** store; `_lock` + `BEGIN IMMEDIATE`/`COMMIT`/`ROLLBACK`; chunked `IN (?)`; read-only reader; `count`, `count_by_source`, `health_snapshot`; retention pruning |
| `labels.py` | `ApplyLabelsMixin`: `apply_labels`, `get_label`, `label_status`; canonical category validation; upsert (last write wins) |
| `export.py` | `ExportStoreMixin`: streaming CSV generator, 95-column serializer, CSV-injection neutralization |
| `records.py` | Row/serialization models for captured flows |
| `source.py` | Fail-closed `classify_source` (`live` / `demo` / `replay`) |
| `model_id.py` | Model lineage id stamping |

### 5.3 Capture configuration (env)
| Variable | Default / meaning |
|---|---|
| `CAPTURE_ENABLED` | `true` — enable capture |
| `CAPTURE_DB_PATH` | `data/capture/capture.db` |
| `CAPTURE_MAX_ROWS` | Row retention cap |
| `CAPTURE_MAX_AGE_DAYS` | Age retention limit |
| `CAPTURE_PRUNE_INTERVAL` | Opportunistic prune cadence |
| `CAPTURE_SOURCE_BASELINE` | Default source classification |
| `CAPTURE_DEMO_FLOW_PREFIXES` | Prefixes that force `demo` |
| `CAPTURE_MODEL_ID` | Optional model-id override |

Store timestamps use `"%Y-%m-%dT%H:%M:%S.%fZ"`.

### 5.4 Database schema (`capture.db`)
- `flows`: `flow_id` unique, capture timestamp, 5-tuple, protocol, duration, `xgb_prob`,
  `ueba_risk`, `fused_risk`, `is_threat`, `latency_ms`, `source`, `is_training_eligible`,
  `model_id`, and the 77 features (JSON or columns per implementation).
- `labels`: `flow_id` PK → `flows.flow_id` **ON DELETE CASCADE**; `label_binary` 0/1 CHECK;
  `label_multiclass`/`label_raw`/`labeled_at` NOT NULL; `label_source` default `'operator'`;
  `operator_id` (v1.6 audit); nullable `operator_note`.
- **Deliberate omission:** no DB CHECK on category values (would break the `_seed_label`
  test seam); categories validated in the Pydantic/service layer.

### 5.5 Auth (`src/service/auth.py`)
- `require_operator` FastAPI dependency.
- Constant-time token comparison (`secrets.compare_digest`) against `SENTINEL_OPERATOR_TOKEN`.
- Operator identity persisted into `labels.operator_id` for audit.

### 5.6 Safety behaviours
- Capture **never blocks/fails inference**: store errors are caught, logged, counted.
- `/predict` and `/stream` responses unchanged even on store failure (fault injection tested).
- `capture_store is None` → capture endpoints return **503**.
- Blocking store calls run via `anyio.to_thread.run_sync`.
- Row counter is per-process; the DB is the source of truth (multi-worker safe on reads).
- Upsert-safe counting: `record_batch` counts pre-existing ids inside `BEGIN IMMEDIATE`
  and advances `_row_count` only for new ids → `/health` row count is exact.

### 5.7 SIEM integration (`src/service/siem_serializers.py`)
- **ArcSight CEF v0.1** with strict `\|`, `\\`, `\=` escaping and monotonic 1–10 severity.
- **Elastic Common Schema (ECS v8.11.0) / Splunk CIM JSON**.

### 5.8 Streaming broadcaster (`src/service/stream_bus.py`)
- `StreamBroadcaster`: bounded per-subscriber `asyncio.Queue` (default 128).
- `subscribe` / `unsubscribe` / `publish_batch` (non-blocking; drops on full queue).
- Used by `/predict` and push-mode `/stream` to fan out scored flows.

---

## 6. Frontend (`frontend/`)

### 6.1 Stack
- Vite, React 18, TypeScript, Tailwind 3.4.19.
- Dependencies: `react`, `react-dom`, `lucide-react`, Geist/Geist Mono/Manrope fonts.
- Scripts: `dev`, `build` (`tsc -b && vite build`), `typecheck`, `test`, `check:classes`,
  `check:fixture`, `check:assets`, `check:a11y`, `audit:visual`, `copy:benchmarks`,
  `audit:contrast`; `predev`/`prebuild` copy benchmarks.
- Dev server `http://localhost:5173`; API proxied to `127.0.0.1:8000`.

### 6.2 Routes (dependency-free hash router, `src/router.tsx`)
| Route | Screen |
|---|---|
| `#/monitor` (default) | `LiveMonitor` |
| `#/alerts` | `Alerts` inbox |
| `#/alerts/:id` | `AlertDetail` |
| `#/health` | `ModelHealth` |
| `#/connect` | `Connect` |

### 6.3 Component library (`src/components/`)
`StatusHero`, `StatusChip`, `Gauge`, `ActionRow`, `TrafficTable`, `InfoPopover`,
`AlertSheet`, `Chart`, `Button`, `Card`, `AppShell`, `AlertTriagePanel` —
each with a colocated `.test.tsx`. Barrel export in `components/index.ts`.

### 6.4 Services (`src/services/`)
- `api.ts` / `api.capture.test.ts` — API client (health, predict, capture).
- `actions.ts` — collector/block calls.
- `alertCorrelation.ts` + test — **bidirectional endpoint-pair normalization** (v1.6 CORR-01),
  60s/15m `src_ip` windows.
- `streamClient.ts` + test — WebSocket push with exponential reconnect/backoff.
- `healthPoller.ts` — 5s health polling fallback.
- `thresholds.ts` — fail-closed dynamic thresholds from `threshold_calibration.json`.
- `captureExport.ts`, `exportPayload.ts` — gated CSV download (native blob/anchor).
- `formatters.ts`, `modelHealth.ts`, `viewModels.ts` — display transforms.

### 6.5 Telemetry & safety
- `context/TelemetryContext.tsx` + `telemetryReducer.ts`.
- **Invariant:** simulated/replayed flows can never yield "Your network looks safe".
- Demo/replay rows carry a visible badge and can never originate an enabled training export.
- No fake controls: gated actions show truthful disabled reasons.

### 6.6 Design system
- `design/DESIGN.md` tokens; approved breakpoints `mobile:`/`tablet:`/`desktop:`/`wide:`.
- `check:classes` Tailwind token gate (163 token classes, 0 missing at v1.3).
- `check:a11y` (reduced motion, contrast, transparency, focus trap/rings), `audit:visual`
  pixel diff at 1440px/375px, `check:assets` ensures **0 backend leaks** in built assets.

---

## 7. Milestones (chronological)

### v1.0 — Detection pipeline (2026-11-03) · 13/13
CIC-IDS2017 ingestion + 70/15/15 split + SHA-256 audit; UEBA IF + XGBoost; SMOTE winner;
quality gate (AUC ≤ 0.95) + DCR; late-fusion; SHAP; Streamlit dashboard; 5-seed ablation,
TSTR, evasion benchmark. Fused F1 = 0.9935.

### v1.1 — Cross-dataset generalization (2026-11-07) · 12/12
4 new datasets, `FeatureAligner`, transfer learning, CORAL + DANN, zero-shot benchmark
(F1 0.9496 vs 0.0056), multi-seed benchmark, synthesis report.

### v1.2 — Evasion hardening & production pipeline (2026-11-09) · 12/12
Centroid-directed perturbations α∈[0,0.5]; robust F1 0.9822 @ α=0.2; PCAP/Zeek/Suricata
streaming; p95 0.7928 ms; Docker/compose; FastAPI `/health` `/predict` `/stream`;
CEF + ECS/CIM serializers; 34 integration tests.

### v1.3 — Sentinel "Mist & Plum" web frontend (2026-12-05) · 7/7
Vite/React/TS/Tailwind; 10 primitives (196 tests / 26 files); telemetry adapters +
correlation + safety invariant; 7 Stitch screens across 5 hash routes; motion/a11y;
visual audit; production build with benchmark packaging, 0 backend leaks.

### v1.4 — Labeled capture & training export (2026-12-08) · 18/18
- **Phase 14 CAP-01..04:** SQLite WAL scored-flow capture (77 features), source
  classification, fault isolation, retention + counts.
- **Phase 15 LBL-01..04:** `POST /capture/labels`, `GET /capture/stats`, 8 categories,
  `label_source='operator'`, idempotent replacement, unknown-id reporting.
- **Phase 16 EXP-01..04:** streaming 95-column `GET /capture/export.csv`, `409` gating,
  formula-injection neutralization, numeric stability.
- **Phase 17 UI-01..03:** Connect capture stats + gated CSV download, `AlertTriagePanel`,
  demo/replay exclusion badges.
- **Phase 18 TRN-01..03:** `load_captured_export_csv`, `SupervisedModel` smoke train/predict,
  6-invariant `validate_training_export`.

### v1.5 — Automated retraining & evaluation loop (2026-12-08) · 8/8
- **Phase 19 SPLIT-01..02:** deterministic chronological + group-aware split
  (`split_captured_temporal`) with leakage/class-presence gates.
- **Phase 20 RETRAIN-01..02:** `retrain_from_captured_csv`, val-only
  `calibrate_thresholds_on_val`, staged `.joblib` + `threshold_calibration.json` +
  `retrain_manifest.json`.
- **Phase 21 GATE-01..02:** `evaluate_candidate_dir` (clean F1, evasion F1 @ α=0.2,
  p95 latency), regression-blocking `check_promotion_gate`.
- **Phase 22 ROLL-01..02:** atomic `promote_candidate` with SHA-256 `active_manifest.json`,
  `rollback_promotion` backup restore.

### v1.6 — Frontend & streaming limitations (2026-12-08) · 5/5
- **Phase 23 CORR-01:** bidirectional endpoint-pair alert correlation.
- **Phase 24 STREAM-UI-01..02:** `StreamBroadcaster`, `/stream?mode=push` heartbeats +
  `correlation_id`; `streamClient.ts` reconnect/backoff + polling fallback.
- **Phase 25 AUTH-01 / ACT-01:** constant-time `require_operator`, `operator_id` label audit,
  `/actions/*` collector/block endpoints, live `Connect`/`AlertDetail` wiring.

---

## 8. Planning System (GSD)

- `.planning/PROJECT.md` — milestone ledger, shipped summaries, requirement archive.
- `.planning/ROADMAP.md` — phase definitions + progress table (note: Phase 25 row lags).
- `.planning/STATE.md` — milestone state; currently `v1.6 / status: milestone_complete`.
- `.planning/milestones/v1.0…v1.6-{REQUIREMENTS,ROADMAP}.md` + audit reports.
- `.planning/phases/14…25-*/` — per-phase `*-RESEARCH.md`, `*-PLAN.md`, verification.
- `.planning/codebase/`, `research/`, `reports/`, `onboarding/`, `config.json`.
- GSD tooling: `node .agents/gsd-core/bin/gsd-tools.cjs query <subcommand>`.

---

## 9. Tests & Quality Gates

### 9.1 Backend (`tests/`, pytest)
40 modules, including:
- Capture: `test_capture_store`, `test_capture_retention`, `test_capture_api`,
  `test_capture_labels_store`, `test_capture_labels_api`, `test_capture_export_store`,
  `test_capture_export_api`, `test_training_boundary`.
- Service: `test_service_api`, `test_siem_serializers`, `test_stream_push`,
  `test_operator_auth_actions`, `test_container_integration`.
- ML: `test_adversarial_generator/trainer`, `test_feature_aligner`, `test_dataset_loaders`,
  `test_dataset_schemas`, `test_aligned_zeroshot`, `test_coral_adapter`, `test_dann_model`,
  `test_transfer_trainer/benchmark`, `test_domain_adaptation_benchmark`,
  `test_evasion_hardening`, `test_generalization_synthesis`, `test_splits`,
  `test_temporal_splitter`, `test_pcap_streaming`, `test_streaming_pipeline`,
  `test_log_ingestion`, `test_captured_retrainer`, `test_promotion_gate`,
  `test_artifact_promoter`, `test_audit_reproducibility`,
  `test_open_limitations_resolved`.
- Run: `.\.venv\Scripts\python.exe -m pytest tests/ -v -p no:cov`

### 9.2 Frontend (`vitest`)
- Component, context, router, reducer, services, capture, and actions suites.
- Run: `npm test` in `frontend/` (**220 passed** at v1.6).

### 9.3 Gates
| Gate | Command | Checks |
|---|---|---|
| Backend tests | `make test` / pytest | all suites |
| Lint | `make lint` (ruff) | `ruff.toml` |
| Class coverage | `npm run check:classes` | Tailwind token classes present |
| Fixture integrity | `npm run check:fixture` | deterministic fixtures |
| Build assets | `npm run check:assets` | benchmark copy, 0 backend leaks |
| Accessibility | `npm run check:a11y` | motion/contrast/focus |
| Visual audit | `npm run audit:visual` | 1440px & 375px pixel diff |
| Contrast | `npm run audit:contrast` | WCAG |

---

## 10. Configuration & Operations

### 10.1 Key config files
- `configs/data_config.yaml` — seed, paths, split ratios, rare/mid classes.
- `configs/dataset_schemas/*.yaml` — per-dataset column contracts.
- `configs/feature_alignments/*.yaml` — semantic alignment maps.
- `threshold_calibration.json` — decision thresholds consumed by frontend (fail-closed).
- `pytest.ini`, `ruff.toml`, `CODING_STANDARDS.md`.

### 10.2 Run locally (Windows PowerShell)
```powershell
# Backend
.\.venv\Scripts\python.exe -m uvicorn src.service.app:app `
  --host 127.0.0.1 --port 8000 --ws-max-size 1048576

# Frontend
cd frontend; npm run dev        # http://localhost:5173

# Tests
.\.venv\Scripts\python.exe -m pytest tests/ -v -p no:cov
cd frontend; npm test
```

### 10.3 Docker
```bash
docker compose up --build
```
- Multi-stage Dockerfile, unprivileged **UID 10001**, curl healthcheck.
- Models mounted read-only: `./saved_models:/app/saved_models:ro`.

### 10.4 Make targets
`help, setup, data, synth, train, ablation, streaming, evasion, eval, dashboard, serve,
test, lint, frontend-install, frontend-build, frontend-test, docker, clean`.

---

## 11. Operating Rules (project invariants)

1. **No new third-party dependencies** without explicit approval (repo keeps the existing
   React stack + stdlib/pandas/pyarrow/FastAPI).
2. **No fake controls** — every button either does real work or is truthfully disabled with a reason.
3. **Demo/sample/replay traffic is never training truth** — enforced server-side at export.
4. **Model predictions are never ground truth** — `label_source` must be `operator`.
5. **Simulated traffic can never yield "safe"** — safety invariant in the telemetry reducer.
6. **Capture never breaks inference** — all store errors swallowed, logged, counted.
7. **Every requirement needs a verifiable automated pass/fail gate.**
8. **Keep changes surgical; files < 500 lines; never commit secrets/.env.**
9. **Validate at system boundaries** (Pydantic, IP/URL validators).
10. Approved breakpoints/tokens only (`design/DESIGN.md`).

---

## 12. Known Notes & Open Items

- **Phase 25 is complete and verified** (`25-VERIFICATION.md`, status `passed`, 2026-12-08):
  `AUTH-01` + `ACT-01` covered; re-verified 2026-12-10 with
  `tests/test_operator_auth_actions.py` + capture label/export API tests
  (**19 passed**) and the Phase 25 frontend action suite (**3 passed**).
- `ROADMAP.md` progress table and `v1.4-REQUIREMENTS.md` traceability were synced on
  2026-12-10 (Phase 25 → `2/2 Complete`; v1.4 LBL/EXP/TRN/UI rows → `Complete`).
- Working tree on `ui/phase-13` currently carries uncommitted changes across backend,
  frontend, and `.planning/` (v1.4–v1.6 work + milestone archives) — needs a commit pass.
- No hardware acceleration, no DPI/payload extraction, no kernel capture driver (by design).
- Counter is per-process; multi-worker deployments must treat the SQLite DB as source of truth.
