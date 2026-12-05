# Stack Research: v1.4 Labeled Capture & Training Export

**Researched:** 2026-12-05 (inline synthesis; 4 subagent researchers failed due to runtime quota, no files produced)
**Overall confidence:** HIGH (grounded in this repo's existing code and stdlib capabilities)

## Recommendation

Use **SQLite (stdlib `sqlite3`)** as the durable capture/label store, **stdlib `csv`** for export, and **FastAPI `StreamingResponse`** for download. No new dependencies.

Rationale: the service is currently stateless and single-operator/local. SQLite gives durable, queryable, atomic writes, easy label updates, and retention pruning with zero deps and WAL mode for concurrent read-during-write. JSONL is append-only and awkward for relabeling; Parquet is columnar/append-unfriendly for mutable labels and overkill for this volume; in-memory loses data on restart (defeats “usable dataset”).

## What Exists (do not replace)

| Layer | Current | Implication |
|---|---|---|
| API | FastAPI router (`src/service/routes.py`): `/health`, `/predict`, WebSocket `/stream` | Add capture/label/export endpoints on the same router/app |
| Scoring payload | `serialize_predictions()` emits `flow_id, timestamp, src_ip, dst_ip, anomaly_score, threat_score, severity, final_decision, confidence, model_scores, shap_top_features, attack_family, …` | Capture row must persist the full feature vector + these score fields + provenance |
| SIEM serializers | `src/service/siem_serializers.py` (CEF/ECS) | Reuse field naming/provenance conventions; do not duplicate severity math |
| Training schema | `src/data/loaders/base.py` — metadata `label_raw,label_binary,label_multiclass,protocol_standard,source_dataset`; 8 classes `Benign,DoS_DDoS,Recon_Probe,Brute_Force,Exploit_Infiltration,Botnet,Web_Attack,Other_Attack` | Export MUST emit these exact columns/values |
| Training splits | Parquet (`std_*`) but loaders accept CSV | CSV export is compatible; no loader change required if schema matches |
| Frontend | React/TS, no new deps; `Connect.tsx` copies one alert JSON/CEF; `api.ts` fetch wrapper; reducer caps 500/100 in memory | Add download action + triage UI; fetch/blob download is native |
| Correlation | Client-side (`alertCorrelation.ts`, 60s/15m by `src_ip`) | Server stores flows by `flow_id`; UI submits label for selected `flow_ids` |

## Recommended Additions

### 1. Storage: SQLite (stdlib) — `data/capture/capture.db` (configurable)

```sql
flows(
  flow_id TEXT PRIMARY KEY,
  captured_at TEXT NOT NULL,          -- ISO8601 UTC
  source TEXT NOT NULL,               -- 'live' | 'replay' | 'demo' (gate export on this)
  src_ip TEXT, dst_ip TEXT, src_port INT, dst_port INT, protocol TEXT,
  anomaly_score REAL, threat_score REAL, threat_confidence REAL,
  severity TEXT, final_decision TEXT, attack_family TEXT,
  model_scores_json TEXT,             -- JSON
  features_json TEXT NOT NULL,        -- canonical feature vector (name->value)
  raw_payload_json TEXT               -- original record for provenance/debug (optional)
);
labels(
  flow_id TEXT PRIMARY KEY REFERENCES flows(flow_id),
  label_binary INTEGER NOT NULL,      -- 0/1
  label_multiclass TEXT NOT NULL,     -- one of 8 canonical categories
  label_raw TEXT NOT NULL,            -- operator-facing value recorded verbatim
  labeled_at TEXT NOT NULL,
  label_source TEXT NOT NULL,         -- 'operator'
  operator_note TEXT
);
```

- WAL mode (`PRAGMA journal_mode=WAL`) + `busy_timeout` for safe concurrent read/export.
- Index on `captured_at`, `source`, and a view/join for “labeled export rows”.
- Retention: cap by max rows and/or max age (config env, e.g. `CAPTURE_MAX_ROWS`, `CAPTURE_MAX_AGE_DAYS`); prune oldest unlabeled first (or oldest overall) in a maintenance step — never block `/predict`.

### 2. Capture hook (non-blocking)

- Hook inside the `/predict` path **after** successful scoring/serialization, before response return is also acceptable if write is fast; safer pattern is `try: store.capture(records, predictions) except: log + metrics, never fail inference`.
- Persist the **input features actually scored** (the aligned vector) plus scores. Record `source` (`live` default; mark demo/replay explicitly — the UI/reducer already knows `isDemo`, but the server must not trust the client alone for training safety; prefer a server-side flag/allowlist and also store client-declared mode as provenance).
- Idempotent on `flow_id` (`INSERT OR IGNORE` / upsert) to survive duplicate submits.

### 3. API surface (additive)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/capture/labels` | Body: `{flow_ids:[], label_binary, label_multiclass, label_raw?, operator_note?}`. Applies verdict to flows (alert-level). Validates category against the 8 canonical values. |
| `GET` | `/capture/flows` | Paginated recent captured flows + label status (for UI triage context / counts). |
| `GET` | `/capture/stats` | Counts: captured, labeled, unlabeled, by class, demo-excluded. Drives “export disabled until confirmed labels exist”. |
| `GET` | `/capture/export.csv` | `StreamingResponse` (`text/csv`) of **labeled, non-demo** rows in canonical schema. 409/empty when no confirmed labels. |

- CSV generation: stream rows with `csv.DictWriter` over chunked SQLite cursor to cap memory on large exports.
- Include a `schema_version`/`exported_at` header comment or companion metadata row strategy ONLY if it doesn’t break loaders; safest is metadata columns in-file plus a small sidecar JSON endpoint — but keep v1 simple: columns in CSV.

### 4. CSV schema (training-contract)

Required metadata (match loader): `label_raw,label_binary,label_multiclass,protocol_standard,source_dataset`.
Provenance (extra, loader-ignored columns are fine): `flow_id,captured_at,src_ip,dst_ip,src_port,dst_port,protocol,anomaly_score,threat_score,severity,final_decision,attack_family,label_source,labeled_at`.
Features: the canonical aligned feature columns (the 77/80-feature vector used by the model) — **exact names/order** from the feature contract; export the values that were scored.

`source_dataset` should be a fixed value like `sentinel_captured_v1` (distinct from CIC/UNSW) so lineage is explicit.

### 5. Frontend

- `api.ts`: `postLabels()`, `getCaptureStats()`, `downloadExportCsv()` (blob download via `URL.createObjectURL` + anchor click — native, no dep).
- `Connect.tsx`: keep JSON/CEF copy; add a “Training export (CSV)” card/panel showing labeled-count + disabled state + download button. Gate on `stats.labeled_confirmed > 0`.
- Triage UI: alert-level action on Alert Detail / Alerts list to assign Benign or an Attack category; submits contributing `flow_ids`. Show “labeled” badge. No auth (single operator).

## Alternatives Considered

| Alternative | Why not |
|---|---|
| JSONL capture files | Mutable labels and filtered export are painful; rotation/locking fiddly on Windows |
| Parquet capture | Append + in-place label updates are awkward; needs careful writer management; CSV is required output anyway |
| In-memory only | Lost on restart; cannot build a real dataset |
| Server-side alert correlation | Duplicates client logic and needs new state model; labeling by `flow_ids` is simpler and matches current architecture |
| Client-side CSV from reducer | Capped at 500 flows, lost on refresh, no authoritative labels/provenance, easy to contaminate with demo data |
| New DB dependency (Postgres/Redis) | Violates “no new deps”, overkill for single-operator local |

## Risks / constraints

- Must not block or slow `/predict` (wrap capture in try/except, bounded work).
- Must not leak demo/sample traffic into export.
- Schema must stay loader-compatible (column names + label domains).
- Windows file locking: use SQLite WAL + short transactions; avoid holding file handles during CSV streaming beyond the query.

## Confidence

- SQLite/stdlib/FastAPI streaming: HIGH (stdlib/established).
- Schema contract: HIGH (read directly from `base.py`).
- Capture hook placement: MEDIUM (needs care around stream vs predict and demo flag source of truth).
