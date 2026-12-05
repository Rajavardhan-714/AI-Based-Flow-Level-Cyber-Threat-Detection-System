# Research Summary: v1.4 Labeled Capture & Training Export

**Researched:** 2026-12-05
**Mode:** Inline synthesis (the 4 GSD researcher subagents were spawned but all failed with a runtime quota error before producing files; this summary is grounded directly in the codebase.)

## Stack recommendation
- **SQLite (stdlib `sqlite3`, WAL)** for durable capture + mutable labels; **stdlib `csv` + FastAPI `StreamingResponse`** for export. No new deps.
- Capture hook in `/predict` (and stream) **after scoring**, best-effort (`try/except`) so inference never breaks.
- Server stores flows by `flow_id` (idempotent). Client keeps alert correlation; label submit sends explicit `flow_ids` per alert.

## Table stakes (v1.4)
- Durable capture of every scored flow (features + scores + timestamps + `source`).
- Alert-level operator triage -> Benign/Attack + one of 8 canonical categories; relabel allowed (audited).
- Gated CSV download (only when confirmed-labeled, non-demo rows exist).
- Demo/sample exclusion enforced server-side.
- Training proof: export loads through existing loader/aligner and passes an end-to-end smoke test.

## Watch out for (critical)
- **Confirmation bias:** never export model predictions as ground truth (`label_source='operator'` only).
- **Demo contamination:** hard-filter `source='demo'` from export; keep v1.3 safety invariant.
- **Schema drift:** lock columns to `base.py` metadata + canonical feature contract; smoke-test via real loader.
- **Inference regression:** capture is best-effort and non-blocking.
- **CSV injection / precision / retention / Windows locking:** sanitize strings, type labels/scores, cap+prune, WAL+busy_timeout.

## Suggested phase split (feeds roadmap)
1. **Capture foundation** — SQLite store, schema/contract, retention, idempotent flow capture hooked into `/predict` (demo-flagged, non-blocking).
2. **Labeling & export API** — label endpoint (alert-level flow_ids), stats, streaming canonical CSV export with hard filters.
3. **UI triage & download** — alert-level triage controls + Connect stats/download (gated, no fake controls).
4. **Training-boundary proof** — loader/aligner ingest + end-to-end smoke test + gates (schema, domains, dedup, no-demo, no-predicted-label leakage).

## Open questions
- Confirm the single source of truth for the canonical feature column list/order used at inference (aligner/feature contract) so export matches exactly.
- Server-side authoritative demo/source flagging rule (don’t trust client alone).
- Retention defaults (propose 100k rows / 30 days, configurable).

## Confidence
- HIGH: storage choice, schema contract, pitfalls, integration boundaries (from code).
- MEDIUM: exact capture hook placement for stream path + feature-column source-of-truth location (confirm during planning).
