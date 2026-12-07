# Phase 14: Scored-Flow Capture Foundation - Research

**Researched:** 2026-12-06
**Domain:** Durable scored-flow capture on stdlib SQLite inside a FastAPI/AnyIO service
**Confidence:** HIGH (code read this session; SQL semantics and latency measured on this machine)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Source Trust (CAP-02)
- **D-01:** Source classification is **fail-closed and downgrade-only**. The server has a configured baseline (default `live`); a request may mark itself `demo` or `replay`, but can never promote itself to `live`. Export eligibility trusts only `live`. — **Reversibility:** costly — changing this later would rewrite the meaning of stored rows and the API contract the frontend/export depend on.
- **D-02:** The server **auto-downgrades known markers** to non-live: RFC 5737 TEST-NET addresses (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`), known fixture/sample flow-id prefixes, and the client demo/replay flag. A forgotten client flag must not silently contaminate training data.
- **D-03:** Demo/replay flows are **persisted with their source** but excluded from default read/export queries. Storing them preserves an audit/debug trail without risking export.
- **D-04:** Every captured flow records a **per-row model identifier/hash** plus capture timestamp, so provenance survives model swaps.

#### Retention (CAP-04)
- **D-05:** Default retention is **100,000 rows or 30 days, whichever comes first**, both overridable via environment config (`CAPTURE_MAX_ROWS`, `CAPTURE_MAX_AGE_DAYS`).
- **D-06:** Pruning deletes the **oldest unlabeled rows first**, then oldest labeled rows only after unlabeled are exhausted. Confirmed training rows are preserved longest.
- **D-07:** Pruned rows are **hard-deleted**, not archived. The exported CSV (Phase 16) is the durable training artifact; the capture DB is a rolling buffer. — **Reversibility:** one-way — deleted rows cannot be recovered.
- **D-08:** Pruning runs **opportunistically on write** (e.g. every N inserts), wrapped so it can never fail a prediction request. No background thread.

#### Sensitive Fields
- **D-09:** Raw `src_ip`/`dst_ip` are stored **locally only** for triage, correlation, and audit, and are **omitted from the training CSV** (they are not model features).
- **D-10:** The store keeps **structured fields + the 77 canonical features + scores only** — no raw request payload. This avoids retaining packet-borne sensitive data and keeps rows small.

#### Failure Visibility (CAP-03)
- **D-11:** Capture failures are **logged**, increment a **failure counter**, and expose **capture health** (last successful write, failure count, row count) in `/health`. Capture failure must not flip the service's detection status to degraded and must never fail `/predict` or `/stream`.

#### Re-score Semantics (CAP-01)
- **D-12:** Re-scoring the same `flow_id` is a **last-write upsert**: update features/scores/`model_id`/`captured_at` in place. The **most-restrictive source wins** (demo/replay beats live), and an existing label is **never cleared** by a re-score. — **Reversibility:** costly — changes dedup semantics and the provenance of already-captured rows.

### the agent's Discretion
- Exact environment variable names, SQLite pragmas (WAL, `busy_timeout`), table/index DDL, and connection lifecycle.
- Where exactly the capture hook is inserted in `predict_flows` and the WebSocket loop (must be after scoring, before/around response, always wrapped).
- The prune interval `N`, and whether `/health` capture fields sit under a `capture` sub-object.
- How the `/stream` path applies the same source rules (same fail-closed logic, per-message downgrade only).
- Whether the store opens one connection per operation or a small shared connection guarded for thread-safety.

### Deferred Ideas (OUT OF SCOPE)
- **Labeling API and alert-level triage** — Phase 15 (`LBL-01`–`LBL-04`).
- **Canonical CSV export** — Phase 16 (`EXP-01`–`EXP-04`).
- **Dashboard triage/export UI** — Phase 17 (`UI-01`–`UI-03`).
- **Training-boundary proof and gates** — Phase 18 (`TRN-01`–`TRN-03`).
- **Archiving pruned rows** to Parquet/CSV before deletion — explicitly rejected for this phase (hard delete chosen).
- **Raw request payload retention** — explicitly rejected (structured fields only).
- **IP hashing/anonymization** — not needed now; raw IPs stay local and out of the CSV.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| CAP-01 | Persist every scored flow with structured fields, scores, timestamp, and the full 77-feature canonical vector; idempotent by `flow_id` | `process_batch(..., with_features=True)` supplies the exact model input (§3.1); `flows` table + upsert SQL (§2.2–2.3); `get_flow()` returns a 77-key `features` object (§2.5) |
| CAP-02 | Record `source` (`live`/`demo`/`replay`); server-side default authority; demo/replay excluded from training-eligible queries | Fail-closed rank-max classifier (§4), stored `is_training_eligible` + `CHECK` (§2.1), auto-downgrade markers verified against the real fixture (§4.2), `query_training_eligible()` (§2.5) |
| CAP-03 | Capture never blocks or fails inference; errors logged and counted | Two-hop `run_sync` + never-raising `record_batch_best_effort` (§3.3); fault-injection test matrix (§Validation); measured p95 0.5 ms write (§3.4) |
| CAP-04 | Configurable retention (`CAPTURE_MAX_ROWS`, `CAPTURE_MAX_AGE_DAYS`), opportunistic pruning, row counts exposed | Prune SQL verified on a 100k-row DB (§6.2); counter-scheduled prune in its own transaction (§6.1); `/health` capture snapshot (§7) |
</phase_requirements>

## Research Summary

Phase 14 is a persistence phase with a hostile failure budget: it must write every scored flow durably, yet add zero new failure modes to `/predict` and `/stream`. The research below is therefore built around one seam — a single `CaptureStore` that owns schema, source classification, model provenance, and retention — and two hooks that hand it already-computed data from inside the existing `anyio.to_thread.run_sync` offload, so no sync `sqlite3` call ever runs on the event loop.

Three findings drive the design. First, the 77 canonical features the model actually saw are computed inside `StreamingInferencePipeline.process_batch` and are currently discarded; the cheapest correct capture path is an additive `with_features=True` flag on that method rather than re-normalizing the records a second time (a full 1,000-row re-normalization would add ~8 ms per request, versus ~0.2 ms for the write). Second, the two properties that must never regress — "demo never becomes training truth" and "a label survives a re-score" — are both enforced structurally, not procedurally: a stored, indexed `is_training_eligible` column guarded by a multi-column `CHECK`, and a separate `labels` table that the flows upsert physically cannot touch. Third, retention must never run `COUNT(*)` per request (measured 8.9 ms at the 100k cap) and must never let a prune failure roll back an insert (measured 18 ms for the unlabeled-first prune scan, which runs once per 500 writes).

Measured on this machine with the repo's own `.venv`: single-row write median **0.172 ms** (p95 0.496 ms), 1,000-row batch **15.9 ms**, 100k rows ≈ **215 MB**, export page (500 rows) **0.68 ms** with an index on `(source, captured_at)`. Capture is therefore affordable on the request path as a bounded, awaited best-effort write, with no background thread.

**Primary recommendation:** Add a `src/service/capture/` package (`config.py`, `source.py`, `model_id.py`, `store.py`) whose `CaptureStore.record_batch()` is called through `anyio.to_thread.run_sync` immediately after scoring in both endpoints, wrapped so it can only log and count; store the 77 features as a JSON **array** in canonical order plus a schema hash, keep labels in a FK-linked `labels` table, and index `(is_training_eligible, captured_at)`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Durable scored-flow persistence | Database / Storage | API / Backend | SQLite owns durability, atomicity, and retention; the backend only hands it rows |
| Canonical 77-feature vector extraction | API / Backend (scoring layer) | — | The vector exists only inside `process_batch`; the store must receive it, not recompute it |
| Source classification (fail-closed) | API / Backend | Database / Storage | Policy is server-side; the store persists the verdict and enforces eligibility with a `CHECK` |
| Model provenance | API / Backend (startup) | Database / Storage | Artifact hashes are only knowable at model-load time; each row carries the result |
| Retention / pruning | Database / Storage | API / Backend (trigger) | SQL does the deletion; the request path only decides *when* to ask |
| Health surface | API / Backend | — | `/health` composes a snapshot; it must not change 200/503 semantics |
| Training-eligibility filtering | Database / Storage | — | `source='live'` is the single authority; Phase 16 only reads it |

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `sqlite3` (stdlib) | SQLite **3.50.4**, `sqlite3.threadsafety == 3` | Durable capture store, upsert, retention | Zero new dependencies; WAL gives concurrent read-during-write; `ON CONFLICT DO UPDATE` gives idempotent re-score in one statement [VERIFIED: `.venv` probe, this session] |
| `json` (stdlib) | 3.12.13 | Serialize the 77-feature vector | Compact ordered array; no third-party serializer needed |
| `ipaddress` (stdlib) | 3.12.13 | RFC 5737 TEST-NET detection | Correct CIDR membership for IPv4/IPv6 without string prefixes |
| `hashlib` (stdlib) | 3.12.13 | Model provenance hash; feature-schema hash | `hashlib.file_digest()` streams artifacts without loading them into memory |
| `anyio.to_thread.run_sync` | 4.16.0 | Keep sync `sqlite3` off the event loop | Already the service's offload primitive (`routes.py:174`) [VERIFIED: src/service/routes.py:172-175] |
| `fastapi` / `pydantic` | 0.162.2 / 2.14.3 | Additive `HealthResponse.capture` sub-model | Nested Pydantic model keeps `model_dump()` (used by the 503 path) working [VERIFIED: .venv probe, this session] |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `pytest` | 8.2.2 | Test harness | All phase tests; `tmp_path` + `monkeypatch` already used across the suite |
| `fastapi.testclient.TestClient` | (bundled) | Exercises real lifespan + `app.state` | Integration tests for `/predict`, `/stream`, `/health` |
| `threading.Lock` (stdlib) | 3.12.13 | Guards the single shared writer connection | One writer connection for the process; readers use a separate read-only connection |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Stored `is_training_eligible` column | `VIRTUAL` generated column | Generated columns are supported (3.31+) and stay consistent, but the planner ignored the index on an unanalyzed table in a 100k-row probe (234 ms scan vs 11 ms indexed); a stored column + multi-column `CHECK` is deterministic and still cannot drift |
| JSON array for features | JSON object (`{name: value}`) | Object is self-describing but measured **2,943 B/row vs 1,511 B/row**; at the 100k cap that is ~294 MB vs ~151 MB of payload. `get_flow()` still returns a 77-key object, so the API contract is unchanged |
| Single shared writer connection | Connection per operation | Per-operation connections re-run pragmas and churn WAL handles on Windows; median write is 0.17 ms, so open/close would dominate. One `check_same_thread=False` connection + `threading.Lock` is the documented CPython pattern for `threadsafety == 3` |
| `INSERT OR REPLACE` | `ON CONFLICT DO UPDATE` | `OR REPLACE` is DELETE+INSERT: it would cascade-delete the row's label, reset `first_captured_at`, and break D-12 |
| `BackgroundTasks` for capture | Awaited `run_sync` write | Starlette background tasks run after the response on REST but do not exist for WebSocket frames; mixing them yields two different guarantees and flaky tests. A bounded awaited write is uniform and p95 0.5 ms |

**Installation:**

```bash
# No installation. This phase must add zero third-party dependencies.
```

## Package Legitimacy Audit

Not applicable — this phase installs no external packages. Every dependency used (`sqlite3`, `json`, `ipaddress`, `hashlib`, `threading`, `datetime`) is Python 3.12 stdlib; FastAPI/Pydantic/AnyIO/pytest are already pinned in `requirements.txt`.

## 1. Architecture Patterns

### System Architecture Diagram

```
POST /predict ─┐
               ├─ FlowInputRecord(s) ──► records: list[FlowDict]
WS /stream ────┘                              │
                                              ▼
                             anyio.to_thread.run_sync(
                               partial(pipeline.process_batch, with_features=True))
                                              │
                                ┌─────────────┴──────────────┐
                                ▼                            ▼
                    list[StreamPrediction]        feat_matrix (N, 77) float32
                                │                            │
                                └─────────────┬──────────────┘
                                              ▼
                            build_capture_records(records, preds, matrix,
                                  baseline, declared_source, model_id, now)
                                              │
                                              ▼
                    await anyio.to_thread.run_sync(store.record_batch_best_effort)
                                              │
                        ┌─────────────────────┴──────────────────────┐
                        ▼                                            ▼
             BEGIN IMMEDIATE → upsert flows → COMMIT      failure → log + counter (never raises)
                        │
                        └─ every N rows: prune(age cutoff, then row cap)  [own transaction]

GET /health ──► capture snapshot (enabled, last_write_at, failure_count, row_count)
                → nested in HealthResponse; 200/503 logic untouched
```

Data flow rule: the hooks receive data that already exists in the request scope. No component below the store recomputes features, re-parses records, or inspects the response body.

### Recommended Project Structure

```
src/service/
├── capture/
│   ├── __init__.py        # re-exports CaptureStore, CaptureConfig, classify_source, compute_model_id
│   ├── config.py          # CaptureConfig.from_env(); env parsing + validation
│   ├── source.py          # source rank constants, RFC 5737 networks, classify_source()
│   ├── model_id.py        # compute_model_id(artifact_paths, fusion_method, threshold)
│   ├── records.py         # CaptureRecord dataclass + build_capture_records()
│   └── store.py           # CaptureStore: DDL, upsert, prune, get_flow, health_snapshot
├── app.py                 # lifespan: construct/attach/close store  (MODIFY)
├── routes.py              # two capture hooks + source params + health block  (MODIFY)
└── schemas.py             # CaptureHealth + HealthResponse.capture  (MODIFY)

src/streaming/pipeline.py  # record artifact paths; process_batch(..., with_features=False)  (MODIFY)

tests/
├── conftest.py            # NEW: autouse CAPTURE_DB_PATH isolation
├── test_capture_store.py  # NEW: unit tests (no FastAPI)
├── test_capture_retention.py  # NEW: CAP-04 row-cap/age/cascade/failure unit tests (no FastAPI)
└── test_capture_api.py    # NEW: /predict, /stream, /health integration
```

Splitting into a package (rather than one `capture_store.py`) keeps every file under the repo's 500-line guideline and gives Phases 15–16 a stable seam: label endpoints and the CSV exporter import `CaptureStore`, not routes.

### Pattern 1: Additive `with_features` return on `process_batch`

**What:** Capture needs the exact `(N, 77)` matrix the model consumed. `process_batch` computes it at line 161 and discards it.

```python
# src/streaming/pipeline.py:143-161 (current, verbatim excerpt)
def process_batch(
    self, flow_records: Sequence[FlowRecord | RawFlowEvent]
) -> list[StreamPrediction]:
    ...
    # Step 1: Canonical Feature Normalization into (N, 77) matrix
    feat_matrix = self.normalizer.to_feature_matrix(flow_records)
```

[VERIFIED: src/streaming/pipeline.py:143-161]

**When to use:** Always, in the two service routes. Keep `process_batch(records)` behavior byte-identical so `scripts/extract_sample_flows.py` and `tests/test_streaming_pipeline.py` are untouched.

**Example:**

```python
def process_batch(
    self,
    flow_records: Sequence[FlowRecord | RawFlowEvent],
    *,
    with_features: bool = False,
) -> list[StreamPrediction] | tuple[list[StreamPrediction], np.ndarray]:
    ...
    if with_features:
        return predictions, feat_matrix
    return predictions
```

Why a keyword flag and not a new method: `tests/test_service_api.py::test_websocket_inference_error_is_sanitized` monkeypatches `pipeline.process_batch` to raise (`tests/test_service_api.py:419-432`). Because routes still call `process_batch`, that test keeps working with **zero edits** — even the patched `_boom(_records)` raising `TypeError` on the unexpected keyword still produces the same sanitized 500 frame.

**Anti-pattern:** stashing the last matrix on `self` (e.g. `self._last_features`) — under `anyio.to_thread.run_sync` two requests run concurrently in different worker threads and would capture each other's features.

### Pattern 2: One shared writer connection, `threading.Lock`, separate reader

`sqlite3.threadsafety == 3` on this interpreter means the underlying library is serialized, so a `check_same_thread=False` connection may be used from any thread — but multi-statement transactions still need application-level serialization to stay atomic. A single writer connection behind one `threading.Lock` gives that for free and makes write ordering deterministic.

Readers (`get_flow`, row counts, Phase 16 export) use a **separate read-only connection** (`sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)` — build the URI with `Path.as_uri()` so the Windows drive letter and the space in `C:\Users\rajavardhan reddy\...` are encoded correctly; verified this form opens read-only and rejects writes), because WAL allows a reader to proceed while a writer commits. This is also the seam Phase 16 needs for a lazily consumed export cursor.

### Pattern 3: Encode invariants structurally

Two invariants must survive every future change: demo never becomes eligible, and a re-score never clears a label. Encode them in the schema, not in call-site discipline:

- `CHECK (is_training_eligible = (source = 'live'))` — the eligibility flag cannot disagree with the source (verified: the guard fires on a forced update).
- `labels.flow_id REFERENCES flows(flow_id) ON DELETE CASCADE` — pruning a flow removes its label; the flows upsert never names the `labels` table, so it cannot clobber a label.

### Anti-Patterns to Avoid

- **`INSERT OR REPLACE`:** DELETE+INSERT semantics cascade-delete labels and reset `first_captured_at`. Use `ON CONFLICT(flow_id) DO UPDATE`.
- **Sync `sqlite3` in the route body:** even a 0.2 ms write blocks the event loop for every concurrent request. Keep it in `run_sync`.
- **Per-request `SELECT COUNT(*)`:** 8.9 ms at the 100k cap. Refresh counts at startup/prune, or on `/health` through the read connection.
- **`COUNT(*)` on a cold planner with an unindexed eligibility predicate:** measured 234 ms before the composite index existed; always create `(is_training_eligible, captured_at)`.
- **Recomputing features in the hook:** doubles normalization cost and can silently diverge from the model input if the normalizer changes.
- **Treating loopback as demo:** `FlowInputRecord` defaults both IPs to `127.0.0.1` (`src/service/schemas.py:34-35`); if loopback auto-downgraded, every minimal test payload and local client would become demo.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Idempotent capture + label preservation | Read-then-branch insert/update logic | `INSERT ... ON CONFLICT(flow_id) DO UPDATE` | One statement is atomic under concurrency; read-then-write races |
| Most-restrictive source merge | Python `if/elif` chains per row before writing | `MAX(flows.source_rank, excluded.source_rank)` in the upsert | The merge happens inside the transaction; no read-modify-write window |
| JSON serialization of features | Manual string concatenation | `json.dumps(values, separators=(",", ":"))` | Correct escaping, compact output, round-trips exactly |
| CIDR matching | `startswith("192.0.2.")` | `ipaddress.ip_network` / `ip_address in network` | Handles version mismatch (returns `False`), no prefix false positives |
| Durable file writes | Custom journal/rotation | SQLite WAL + `busy_timeout` | Crash recovery, atomic commits, concurrent readers already solved |
| Model artifact hashing | Manual chunk loop | `hashlib.file_digest(fh, "sha256")` (3.11+) | Streams without loading a 100 MB artifact into RAM |

**Key insight:** every hard part of this phase is already solved by SQLite + stdlib. The only genuinely new logic is the source classifier (≈40 lines) and the row builder (≈30 lines).

## 2. Capture Store Design

### 2.1 Table DDL (exact, verified)

```sql
-- Executed once per writer connection, in this order.
PRAGMA journal_mode = WAL;          -- persistent in the DB file; returns ('wal',)
PRAGMA synchronous  = NORMAL;       -- WAL companion: durable across app crash, cheap
PRAGMA busy_timeout = 2000;         -- ms; bounds cross-process contention
PRAGMA foreign_keys = ON;           -- REQUIRED for labels ON DELETE CASCADE

CREATE TABLE IF NOT EXISTS flows (
  flow_id               TEXT    PRIMARY KEY,
  first_captured_at     TEXT    NOT NULL,          -- preserved across re-scores
  captured_at           TEXT    NOT NULL,          -- last write; 'YYYY-MM-DDTHH:MM:SS.ffffffZ'
  source                TEXT    NOT NULL CHECK (source IN ('live','replay','demo')),
  source_rank           INTEGER NOT NULL CHECK (source_rank BETWEEN 0 AND 2),
  source_reason         TEXT    NOT NULL DEFAULT 'server_baseline',
  is_training_eligible  INTEGER NOT NULL,          -- derived, guarded by CHECK below
  model_id              TEXT    NOT NULL,
  src_ip                TEXT    NOT NULL DEFAULT '',
  dst_ip                TEXT    NOT NULL DEFAULT '',
  src_port              INTEGER NOT NULL DEFAULT 0,
  dst_port              INTEGER NOT NULL DEFAULT 0,
  protocol              INTEGER NOT NULL DEFAULT 0,
  flow_timestamp        REAL    NOT NULL DEFAULT 0, -- client-reported epoch seconds
  duration              REAL    NOT NULL DEFAULT 0,
  xgb_prob              REAL    NOT NULL,
  ueba_risk             REAL    NOT NULL,
  fused_risk            REAL    NOT NULL,
  is_threat             INTEGER NOT NULL CHECK (is_threat IN (0,1)),
  latency_ms            REAL    NOT NULL,
  features_json         TEXT    NOT NULL,          -- JSON array, 77 numbers, canonical order
  feature_count         INTEGER NOT NULL CHECK (feature_count = 77),
  feature_schema_hash   TEXT    NOT NULL,          -- sha256("|".join(feature_names))[:12]
  schema_version        INTEGER NOT NULL DEFAULT 1,
  CHECK (is_training_eligible = (source = 'live')),
  CHECK (source_rank = (CASE source WHEN 'demo' THEN 2 WHEN 'replay' THEN 1 ELSE 0 END))
);

CREATE TABLE IF NOT EXISTS labels (              -- empty until Phase 15; exists now for pruning
  flow_id           TEXT PRIMARY KEY REFERENCES flows(flow_id) ON DELETE CASCADE,
  label_binary      INTEGER NOT NULL CHECK (label_binary IN (0,1)),
  label_multiclass  TEXT    NOT NULL,
  label_raw         TEXT    NOT NULL,
  labeled_at        TEXT    NOT NULL,
  label_source      TEXT    NOT NULL DEFAULT 'operator',
  operator_note     TEXT
);

CREATE INDEX IF NOT EXISTS idx_flows_captured_at
  ON flows(captured_at);
CREATE INDEX IF NOT EXISTS idx_flows_eligible_captured
  ON flows(is_training_eligible, captured_at);
```

**Column decisions that a planner must not "simplify":**

| Column | Why it exists | Consequence if removed |
|--------|---------------|------------------------|
| `source_rank` | Makes "most restrictive wins" a `MAX()` instead of a nested `CASE`; the second `CHECK` ties it to `source` | Upsert needs a 3-level nested `CASE` on every column branch |
| `source_reason` | Answers "why was this row demo?" during triage (`server_baseline`, `client:demo`, `auto:rfc5737`, `auto:fixture_flow_id`) | Demo contamination becomes undiagnosable |
| `first_captured_at` | `captured_at` is overwritten on re-score (D-12), so original capture time is otherwise lost | Provenance gap for Phase 18 leakage analysis |
| `feature_schema_hash` | Detects canonical-order drift without a version bump; directly feeds TRN-03 | Silent feature misalignment on export |
| `feature_count` + `CHECK` | CAP-01's "exactly 77" is enforced by the database, not only by tests | A 76-feature row can be written |
| stored `is_training_eligible` | Indexable, directly queryable by Phase 16, cannot drift (CHECK) | Export must re-derive `source='live'` in every query |
| separate `labels` table | The flows upsert physically cannot clear a label; `ON DELETE CASCADE` cleans up on prune | Labels would need to be preserved by hand in the upsert |

`flow_timestamp` is stored under a distinct name to avoid confusion with `captured_at`; `get_flow()` exposes it as `timestamp` to match `PredictionResponse`.

**Verified behaviours** (probe against the real DDL on this machine):
- live insert → `('live', 1)`; upsert as `demo` → `('demo', 0)`; later upsert as `live` → stays `('demo', 0)` (no promotion).
- forcing `UPDATE flows SET is_training_eligible = 1` raises `CHECK constraint failed: is_training_eligible = (source = 'live')`.
- two rows with the same `flow_id` inside one `executemany` transaction collapse to one row with the stricter source.
- age-prune deletes cascade cleanly (`PRAGMA foreign_key_check` returns no rows).
- 100k-row seed → **215.4 MB** DB file (features ≈1.1 KB JSON per row).

### 2.2 Upsert SQL (last-write, sticky source, stable label)

```sql
INSERT INTO flows (
  flow_id, first_captured_at, captured_at, source, source_rank, source_reason,
  is_training_eligible, model_id, src_ip, dst_ip, src_port, dst_port, protocol,
  flow_timestamp, duration, xgb_prob, ueba_risk, fused_risk, is_threat, latency_ms,
  features_json, feature_count, feature_schema_hash, schema_version
) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
ON CONFLICT(flow_id) DO UPDATE SET
  captured_at          = excluded.captured_at,
  source               = CASE WHEN excluded.source_rank > flows.source_rank
                              THEN excluded.source ELSE flows.source END,
  source_reason        = CASE WHEN excluded.source_rank > flows.source_rank
                              THEN excluded.source_reason ELSE flows.source_reason END,
  source_rank          = MAX(flows.source_rank, excluded.source_rank),
  is_training_eligible = (CASE WHEN (CASE WHEN excluded.source_rank > flows.source_rank
                                          THEN excluded.source ELSE flows.source END) = 'live'
                               THEN 1 ELSE 0 END),
  model_id             = excluded.model_id,
  src_ip               = excluded.src_ip,
  dst_ip               = excluded.dst_ip,
  src_port             = excluded.src_port,
  dst_port             = excluded.dst_port,
  protocol             = excluded.protocol,
  flow_timestamp       = excluded.flow_timestamp,
  duration             = excluded.duration,
  xgb_prob             = excluded.xgb_prob,
  ueba_risk            = excluded.ueba_risk,
  fused_risk           = excluded.fused_risk,
  is_threat            = excluded.is_threat,
  latency_ms           = excluded.latency_ms,
  features_json        = excluded.features_json,
  feature_count        = excluded.feature_count,
  feature_schema_hash  = excluded.feature_schema_hash,
  schema_version       = excluded.schema_version;
```

- `first_captured_at` is **absent** from the `DO UPDATE` list — that is the mechanism, not an omission.
- `labels` is never referenced — a re-score cannot clear a label (verified: label row survives a downgrade upsert).
- `source_reason` follows the winning source; a later live re-score does not overwrite the demo reason.
- Bind `is_threat` as `int(bool(...))`; `True` binds as 1 but explicitness documents the column contract.

### 2.3 Connection lifecycle (recommendation)

```python
class CaptureStore:
    def __init__(self, config: CaptureConfig, model_id: str, clock=None):
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(
            str(config.db_path), timeout=config.busy_timeout_s,
            check_same_thread=False, isolation_level=None,   # explicit transactions
        )
        self._apply_pragmas(self._conn)
        self._ensure_schema()
        self._reader = None            # lazily opened read-only connection
        self._row_count = self._count_rows()   # exact at startup
```

| Option | Correct under `run_sync`? | Windows/WAL behaviour | Verdict |
|--------|---------------------------|-----------------------|---------|
| One connection per operation | Yes | Re-runs pragmas, opens/closes `-wal`/`-shm` handles per request; open cost ≫ 0.17 ms write | Reject |
| Thread-local connections | Yes | Up to 40 long-lived connections and 40 WAL readers; write contention becomes `SQLITE_BUSY` dependent | Reject for Phase 14 |
| **One writer conn + `threading.Lock` + separate RO reader** | Yes | Deterministic write order; readers never block the writer; one place to close on shutdown | **Use this** |

`isolation_level=None` disables the DB-API's implicit transaction handling, so the store controls `BEGIN IMMEDIATE` / `COMMIT` explicitly. `BEGIN IMMEDIATE` takes the write lock up front, which avoids the WAL "upgrade at COMMIT" busy path.

Lifespan wiring (additive):

```python
# src/service/app.py lifespan — inside the existing try/except block, after pipeline attaches
capture_cfg = CaptureConfig.from_env()          # reads env at startup, not import time
model_id = compute_model_id(pipeline.artifact_paths, fusion_method, threshold)
app.state.capture_store = CaptureStore(capture_cfg, model_id)   # or None on failure

# shutdown path (code after `yield` in lifespan, src/service/app.py:75-78)
store = getattr(app.state, "capture_store", None)
if store is not None:
    store.close()                                # closes writer + reader; Windows releases -wal/-shm
```

Startup failure must never flip readiness: wrap store construction in its own `try/except Exception`, set `app.state.capture_store = None`, log at WARNING. The existing readiness block already sets `app.state.ready = False` only when the pipeline fails (`src/service/app.py:70-73`).

### 2.4 Pragmas — recommended values and rationale

| Pragma | Value | Why |
|--------|-------|-----|
| `journal_mode` | `WAL` | Readers (health, Phase 16 export) proceed while the single writer commits; crash-safe. Persistent in the DB file, but re-issue is harmless |
| `synchronous` | `NORMAL` | In WAL this is durable against process crash; only an OS/hardware crash can lose the last commits. Capture is explicitly best-effort (D-07: the CSV is the durable artifact) |
| `busy_timeout` | `2000` ms | Bounds a blocked write to 2 s even if another process (a test or script) holds the lock; keeps `/predict` latency bounded |
| `foreign_keys` | `ON` | Per-connection in SQLite; without it `ON DELETE CASCADE` silently does nothing and pruned flows leave orphan labels |
| `wal_autocheckpoint` | default (1000 pages) | No tuning needed at 100k rows; explicit `wal_checkpoint(TRUNCATE)` measured 40 ms and is optional on `close()` |

### 2.5 Module surface (what Phases 15–18 will consume)

```python
# src/service/capture/store.py
class CaptureStore:
    enabled: bool
    model_id: str
    feature_names: tuple[str, ...]          # == CIC_IDS2017_ORDERED_FEATURES
    feature_schema_hash: str

    def record_batch(self, rows: Sequence[CaptureRecord]) -> int: ...      # raises only to the wrapper
    def record_batch_best_effort(self, rows) -> None: ...                  # NEVER raises
    def get_flow(self, flow_id: str) -> dict | None: ...                   # features -> 77-key dict
    def query_training_eligible(self, limit=100, offset=0) -> list[dict]: ...  # WHERE is_training_eligible=1
    def count_by_source(self) -> dict[str, int]: ...                        # {'live': n, 'replay': n, 'demo': n}
    def count(self) -> int: ...                                             # exact COUNT(*)
    def health_snapshot(self) -> CaptureHealth: ...                         # cached values, never raises
    def prune_now(self) -> int: ...                                         # test/maintenance entry point
    def close(self) -> None: ...
```

`record_batch_best_effort` is the only function routes import; everything else is for tests and later phases.

## 3. Capture Hook Integration

### 3.1 Where the 77 features actually come from

The canonical order is a module constant, not a database concept:

```python
# src/features/feature_aligner.py:25-26
# Canonical 77-feature ordered reference list for CIC-IDS2017
CIC_IDS2017_ORDERED_FEATURES: list[str] = [
```

[VERIFIED: src/features/feature_aligner.py:25-104 — the list ends with `"Idle Min",` at line 103 and `]` at line 104]

The normalizer asserts the invariant at construction and is the only component that maps records to the matrix:

```python
# src/streaming/feature_normalizer.py:29-32
        self.feature_names: list[str] = list(CIC_IDS2017_ORDERED_FEATURES)
        self.feature_indices: dict[str, int] = {feat: idx for idx, feat in enumerate(self.feature_names)}
        self.n_features = len(self.feature_names)
        assert self.n_features == 77, f"Expected 77 canonical features, found {self.n_features}."
```

[VERIFIED: src/streaming/feature_normalizer.py:29-32]

For `/predict` and `/stream` the inputs are `FlowDict` objects (dicts), so `to_feature_matrix` takes the `isinstance(rec, dict)` branch and does a direct `feat_dict.get(name, 0.0)` per canonical name, then `np.nan_to_num(...)` (`src/streaming/feature_normalizer.py:263-272`). **Consequence:** alias names are not applied. A client field named `"Total Length of Fwd Packets"` (as in `tests/test_service_api.py:46-47`) is silently zero for both canonical columns it resembles. Tests must therefore assert *count/order/equality to the matrix*, never "some feature is non-zero".

The prediction objects already carry every structured field CAP-01 needs:

```python
# src/service/schemas.py:95-110
class PredictionResponse(BaseModel):
    """Enriched scoring and threat verdict for an individual flow."""

    flow_id: str
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: int
    timestamp: float
    duration: float
    xgb_prob: float
    ueba_risk: float
    fused_risk: float
    is_threat: bool
    latency_ms: float
```

[VERIFIED: src/service/schemas.py:95-110]

**Score precision decision:** capture the **raw** `StreamPrediction` floats, not `PredictionResponse`'s rounded values. `PredictionResponse` applies `round(p.xgb_prob, 5)` etc. (`src/service/routes.py:187-191`), so a test comparing the captured score to the standard-format response must use `abs=1e-5`. Capturing at the scoring layer is the defensible provenance: the DB records what the model produced, not what one formatter printed.

### 3.2 Exact insertion points

**`POST /predict` — `src/service/routes.py:126-212`.** Current flow:

```python
# src/service/routes.py:172-175
    t0 = time.perf_counter()
    # Offload CPU inference to worker threadpool to preserve async event-loop responsiveness (T-12-04)
    raw_predictions = await anyio.to_thread.run_sync(pipeline.process_batch, records)
    total_batch_latency_ms = (time.perf_counter() - t0) * 1000.0
```

[VERIFIED: src/service/routes.py:172-175]

Concrete change set:

1. Replace the `run_sync` call with `await anyio.to_thread.run_sync(partial(pipeline.process_batch, with_features=True), records)` and unpack `raw_predictions, feat_matrix`.
2. Keep `total_batch_latency_ms` measuring **scoring only** (capture is a second offload, so the metric's meaning is unchanged).
3. Insert the capture call **after** `prediction_responses` is built (line 194) and **before** the `if format == "cef":` branch (line 197). Otherwise the CEF and `json/siem` branches return early (lines 197-206) and those requests would never be captured.

```python
    if store is not None and store.enabled:
        try:
            rows = build_capture_records(
                records=records, predictions=raw_predictions, features=feat_matrix,
                baseline=capture_baseline,            # resolved from env at request scope
                model_id=store.model_id, now=utc_now(),
            )
            await anyio.to_thread.run_sync(store.record_batch_best_effort, rows)
        except Exception:                          # belt and braces; store already swallows
            logger.warning("capture hook failed; continuing", exc_info=True)
```

**`WebSocket /stream` — `src/service/routes.py:215-353`.** Current scoring/send block:

```python
# src/service/routes.py:332-343
            # Offload CPU scoring to threadpool
            try:
                predictions = await anyio.to_thread.run_sync(pipeline.process_batch, records)
                if current_format == "cef":
                    cef_output, _ = serialize_predictions(predictions, "cef")
                    await websocket.send_text(cef_output)
                elif current_format in ("json", "siem"):
                    ecs_output, _ = serialize_predictions(predictions, "json")
                    await websocket.send_json(ecs_output)
                else:
                    response_payload = [p.to_dict() for p in predictions]
                    await websocket.send_json(response_payload)
```

[VERIFIED: src/service/routes.py:332-343]

Change: unpack `(predictions, feat_matrix)`, then run the same best-effort capture in its **own** `try/except` immediately after scoring and before the format branches. A capture exception must not fall through to `except Exception as exc: ... "Inference execution error."` (line 344-348) — that would change the frame the client receives.

**`GET /health` — `src/service/routes.py:85-118`.** Build the snapshot before constructing `HealthResponse`:

```python
    capture = None
    store = getattr(request.app.state, "capture_store", None)
    if store is not None:
        capture = await anyio.to_thread.run_sync(store.health_snapshot)

    resp = HealthResponse(..., capture=capture)
```

The 503 path serializes the whole model (`raise HTTPException(..., detail=resp.model_dump())`, `src/service/routes.py:112-116`), so `capture` must be a JSON-safe nested model (see §7).

### 3.3 The never-failing wrapper shape

```python
# src/service/capture/store.py
def record_batch_best_effort(self, rows: Sequence[CaptureRecord]) -> None:
    if not self.enabled or not rows:
        return
    try:
        self.record_batch(rows)          # may raise: lock, disk, serialization
        self._failure_count_reset_on_success()
    except Exception:
        with self._stats_lock:
            self._failure_count += 1
        logger.warning("capture_write_failed flow_count=%d", len(rows), exc_info=True)
        # never re-raise
```

Rules the planner should encode as acceptance criteria:

1. `record_batch_best_effort` catches `Exception` (not `BaseException`) and returns `None` on failure.
2. `record_batch` may raise; it is the unit-testable inner function.
3. Row building is separate from the write; a bad row must be skipped with a warning, not abort the batch (`build_capture_records` drops any row whose feature length ≠ 77 and logs).
4. `store is None` (startup failure) and `store.enabled is False` are both zero-cost no-ops.
5. The prune path is inside its own `try/except` and its own transaction, so a prune failure cannot roll back the insert.

### 3.4 Measured latency budget

| Operation | Measured | Notes |
|-----------|----------|-------|
| Single-row upsert + commit (WAL, `synchronous=NORMAL`) | median **0.172 ms**, p95 **0.496 ms**, max 1.516 ms (n=200) | [VERIFIED: probe, this session] |
| 1,000-row batch upsert + commit | **15.9 ms** (0.016 ms/row) | Same order as the response's own JSON serialization |
| Second `run_sync` hop | ~0.05–0.2 ms | Threadpool handoff; no event-loop blocking |
| Re-normalizing 1,000 rows in the hook instead of returning the matrix | ~8 ms | Why `with_features=True` is the recommendation |

Net effect: a single-flow `/predict` grows by well under 1 ms; a 1,000-flow batch by ~16 ms on top of a batch that already does vectorized inference. The v1.2 latency budget was p95 0.79 ms/flow with a 50 ms target (`STATE.md:55`), so this is inside the noise.

## 4. Source Classification (fail-closed, downgrade-only)

### 4.1 Rank-max algorithm (single pure function)

```python
# src/service/capture/source.py
SOURCE_RANK = {"live": 0, "replay": 1, "demo": 2}
RANK_SOURCE = {v: k for k, v in SOURCE_RANK.items()}

TEST_NET_V4 = tuple(ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24"))
DEFAULT_DEMO_PREFIXES = ("flow-sample-", "sample-", "demo-", "replay-", "fixture-")

def classify_source(*, baseline: str, declared: Iterable[str], flow_id: str,
                    src_ip: str, dst_ip: str, prefixes=DEFAULT_DEMO_PREFIXES
                    ) -> tuple[str, int, str]:
    rank = SOURCE_RANK.get(baseline, 0)
    reason = "server_baseline"

    for value in declared:
        value = (value or "").strip().lower()
        if not value:
            continue
        r = SOURCE_RANK.get(value)
        if r is None:                      # unknown non-empty declaration -> fail closed
            r, why = 2, f"invalid_declared:{value[:16]}"
        else:
            why = f"client:{value}"
        if r > rank:
            rank, reason = r, why

    if any(_in_test_net(ip) for ip in (src_ip, dst_ip)):
        rank, reason = 2, "auto:rfc5737"
    if flow_id.lower().startswith(prefixes):
        rank, reason = 2, "auto:fixture_flow_id"

    return RANK_SOURCE[rank], rank, reason
```

Property that makes it fail-closed: the effective rank is the **maximum** of the server baseline, every valid declaration, every invalid declaration (treated as demo), and every auto-marker. There is no branch that lowers the rank, so no client input can produce `live` when the baseline is not `live`.

### 4.2 Auto-downgrade markers — verified against this repo's real fixtures

The frontend's replay path posts the approved fixture through `postPredictBatch` with `isSample: true` mapped only on the **client** side (`frontend/src/dev/replay.ts:98-107`); the request itself carries no source flag today. The fixture rows are exactly the markers D-02 describes:

```json
    "flow_id": "flow-sample-01",
    "src_ip": "198.51.100.31",
    "dst_ip": "203.0.113.31",
```

[VERIFIED: frontend/src/dev/fixtures/sample_flows.json:3-5]

So `flow-sample-` + `198.51.100.0/24` + `203.0.113.0/24` auto-catch the replay path **today, with no frontend change** — which is precisely the "forgotten client flag" scenario D-02 exists to survive. `192.0.2.0/24` is included for completeness (TEST-NET-1; the provenance file documents TEST-NET-2/3 usage: `frontend/src/dev/fixtures/sample_flows_provenance.json:5`).

Rules:

- Match **either** IP, not just the source: fixtures can swap direction.
- `_in_test_net` must catch `ValueError` from `ipaddress.ip_address` and return `False`; `src_ip` is a free-form `str` (`src/service/schemas.py:34`), so a hostname must not crash capture.
- Do **not** include loopback (`127.0.0.0/8`) or RFC 1918 ranges — the schema defaults to `127.0.0.1` and private LAN traffic is the product's primary input.
- IPv4-mapped IPv6 (`::ffff:198.51.100.1`) will not match; document as an accepted gap (no client sends it today).

### 4.3 Where the signals come from, per endpoint

| Endpoint | Signal | Shape | Notes |
|----------|--------|-------|-------|
| `POST /predict` | query param | `?source=demo` | Add `source: str \| None = None` to the handler signature **without** a `pattern=`; an invalid value must degrade to demo, never 422 (a 422 would fail a prediction for a capture concern) |
| `POST /predict` | per record | `{"flow_id": ..., "source": "demo"}` | `FlowInputRecord` is `extra="allow"` (`src/service/schemas.py:28`) and `to_record_dict()` overlays extras (`:77-78`), so it is readable as `record.get("source")`; the normalizer ignores non-canonical keys |
| `WS /stream` (connect) | query param | `/stream?source=replay` | Same additive param as the existing `format` param (`src/service/routes.py:216-219`) |
| `WS /stream` (frame) | envelope | `{"source": "replay", "flows": [...]}` | **Must be stripped** alongside `format` (`src/service/routes.py:282` currently strips only `format`); otherwise it becomes a stray flow field |
| `WS /stream` (record) | per record | same as `/predict` | Read from the `FlowDict` built at `src/service/routes.py:311` |
| all | server default | `CAPTURE_SOURCE_BASELINE` | `live` unless the deployment is a demo box |

**Downgrade-only across a connection:** compute `connection_rank = max(server_baseline_rank, connect_param_rank)` once at accept; for every frame compute `frame_rank = max(connection_rank, frame_param_rank, record_ranks, auto_rank)`. A frame cannot promote itself back to `live` after the connection declared `replay`.

**Validation of the baseline:** unknown/empty `CAPTURE_SOURCE_BASELINE` → `live` with a startup warning. It is an operator variable, so failing fast at startup would be defensible, but a warning keeps the service booting (the models are the only readiness gate).

## 5. Per-Row Model Provenance

### 5.1 What is actually available at runtime

`StreamingInferencePipeline` keeps only the directory and the loaded objects; the resolved artifact paths are locals:

```python
# src/streaming/pipeline.py:87-114 (excerpt)
    def _load_models(self) -> None:
        ...
        xgb_path = self.model_dir / "xgb_adversarial_model.joblib"
        if not xgb_path.exists():
            xgb_path = self.model_dir / "xgb_model.joblib"
        ...
        self.xgb_model = joblib.load(xgb_path)
        ...
        ueba_path = self.model_dir / "ueba_model.joblib"
        ...
        fusion_path = self.model_dir / "robust_fusion_model.pkl"
        if not fusion_path.exists():
            fusion_path = self.model_dir / "fusion_model.pkl"
```

[VERIFIED: src/streaming/pipeline.py:87-114]

**`self.model_dir` alone is not provenance.** The directory contains both a fallback and a preferred model (`xgb_model.joblib` vs `xgb_adversarial_model.joblib`), and files can be replaced in place without changing the path. The only stable identifier is a hash of the bytes actually loaded.

**Required additive change:** `_load_models` records its choices once:

```python
        self.artifact_paths: dict[str, str | None] = {
            "xgb": str(xgb_path),
            "ueba": str(ueba_path),
            "fusion": str(fusion_path) if fusion_path.exists() else None,
        }
```

No behaviour change; `tests/test_streaming_pipeline.py` and the existing `/health` readiness checks (`pipeline.xgb_model`, `pipeline.ueba_model`, `pipeline.fuser`) are untouched.

### 5.2 `compute_model_id` — cheap, deterministic, swap-sensitive

```python
# src/service/capture/model_id.py
def compute_model_id(artifact_paths: dict[str, str | None],
                     fusion_method: str, threshold: float | None,
                     *, override: str | None = None) -> str:
    if override:
        return override
    h = hashlib.sha256()
    for name in sorted(artifact_paths):
        path = artifact_paths[name]
        if not path:
            h.update(f"{name}:missing\n")
            continue
        with open(path, "rb") as fh:
            digest = hashlib.file_digest(fh, "sha256").hexdigest()
        h.update(f"{name}:{Path(path).name}:{digest}\n")
    h.update(f"fusion:{fusion_method}:threshold={threshold}\n")
    return "m1-" + h.hexdigest()[:16]
```

- Cost at startup with the current artifacts: `xgb_adversarial_model.joblib` 202,575 B + `ueba_model.joblib` 748,760 B + `robust_fusion_model.pkl` 166 B ≈ **951 KB**, i.e. a few milliseconds, once [VERIFIED: `saved_models/` directory listing, this session].
- Including `fusion_method` and `threshold` matters because `RobustRiskFuser` can be constructed fresh (not loaded) and the threshold can be overridden by env (`src/streaming/pipeline.py:126-141`); two different decisions must not share an id.
- Precedent already in the repo: `scripts/extract_sample_flows.py:181-186` hashes exactly these three artifacts into the fixture provenance. That file's `model_sha256` values (`frontend/src/dev/fixtures/sample_flows_provenance.json:11-15`) can be used as a one-off sanity check, but do not make the test depend on committed model bytes.
- Override `CAPTURE_MODEL_ID` exists for deployments that mount models read-only with a known release id (also avoids hashing a future 500 MB artifact).
- Compute **once at startup**. The service never hot-reloads models (no reload path exists in `app.py`/`pipeline.py`), so per-row recomputation would be pure waste.

**Do not** use mtime or size: a `git checkout`/container rebuild changes mtime without changing the model, and two different checkpoints can share a size.

## 6. Retention & Pruning

### 6.1 Defaults and trigger

| Setting | Default | Env var | Rationale |
|---------|---------|---------|-----------|
| Max rows | 100,000 | `CAPTURE_MAX_ROWS` | D-05 locked default; 100k ≈ 215 MB measured |
| Max age | 30 days | `CAPTURE_MAX_AGE_DAYS` | D-05 locked default; age is a hard bound (CAP-04's "rows older than the age limit are removed") |
| Prune interval | 500 written rows | `CAPTURE_PRUNE_INTERVAL` | Amortizes an 18 ms scan; at ~1k flows/s that is twice a second, at UI rates far less |
| Per-prune delete cap | 5,000 rows | constant | Bounds one prune to tens of ms instead of a multi-second delete after a long idle |

`_writes_since_prune += len(rows)`; when it reaches the interval, reset to 0 and run prune in its **own transaction after the insert commit**. Reason: if prune raises, the captured rows are already durable and the request still succeeds (CAP-03). Two commits happen only once per 500 rows.

### 6.2 SQL (verified ordering semantics)

```sql
-- (a) Age bound: hard cutoff, applies to labeled and unlabeled alike.
DELETE FROM flows WHERE rowid IN (
  SELECT rowid FROM flows
  WHERE captured_at < :cutoff
  ORDER BY captured_at ASC
  LIMIT :max_per_prune
);

-- (b) Row cap, step 1: oldest unlabeled first.
DELETE FROM flows WHERE rowid IN (
  SELECT f.rowid FROM flows f
  WHERE NOT EXISTS (SELECT 1 FROM labels l WHERE l.flow_id = f.flow_id)
  ORDER BY f.captured_at ASC
  LIMIT :remaining_excess
);

-- (c) Row cap, step 2: oldest labeled, only if unlabeled were exhausted.
DELETE FROM flows WHERE rowid IN (
  SELECT f.rowid FROM flows f
  WHERE EXISTS (SELECT 1 FROM labels l WHERE l.flow_id = f.flow_id)
  ORDER BY f.captured_at ASC
  LIMIT :still_excess
);
```

Measured on a 100k-row / 215 MB database with 1,000 labeled rows:

| Query | Cost |
|-------|------|
| (a) age-prune candidate scan (LIMIT 5000) | **2.66 ms** (uses `idx_flows_captured_at`) |
| (b) unlabeled-first candidate scan (LIMIT 5000) | **18.37 ms** (ordered index scan + `labels` PK probes) |
| `SELECT COUNT(*)` | **8.92 ms** |
| `COUNT(*) WHERE source='live'` with `(source,captured_at)` index | **7.28 ms** (covering index; 234 ms without) |
| eligible export page (500 rows) | **0.68 ms** |

[VERIFIED: probe against this machine, this session]

`cursor.rowcount` after each `DELETE` gives the affected rows (verified: 5 deleted, 3 labeled kept in a 15→10 prune), so the store can compute how much of the excess remains without an extra query.

**Count bookkeeping:** do not `COUNT(*)` on the request path.
- At startup: one exact `COUNT(*)` seeds `self._row_count`.
- After a prune transaction: one exact `COUNT(*)` refreshes it (already inside the same transaction).
- `/health`: `health_snapshot()` returns the cached count — exact as of the last prune/startup.
- `count()` (exact, on the read connection) exists for tests and Phase 15 stats; it is **not** called by `/predict`.
- Re-scores make a naive `+= len(rows)` delta wrong, which is why no delta is attempted.

**Age semantics (explicit):** pruning by age removes labeled rows too. That is the literal CAP-04 acceptance ("rows older than the age limit are removed") and is safe because D-07 defines the CSV export as the durable training artifact. The unlabeled-first ordering (D-06) governs the *row cap*, where there is a choice about who dies first.

### 6.3 Startup prune

Run one prune inside the lifespan `try/except` (ignoring the interval). It tightens bounds after downtime and is the only guaranteed prune if the service is restarted before 500 writes. Failure logs and continues — it must not affect `app.state.ready`.

## 7. Health Surface

### 7.1 Additive schema

```python
# src/service/schemas.py
class CaptureHealth(BaseModel):
    enabled: bool
    last_write_at: str | None = None     # ISO-8601 UTC of the last successful write
    failure_count: int = 0               # failed write attempts since process start
    row_count: int = 0                   # exact as of startup/last prune

class HealthResponse(BaseModel):
    status: str
    model_readiness: bool
    models_loaded: dict[str, bool]
    uptime_seconds: float
    timestamp: str
    capture: CaptureHealth | None = None   # NEW — default keeps existing constructors valid
```

[VERIFIED: src/service/schemas.py:121-128 shows the current five fields verbatim]

The default `None` is load-bearing: `tests/test_service_api.py:107-117` constructs `HealthResponse(...)` with only the five existing fields, and must keep passing unchanged.

### 7.2 Semantics that must not change

- `status`, `model_readiness`, and the HTTP code remain a function of `app.state.ready` + the three model attributes only (`src/service/routes.py:90-116`). A capture failure never sets `degraded`.
- `failure_count` counts **write attempts that raised**, not rows; a store disabled at startup reports `enabled: false`, `row_count: 0`.
- `last_write_at` is updated only after a successful commit.
- The 503 path embeds the same model via `resp.model_dump()`; nested Pydantic models dump cleanly, so the body shape changes only additively.
- **Frontend compatibility:** `validateEngineHealth` constructs its own object and drops unknown fields:

```typescript
  return {
    status: candidate.status as 'healthy' | 'unhealthy' | 'degraded',
    model_readiness: candidate.model_readiness,
    models_loaded: candidate.models_loaded as Record<string, boolean>,
    uptime_seconds: candidate.uptime_seconds,
    timestamp: candidate.timestamp,
  };
```

[VERIFIED: frontend/src/services/api.ts:80-86]

So adding `capture` is invisible to the v1.3 dashboard until Phase 17 consumes it. Do not rename or restructure existing fields.

### 7.3 Cost of the health read

`health_snapshot()` touches no disk in the common case (in-memory counters + cached count). If an exact count is desired later, run it on the read-only connection with a short `busy_timeout` and fall back to the cached value — never on the writer connection, or a long prune would delay `/health` and the container healthcheck (`Dockerfile:59-61`, 5 s timeout).

## 8. Configuration (all read at startup)

| Env var | Default | Parsing | Notes |
|---------|---------|---------|-------|
| `CAPTURE_ENABLED` | `1` | `{"0","false","no"}` → disabled | Disabled = no file created, no hook work |
| `CAPTURE_DB_PATH` | `data/capture/capture.db` | path | Parent dirs created with `mkdir(parents=True, exist_ok=True)`; failure disables capture |
| `CAPTURE_MAX_ROWS` | `100000` | positive int | Reuse the `_env_positive_int` pattern, `src/service/routes.py:44-57` |
| `CAPTURE_MAX_AGE_DAYS` | `30` | positive int | Days, converted to a UTC cutoff at prune time |
| `CAPTURE_PRUNE_INTERVAL` | `500` | positive int | Written rows between prune attempts |
| `CAPTURE_SOURCE_BASELINE` | `live` | `{live,replay,demo}` | Unknown → `live` + warning |
| `CAPTURE_DEMO_FLOW_PREFIXES` | `flow-sample-,sample-,demo-,replay-,fixture-` | comma list | Lower-cased once at startup |
| `CAPTURE_MODEL_ID` | unset | string | Overrides the computed `m1-…` hash |

`_env_positive_int` is currently module-private in `routes.py`:

```python
# src/service/routes.py:44-57
def _env_positive_int(name: str, default: int) -> int:
    """Read a positive integer environment variable, falling back safely."""
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        logger.warning("Ignoring invalid %s=%r; using %d.", name, raw, default)
        return default
    if value <= 0:
        logger.warning("Ignoring non-positive %s=%r; using %d.", name, raw, default)
        return default
    return value
```

[VERIFIED: src/service/routes.py:44-57]

Either move it to `src/service/capture/config.py` (imported by routes) or duplicate the 10-line helper. Moving is better: one behaviour for rejection logging across `MAX_WS_FRAME_BYTES` and `CAPTURE_MAX_ROWS`. Keep the public constants (`MAX_WS_FRAME_BYTES`, `MAX_STREAM_BATCH`) where they are — `tests/test_service_api.py:395,405` monkeypatches them by module attribute.

### 8.1 Container durability (recommended, small)

The shipped compose file mounts only models, read-only, and freezes the root filesystem:

```yaml
    volumes:
      # Read-only model artifact mount prevents runtime tampering (D-01, T-12-02)
      - ./saved_models:/app/saved_models:ro
    # Runtime hardening: immutable root filesystem, no Linux capabilities,
    # and a small writable /tmp for Python/uvicorn scratch files.
    read_only: true
```

[VERIFIED: docker-compose.yml:24-31]

Without a writable mount, `data/capture/capture.db` cannot be created inside the container; capture disables itself gracefully (CAP-03 still passes) but nothing is durable. Add:

```yaml
    environment:
      - CAPTURE_DB_PATH=/app/data/capture/capture.db
      - CAPTURE_MAX_ROWS=${CAPTURE_MAX_ROWS:-100000}
      - CAPTURE_MAX_AGE_DAYS=${CAPTURE_MAX_AGE_DAYS:-30}
      - CAPTURE_SOURCE_BASELINE=${CAPTURE_SOURCE_BASELINE:-live}
    volumes:
      - ./saved_models:/app/saved_models:ro
      - ./data/capture:/app/data/capture
```

`/data/` is already gitignored, and `data/` is excluded from the image build, so nothing leaks into git or the image:

```
/data/
/data/**
```

[VERIFIED: .gitignore:14-15]

The shipped server is a **single uvicorn process**, which is what makes the single-writer design exact:

```
CMD ["sh", "-c", "exec uvicorn src.service.app:app --host 0.0.0.0 --port ${PORT:-8000} --ws-max-size ${MAX_WS_FRAME_BYTES:-1048576} --no-server-header"]
```

[VERIFIED: Dockerfile:66]

If anyone later adds `--workers N`, each process gets its own `CaptureStore`: WAL + `busy_timeout` keeps writes correct, but `row_count` and `failure_count` become per-process and `/health` reports whichever worker answered. Document that scaling constraint rather than pretending otherwise.

## Common Pitfalls

### Pitfall 1: Sync `sqlite3` call on the event loop
**What goes wrong:** a 0.2 ms write looks harmless, but it is serialized against every concurrent request and every WebSocket frame; under load the loop stalls and `/stream` frames bunch up.
**Why it happens:** the hook is written directly in the `async def` body because it "is fast".
**How to avoid:** only ever call the store through `anyio.to_thread.run_sync`, exactly like inference (`src/service/routes.py:174, 334`).
**Warning signs:** `/stream` latency spikes that correlate with `/predict` traffic; no `run_sync` frame around the write in a code review.

### Pitfall 2: Sharing one connection without `check_same_thread=False` + a lock
**What goes wrong:** `sqlite3.ProgrammingError: SQLite objects created in a thread can only be used in that same thread`, or interleaved `BEGIN`/`COMMIT` from two worker threads producing one rolled-back transaction.
**Why it happens:** `sqlite3.threadsafety == 3` is read as "no lock needed" — it makes the C layer safe, not multi-statement transactions atomic.
**How to avoid:** create with `check_same_thread=False`, wrap every write in `with self._lock:` and use explicit `BEGIN IMMEDIATE`/`COMMIT`.
**Warning signs:** intermittent `cannot start a transaction within a transaction`, or rows missing under concurrent load.

### Pitfall 3: `INSERT OR REPLACE` erases labels and original capture time
**What goes wrong:** `OR REPLACE` deletes the conflicting row first; with `labels ON DELETE CASCADE` the operator's label vanishes and `first_captured_at` resets on every re-score. D-12 is violated silently.
**Why it happens:** it is the shortest idempotency idiom.
**How to avoid:** `ON CONFLICT(flow_id) DO UPDATE` with `first_captured_at` absent from the update list.
**Warning signs:** a labeled flow becomes unlabeled after a replay/refresh re-scores it.

### Pitfall 4: Recomputing features instead of capturing the scored matrix
**What goes wrong:** two normalization passes can diverge (a normalizer change lands between them), and the hook pays ~8 ms per 1,000 rows.
**Why it happens:** `process_batch` does not return the matrix today, so the hook calls `to_feature_matrix` again.
**How to avoid:** `with_features=True` (§3.1). Never stash the matrix on `self`.
**Warning signs:** captured features that differ from the values the model saw; a test that cannot assert equality with the matrix.

### Pitfall 5: The canonical-name trap — features silently become zeros
**What goes wrong:** `to_feature_matrix` on dicts does `feat_dict.get(name, 0.0)` with **no alias mapping** (`src/streaming/feature_normalizer.py:263-269`). The repo's own sample payload sends `"Total Length of Fwd Packets"`, which is not canonical, so two columns are captured as `0.0`.
**Why it happens:** alias resolution lives in `FeatureAligner`, not the streaming normalizer.
**How to avoid:** tests assert count, order, and equality to `normalizer.to_feature_matrix(...)` — never "the feature is non-zero".
**Warning signs:** a CAP-01 test written against the existing sample payload asserting meaningful feature values.

### Pitfall 6: Re-score clobbers the label or promotes the source
**What goes wrong:** a naive update sets `source = excluded.source` (promoting a replayed/demo row to live) or overwrites label columns stored on `flows`.
**Why it happens:** the upsert is written column-by-column without a rank or a separate label table.
**How to avoid:** `MAX(rank)` merge + separate `labels` table + the two `CHECK`s (§2.1–2.2).
**Warning signs:** row counts by source change after a replay; labels disappear after re-scoring.

### Pitfall 7: `captured_at` overwrite loses the original capture time
**What goes wrong:** D-12 mandates updating `captured_at`, so age pruning and Phase 18 leakage analysis lose when the flow was first seen.
**Why it happens:** one timestamp column.
**How to avoid:** `first_captured_at` written on insert only; `captured_at` is last-scored.
**Warning signs:** a row that has existed for weeks looks brand new.

### Pitfall 8: Model provenance from a directory name or mtime
**What goes wrong:** `model_dir` is constant across model swaps; mtime changes on `git checkout`/image rebuild without a model change.
**Why it happens:** it is the only attribute the pipeline keeps today.
**How to avoid:** record `artifact_paths` during `_load_models` and hash bytes at startup (§5).
**Warning signs:** two different checkpoints share a `model_id`; the same checkpoint produces two ids after a deploy.

### Pitfall 9: `COUNT(*)` on the request path or in `/health`
**What goes wrong:** 8.9 ms at the cap on every write; worse, a scan competing with a prune can push the container healthcheck (5 s timeout, `Dockerfile:59-61`) toward failure.
**Why it happens:** "expose row count" is implemented at the only place that renders it.
**How to avoid:** cached count refreshed at startup/prune; exact `count()` only for tests/stats and on the read connection.
**Warning signs:** `/health` p95 climbing with row count; `curl -f /health` timing out under load.

### Pitfall 10: A prune failure rolls back the insert
**What goes wrong:** pruning inside the insert transaction means one bad prune (disk full during delete, schema surprise) loses the flow the request just scored.
**Why it happens:** "one transaction is cheaper".
**How to avoid:** commit the upserts first; prune in a separate `try/except` transaction.
**Warning signs:** `failure_count` rising at the same cadence as `CAPTURE_PRUNE_INTERVAL`.

### Pitfall 11: Windows WAL file handles survive shutdown, breaking test cleanup
**What goes wrong:** `-wal`/`-shm` files stay open if the store is never closed; `tmp_path` cleanup fails with `PermissionError` and the next test run may see a stale DB.
**Why it happens:** the store is attached to `app.state` but nothing closes it in the lifespan shutdown.
**How to avoid:** `store.close()` in the lifespan `finally`; close both writer and reader connections; tests use `tmp_path`, never the repo path.
**Warning signs:** intermittent `PermissionError: [WinError 32]` from pytest cleanup on Windows.

### Pitfall 12: Test isolation — the default DB path is the repo
**What goes wrong:** running `tests/test_service_api.py` or `tests/test_container_integration.py` (both build `TestClient(app)`) writes into `data/capture/capture.db`, accumulating rows across runs and making count assertions flaky.
**Why it happens:** the global `app` reads config in the lifespan, and no fixture overrides the path.
**How to avoid:** new autouse fixture in `tests/conftest.py` setting `CAPTURE_DB_PATH=<tmp_path>/capture.db` and `CAPTURE_PRUNE_INTERVAL=1` for tests that opt in; existing tests inherit the isolation for free.
**Warning signs:** `data/capture/` appearing after a pytest run; phase tests passing alone but failing in the suite.

### Pitfall 13: `/stream` envelope `source` leaks into the feature dict; frames can promote
**What goes wrong:** `routes.py:282` strips only `format`, so a frame-level `source` becomes a stray record field; a frame with `source=live` after a `?source=replay` connect can re-promote.
**Why it happens:** the envelope handling predates the source concept.
**How to avoid:** strip `source` next to `format`; compute rank as a max including the connection baseline (§4.3).
**Warning signs:** captured rows with an unexpected `source` field in features; replay traffic stored as live mid-stream.

### Pitfall 14: Early format returns skip the capture hook
**What goes wrong:** `/predict?format=cef` and `?format=json` return at `src/service/routes.py:197-206`, before a hook placed at the end of the function. SIEM consumers silently produce no captured data.
**Why it happens:** the hook is appended to the function's last line.
**How to avoid:** place it after `prediction_responses` is built (line 194) and before the format branches.
**Warning signs:** captured counts lower than request counts when the dashboard uses the `format=` switch.

### Pitfall 15: `HealthResponse` gains a required field and breaks existing tests/clients
**What goes wrong:** `tests/test_service_api.py:107-117` constructs `HealthResponse` without `capture`; a required field raises `ValidationError`. The frontend parser would also reject a body it cannot map.
**Why it happens:** the sub-model is added as required.
**How to avoid:** `capture: CaptureHealth | None = None`; keep the existing five fields byte-identical.
**Warning signs:** the schema unit test failing before any capture code exists.

### Pitfall 16: Unbounded `flow_id`/IP text becomes a storage DoS
**What goes wrong:** `FlowInputRecord.flow_id` is an unconstrained `str` (`src/service/schemas.py:30-33`); a 1 MiB id is accepted (frame limit is 1 MiB) and stored forever until retention catches it.
**Why it happens:** the schema validates ports/protocols but not identifier length.
**How to avoid:** truncate `flow_id` to 256 chars (and IPs to 64) at row-build time with a warning; never reject the request (CAP-03).
**Warning signs:** outlier row sizes; `features_json`-unrelated DB growth.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `INSERT OR REPLACE` for upserts | `ON CONFLICT ... DO UPDATE` | SQLite 3.24 (2018) | Preserves row identity, labels, and original timestamps |
| Rolling-journal/JSONL capture | SQLite WAL | WAL since 3.7 (2010) | Crash-safe, concurrent reads, no custom rotation |
| Manual `hashlib` chunk loops | `hashlib.file_digest()` | Python 3.11 | One call, constant memory |
| Sort-then-limit retention | Indexed `ORDER BY ... LIMIT` deletes | — | 2.7–18 ms bounded prunes instead of full sorts |
| Generated columns for derived flags | Stored column + multi-column `CHECK` | 3.31 supports generated columns; **measured planner regression** here | Deterministic index use, same drift-proofing |

**Deprecated/outdated for this codebase:**
- `pipeline.model_dir` as a provenance key — replaced by artifact hashing.
- In-memory-only flow retention (`TelemetryProvider` caps 500/100) — the server store is now the durable buffer; the client cap is unrelated and stays.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | A ~215 MB capture DB at the 100k cap is acceptable on the target machine | §2, §6 | Disk pressure on small deployments; lower `CAPTURE_MAX_ROWS` |
| A2 | `PRAGMA synchronous=NORMAL` durability is sufficient for a best-effort buffer | §2.4 | Last commits can be lost on OS crash; a "strict" deployment wants `FULL` |
| A3 | Prune every 500 written rows is the right frequency | §6.1 | Too frequent = periodic 18 ms spikes; too rare = overshoot past the cap |
| A4 | `demo` outranks `replay` when both appear | §4.1 | Either ordering is export-ineligible; only `source_reason`/reports differ |
| A5 | Age pruning deletes labeled rows too (literal CAP-04) | §6.2 | Operators may expect labeled rows to survive the age bound |
| A6 | Unknown non-empty client source values mean `demo` (fail-closed) | §4.1 | A typo (`demoo`) makes real rows ineligible — safe direction, noisy |
| A7 | Loopback and RFC 1918 are **not** auto-demo | §4.2 | The existing sample payload (defaults to 127.0.0.1) would become demo |
| A8 | The `labels` table is created in Phase 14 though unused until Phase 15 | §2.1 | Schema churn if Phase 15 wants a different shape (ALTER is cheap) |
| A9 | Capture stores raw (unrounded) model scores | §3.1 | A test comparing to `/predict`'s rounded JSON must allow `abs=1e-5` |
| A10 | Capture is an awaited write on the request path, not a background task | §3.2 | p95 grows ~0.5 ms; a true fire-and-forget design would need a queue |

## Open Questions (RESOLVED)

1. **Should age pruning exempt labeled rows?**
   - What we know: CAP-04 says "rows older than the age limit are removed"; D-06 only orders row-cap pruning.
   - What's unclear: whether an operator expects a 31-day-old confirmed label to survive.
   - RESOLVED: Implement the literal reading (A5) — age expiry deletes labeled rows too — and let Phase 15 surface counts so the operator can export before retention bites. Encoded in Plan 14-04 (`_prune` age DELETE runs before the row-cap loop, independent of `labels`).

2. **Is Phase 15's label schema exactly the `labels` table above?**
   - What we know: LBL-01..04 require `label_binary`, `label_multiclass`, `label_raw`, `labeled_at`, `label_source`, `operator_note`.
   - What's unclear: whether alert-level provenance (`alert_id`) or a label history table is wanted.
   - RESOLVED: Ship this table; Phase 15 can `ALTER TABLE` or add a history table without touching Phase 14's retention SQL. Plan 14-01 creates the table and Plan 14-04 pins `ON DELETE CASCADE`.

3. **Should `/predict` accept a batch-level `source` in the body instead of the query string?**
   - What we know: `BatchPredictRequest` is `extra="forbid"`, so a body field needs a schema change; the query-param style already exists for `format`.
   - RESOLVED: Query param only — no body contract change, no new 422 path. Implemented in Plan 14-02 Task 2 as `source: str | None = Query(default=None)` with no `pattern`.

4. **Is the `demo` > `replay` ordering meaningful to the operator?**
   - RESOLVED: Keep the rank ordering internally, but expose only `source` (never `source_rank`) in APIs and `/health`. Encoded in Plan 14-02 Task 2 (`/health` shows counters only) and the `must_haves.prohibitions`.

5. **Will the deployed container mount be writable by UID 10001?** — DEFERRED (operational, not a Phase 14 gate).
   - What we know: root FS is read-only in `docker-compose.yml`; a bind mount `./data/capture` is the proposed fix.
   - What's unclear: Windows Docker Desktop bind-mount permissions for a non-root UID.
   - RESOLVED: Deferred out of Phase 14 scope — the compose file is not edited this phase (marked DEFERRED in `14-PATTERNS.md` and listed under `## Deferred Ideas` in `14-CONTEXT.md`). Capture disabling itself keeps the service healthy if the mount is absent, so no code path depends on it. **Owner:** deployment operator (the phase executor records the follow-up in the Phase 14 summary); **forced later by:** the first real containerized deployment that needs durable capture, at which point a writable `./data/capture` volume plus a UID check is required.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | Runtime | ✓ | 3.12.13 | — |
| SQLite (stdlib) | Capture store | ✓ | 3.50.4, `threadsafety=3` | — |
| `sqlite3` CLI | Manual DB inspection (optional) | not assumed | — | use a 3-line Python script |
| FastAPI / Pydantic / AnyIO | Service + hooks | ✓ | 0.162.2 / 2.14.3 / 4.16.0 | — |
| pytest | Validation | ✓ | 8.2.2 | — |
| Git CLI | Commits (not research) | ✓ | full path required (`C:\Program Files\Git\bin\git.exe`) | — |
| Docker | Optional compose check only | not required | — | phase gate must not depend on Docker |

**Missing dependencies with no fallback:** none — the phase is stdlib-only.

## Project Constraints (repo instructions)

- Keep files under 500 lines; prefer editing existing files over adding new ones.
- Never save working files or tests outside `src/`, `tests/`, `docs/`, `config/`, `scripts/`.
- Read a file before editing it; validate input at system boundaries.
- Run tests after every code change: `.venv\Scripts\python.exe -m pytest tests/ -v -p no:cov`.
- Use the full Git path (`C:\Program Files\Git\bin\git.exe`) — `git` is not on PATH.
- Do not create documentation files unless requested (this RESEARCH.md is the exception).

## Validation Architecture

> Nyquist validation is enabled (`.planning/config.json` has `"nyquist_validation": true`), so every CAP requirement must map to an automated, observable check.

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8.2.2 (pinned in `requirements.txt`), `pytest-cov` 5.0.0 available but not required |
| Config file | none — no `pytest.ini`, `pyproject.toml`, or `setup.cfg` exists (verified). Root-level `tests/` discovery with repo root on `sys.path` |
| Quick run command | `.venv\Scripts\python.exe -m pytest tests/test_capture_store.py tests/test_capture_api.py tests/test_capture_retention.py -q -p no:cacheprovider` |
| Full suite command | `.venv\Scripts\python.exe -m pytest tests/ -q -p no:cacheprovider` |
| Regression command | `.venv\Scripts\python.exe -m pytest tests/test_service_api.py tests/test_container_integration.py -q -p no:cacheprovider` |

### Existing harness to reuse (do not rebuild)

| Asset | Location | Reuse |
|-------|----------|-------|
| Service TestClient pattern | `tests/test_service_api.py:25-29` (`with TestClient(app) as test_client`) | Same lifecycle; new module wraps `create_app()` instead of the singleton so env can vary per test |
| Realistic payload fixture | `tests/test_service_api.py:32-49` (`sample_flow_dict`, flow_id `test_flow_001`, 192.168.1.100 → 10.0.0.1) | Use for "live" rows |
| Injected-store-failure pattern | `tests/test_service_api.py:419-432` (`monkeypatch.setattr(pipeline, "process_batch", _boom)`) | Same idiom for `monkeypatch.setattr(store, "record_batch", _boom)` |
| Env-mutation pattern | `tests/test_service_api.py:362-394` (`monkeypatch.setenv`, `monkeypatch.delenv`) | Env configuration tests |
| Compose/volume assertions | `tests/test_container_integration.py:168-176, 303-311` (`any("saved_models" in ...)` on `volumes`) | Additive compose changes stay safe; `any(...)` still passes |
| Fixture flow ids / TEST-NET IPs | `frontend/src/dev/fixtures/sample_flows.json:3-5` | Real demo markers for auto-downgrade tests |
| Model artifact hashes | `frontend/src/dev/fixtures/sample_flows_provenance.json:11-15` | Optional one-off cross-check, not a test dependency |

### Fast-client recipe (required — model load dominates the suite)

Measured: `tests/test_service_api.py -k "health_endpoint_healthy or predict_single_flow"` took **22.19 s** for two tests, because each function-scoped `TestClient(app)` re-runs the lifespan and re-loads three joblib artifacts. Twenty Phase-14 API tests with that pattern would take ~4 minutes and fail the "quick run < 30 s" rule.

```python
# tests/test_capture_api.py
import pytest
from fastapi.testclient import TestClient

from src.service.app import create_app


@pytest.fixture(scope="session")
def real_pipeline():
    from src.streaming.pipeline import StreamingInferencePipeline
    return StreamingInferencePipeline()          # one model load per session (~11 s)


@pytest.fixture
def app_client(real_pipeline, tmp_path, monkeypatch):
    # Reuse the already-loaded pipeline for every lifespan -> app creation is ~10 ms.
    monkeypatch.setattr("src.service.app.StreamingInferencePipeline", lambda **_: real_pipeline)
    monkeypatch.setenv("CAPTURE_DB_PATH", str(tmp_path / "capture.db"))
    with TestClient(create_app()) as client:
        yield client
```

Why this is safe: `lifespan` resolves `StreamingInferencePipeline` from module globals (`src/service/app.py:62-66`), and the loaded pipeline is stateless after construction (`process_batch` is a pure function of its inputs). Tests that need a different env (baseline `demo`, capture disabled, unopenable path) build their own `create_app()` inside the same monkeypatched module, still without reloading models.

**Store access in tests:** `client.app.state.capture_store` is the instance the hooks used. Read rows through `store.get_flow(...)`, `store.count()`, `store.count_by_source()` — never by opening the SQLite file directly, so tests exercise the same read path Phase 15/16 will.

### Phase Requirements → Test Map

| Req | Behavior | Test type | Automated command / test id | File exists? |
|-----|----------|-----------|-----------------------------|--------------|
| CAP-01 | Single `/predict` flow is queryable by `flow_id` with every structured field | integration | `pytest tests/test_capture_api.py::test_predict_single_flow_is_captured -x` | ❌ Wave 0 |
| CAP-01 | Exactly 77 canonical features, correct order, values equal to the model input | integration | `::test_capture_has_exactly_77_canonical_features` | ❌ Wave 0 |
| CAP-01 | Every row of a batch is captured | integration | `::test_predict_batch_captures_every_flow` | ❌ Wave 0 |
| CAP-01 | A `/stream` frame is captured | integration | `::test_stream_frame_is_captured` | ❌ Wave 0 |
| CAP-01 | Re-score is an upsert: one row, new scores, same `first_captured_at` | integration + unit | `tests/test_capture_store.py::test_rescore_upserts_without_duplicate_row` | ❌ Wave 0 |
| CAP-02 | Fixture flow-id prefix auto-downgrades to `demo` | unit | `tests/test_capture_store.py::test_fixture_flow_id_auto_downgraded` | ❌ Wave 0 |
| CAP-02 | All three RFC 5737 networks auto-downgrade | unit (parametrized) | `::test_testnet_ips_auto_downgraded` | ❌ Wave 0 |
| CAP-02 | Declared `?source=demo` downgrades `/predict` | integration | `tests/test_capture_api.py::test_query_param_source_downgrades_predict` | ❌ Wave 0 |
| CAP-02 | A `demo` server baseline cannot be promoted by a live declaration | integration | `::test_baseline_demo_cannot_be_promoted` | ❌ Wave 0 |
| CAP-02 | `/stream` connect `?source=replay` cannot be promoted per frame | integration | `::test_stream_connection_source_cannot_be_promoted` | ❌ Wave 0 |
| CAP-02 | Unknown source value fails closed to `demo` | unit | `tests/test_capture_store.py::test_unknown_source_value_fails_closed` | ❌ Wave 0 |
| CAP-02 | Default eligible query returns only `live`; counts per source are exact | unit + integration | `::test_default_eligible_query_excludes_demo_and_replay` | ❌ Wave 0 |
| CAP-03 | Store write failure: `/predict` still 200, failure counter increments | integration | `tests/test_capture_api.py::test_predict_survives_store_write_failure` | ❌ Wave 0 |
| CAP-03 | Store write failure: `/stream` still emits the frame | integration | `::test_stream_survives_store_write_failure` | ❌ Wave 0 |
| CAP-03 | Unopenable DB path disables capture but not the service | integration | `::test_unopenable_store_disables_capture_not_service` | ❌ Wave 0 |
| CAP-03 | Capture failure never flips `/health` to degraded | integration | `::test_health_capture_failure_does_not_change_status` | ❌ Wave 0 |
| CAP-04 | Exceeding the row cap prunes to the cap, unlabeled before labeled | unit | `tests/test_capture_retention.py::test_row_cap_prunes_unlabeled_before_labeled` | ❌ Wave 0 |
| CAP-04 | Rows older than the age limit are removed | unit | `tests/test_capture_retention.py::test_age_limit_prunes_old_rows` | ❌ Wave 0 |
| CAP-04 | A pruning error does not fail a prediction | unit + integration | `tests/test_capture_retention.py::test_prune_failure_does_not_raise_or_lose_insert` | ❌ Wave 0 |
| CAP-04 | `/health` exposes row count and last write time | integration | `tests/test_capture_api.py::test_health_capture_block` | ❌ Wave 0 |
| CAP-01..04 | Existing service contract is unchanged | regression | `.venv\Scripts\python.exe -m pytest tests/test_service_api.py -q` | ✅ exists |
| CAP-02 | Capture env additions do not break packaging gates (compose file unmodified this phase) | regression | `.venv\Scripts\python.exe -m pytest tests/test_container_integration.py -q` | ✅ exists |

### Assertion detail (what "observable" means per criterion)

**CAP-01 — exactness proof.** After `POST /predict` with `sample_flow_dict`:

```python
row = client.app.state.capture_store.get_flow("test_flow_001")
assert row is not None
assert set(row) >= {
    "flow_id", "captured_at", "src_ip", "dst_ip", "src_port", "dst_port",
    "protocol", "duration", "xgb_prob", "ueba_risk", "fused_risk",
    "is_threat", "latency_ms", "model_id", "source", "features",
}
assert len(row["features"]) == 77
assert list(row["features"]) == CIC_IDS2017_ORDERED_FEATURES          # order, not just count
assert row["feature_schema_hash"] == client.app.state.capture_store.feature_schema_hash

expected = client.app.state.pipeline.normalizer.to_feature_matrix([record])[0]
assert [row["features"][n] for n in CIC_IDS2017_ORDERED_FEATURES] == pytest.approx(
    [float(v) for v in expected], abs=1e-6
)
```

Also assert `row["xgb_prob"] == pytest.approx(body["xgb_prob"], abs=1e-5)` — the tolerance is required because the response rounds to 5 decimals (§3.1).

Re-score: post the same `flow_id` twice with a different `fused_risk` (e.g. different `features`), then `store.count() == 1`, `captured_at` changed, `first_captured_at` unchanged, `features` reflect the second request.

**CAP-02 — exclusion proof.** Three flows in one batch with `?source=demo` on one request and none on another, plus a fixture id; then:

```python
eligible = store.query_training_eligible(limit=100)
assert {r["flow_id"] for r in eligible} == {"live_flow"}
assert store.count_by_source() == {"live": 1, "replay": 1, "demo": 2}
```

The default query must be the *only* thing a Phase 16 exporter calls; assert it filters on `is_training_eligible`, not on caller-supplied flags.

**CAP-03 — forced failure.** Three injection levels, all must leave the response unchanged:

```python
# 1. Write raises after scoring
monkeypatch.setattr(store, "record_batch", lambda rows: (_ for _ in ()).throw(sqlite3.OperationalError("disk I/O error")))
resp = client.post("/predict", json=sample_flow_dict)
assert resp.status_code == 200
assert set(resp.json()) == {"flow_id","src_ip","dst_ip","src_port","dst_port","protocol",
                            "timestamp","duration","xgb_prob","ueba_risk","fused_risk",
                            "is_threat","latency_ms"}
assert store.failure_count >= 1

# 2. Connection is dead
store._conn.close()
assert client.post("/predict", json=sample_flow_dict).status_code == 200
assert client.get("/health").json()["capture"]["failure_count"] >= 1

# 3. DB cannot be opened at all (parent path is a file)
#    CAPTURE_DB_PATH=<tmp>/blocked/capture.db where <tmp>/blocked is a regular file
assert client.get("/health").status_code == 200
assert client.get("/health").json()["capture"]["enabled"] is False
assert client.post("/predict", json=sample_flow_dict).status_code == 200
```

For `/stream`: `websocket.send_json(sample_flow_dict)` must still return a one-element list frame with a failing store; the connection must not close.

**CAP-04 — bounds proof.** Unit-level with `CAPTURE_MAX_ROWS=10`, `CAPTURE_PRUNE_INTERVAL=1` (or explicit `store.prune_now()`), seed 12 unlabeled + 3 labeled rows, then assert `store.count() == 10`, the 3 labeled rows survive, and the 5 deleted rows are the oldest unlabeled ones. Age: seed one row with `captured_at` = now − 40 days (construct `CaptureRecord` directly with the old timestamp), one fresh row, `prune_now()`, assert only the fresh row remains and `store.count() == 1`. `CAPTURE_MAX_AGE_DAYS` must be read from config, not hard-coded in the query.

**Health shape.** `GET /health` returns 200 with `capture == {"enabled": True, "last_write_at": <ISO8601 Z>, "failure_count": 0, "row_count": n}` and the unchanged five top-level fields. Then force `client.app.state.ready = False` (restore in `finally`) and assert 503 with `detail["capture"]` still present and `detail["status"] == "degraded"` — capture health must not alter the code.

### Fault-injection matrix

| Fault | Injection point | Expected service behaviour | Expected capture signal |
|-------|-----------------|----------------------------|-------------------------|
| Disk/write error | `store.record_batch` raises `sqlite3.OperationalError` | `/predict` 200, `/stream` frame emitted | `failure_count` +1, WARNING log |
| Dead connection | `store._conn.close()` | 200 / frame | `failure_count` +1 |
| Unopenable DB | invalid `CAPTURE_DB_PATH` before lifespan | 200 / frame; app ready | `capture.enabled == False` |
| Disabled by config | `CAPTURE_ENABLED=0` | 200 / frame | `capture.enabled == False`, no file created |
| Prune error | `store._prune` raises | 200 / frame | insert still durable, `failure_count` unchanged (prune failures logged separately) |
| Serialization error | one row with 76 features | 200 / frame | row skipped + WARNING, batch continues |
| Concurrent writes | two threads call `record_batch` | both succeed | `store.count()` exact |

### Sampling Rate

- **Per task commit:** quick command (`test_capture_store.py` + `test_capture_api.py` + `test_capture_retention.py`) — target under 30 s.
- **Per wave merge:** quick command + `tests/test_service_api.py` (regression on the two modified endpoints).
- **Phase gate:** full suite green (`.venv\Scripts\python.exe -m pytest tests/ -q -p no:cacheprovider`) before `/gsd-verify-work`.

### Wave 0 Gaps

- [ ] `tests/conftest.py` — autouse `CAPTURE_DB_PATH`/`CAPTURE_PRUNE_INTERVAL` isolation so `test_service_api.py` and `test_container_integration.py` never write to `data/capture/`
- [ ] `tests/test_capture_store.py` — covers CAP-01 upsert, CAP-02 classifier/eligibility, CAP-03 wrapper (no FastAPI)
- [ ] `tests/test_capture_retention.py` — covers CAP-04 row-cap/age pruning, cascade, failure isolation, idempotency, concurrency (no FastAPI)
- [ ] `tests/test_capture_api.py` — covers the endpoint hooks, health surface, and fault injection through `TestClient`
- [ ] No framework install needed; no new fixtures directory needed (reuse `tests/test_service_api.py` payloads)
- [ ] Not a gap, but must be verified: `tests/test_service_api.py:107-117` and `:25-29` keep passing with zero edits

### Anti-flake rules

1. Never assert on wall-clock ordering of two writes faster than 1 µs — `captured_at` has microsecond precision; use `!=` rather than `>` when proving an update.
2. Never assert captured scores equal the JSON response exactly — `abs=1e-5` (§3.1).
3. Never assert a feature is non-zero — canonical-name lookup is strict (§Pitfall 5).
4. Always build apps from `create_app()` in this module; the singleton `app` in `src/service/app.py:110` is shared across modules and makes env mutation order-dependent.
5. On Windows, let the `with TestClient(...)` block exit (lifespan shutdown closes the store) before `tmp_path` is cleaned.

## Security Domain

`security_enforcement` is enabled at ASVS level 1 (`.planning/config.json:49-50`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard control |
|---------------|---------|------------------|
| V2 Authentication | No | Single-operator local deployment; no auth surface added or changed (accepted risk, documented in `REQUIREMENTS.md` "Out of Scope") |
| V3 Session Management | No | Same as V2; the WebSocket has no session concept beyond the connection |
| V4 Access Control | No | No authorization model exists in v1.4; expose nothing new that mutates state (Phase 14 adds no endpoints) |
| V5 Input Validation | Yes | Pydantic `FlowInputRecord` is the boundary (`src/service/schemas.py:25-79`); source strings validated by allow-list with fail-closed default; SQL is fully parameterized; `flow_id`/IPs length-capped before storage |
| V6 Cryptography | Partial | `hashlib.sha256` is used for **provenance identity only**, never for secrecy. No hand-rolled crypto; no encryption at rest (accepted: local single-user store, D-09) |

### Known Threat Patterns for FastAPI + SQLite

| Pattern | STRIDE | Standard mitigation |
|---------|--------|---------------------|
| SQL injection via `flow_id`, IPs, or source | Tampering | Parameterized `?` binds only; table/column names are compile-time constants in the store module; no f-string SQL with values |
| Demo contamination as a data-integrity attack (client lies) | Tampering / Repudiation | Rank-max fail-closed classification; server-side auto-downgrade; `source` is never taken verbatim from the client |
| Formula/CSV injection into exported fields | Tampering | Out of Phase 14 scope, but the source-of-truth values are stored raw; Phase 16 must neutralize cells starting with `= + - @` (EXP-04) |
| Sensitive data at rest (packet payloads, IPs) | Information disclosure | No raw payload stored (D-10); raw IPs local-only and excluded from CSV (D-09); DB file lives under gitignored `data/` |
| Disk exhaustion / unbounded growth | Denial of service | `CAPTURE_MAX_ROWS` + `CAPTURE_MAX_AGE_DAYS` retained bounds; per-prune delete cap |
| Oversized identifiers inflating rows | Denial of service | Truncate `flow_id` to 256 chars and IPs to 64 at row build; never reject the prediction |
| Log injection via captured values | Repudiation | Log counts and error types, not raw client strings; `exc_info=True` only |
| Path traversal via store path | Tampering | `CAPTURE_DB_PATH` comes from the process environment only; never from a request |
| Error-detail leakage in `/health` | Information disclosure | `capture` exposes counters and `last_write_at` only — no exception text, no filesystem paths |

**Security invariant the planner should test:** a request that supplies `source: "live"` while the server baseline is `demo`, or while the IPs are TEST-NET, must be stored non-live. That single test covers the phase's most consequential abuse case.

## Sources

### Primary (HIGH confidence — read or executed in this session)

- `src/service/routes.py` — `/health` (85-118), `/predict` (126-212), `/stream` (215-353), `_env_positive_int` (44-57); hook lines 174/194-206 and 334-343 quoted verbatim.
- `src/service/app.py` — lifespan/model wiring (47-78), `create_app` (81-110).
- `src/service/schemas.py` — `FlowInputRecord` (25-79), `PredictionResponse` (95-110), `HealthResponse` (121-128).
- `src/streaming/pipeline.py` — `StreamPrediction` (29-51), `_load_models` (87-141), `process_batch` (143-239).
- `src/streaming/feature_normalizer.py` — canonical list + 77 assertion (29-32), `to_feature_matrix` (247-272).
- `src/features/feature_aligner.py` — `CIC_IDS2017_ORDERED_FEATURES` (26-104).
- `src/data/loaders/base.py` — `STANDARD_META_CATEGORIES` (18-27), metadata columns (36-42).
- `tests/test_service_api.py` — harness (25-49), 503/model tests (107-135), injection idiom (419-432).
- `tests/test_container_integration.py` — compose assertions (168-176, 297-311).
- `docker-compose.yml` (24-31), `Dockerfile` (60-66), `.gitignore` (14-15).
- `frontend/src/dev/fixtures/sample_flows.json` (3-5), `sample_flows_provenance.json` (5, 11-15), `frontend/src/services/api.ts` (80-86), `frontend/src/dev/replay.ts` (70-114).
- Runtime probes executed against `.venv`: Python 3.12.13, SQLite 3.50.4, `sqlite3.threadsafety == 3`; upsert/source-rank/prune/CHECK semantics; 100k-row timing and size; single-row write p50/p95; `hashlib.file_digest` present; `ipaddress` version-mismatch containment returns `False`; `anyio.to_thread.run_sync(func, *args)` accepts no keyword arguments (hence `functools.partial`).
- `.planning/config.json` — `nyquist_validation: true`, `security_enforcement: true`, ASVS level 1, `commit_docs: false`.

### Secondary (MEDIUM confidence)

- `.planning/research/STACK.md`, `ARCHITECTURE.md`, `PITFALLS.md`, `FEATURES.md`, `SUMMARY.md` — milestone-level direction; SQLite/capture-hook recommendations were adopted, the `labels`-on-`flows` alternative was superseded by the separate-table design for D-12.

### Tertiary (LOW confidence / training knowledge, not independently verified)

- SQLite version-introduction claims in "State of the Art" (`ON CONFLICT` in 3.24, WAL in 3.7, generated columns in 3.31) — the *behaviour* was verified against 3.50.4; the version numbers are training knowledge.
- Docker Desktop Windows bind-mount ownership for a non-root container UID — flagged as an operational verification step, not asserted.

## Metadata

**Confidence breakdown:**

- **Standard stack: HIGH** — stdlib-only, and every behaviour used (upsert merge, CHECK guards, cascade, prune ordering, WAL pragmas, write latency, DB size) was executed on this machine against the repo's interpreter.
- **Architecture: HIGH** — hook points, data shapes, and the exact 77-feature source were read from the files that own them this session; the two-hop `run_sync` design follows the service's existing offload convention.
- **Pitfalls: HIGH** — most are derived from verified behaviour (label preservation, source stickiness, planner/index cost, canonical-name zeros), with the packaging pitfalls grounded in the shipped compose/Dockerfile.
- **Retention defaults / env names: MEDIUM** — defaults are locked by D-05; names, interval (500), delete cap (5,000), and `synchronous=NORMAL` are this research's recommendation and are flagged in the Assumptions Log.
- **Validation: HIGH** — the test map is concrete and the model-load cost problem has a measured solution.

**Research date:** 2026-12-06
**Valid until:** 2027-01-05 (stable stack; re-check only if SQLite, FastAPI, or the service's model-loading path changes)

