# Phase 14: Scored-Flow Capture Foundation - Context

**Gathered:** 2026-12-06
**Status:** Ready for planning

<domain>
## Phase Boundary

Deliver a durable, non-blocking capture store that persists every scored flow from `/predict` and `/stream` — canonical 77-feature vector, model scores, provenance, source classification, and timestamps — with a retention policy and observable failure handling. This phase does **not** add labeling, export, or training-proof endpoints; those belong to Phases 15–18.

</domain>

<decisions>
## Implementation Decisions

### Source Trust (CAP-02)
- **D-01:** Source classification is **fail-closed and downgrade-only**. The server has a configured baseline (default `live`); a request may mark itself `demo` or `replay`, but can never promote itself to `live`. Export eligibility trusts only `live`. — **Reversibility:** costly — changing this later would rewrite the meaning of stored rows and the API contract the frontend/export depend on.
- **D-02:** The server **auto-downgrades known markers** to non-live: RFC 5737 TEST-NET addresses (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`), known fixture/sample flow-id prefixes, and the client demo/replay flag. A forgotten client flag must not silently contaminate training data.
- **D-03:** Demo/replay flows are **persisted with their source** but excluded from default read/export queries. Storing them preserves an audit/debug trail without risking export.
- **D-04:** Every captured flow records a **per-row model identifier/hash** plus capture timestamp, so provenance survives model swaps.

### Retention (CAP-04)
- **D-05:** Default retention is **100,000 rows or 30 days, whichever comes first**, both overridable via environment config (`CAPTURE_MAX_ROWS`, `CAPTURE_MAX_AGE_DAYS`).
- **D-06:** Pruning deletes the **oldest unlabeled rows first**, then oldest labeled rows only after unlabeled are exhausted. Confirmed training rows are preserved longest.
- **D-07:** Pruned rows are **hard-deleted**, not archived. The exported CSV (Phase 16) is the durable training artifact; the capture DB is a rolling buffer. — **Reversibility:** one-way — deleted rows cannot be recovered.
- **D-08:** Pruning runs **opportunistically on write** (e.g. every N inserts), wrapped so it can never fail a prediction request. No background thread.

### Sensitive Fields
- **D-09:** Raw `src_ip`/`dst_ip` are stored **locally only** for triage, correlation, and audit, and are **omitted from the training CSV** (they are not model features).
- **D-10:** The store keeps **structured fields + the 77 canonical features + scores only** — no raw request payload. This avoids retaining packet-borne sensitive data and keeps rows small.

### Failure Visibility (CAP-03)
- **D-11:** Capture failures are **logged**, increment a **failure counter**, and expose **capture health** (last successful write, failure count, row count) in `/health`. Capture failure must not flip the service's detection status to degraded and must never fail `/predict` or `/stream`.

### Re-score Semantics (CAP-01)
- **D-12:** Re-scoring the same `flow_id` is a **last-write upsert**: update features/scores/`model_id`/`captured_at` in place. The **most-restrictive source wins** (demo/replay beats live), and an existing label is **never cleared** by a re-score. — **Reversibility:** costly — changes dedup semantics and the provenance of already-captured rows.

### the agent's Discretion
- Exact environment variable names, SQLite pragmas (WAL, `busy_timeout`), table/index DDL, and connection lifecycle.
- Where exactly the capture hook is inserted in `predict_flows` and the WebSocket loop (must be after scoring, before/around response, always wrapped).
- The prune interval `N`, and whether `/health` capture fields sit under a `capture` sub-object.
- How the `/stream` path applies the same source rules (same fail-closed logic, per-message downgrade only).
- Whether the store opens one connection per operation or a small shared connection guarded for thread-safety.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope and requirements
- `.planning/ROADMAP.md` — Phase 14 goal, dependencies, and success criteria (Phases `14`–`18`).
- `.planning/REQUIREMENTS.md` — `CAP-01`, `CAP-02`, `CAP-03`, `CAP-04` acceptance criteria and verification.
- `.planning/research/STACK.md` — recommended SQLite schema, capture hook, and API shape.
- `.planning/research/ARCHITECTURE.md` — component boundaries, data flow, failure modes.
- `.planning/research/PITFALLS.md` — critical pitfalls (confirmation bias, demo contamination, schema drift, inference breakage).

### Existing service code
- `src/service/routes.py` — `POST /predict` (line ~126) and `WebSocket /stream`; the capture hook points.
- `src/service/schemas.py` — `FlowInputRecord`, `BatchPredictRequest`, `PredictionResponse`, `HealthResponse`.
- `src/service/app.py` — `app.state.pipeline` / `app.state.ready`; where the store should be attached.
- `src/features/feature_aligner.py` — `CIC_IDS2017_ORDERED_FEATURES` (line ~26), the canonical 77-feature order.
- `src/streaming/feature_normalizer.py` — how records map to the 77-feature vector (asserts 77).
- `src/streaming/pipeline.py` — `process_batch` produces the scored predictions to capture.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `StreamFeatureNormalizer.get_feature_names()` / `CIC_IDS2017_ORDERED_FEATURES`: the single source of truth for the 77 exported feature columns.
- `PredictionResponse`: already carries `flow_id`, IPs, ports, protocol, timestamp, duration, `xgb_prob`, `ueba_risk`, `fused_risk`, `is_threat`, `latency_ms` — map directly to capture columns.
- `_env_positive_int()` in `routes.py`: reuse the pattern for `CAPTURE_MAX_ROWS` / `CAPTURE_MAX_AGE_DAYS`.
- `HealthResponse` in `schemas.py`: extend additively with a capture-health sub-object.

### Established Patterns
- FastAPI `APIRouter`, Pydantic schemas in `src/service/schemas.py`, settings via environment variables.
- Inference is offloaded with `anyio.to_thread.run_sync`; capture should follow the same thread-safety assumptions.
- Existing tests in `tests/test_service_api.py` and `tests/test_container_integration.py` show the service test harness to extend.
- Windows + no `git` on PATH: use the full Git path for commits; pytest via `.venv\Scripts\python.exe`.

### Integration Points
- `predict_flows` → after `process_batch` / response construction: best-effort `capture_store.record(...)`.
- `stream_telemetry_endpoint` → per scored frame: same best-effort capture.
- `app.py` startup → construct/attach the store to `app.state`; close on shutdown.
- `GET /health` → add capture health fields without changing the 200/503 semantics.

</code_context>

<specifics>
## Specific Ideas

- The capture DB is a **rolling buffer**, not the system of record for training data — the exported CSV is.
- "A forgotten demo flag must not poison training" is the guiding test for source handling.
- Keep `/predict` latency untouched: capture is strictly best-effort and out of the response's success path.

</specifics>

<deferred>
## Deferred Ideas

- **Labeling API and alert-level triage** — Phase 15 (`LBL-01`–`LBL-04`).
- **Canonical CSV export** — Phase 16 (`EXP-01`–`EXP-04`).
- **Dashboard triage/export UI** — Phase 17 (`UI-01`–`UI-03`).
- **Training-boundary proof and gates** — Phase 18 (`TRN-01`–`TRN-03`).
- **Archiving pruned rows** to Parquet/CSV before deletion — explicitly rejected for this phase (hard delete chosen).
- **Raw request payload retention** — explicitly rejected (structured fields only).
- **IP hashing/anonymization** — not needed now; raw IPs stay local and out of the CSV.
- **Container writable capture mount (`docker-compose.yml`)** — deferred out of Phase 14. The shipped compose file is `read_only: true` with no writable data volume, so a containerized service starts with capture disabled; a `./data/capture` bind mount plus a UID-10001 write check would be required for durable containerized capture. **Owner:** deployment operator. **Forced later by:** the first real containerized deployment that needs durable capture. Phase 14 leaves `docker-compose.yml` untouched (see `14-PATTERNS.md` and `14-RESEARCH.md § Open Questions (RESOLVED)` item 5).

</deferred>

---

*Phase: 14-Scored-Flow Capture Foundation*
*Context gathered: 2026-12-06*
