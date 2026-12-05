# Features Research: v1.4 Labeled Capture & Training Export

**Researched:** 2026-12-05 (inline synthesis; subagent researchers failed due to runtime quota)
**Overall confidence:** MEDIUM-HIGH (domain patterns well known; grounded in this repo)

## Context

Goal: turn scored live traffic into a trustworthy, training-ready CSV. Decisions fixed: capture ALL scored flows; operator labels at ALERT (correlated) level; verdict applies to contributing flows; export canonical CSV via API + Connect screen; prove loader ingest + smoke test; no retraining; no new frontend deps.

## Table Stakes

| Feature | Why expected | Complexity | Notes |
|---|---|---|---|
| Durable flow capture | Can’t export what you didn’t keep (today: 500 in-memory) | Med | Persist every scored flow + features + scores + timestamps; idempotent by `flow_id` |
| Alert-level triage action | Human-confirmed labels are the whole point | Med | One-click/compact control: Benign or Attack + category (8). Applies to alert’s contributing flows |
| Canonical label values | Training loader rejects/garbles unknown labels | Low | Enforce the 8 categories + binary mapping at API boundary |
| CSV export download | The stated deliverable | Low | API streams CSV; Connect downloads via blob link |
| Export gating | Prevents empty/meaningless exports and “fake controls” | Low | Disable until >=1 confirmed-labeled, non-demo flow exists; show counts |
| Demo/sample exclusion | Demo data would poison training | Low | `source=demo/sample` captured but excluded from export by default; visible badge |
| Provenance columns | Needed to debug/trace training data | Low | flow_id, timestamps, scores, label_source, labeled_at, source_dataset |
| Label audit trail | Know who/when/what; supports correction | Low | `labeled_at`, `label_source='operator'`, optional note; allow relabel (latest wins) |
| Training-smoke proof | “Usable for training” must be verified | Med | Automated test: export fixture -> loader/aligner -> smoke train step passes |

## Differentiators (nice, only if cheap)

| Feature | Value | Complexity | Recommendation |
|---|---|---|---|
| Class-balance summary | Operator sees skew before export (attacks rare) | Low | Include in `/capture/stats` and show in Connect; v1 yes |
| Export filters | `only=labeled`, date range, class | Low-Med | v1: labeled+non-demo default only; filters defer |
| Dedup by flow_id | Avoids overweighting repeated flows | Low | v1 yes (PRIMARY KEY / upsert) |
| “Unlabeled queue” count | Directs operator effort | Low | v1 yes (stats) |
| Relabel / undo | Fix mistakes | Low | v1 yes (upsert label) |

## Anti-Features (do NOT build in v1.4)

| Anti-feature | Why avoid |
|---|---|
| Auto-label by model verdict | Confirmation bias / feedback loop; defeats the purpose of human labels |
| Retraining/fine-tuning pipeline | Explicitly out of scope; v1.4 proves readiness only |
| Auth/multi-user/RBAC | Single-operator local; adds complexity, no stated need |
| Client-only CSV from in-memory state | Capped, lossy, unauditable, easy demo contamination |
| Free-text labels | Breaks canonical schema and training contract |
| Full active-learning ranking/scoring loop | Overbuilt for first slice; capture + manual triage is enough |
| New charting/analytics dashboards | Scope creep; stats counts suffice |
| Inline per-flow labeling of all 500 rows | High toil; alert-level is the decided unit |

## Feature Dependencies

```
capture store  ->  stats endpoint  ->  export gating (UI)
capture store  ->  label endpoint  ->  labeled CSV export
alert correlation (existing, client) + flow_ids  ->  alert-level label submit
canonical schema (base.py)  ->  export column contract  ->  loader smoke test
demo/source flagging  ->  safe export exclusion
```

## MVP Recommendation (v1.4)

Build:
1. Server-side durable capture of every scored flow (features+scores) with `source` and dedup.
2. `POST /capture/labels` (alert-level, flow_ids list) + `GET /capture/stats`.
3. `GET /capture/export.csv` streaming labeled non-demo rows in canonical schema.
4. Connect screen: capture stats + gated CSV download; Alert detail/list: triage control (Benign / Attack+category).
5. Automated gates: schema/label-domain/dedup/demo-exclusion + loader+smoke-train proof.

Defer: date/class filters, per-flow override UI, bulk auto-suggest, retraining, auth.

## Complexity Notes

- Backend capture+export: **Med** (schema mapping is the real work, not the plumbing).
- Triage UI: **Med** (needs to surface contributing flow_ids cleanly; must keep “no fake controls”).
- Training-smoke proof: **Med** (must use real loader/alignment path, not a toy CSV reader).
- Overall: **Med** — bounded by existing contracts.

## Open Questions (for requirements)

- Exact canonical feature column list/order for export: confirm from the training feature contract / aligner (single source of truth).
- How to mark `source=demo` server-side: client flag is convenience; export must be safe even if client lies (default to excluding unless explicitly live-captured via real /predict path with demo mode off).
- Retention default (rows/days) — propose 100k rows / 30 days, configurable.
