# Architecture Research: v1.4 Labeled Capture & Training Export

**Researched:** 2026-12-05 (inline synthesis; subagent researchers failed due to runtime quota)
**Overall confidence:** HIGH on boundaries (read from code); MEDIUM on some hook details

## Current Architecture (relevant)

```
[client/UI] --POST /predict--> [routes.predict_flows] -> score -> serialize_predictions() -> JSON response
[client/UI] --WS /stream-----> [routes.stream_telemetry_endpoint] -> per-record score -> JSON frame
[client/UI] --GET /health----> health

Frontend: TelemetryProvider/reducer (in-memory 500 flows/100 alerts) <- poll /health, post /predict
          alertCorrelation.ts groups by src_ip (client-side, 60s/15m)
          Connect.tsx copies one alert JSON/CEF (exportPayload.ts)
```

Stateless service; no persistence. Correlation is client-side only.

## Recommended Architecture

### Component boundaries

| Component | Responsibility | Location |
|---|---|---|
| `CaptureStore` | Durable capture + label CRUD + export query; owns SQLite schema/migrations | `src/service/capture_store.py` (new) |
| `capture` routes | HTTP endpoints for labels/stats/export (and optional flows list) | `src/service/routes.py` or `src/service/capture_routes.py` (new router) |
| Capture hook | Best-effort persist after scoring | called from `predict_flows` (and stream path if in scope) |
| CSV builder | Maps stored flow+features+label -> canonical row | `src/service/capture_store.py` or `src/service/export_schema.py` |
| Frontend API | `postLabels/getCaptureStats/downloadExport` | `frontend/src/services/api.ts` |
| Triage UI | Alert-level label action (passes contributing flow_ids) | `Alerts.tsx` / `AlertDetail.tsx` (+ small component) |
| Export UI | Stats + gated CSV download | `frontend/src/screens/Connect.tsx` |

### Data flow

```
/predict request
  -> validate + score (existing)
  -> serialize_predictions() (existing)
  -> capture_store.record_scored_flows(records, serialized, source=live|demo)  [best-effort, try/except]
  -> return response (unchanged)

operator triages alert in UI (alert has contributing flow_ids from client correlation)
  -> POST /capture/labels {flow_ids, label_binary, label_multiclass, label_raw, operator_note}
  -> store upserts labels for those flow_ids (only if flow exists & not demo-excluded policy)

operator downloads
  -> GET /capture/export.csv?labeled_only=true
  -> store streams joined rows (flows INNER JOIN labels) WHERE source != 'demo' AND labeled
  -> StreamingResponse(text/csv) with canonical columns
```

### Key integration decisions

1. **Hook in `/predict` (and stream) — not middleware.** Middleware can’t see parsed domain objects/feature vectors cleanly; hook point has both input features and scores. Wrap in try/except so capture never breaks inference.
2. **Server is source of truth for capture; client is source of truth for alert grouping.** Keeps correlation logic in one place (client). Label endpoint accepts explicit `flow_ids` — idempotent, auditable.
3. **Store the scored feature vector.** Export must include the model’s canonical features. Persist the aligned feature dict used for inference (or reconstructable equivalent) as `features_json`; define column order from a single contract (feature list constant / aligner contract) to avoid drift.
4. **Demo exclusion enforced server-side.** A request/source flagged demo is stored with `source='demo'` but excluded from export. Default export query filters `source='live'` (and labeled). Never rely on UI hiding alone.
5. **Idempotency.** `flow_id` PRIMARY KEY; `INSERT OR IGNORE` for flows, `INSERT OR REPLACE` (or upsert) for labels. Reposting a label is a relabel.
6. **Retention.** Enforce cap on insert/periodic maintenance (delete oldest rows beyond `CAPTURE_MAX_ROWS` / older than `CAPTURE_MAX_AGE_DAYS`). Keep it cheap; run opportunistically.

### Patterns to follow

- Keep router style consistent with existing `routes.py` (`APIRouter`, Pydantic models in `api_schemas.py`).
- Keep “no fake controls”: export button disabled with explicit reason when no confirmed labels.
- Preserve the v1.3 safety invariant (demo/simulated never “safe”) — extend the mental model: demo never becomes training truth.
- Reuse `STANDARD_META_CATEGORIES` / label domain from `base.py` (or a shared constant) rather than duplicating strings.

### Anti-patterns to avoid

- **Do not** write capture synchronously in a way that can fail the prediction response.
- **Do not** build server-side alert correlation just for labeling (duplicates client, drifts).
- **Do not** export model-predicted labels as ground truth; `label_source` must distinguish operator-confirmed.
- **Do not** let CSV column names/order diverge from loader/aligner contract.
- **Do not** load the whole export into memory; stream it.

### Scalability / retention

| Volume | Approach |
|---|---|
| <100k rows (expected v1.4) | SQLite WAL, indexed, streamed CSV — trivial |
| 100k–1M | Still fine with SQLite; enforce retention cap; stream export |
| >1M / multi-user | Out of scope; would need Postgres + pagination + auth (not this milestone) |

### Failure modes

| Failure | Handling |
|---|---|
| Capture write fails | log warning, increment metric/counter, return prediction response normally |
| Duplicate flow_id | ignore/merge idempotently |
| Label for unknown flow_id | 404/partial result with clear message; do not create phantom rows |
| Service restart | SQLite persists; no loss |
| Partial/locked DB (Windows) | WAL + busy_timeout + short transactions; export uses read transaction |
| Demo flagged inconsistently | server defaults to safe exclusion; export query requires non-demo |

## Suggested build order (feeds roadmap)

1. Capture store + schema/contract (foundation, testable in isolation)
2. `/predict` capture hook + stats/flows read endpoints
3. Label endpoint (depends on stored flows)
4. CSV export endpoint (depends on labels + schema mapping)
5. Frontend triage + Connect download + gates
6. Loader/aligner smoke-test proof (end-to-end gate)
