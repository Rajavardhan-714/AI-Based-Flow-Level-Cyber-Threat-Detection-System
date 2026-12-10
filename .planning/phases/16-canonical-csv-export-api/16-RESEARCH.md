# Phase 16 Research: Canonical CSV Export API

**Phase:** 16 — Canonical CSV Export API (milestone v1.4 — Labeled Capture & Training Export)
**Goal (ROADMAP):** "Stream a training-ready, canonical-schema CSV of confirmed-labeled, non-demo flows with gating and injection safety." [CITED: .planning/ROADMAP.md:97]
**Requirements:** EXP-01, EXP-02, EXP-03, EXP-04 [CITED: .planning/REQUIREMENTS.md:51-66]
**Researched:** 2026-12-08

---

## User Constraints & Hard Rules

1. **No new third-party dependencies.** Use stdlib `csv`, `io`, `json`, `sqlite3`, `datetime` plus existing FastAPI/AnyIO/Pydantic. `requirements*.txt` must remain untouched.
2. **Demo/replay never exported.** Only rows with `f.is_training_eligible = 1` (which SQLite `CHECK (is_training_eligible = (source = 'live'))` enforces) AND `l.label_source = 'operator'` may be exported.
3. **Never export model predictions as ground truth.** `label_source` must be `'operator'`; unlabeled rows and non-operator rows are excluded by the SQL `WHERE` clause.
4. **Files target < 500 lines.** Split export query/serializer logic into `src/service/capture/export.py` and add `GET /capture/export.csv` to `src/service/label_routes.py` (currently 115 lines) or `src/service/export_routes.py`.
5. **Every requirement needs an automated pass/fail gate.**

---

## Standard Stack

| Layer | Choice | Role in Phase 16 |
|---|---|---|
| CSV serialization | stdlib `csv.writer` + `io.StringIO` | Streaming row-by-row formatting with RFC 4180 quoting |
| HTTP Streaming | FastAPI `StreamingResponse` (`media_type="text/csv; charset=utf-8"`) | Streams chunks with `Content-Disposition: attachment; filename="sentinel_captured_v1_<timestamp>.csv"` |
| Storage | `sqlite3` read-only WAL connection (`_read_connection()`) | Chunked/cursor-based `fetchmany(batch_size)` inside a single read snapshot (`BEGIN`...`COMMIT`) |
| Schema source of truth | `FEATURE_NAMES` (`CIC_IDS2017_ORDERED_FEATURES` 77 features) + `STANDARD_METADATA_COLUMNS` | Exact 5 metadata + 13 provenance + 77 feature = **95 columns** |

---

## Architecture Patterns

### 1. Canonical CSV Header Contract (EXP-02)

From `REQUIREMENTS.md` (`EXP-02`) and `src/data/loaders/base.py:36-42`:
1. **Training-loader metadata contract (5 columns):**
   `label_raw`, `label_binary`, `label_multiclass`, `protocol_standard`, `source_dataset`
   - `protocol_standard` maps integer `protocol` via `{6: "TCP", 17: "UDP", 1: "ICMP"}`, defaulting to `"OTHER"` (matches `STANDARD_PROTOCOLS` in `src/data/loaders/base.py:29-34`).
   - `source_dataset` is the fixed lineage constant `"sentinel_captured_v1"`.
2. **Provenance columns (13 columns):**
   `flow_id`, `captured_at`, `labeled_at`, `label_source`, `src_ip`, `dst_ip`, `src_port`, `dst_port`, `protocol`, `xgb_prob`, `ueba_risk`, `fused_risk`, `is_threat`
3. **Canonical 77 feature columns:**
   `FEATURE_NAMES` (`tuple(CIC_IDS2017_ORDERED_FEATURES)` from `src/service/capture/records.py:23`).

### 2. Gating & Empty Outcome (EXP-03)

- Before returning `StreamingResponse`, check the eligible-labeled count (or fetch the first batch/count inside the read snapshot).
- If `store is None or not store.enabled`: raise `HTTPException(status_code=503, detail="Capture store is not enabled.")`.
- If `eligible_labeled == 0`: raise `HTTPException(status_code=409, detail="No confirmed operator-labeled live flows are available for export.")`.
- Why check before `StreamingResponse`: once headers (`200 OK`, `text/csv`) are sent, an HTTP status code cannot be changed to `409 Conflict`.

### 3. Streaming Without Full-Result Buffering (EXP-01)

- Never call `fetchall()` or build the entire CSV string in memory.
- Use a generator that:
  1. Yields the CSV header row first.
  2. Opens a dedicated read-only WAL connection (or holds `_read_lock` per batch / uses a short-lived read-only connection with `PRAGMA query_only = ON`) and fetches rows in batches (`fetchmany(batch_size)`, e.g. `batch_size=256`).
  3. Formats each batch into a reusable `io.StringIO` buffer, yields `buf.getvalue()`, and clears the buffer (`buf.seek(0); buf.truncate(0)`).
  4. Closes the cursor/connection in `finally:`.
- Note on `_read_lock`: holding a single `self._read_lock` across a slow network stream could block `/health` or `/capture/stats` if a client stalls. Opening a short-lived `?mode=ro` connection inside the export iterator (or fetching batches under `_read_lock`? No — a single read-only `?mode=ro` connection with `BEGIN` snapshot inside the generator gives snapshot isolation without blocking `/health` or `/capture/stats`, and closes cleanly in `finally:`!).

### 4. CSV Formula-Injection Neutralization & Numeric Stability (EXP-04)

- Formula triggers: `("=", "+", "-", "@", "\t", "\r")` (also strip/check leading whitespace if needed, or prefix leading trigger chars with `'`, e.g. `"'=HYPERLINK(...)"`).
- **Critical rule:** Apply `sanitize_csv_cell(value)` **only to string fields** (`label_raw`, `label_multiclass`, `protocol_standard`, `source_dataset`, `flow_id`, `captured_at`, `labeled_at`, `label_source`, `src_ip`, `dst_ip`).
- **Never** apply formula prefixing to numeric columns (`label_binary`, `src_port`, `dst_port`, `protocol`, `xgb_prob`, `ueba_risk`, `fused_risk`, `is_threat`, and the 77 `features`), so negative feature values (e.g. `-1.0`, `-0.25`) round-trip as valid numbers!
- Emit integers (`label_binary`, `src_port`, `dst_port`, `protocol`, `is_threat`) as `int`, and floats (`xgb_prob`, `ueba_risk`, `fused_risk`, and 77 features) as `float` (preserving finite numeric representation).

---

## Validation Architecture

### Test Files

| File | Level | What it owns |
|---|---|---|
| `tests/test_capture_export_store.py` | Unit | Header contract (95 columns, order), `protocol_standard` mapping, `source_dataset`, `is_training_eligible=1` & `label_source='operator'` SQL filtering, `batch_size` lazy iteration, `sanitize_csv_cell` |
| `tests/test_capture_export_api.py` | Integration (`create_app()` + `TestClient`) | `GET /capture/export.csv` `200 text/csv` + `Content-Disposition`, `409` when 0 eligible-labeled flows (even if demo/replay/unlabeled flows exist), `503` when disabled, formula-injection neutralization (`=HYPERLINK(...)`), numeric dtype round-trip via `pandas.read_csv` |

### Test Matrix Mapped to Requirements

| Req | Test(s) | Assertions |
|---|---|---|
| EXP-01 | `test_export_streams_csv_with_attachment_header` & `test_export_generator_is_lazy` | `200`, `text/csv`, `Content-Disposition: attachment; filename=...csv`, `fetchmany` / chunked generator yields header + batches incrementally |
| EXP-02 | `test_export_header_and_metadata_contract` | Exact 95 columns: 5 `STANDARD_METADATA_COLUMNS` + 13 provenance + 77 `CIC_IDS2017_ORDERED_FEATURES` in order; `source_dataset == "sentinel_captured_v1"`; `protocol_standard` in `STANDARD_PROTOCOLS` |
| EXP-03 | `test_export_409_when_no_eligible_labeled_flows` & `test_export_excludes_demo_replay_unlabeled_and_non_operator` | `409` when only unlabeled, demo, or replay flows exist; exported rows all have `label_source == "operator"` and `source == "live"` |
| EXP-04 | `test_export_neutralizes_formula_injection_and_preserves_numerics` | `=HYPERLINK(...)`, `+cmd`, `-cmd`, `@SUM(...)` in `label_raw` are prefixed with `'`; negative numeric features remain numeric (`float64`/`int64`) on `pandas.read_csv` read-back |
| Cross | `test_export_503_when_capture_disabled` | `CAPTURE_ENABLED=0` -> `503`, no DB created |

### Commands

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_capture_export_store.py tests/test_capture_export_api.py -v -p no:cov
.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov
```
