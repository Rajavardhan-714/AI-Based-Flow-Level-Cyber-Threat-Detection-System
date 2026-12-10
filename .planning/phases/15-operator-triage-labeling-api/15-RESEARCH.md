# Phase 15 Research: Operator Triage & Labeling API

**Phase:** 15 — Operator Triage & Labeling API (milestone v1.4 — Labeled Capture & Training Export)
**Goal (ROADMAP):** "Alert-level operator labels (Benign / Attack + canonical category) applied to contributing flows with auditable provenance." [CITED: .planning/ROADMAP.md:81]
**Requirements:** LBL-01, LBL-02, LBL-03, LBL-04 (all currently `[ ]` Pending) [CITED: .planning/REQUIREMENTS.md:33-47]
**Researched:** 2026-12-08

---

## User Constraints

### No CONTEXT.md exists for Phase 15

At research time the phase directory contained **no context artifacts**: there is no `15-CONTEXT.md` and no `15-DISCUSSION-LOG.md`. Planning therefore proceeds from `REQUIREMENTS.md` + `ROADMAP.md` plus the conventions established in Phase 14. [VERIFIED: .planning/phases/15-operator-triage-labeling-api/ — empty directory listing before this report was written]

### Hard constraints copied from repo docs

1. **No new third-party dependencies.** Phase 14's security contract records that only stdlib `sqlite3`, `json`, `ipaddress`, `hashlib`, `threading`, `datetime`, `csv` plus existing FastAPI/Pydantic/AnyIO/pandas/numpy are permitted, with `requirements*.txt` unchanged. [CITED: .planning/phases/14-scored-flow-capture-foundation/14-SECURITY.md:51 — "No package installs in this phase"]
2. **Exactly 8 canonical categories**, with `label_binary = 0` only for `Benign` and `1` otherwise; invalid combos are rejected with a clear error and write nothing. [CITED: .planning/REQUIREMENTS.md:33]
   - The same 8-value list is already the training-schema source of truth:

     ```python
     STANDARD_META_CATEGORIES: list[str] = [
         "Benign",
         "DoS_DDoS",
         "Recon_Probe",
         "Brute_Force",
         "Exploit_Infiltration",
         "Botnet",
         "Web_Attack",
         "Other_Attack",
     ]
     ```

     [VERIFIED: src/data/loaders/base.py:18-27]
3. **`label_source` is always `operator`.** "Every label records provenance — `label_source='operator'`, `labeled_at`, and optional `operator_note`". [CITED: .planning/REQUIREMENTS.md:37] The carried-forward working rule says: "Never export model predictions as ground truth; `label_source` must be `operator`." [CITED: .planning/STATE.md:68]
4. **Demo/replay never becomes training truth**; exclusion is server-side. [CITED: .planning/STATE.md:67] The DB enforces eligibility by construction: `CHECK (is_training_eligible = (source = 'live'))` [VERIFIED: src/service/capture/store.py:57]
5. **No authentication exists or is in scope.** Operator auth/authorization and multi-user label auditing are explicitly deferred (`CAP-F2`). [CITED: .planning/REQUIREMENTS.md:109] The deployment is described as "Single-operator local deployment". [CITED: .planning/phases/14-scored-flow-capture-foundation/14-SECURITY.md:45]
6. **Files target < 500 lines**; "Split distinct capabilities into cohesive submodules." [VERIFIED: CODING_STANDARDS.md:46]
7. **Every requirement needs an automated pass/fail gate.** [CITED: .planning/STATE.md:71]
8. **Scope boundary:** labels and status only. CSV export is Phase 16, UI is Phase 17, training-boundary proof is Phase 18. [CITED: .planning/ROADMAP.md:91-120] Phase 14 explicitly deferred "Operator label API that writes the `labels` table" to Phase 15. [CITED: .planning/phases/14-scored-flow-capture-foundation/14-VERIFICATION.md:101]
9. **Keep the existing API contract stable for existing consumers** while backend edits are in scope this milestone. [CITED: .planning/STATE.md:65]

---

## Standard Stack

| Layer | Choice | Version / evidence | Role in Phase 15 |
|---|---|---|---|
| Language | Python 3.12 (`ruff` target `py312`) | `target-version = "py312"` [VERIFIED: ruff.toml:4] | New modules/routes |
| Web | FastAPI | `fastapi==0.162.2` [VERIFIED: requirements-service.txt:19] | `APIRouter`, `HTTPException`, `Request` |
| Validation | Pydantic v2 | `pydantic==2.14.3` [VERIFIED: requirements-service.txt:21] | Request/response models, cross-field validator |
| Concurrency | AnyIO | `anyio==4.16.0` [VERIFIED: requirements-service.txt:22] | `anyio.to_thread.run_sync` for SQLite work off the event loop |
| Storage | stdlib `sqlite3` (WAL, one writer + read-only reader) | `import sqlite3` + `PRAGMA journal_mode = WAL` [VERIFIED: src/service/capture/store.py:14,212] | `labels` upsert and status counts |
| Tests | pytest + `fastapi.testclient.TestClient` | `testpaths = tests` [VERIFIED: pytest.ini:3] | Unit + API gates |

**No new packages.** Everything Phase 15 needs (`sqlite3`, `json`, `datetime`, `logging`, `threading`, Pydantic, FastAPI, AnyIO) is already a runtime dependency. `requirements-service.txt` / `requirements.txt` must stay untouched. [CITED: .planning/phases/14-scored-flow-capture-foundation/14-SECURITY.md:51]

---

## Architecture Patterns

### 1. Endpoint registration, routing, and error contract

- **One module-level router, no prefix.** `router = APIRouter()` [VERIFIED: src/service/routes.py:43] and `application.include_router(router)` [VERIFIED: src/service/app.py:149]. Existing paths are therefore absolute (`/health`, `/predict`, `/stream`); the new endpoints must be registered with full paths `/capture/labels` and `/capture/stats` (or the chosen status path — see Open Questions).
- **Decorator style includes `response_model`, `summary`, and an explicit `status_code`** (e.g. `/health`): `@router.get("/health", response_model=HealthResponse, summary="Service Health & Model Readiness Probe", status_code=status.HTTP_200_OK)` [VERIFIED: src/service/routes.py:74-79]. Follow this for both new endpoints.
- **State access is defensive:** `store = getattr(request.app.state, "capture_store", None)` [VERIFIED: src/service/routes.py:101] and an explicit 503 when absent: `raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Inference pipeline not initialized.")` [VERIFIED: src/service/routes.py:147-152].
- **Error detail is a human string for validation/batch errors** — e.g. `detail=f"Batch size {len(records)} exceeds maximum allowed limit of 1000 flows."` [VERIFIED: src/service/routes.py:179-183]. FastAPI/Pydantic 422s return the standard list-of-errors body; existing tests only assert the status code [VERIFIED: tests/test_service_api.py:171-179]. Do not invent a custom error envelope.
- **All store work is offloaded to a worker thread** with `await anyio.to_thread.run_sync(store.record_batch_best_effort, rows)` [VERIFIED: src/service/routes.py:226]. Label writes are operator actions that must fail loudly, not best-effort — but they should still be offloaded (SQLite may block up to `busy_timeout_s` = 2.0 s [VERIFIED: src/service/capture/config.py:90]).

### 2. Request / response models

- Request models use `model_config = ConfigDict(extra="forbid")` [VERIFIED: src/service/schemas.py:85]; lists are bounded at the schema boundary: `flows: list[FlowInputRecord] = Field(..., min_length=1, max_length=1000, ...)` [VERIFIED: src/service/schemas.py:87-92].
- Cross-field validation already has a precedent using `@model_validator(mode="before")` [VERIFIED: src/service/schemas.py:53-59]; the label model needs `mode="after"` (it compares two fields).
- Response models are plain Pydantic classes (e.g. `CaptureHealth` with `enabled: bool`, `last_write_at: str | None`, `failure_count: int`, `row_count: int`) [VERIFIED: src/service/schemas.py:121-127]. A status model should mirror that style and reuse `CaptureHealth`-like naming.
- The request body in `REQUIREMENTS.md` is `{flow_ids: [...], label_binary, label_multiclass, label_raw?, operator_note?}`. [CITED: .planning/REQUIREMENTS.md:33] `label_source` is **not** a request field — it must be a server literal.

### 3. The `labels` table already exists — no schema migration needed

Phase 14 created the exact table Phase 15 needs:

```sql
CREATE TABLE IF NOT EXISTS labels (
  flow_id           TEXT PRIMARY KEY REFERENCES flows(flow_id) ON DELETE CASCADE,
  label_binary      INTEGER NOT NULL CHECK (label_binary IN (0,1)),
  label_multiclass  TEXT    NOT NULL,
  label_raw         TEXT    NOT NULL,
  labeled_at        TEXT    NOT NULL,
  label_source      TEXT    NOT NULL DEFAULT 'operator',
  operator_note     TEXT
);
```

[VERIFIED: src/service/capture/store.py:61-69]

Consequences:

- One label per flow (`flow_id` is the PK) → relabeling is structurally "last write wins"; there is no label-history table (none required by LBL-02, which asks for timestamp-auditability only).
- `ON DELETE CASCADE` ties labels to flow retention; the writer connection sets `PRAGMA foreign_keys = ON` [VERIFIED: src/service/capture/store.py:217] so pruning a flow deletes its label. Retention already asserts this: `assert _label_count(store.config.db_path, "old-labeled") == 0` after prune [VERIFIED: tests/test_capture_retention.py:158-178].
- `label_raw` and `label_multiclass` are `NOT NULL`; a request that omits optional `label_raw` needs a deterministic default (see Open Questions).
- **`label_multiclass` has no DB `CHECK`** and **`label_binary` has no binary/category coherence check**, so validation must live in Pydantic (see Pitfalls for why adding a DB CHECK now is dangerous).
- **No label methods exist on `CaptureStore`.** The only occurrences of `label_` in `store.py` are the DDL above and the prune SQL; there is no `apply_label`, `get_label`, or count method. [VERIFIED: src/service/capture/store.py:61-69,135-149; grep for `def .*label` returned no matches]
- Existing tests write labels through ad-hoc sqlite3 connections as a documented seam: `_seed_label` with the comment "temporary seam until the Phase 15 label API" [VERIFIED: tests/test_capture_store.py:88-99; tests/test_capture_retention.py:81-93]. Those rows are **not** canonical (`"attack"`), which matters (Pitfalls).

### 4. Transaction + lock discipline for label writes

The store has one writer connection and two locks: `self._lock = threading.Lock()` and `self._read_lock = threading.Lock()` [VERIFIED: src/service/capture/store.py:183-186]. Writes use:

```python
with self._lock:
    try:
        self._conn.execute("BEGIN IMMEDIATE")
        ...
        self._conn.execute("COMMIT")
    except BaseException:
        if self._conn.in_transaction:
            try:
                self._conn.execute("ROLLBACK")
            except sqlite3.Error:
                logger.warning("capture_rollback_failed", exc_info=True)
        raise
```

[VERIFIED: src/service/capture/store.py:281-295]

`BEGIN IMMEDIATE` plus the process-wide lock serializes labels against capture upserts and pruning. Label apply must reuse this exact shape — it is the atomicity boundary that makes "invalid writes nothing" and "mixed known/unknown applies only known" true.

### 5. Determining known flow ids without inventing rows

The store already demonstrates the correct pattern: chunked `IN (...)` existence counting before write, for SQLite's variable limit:

`_EXISTING_FLOW_IDS_SQL = "SELECT COUNT(*) FROM flows WHERE flow_id IN ({placeholders})"` and `_EXISTING_FLOW_IDS_CHUNK = 500`, with the comment "SQLITE_MAX_VARIABLE_NUMBER is 32766 in current builds; 500 keeps the statement well inside older limits." [VERIFIED: src/service/capture/store.py:120-124]

The helper binds chunk values and formats only the `?` placeholders: `placeholders = ",".join("?" for _ in chunk)` [VERIFIED: src/service/capture/store.py:232-238]. Reuse this for a `SELECT flow_id FROM flows WHERE flow_id IN (...)` inside the label transaction: resolve known ids first, then upsert only those, and report the rest as `unknown_flow_ids`. Never insert placeholder `flows` rows. The FK on `labels.flow_id` is a backstop, not the primary check — FK enforcement is per-connection and is off by default [ASSUMED: standard SQLite behavior; the store only enables it on the writer at store.py:217].

### 6. Timestamps and the injectable clock

- The stored format is fixed: `(self._now_utc() - timedelta(days=self.config.max_age_days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")` [VERIFIED: src/service/capture/store.py:349-351] and routes use `datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")` [VERIFIED: src/service/routes.py:215]. `labeled_at` must use the same `"%Y-%m-%dT%H:%M:%S.%fZ"` format so string ordering equals time ordering and the Phase 16 export stays consistent.
- Use the store's clock, not a route-local `datetime.now`, so tests can inject a deterministic clock: `self._clock = clock or (lambda: datetime.now(timezone.utc))` and `self._clock_injected = clock is not None`, consumed by `_now_utc()` [VERIFIED: src/service/capture/store.py:181-182,241-245]. No current test passes `clock=`, so the Phase 15 relabel-timestamp unit test can be the first to use the existing seam.

### 7. Count and status queries

- Reads go through a separate read-only WAL connection: `uri = self.config.db_path.resolve().as_uri() + "?mode=ro"` [VERIFIED: src/service/capture/store.py:247-263].
- Existing exact counts: `SELECT COUNT(*) FROM flows` [VERIFIED: src/service/capture/store.py:118] and `count_by_source()` which initialises all three keys to zero before overwriting: `counts = {name: 0 for name in SOURCE_NAMES}` [VERIFIED: src/service/capture/store.py:485-495]. Mirror the zero-initialisation for all 8 categories so the UI always receives a complete map.
- Do **not** reuse the cached `_row_count` from `health_snapshot()` for LBL-04; it is documented as intentionally cached for `/health` [CITED: .planning/phases/14-scored-flow-capture-foundation/14-VERIFICATION.md:187]. The status endpoint should compute live SQL counts.
- Define `unlabeled` with `NOT EXISTS`, matching the prune query in the same file:

  `DELETE FROM flows WHERE rowid IN (SELECT f.rowid FROM flows f WHERE NOT EXISTS (SELECT 1 FROM labels l WHERE l.flow_id = f.flow_id) ...)` [VERIFIED: src/service/capture/store.py:135-142]

  `captured - labeled` is only equal when no orphan label rows exist; `NOT EXISTS` is exact by construction.
- Multiple SELECTs under `_read_lock` in autocommit mode each get their own snapshot, so `labeled` could momentarily exceed `captured` during concurrent writes. Take one read transaction (`BEGIN` … `COMMIT` on the read-only connection) or compute all scalars in one statement so the status payload is internally consistent. [ASSUMED: SQLite read-transaction snapshot semantics]

### 8. Demo/replay representation

- `SOURCE_NAMES: tuple[str, ...] = ("live", "replay", "demo")` [VERIFIED: src/service/capture/store.py:29] and the schema constrains source, rank, and eligibility:

  `source TEXT NOT NULL CHECK (source IN ('live','replay','demo'))`, `source_rank INTEGER NOT NULL CHECK (source_rank BETWEEN 0 AND 2)`, `CHECK (is_training_eligible = (source = 'live'))` [VERIFIED: src/service/capture/store.py:36-37,57]

- "Excluded" counts are therefore `replay + demo` (or `captured - live`) from `count_by_source()`; no extra column is needed. [VERIFIED: src/service/capture/store.py:485-495]
- Per-category counts require a join: `labels` stores only the category; eligibility lives on `flows`. Use `labels l JOIN flows f ON f.flow_id = l.flow_id` and decide whether the category map is all labels or live-only (Open Questions). Provide a separate `eligible_labeled` count so the UI/export gate does not count labels on demo traffic.

### 9. Module placement vs. the 500-line target

- `src/service/capture/store.py` is already **521 lines** [VERIFIED: src/service/capture/store.py:1-521] against a 500-line target [VERIFIED: CODING_STANDARDS.md:46]; `src/service/routes.py` is 446 lines [VERIFIED: src/service/routes.py:1-446]. Appending ~100 lines of label logic to each pushes both further over.
- Recommended split: new `src/service/capture/labels.py` holding `CANONICAL_LABEL_CATEGORIES`, length caps, label SQL constants, and the label result/status shapes; `CaptureStore` gains the three methods (`apply_labels`, `get_label`, `label_status`) in `store.py`. If the review enforces the line target, move those methods into a `LabelStoreMixin` in `labels.py` and keep `CaptureStore` as the single public class.
- For HTTP, either add the two handlers to `routes.py` or add a small `src/service/label_routes.py` with its own `APIRouter` registered from `create_app()` (one extra `include_router` line). The latter matches "split distinct capabilities into cohesive submodules" and leaves room for Phase 16's export route. [VERIFIED: CODING_STANDARDS.md:46; src/service/app.py:148-149]

### 10. Proposed API contract (design proposal, not yet approved)

Grounding: the POST path and body are fixed by REQUIREMENTS.md; the status path/shape and partial-success semantics are recommendations.

```jsonc
// POST /capture/labels   (request)
{
  "flow_ids": ["flow-a", "flow-b"],
  "label_binary": 1,
  "label_multiclass": "DoS_DDoS",
  "label_raw": "DDoS attack-HOIC",     // optional; server defaults when omitted
  "operator_note": "confirmed by host logs"  // optional
}

// 200 (at least one id applied)
{
  "applied": 2,
  "applied_flow_ids": ["flow-a", "flow-b"],
  "unknown_flow_ids": ["flow-c"],
  "label": {
    "label_binary": 1,
    "label_multiclass": "DoS_DDoS",
    "label_raw": "DDoS attack-HOIC",
    "labeled_at": "2026-12-08T10:11:12.123456Z",
    "label_source": "operator",
    "operator_note": "confirmed by host logs"
  }
}

// GET /capture/stats
{
  "captured": 9,
  "labeled": 4,
  "unlabeled": 5,
  "eligible": 6,           // source = 'live'
  "eligible_labeled": 3,   // export gate input
  "per_category": {
    "Benign": 1, "DoS_DDoS": 2, "Recon_Probe": 0, "Brute_Force": 0,
    "Exploit_Infiltration": 0, "Botnet": 0, "Web_Attack": 0, "Other_Attack": 1
  },
  "excluded": {"demo": 2, "replay": 1}
}
```

Status code recommendation: **200 with `unknown_flow_ids` when ≥1 id applied; 404 with the same detail when 0 applied** (Open Questions Q2). [ASSUMED: design choice within LBL-03's "partial success or 404 detail"]

---

## Don't Hand-Roll

- **Reuse the store's writer lock + `BEGIN IMMEDIATE`/`COMMIT`/`ROLLBACK` discipline** (`store.py:281-298`). Do not open a second write connection in the route: it would bypass the process-wide lock and the `PRAGMA foreign_keys = ON` setting.
- **Reuse `ON CONFLICT(flow_id) DO UPDATE`** as the flows upsert already does (`store.py:84-110`). Do not use `INSERT OR REPLACE`: it deletes then re-inserts and silently resets columns you did not name (and would become destructive if a history/child table is added later).
- **Reuse the chunked `IN (...)` pattern** (`store.py:228-239`, chunk 500) instead of interpolating ids or issuing one query per id.
- **Reuse Pydantic for all request validation** (`extra="forbid"`, `Field(min_length/max_length/ge/le)`, `model_validator`), including the binary/category cross-check. Do not write manual `if` ladders in the route; FastAPI already turns `ValueError` from a validator into a 422 before the handler runs, which guarantees no write.
- **Reuse the canonical category source of truth** (`src/data/loaders/base.py:18-27`) rather than retyping strings ad hoc. Because importing the training loader into the service couples layers (and pulls pandas/yaml), define a small service-side constant and add a drift test asserting `set(CANONICAL_LABEL_CATEGORIES) == set(STANDARD_META_CATEGORIES)` and exact order.
- **Reuse `count_by_source()`** for demo/replay exclusion counts (`store.py:485-495`) rather than re-deriving `source` filtering.
- **Reuse the established error contract** (`HTTPException(..., detail="<human sentence>")`, `store.py`-style `logger.warning("capture_...")` event names) and the `getattr(app.state, ...)` availability check.
- **Do not build** a label history/audit table, CSV export, UI, or auth in this phase — explicitly deferred (LBL-02 requires timestamp-level replacement auditing only; Phase 16/17 own the rest).

---

## Common Pitfalls

1. **Partial write on mixed known/unknown ids.** Resolve existing ids *inside* the same `BEGIN IMMEDIATE` transaction and upsert only the intersection; commit once. Do not loop with per-id commits (a mid-loop failure leaves half the alert labeled) and do not create missing flow rows. Verify with `SELECT COUNT(*) FROM flows` before/after.
2. **Validation after write.** A Pydantic body model plus `model_validator(mode="after")` runs before the handler, so an invalid category or binary/category mismatch cannot write. Never "validate while inserting" or rely on catching an exception after some rows were upserted. Test both the 422 and that `labels`/`flows` counts are unchanged.
3. **Adding a DB `CHECK` on `label_multiclass` now breaks existing tests.** The seams insert a non-canonical category `"attack"` (`tests/test_capture_store.py:95`, `tests/test_capture_retention.py:89`) into fresh `tmp_path` databases. A new CHECK would make those suites fail; `CREATE TABLE IF NOT EXISTS` would also not migrate existing production DBs [ASSUMED: standard SQLite semantics]. Keep canonical-domain validation in Pydantic (or update the seams and add a real migration, which is out of scope). [VERIFIED: tests/test_capture_store.py:88-99; tests/test_capture_retention.py:81-93]
4. **Race with pruning / the FK cascade.** Pruning hard-deletes flows and cascades labels (writer has `PRAGMA foreign_keys = ON`; `tests/test_capture_retention.py:158-178` proves cascade). A label request for a flow pruned a moment earlier must return it as unknown, not raise. In-process races are serialized by `self._lock`; a second process writing directly could invalidate the pre-SELECT, in which case the FK `IntegrityError` must be mapped to unknown/409, never a 500.
5. **Timestamp drift.** A route-local `datetime.now()` without UTC or with `isoformat()` produces `+00:00` instead of `Z`, breaking the store's string ordering and Phase 16 export expectations. Always `strftime("%Y-%m-%dT%H:%M:%S.%fZ")` from a timezone-aware UTC clock (`store.py:349-351`); never `datetime.utcnow()`.
6. **Count correctness and snapshot skew.** Use `NOT EXISTS` for unlabeled, join `labels`→`flows` for labeled, and read all status scalars in one snapshot. `captured - labeled` is wrong if orphan label rows exist (possible via ad-hoc test connections that leave FK off). `count_by_source()` must return zero-valued keys, and `per_category` must include all 8 canonical keys with zeros.
7. **Demo/replay exclusion semantics.** `labeled` counts every label; a label on a demo flow must not satisfy the export gate. Expose `eligible_labeled` (or `live_labeled`) and keep `excluded` separate. Do not let the status endpoint imply demo labels are exportable.
8. **Duplicate `flow_ids` in one request.** `["a","a"]` would upsert twice and report `applied=2` if not deduped. Dedupe stably (preserve first-seen order), then count unique ids; optionally report duplicates, but at minimum keep counts truthful.
9. **Empty `flow_ids`.** Must be a 422 with no writes (`Field(..., min_length=1)`), not a 200 no-op. The DB layer should also return early on an empty list so direct store callers cannot accidentally start a transaction.
10. **Binary/category mismatch edge cases.** `Benign` ⇒ `0`; every other canonical category ⇒ `1`. Watch Pydantic bool→int coercion (`true`/`false` becoming 1/0); use `int` with `ge=0, le=1` plus the cross-validator, or `StrictInt`, and test booleans if strictness matters.
11. **SQL parameter limits and placeholder injection.** Never interpolate user ids. Chunk at 500 placeholders (the existing `_EXISTING_FLOW_IDS_CHUNK`); with the 1000-id request cap this means at most a few statements. A single `IN` of 1000 is fine on modern SQLite but chunking is the established, portable pattern.
12. **`label_raw` is `NOT NULL` but optional in the request.** Choose and document a default (`label_multiclass` is the safest canonical value); otherwise a direct insert raises `IntegrityError`. Also cap `label_raw` and `operator_note` lengths — the columns are unbounded `TEXT`, and these strings flow into the Phase 16 CSV.
13. **flow_id truncation mismatch.** Capture truncates `flow_id` to `MAX_FLOW_ID_LENGTH = 256` (`records.py:25`, `MAX_IP_LENGTH = 64`) before storage. [VERIFIED: src/service/capture/records.py:25-26] A request id longer than 256 can never match a stored row; cap/validate at the boundary and report it as unknown rather than creating a second identity.
14. **Disabled store must fail loudly.** Unlike `/predict`'s best-effort capture, labeling is the operator's primary action. If `capture_store` is `None`/disabled, return 503 with a clear detail; never return 200 pretending success. Add a test with `CAPTURE_ENABLED=0`.
15. **Lock ordering.** Status uses only `_read_lock`; label writes use only `_lock`. Do not hold both in the same operation in the opposite order used elsewhere (or at all), to avoid deadlock with prune/write paths.

---

## Code Examples

### A. Store method — atomic apply with unknown-id reporting

```python
_LABEL_UPSERT_SQL = """
INSERT INTO labels (
  flow_id, label_binary, label_multiclass, label_raw, labeled_at,
  label_source, operator_note
) VALUES (?,?,?,?,?,'operator',?)
ON CONFLICT(flow_id) DO UPDATE SET
  label_binary     = excluded.label_binary,
  label_multiclass = excluded.label_multiclass,
  label_raw        = excluded.label_raw,
  labeled_at       = excluded.labeled_at,
  label_source     = 'operator',
  operator_note    = excluded.operator_note;
"""

def apply_labels(self, flow_ids, *, label_binary, label_multiclass,
                 label_raw, operator_note=None):
    ids = list(dict.fromkeys(str(fid) for fid in flow_ids))
    if not self.enabled or self._conn is None or not ids:
        return {"applied": [], "unknown": ids, "labeled_at": None}
    labeled_at = self._now_utc().strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    with self._lock:
        try:
            self._conn.execute("BEGIN IMMEDIATE")
            known = self._existing_flow_ids(ids)  # new helper modeled on _count_existing_flow_ids
            self._conn.executemany(_LABEL_UPSERT_SQL, [
                (fid, int(label_binary), label_multiclass, label_raw,
                 labeled_at, operator_note)
                for fid in known
            ])
            self._conn.execute("COMMIT")
        except BaseException:
            if self._conn.in_transaction:
                self._conn.execute("ROLLBACK")
            raise
    unknown = [fid for fid in ids if fid not in set(known)]
    return {"applied": known, "unknown": unknown, "labeled_at": labeled_at}
```

Grounded in `store.py:281-298` (transaction/lock), `store.py:84-110` (upsert style), `store.py:228-239` (chunked id lookup), `store.py:349-351` (timestamp format).

### B. Pydantic request model with the binary/category invariant

```python
LabelCategory = Literal[
    "Benign", "DoS_DDoS", "Recon_Probe", "Brute_Force",
    "Exploit_Infiltration", "Botnet", "Web_Attack", "Other_Attack",
]

class LabelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    flow_ids: list[str] = Field(..., min_length=1, max_length=1000)
    label_binary: int = Field(..., ge=0, le=1)
    label_multiclass: LabelCategory
    label_raw: str | None = Field(default=None, max_length=512)
    operator_note: str | None = Field(default=None, max_length=2048)

    @model_validator(mode="after")
    def binary_matches_category(self) -> "LabelRequest":
        expected = 0 if self.label_multiclass == "Benign" else 1
        if self.label_binary != expected:
            raise ValueError(
                "label_binary must be 0 for Benign and 1 for attack categories."
            )
        return self
```

Mirrors `schemas.py:85-92` (forbid + bounds) and `schemas.py:53-59` (validator precedent).

### C. Endpoint — offload, fail loudly, echo the applied label

```python
@router.post(
    "/capture/labels",
    response_model=LabelApplyResponse,
    status_code=status.HTTP_200_OK,
    summary="Apply an alert-level operator verdict to contributing flows",
)
async def apply_operator_labels(payload: LabelRequest, request: Request) -> LabelApplyResponse:
    store = getattr(request.app.state, "capture_store", None)
    if store is None or not store.enabled:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Capture store is not enabled.")

    raw = payload.label_raw or payload.label_multiclass
    result = await anyio.to_thread.run_sync(
        partial(store.apply_labels, payload.flow_ids,
                label_binary=payload.label_binary,
                label_multiclass=payload.label_multiclass,
                label_raw=raw,
                operator_note=payload.operator_note)
    )
    if not result["applied"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"unknown_flow_ids": result["unknown"]})
    return LabelApplyResponse(
        applied=len(result["applied"]),
        applied_flow_ids=result["applied"],
        unknown_flow_ids=result["unknown"],
        label=LabelVerdict(
            label_binary=payload.label_binary,
            label_multiclass=payload.label_multiclass,
            label_raw=raw,
            labeled_at=result["labeled_at"],
            label_source="operator",
            operator_note=payload.operator_note,
        ),
    )
```

Mirrors `routes.py:74-79` (decorator), `routes.py:147-152` (503), `routes.py:226` (`to_thread.run_sync` + `partial`), `routes.py:120-124` (a dict `detail` is already used for structured error bodies). `LabelApplyResponse`/`LabelVerdict` are omitted Pydantic response models; define them next to `CaptureHealth`.

### D. Test seeding — existing flows, then the API

```python
def test_lbl01_valid_multi_flow_apply(app_client):
    store = app_client.app.state.capture_store
    now = _stamp(datetime.now(timezone.utc))
    store.record_batch([_record("flow-a", now), _record("flow-b", now)])

    response = app_client.post("/capture/labels", json={
        "flow_ids": ["flow-a", "flow-b"],
        "label_binary": 1,
        "label_multiclass": "DoS_DDoS",
    })

    assert response.status_code == 200
    body = response.json()
    assert body["applied"] == 2 and body["unknown_flow_ids"] == []
    assert body["label"]["label_source"] == "operator"
    assert body["label"]["labeled_at"].endswith("Z")
```

`_record(...)` is the direct `CaptureRecord` helper used by `tests/test_capture_retention.py:35-60` (canonical 77 zeros); `_stamp(...)` is `tests/test_capture_retention.py:30-32`.

---

## Validation Architecture

### Test files and fixture strategy

| File | Level | What it owns |
|---|---|---|
| `tests/test_capture_labels_store.py` | Unit (no FastAPI) | `apply_labels` atomicity/unknown ids, relabel + clock, `get_label`, `label_status` counts, prune cascade interaction |
| `tests/test_capture_labels_api.py` | Integration (`create_app()` + `TestClient`) | LBL-01..LBL-04 endpoint behavior, 422/404 shapes, disabled-store 503, no-write assertions |
| `tests/test_capture_api.py` / `test_capture_store.py` | Existing regression | Must stay green; do not change the label seams' contract unnecessarily |

- **DB isolation is automatic.** The autouse fixture sets `CAPTURE_DB_PATH` to `tmp_path/capture.db`, `CAPTURE_PRUNE_INTERVAL=1`, `CAPTURE_ENABLED=1`, `CAPTURE_SOURCE_BASELINE=live`, and deletes `CAPTURE_MODEL_ID`. [VERIFIED: tests/conftest.py:17-24]
- **Unit tests** use the `capture_store` fixture (`CaptureConfig.from_env()` + `CaptureStore(config, "m1-test")`, closed in teardown) or build a store with an injected clock for timestamp assertions. [VERIFIED: tests/conftest.py:27-33]
- **API tests** should copy the `make_client` pattern: monkeypatch `service_app.StreamingInferencePipeline` to a session-scoped real pipeline, set `CAPTURE_DB_PATH`/`CAPTURE_PRUNE_INTERVAL`, then `TestClient(create_app())`. [VERIFIED: tests/test_capture_api.py:55-83] Seed flows directly through `client.app.state.capture_store.record_batch(...)` after startup — no `/predict` call is needed for label behavior, and direct seeding keeps demo/replay source values deterministic.
- **Seeding demo/replay:** build rows with `build_capture_records(..., baseline="live", declared_sources=["demo"])` (the helper used by `test_capture_store.py:30-80`) or construct `CaptureRecord` with `source="demo"`, `source_rank=2`, `is_training_eligible=False` (the retention helper pattern). The DB CHECKs reject inconsistent tuples, which is desirable in tests.
- **Timestamp determinism:** API tests cannot inject the store's clock through `create_app()`; assert replacement and format there, and use a directly constructed `CaptureStore(..., clock=fake_clock)` in the unit test for the "`labeled_at` advances" proof.

### Test matrix mapped to requirements

| Req | Test(s) | Assertions |
|---|---|---|
| LBL-01 | `test_post_labels_applies_verdict_to_every_flow` | 200; `applied == N`; one label per flow with the exact binary/category |
| LBL-01 | `test_post_labels_accepts_benign_zero` / `..._attack_one` | `Benign/0` and e.g. `Web_Attack/1` both persist |
| LBL-01 | `test_post_labels_rejects_unknown_category_and_writes_nothing` | 422; `COUNT(labels)==0`; `COUNT(flows)` unchanged |
| LBL-01 | `test_post_labels_rejects_binary_category_mismatch_and_writes_nothing` | 422 containing the mismatch message; zero label rows |
| LBL-01 | `test_post_labels_rejects_empty_flow_ids` | 422; no writes |
| LBL-02 | `test_relabel_replaces_prior_label_and_updates_timestamp` | one row per flow; category/binary/note replaced; `labeled_at` increases (injected clock in unit test) |
| LBL-02 | `test_label_source_is_always_operator` | response and DB `label_source == "operator"` |
| LBL-02 | `test_label_source_cannot_be_forged` | request containing `label_source` → 422 (`extra="forbid"`), no write |
| LBL-02 | `test_operator_note_round_trips` | optional note stored and echoed; omitted note → `NULL`/`None` |
| LBL-03 | `test_mixed_known_unknown_applies_only_known_and_reports_unknown` | `applied`/`unknown_flow_ids` exact; labels exist only for known ids; flow count unchanged |
| LBL-03 | `test_all_unknown_returns_404_and_creates_no_rows` | 404 (or chosen contract) + zero label rows + zero flow rows |
| LBL-04 | `test_status_counts_exact_for_seeded_mix` | seed 6 live / 2 demo / 1 replay, label 3 live + 1 demo (under Q3's recommendation); assert `captured=9`, `labeled=4`, `unlabeled=5`, `eligible=6`, `eligible_labeled=3`, `excluded={"demo":2,"replay":1}` |
| LBL-04 | `test_status_per_category_includes_all_eight_keys` | all 8 keys present, zeros for unused, counts match seeded labels |
| LBL-04 | `test_status_unchanged_by_relabel` | labeled/captured stay constant; per-category moves |
| LBL-04 | `test_status_after_prune_cascades_label` | age-pruned flow and its label both disappear from counts (reuses retention pattern) |
| Cross | `test_labels_endpoints_503_when_capture_disabled` | `CAPTURE_ENABLED=0` → 503, no DB created |

### Commands

```powershell
# Focused gates (run from repo root)
.\.venv\Scripts\python.exe -m pytest tests/test_capture_labels_store.py tests/test_capture_labels_api.py -v -p no:cov

# Existing capture regressions that must stay green
.\.venv\Scripts\python.exe -m pytest tests/test_capture_store.py tests/test_capture_api.py tests/test_capture_retention.py tests/test_service_api.py -q -p no:cov

# Full suite before phase completion
.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov
```

`pytest.ini` already sets `addopts = -p no:cov`, so the explicit flag is redundant but matches `CODING_STANDARDS.md:48` and `CLAUDE.md`. No environment variables need to be exported manually — `tests/conftest.py` supplies them.

---

## Security Considerations

- **Input validation is the first gate, not the DB.** Category is a `Literal` of the 8 canonical values; binary is bounded to `0/1`; the cross-field validator enforces the Benign mapping; `flow_ids` is 1–1000 items; `flow_ids` are strings with a 256-char cap; `label_raw`/`operator_note` are length-capped. Anything else must 422 before the store is touched (nothing written). [CITED: .planning/REQUIREMENTS.md:33]
- **SQL injection is prevented structurally.** Every value is bound with `?`; placeholders are generated as `",".join("?" for _ in chunk)`, never from user text; table/column names are module literals. This is the same mitigation Phase 14 recorded (`T-14-02`: "Every value bound with `?`; table/column names are module literals"). [CITED: .planning/phases/14-scored-flow-capture-foundation/14-SECURITY.md:42; VERIFIED: src/service/capture/store.py:232-238]
- **Unbounded request lists are a DoS vector.** Cap at 1000 (the existing REST batch ceiling) and dedupe before issuing SQL; the transaction is bounded and `busy_timeout` is 2.0 s, but there is no rate limiting. [VERIFIED: src/service/routes.py:46-49; src/service/capture/config.py:90] A request with 1000 ids produces at most a few chunked queries and one `executemany`.
- **`label_source` forgery is impossible by construction.** It is a SQL literal `'operator'` and a server-set response field; it is never read from the request, and `extra="forbid"` rejects an attempt to supply it. `labeled_at` comes from the server clock on every write (so a client cannot backdate or future-date a label through the payload). [CITED: .planning/REQUIREMENTS.md:37; .planning/STATE.md:68]
- **No auth — state this honestly.** `POST /capture/labels` is unauthenticated, exactly like `/predict`; CORS only protects browser callers from other origins [VERIFIED: src/service/app.py:139-146]. Any network client that can reach the service can overwrite labels. The product is a single-operator local deployment today, and `CAP-F2` tracks auth. Do not claim the label provenance is tamper-proof — it is append/replace provenance, not authenticated provenance. [CITED: .planning/REQUIREMENTS.md:109]
- **Operator free-text is latent CSV injection.** `label_raw` and `operator_note` are stored verbatim and will be exported by Phase 16. Phase 15 should cap lengths and must not log full notes; formula neutralization (`=`, `+`, `-`, `@` prefixes) belongs to Phase 16's export gate, but the planner should not assume the strings are safe.
- **Error responses must not leak internals.** Follow the Phase 14 convention: sanitized sentences, no SQL text, no file paths, no stack traces; log server-side with the `capture_*` event style. [CITED: .planning/phases/14-scored-flow-capture-foundation/14-SECURITY.md:43]
- **Info disclosure is low risk:** label rows contain no packet payload, and raw IPs already live locally only; the status endpoint should expose counts, not flow contents. [CITED: .planning/phases/14-scored-flow-capture-foundation/14-SECURITY.md:45]

---

## Open Questions

| # | Question | Recommendation | Confidence |
|---|---|---|---|
| Q1 | What is the LBL-04 read path? REQUIREMENTS names no path; research docs propose `GET /capture/stats` (STACK.md:67, FEATURES.md:61), while `GET /capture/flows` is also listed as a triage-context endpoint. | Use `GET /capture/stats` for LBL-04; defer `GET /capture/flows` to Phase 17 unless the UI needs it sooner. Treat STACK.md/FEATURES.md as the intended contract. | High |
| Q2 | Mixed known/unknown: 200 partial success vs 404 detail? LBL-03 allows either. | 200 when ≥1 id applied with `unknown_flow_ids`; 404 with the same detail when 0 applied. Never 500 for "unknown". | Medium |
| Q3 | May demo/replay flows be labeled? LBL-03 only mentions unknown ids, but ARCHITECTURE says "only if flow exists & not demo-excluded policy" (ARCHITECTURE.md:45). | Allow labeling any existing flow (audit value), but never count demo/replay labels toward `eligible_labeled`; Phase 16 filters export. Document this in the response/status field names. | Medium |
| Q4 | What is `label_raw` when omitted, given the column is `NOT NULL`? | Default to `label_multiclass` (a canonical value) and echo it back; alternatively require it — but the requirement marks it optional. | Medium |
| Q5 | Are `per_category` counts over all labels or only live (export-eligible) labels? UI-01 wants "per-class counts, demo excluded", which can be read either way. | Return `per_category` over **eligible/live** labels (what the export sees) plus `excluded` counts; optionally add an `all_labeled_per_category` if the UI needs the raw view. | Medium |
| Q6 | Should the status payload expose an explicit export-gate boolean (e.g. `export_ready`)? | Expose `eligible_labeled` and let Phase 17 derive `export_ready = eligible_labeled > 0`; a boolean is harmless but duplicates policy. | Medium |
| Q7 | Where should the code live given the 500-line target? | New `src/service/capture/labels.py` for constants/SQL/result shapes and a new `src/service/label_routes.py` (or `routes.py` if it stays under target); keep `CaptureStore` the single public store class, extracting a mixin only if review enforces the cap. | Medium |
| Q8 | Should duplicate `flow_ids` be reported in the response? | Dedupe silently but keep `applied_flow_ids` unique; add `duplicate_flow_ids` only if the UI wants to warn. | Medium |
| Q9 | Should a relabel from Attack→Benign be allowed with the same idempotent path? | Yes — LBL-02 says an operator can correct a mistake; no special case, just the normal upsert with a new `labeled_at`. | High |
