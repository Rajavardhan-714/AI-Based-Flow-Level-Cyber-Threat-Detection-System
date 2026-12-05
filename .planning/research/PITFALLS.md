# Pitfalls Research: v1.4 Labeled Capture & Training Export

**Researched:** 2026-12-05 (inline synthesis; subagent researchers failed due to runtime quota)
**Overall confidence:** HIGH (directly grounded in this repo’s contracts and known ML/data pitfalls)

## Critical

### P1. Confirmation bias / label leakage (model labels treated as truth)
- **What goes wrong:** Exporting `final_decision`/predicted class as the training label trains the next model to repeat its own mistakes; metrics look great, real detection degrades.
- **Consequences:** Silent model collapse; poisoned dataset.
- **Prevention:** Labels come ONLY from operator action. Store `label_source='operator'` and keep model scores separate columns. Never default-export predicted labels as ground truth. UI must make “unlabeled” explicit.
- **Detection:** Gate: export refuses/flags rows without operator label; tests assert no exported row has `label_source` other than `operator` (for training set) and that predicted fields are not mapped into `label_*`.
- **Phase:** capture schema + export + UI (all phases).

### P2. Demo/sample contamination
- **What goes wrong:** Demo/simulated flows (or replayed fixtures) get exported as “real” labeled data.
- **Consequences:** Training distribution is fake; safety story regresses (echoes the v1.3 “simulated must never claim safe” invariant).
- **Prevention:** Persist `source` (`live`/`demo`/`replay`); server-side default exclusion from export; export query hard-filters `source != 'demo'`. UI shows demo badge and export counts exclude demo.
- **Detection:** Automated test seeds demo+live rows; asserts exported CSV contains zero demo rows.
- **Phase:** capture hook + export.

### P3. Schema drift vs training loader/aligner
- **What goes wrong:** CSV columns/names/order/types don’t match what `BaseDatasetLoader`/aligner expects (metadata names, 8 categories, feature names).
- **Consequences:** Export “works” but training fails or silently misaligns features (worst case: wrong columns mapped).
- **Prevention:** Define export schema from a single contract (reuse `STANDARD_METADATA_COLUMNS` / category list; derive feature column list from the canonical feature contract). Write a loader-ingest + smoke-train test against a real export.
- **Detection:** Gate test: load exported CSV through the existing loader path; assert required columns present, label domains valid, no NaN in required label fields, feature count matches.
- **Phase:** schema/export + smoke proof.

### P4. Capture breaks inference
- **What goes wrong:** DB error/lock/slow write makes `/predict` fail or adds latency.
- **Consequences:** Detection availability regresses (core value).
- **Prevention:** Best-effort capture: try/except around persistence, never propagate to response; short SQLite transactions; WAL mode; bounded work. Capture after scoring.
- **Detection:** Test injects store failure and asserts `/predict` still returns 200 with scores; latency budget test (optional).
- **Phase:** capture hook.

## Moderate

### P5. Class imbalance / rare-class starvation
- **What goes wrong:** Benign dominates; rare attack categories have too few confirmed samples to be useful.
- **Prevention:** Stats endpoint reports per-class labeled counts; UI surfaces imbalance; export includes class counts metadata (or UI shows it). (No synthetic rebalancing in v1.4.)
- **Detection:** Stats test with mixed labels.
- **Phase:** stats + UI.

### P6. Temporal / split leakage (downstream)
- **What goes wrong:** Operators export a blob later mixed into training without time-aware splits; or duplicate flows appear across splits.
- **Prevention:** Export includes `captured_at`/timestamps and `flow_id`; dedup on `flow_id`; document that splits must be time/flow-aware. (Actual split logic is in training pipeline — v1.4 proves ingest, not split policy.)
- **Detection:** Dedup test; timestamp column present.
- **Phase:** schema/export.

### P7. Unbounded storage growth
- **What goes wrong:** SQLite grows forever on a long-running sensor.
- **Prevention:** `CAPTURE_MAX_ROWS` / `CAPTURE_MAX_AGE_DAYS` config; prune oldest (prefer unlabeled/expired) opportunistically; expose counts.
- **Detection:** Test inserts over cap and asserts pruning.
- **Phase:** store.

### P8. CSV injection / formula injection
- **What goes wrong:** A crafted `src_ip`/payload-derived field beginning with `= + - @` becomes a formula when opened in Excel.
- **Prevention:** Sanitize string cells on export (prefix `'` or neutralize) for non-numeric fields; keep numeric fields typed. Do not export raw untrusted payload blobs as formula-like cells.
- **Detection:** Test exports a value starting with `=HYPERLINK(...)` and asserts safe encoding.
- **Phase:** export.

### P9. Float precision / type coercion
- **What goes wrong:** Scores/features round-tripped through JSON/CSV lose precision or become strings; `label_binary` becomes float.
- **Prevention:** Explicit dtypes on write; `label_binary` as int 0/1; scores as float with stable formatting; validate on read-back in smoke test.
- **Detection:** Smoke test compares dtypes/ranges.
- **Phase:** export + smoke proof.

### P10. Duplicate / concurrent label submits
- **What goes wrong:** Two operators (or double-click) submit conflicting labels; last-write wins silently or corrupts state.
- **Prevention:** Idempotent upsert; return the applied label + timestamp; UI disables button during submit; last-write-wins is acceptable for single-operator but must be explicit/audited.
- **Detection:** Concurrent/repeat submit test.
- **Phase:** label endpoint + UI.

## Minor

### P11. Missing provenance
- **What goes wrong:** Can’t tell where a row came from or which model version scored it.
- **Prevention:** Include `flow_id, captured_at, labeled_at, label_source, source_dataset, model/version` (if available) and score columns.
- **Phase:** schema.

### P12. Windows file locking / SQLite misuse
- **What goes wrong:** `database is locked` or file-handle errors on Windows.
- **Prevention:** WAL mode, `check_same_thread=False` used safely with connection-per-operation or a small lock, `busy_timeout`, short transactions, close cursors.
- **Detection:** basic concurrent read/write test.
- **Phase:** store.

### P13. Large export memory use
- **What goes wrong:** Building a giant CSV string in memory spikes RAM.
- **Prevention:** `StreamingResponse` + chunked DB iteration + `csv` writer to a buffer/iterator.
- **Detection:** code review / test with moderate row count.
- **Phase:** export.

### P14. Label tampering / no auth
- **What goes wrong:** Anyone with local access can relabel.
- **Prevention:** Out of scope for v1.4 (single-operator local). Document as accepted risk; audit trail (`labeled_at`, note) provides traceability.
- **Phase:** documented constraint.

## Phase-specific warnings

| Phase topic | Likely pitfall | Mitigation |
|---|---|---|
| Capture store/schema | P3 schema drift, P11 provenance, P12 locking | Lock schema to loader contract; WAL; tests |
| Predict hook | P4 inference breakage, P2 demo contamination | try/except + source flagging |
| Label endpoint/UI | P1 confirmation bias, P10 double-submit, P5 imbalance | operator-only labels, idempotent upsert, stats |
| CSV export | P1/P2/P3/P6/P8/P9/P13 | hard filters, canonical columns, sanitize, stream, smoke test |
| Training proof | P3 false confidence | use real loader/aligner path, not a fake parser |
