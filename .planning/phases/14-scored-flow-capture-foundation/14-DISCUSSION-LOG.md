# Phase 14: Scored-Flow Capture Foundation - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-06
**Phase:** 14-Scored-Flow Capture Foundation
**Areas discussed:** Source trust, Retention, Sensitive fields, Failure visibility, Re-score semantics

---

## Source trust

| Option | Description | Selected |
|--------|-------------|----------|
| Fail-closed: downgrade only | Server baseline live; request may mark demo/replay, never promote to live; export trusts only live. | ✓ |
| Server config only | Ignore client source; server config decides all traffic. | |
| Trust client field | Accept a `source` field as-is. | |
| Separate endpoints | Route (`/predict` vs `/replay`) carries the source. | |

**User's choice:** Fail-closed: downgrade only
**Notes:** Recommended option accepted.

| Option | Description | Selected |
|--------|-------------|----------|
| Auto-downgrade known markers | RFC 5737 TEST-NET IPs, fixture/sample flow-id prefixes, client flag → non-live. | ✓ |
| Explicit marking only | Only the explicit signal downgrades. | |
| Prove live, else demo | Nothing is live unless positively proven. | |

**User's choice:** Auto-downgrade known markers
**Notes:** Prevents a forgotten client flag from contaminating training data.

| Option | Description | Selected |
|--------|-------------|----------|
| Store, exclude from export | Persist all flows with source; default queries filter to live. | ✓ |
| Don't persist demo/replay | Never write demo/replay rows. | |
| Persist behind debug flag | Only persist demo/replay when a debug flag is on. | |

**User's choice:** Store, exclude from export
**Notes:** Audit/debug trail without export risk.

| Option | Description | Selected |
|--------|-------------|----------|
| Per-row model id | Record model identifier/hash + timestamp on every row. | ✓ |
| Session-level model id | One version per capture session. | |
| Defer model provenance | Add later. | |

**User's choice:** Per-row model id
**Notes:** Supports reproducibility and staleness filtering.

---

## Retention

| Option | Description | Selected |
|--------|-------------|----------|
| 100k rows / 30 days | Whichever comes first; env-overridable. | ✓ |
| 500k rows / 90 days | Larger history, larger DB. | |
| 1M rows / 180 days | Heavy but feasible. | |
| No default (config required) | Operator must set caps. | |

**User's choice:** 100k rows / 30 days
**Notes:** Bounded disk, suitable for local research/demo.

| Option | Description | Selected |
|--------|-------------|----------|
| Unlabeled first | Delete oldest unlabeled, then labeled. | ✓ |
| Oldest overall | Strict age order regardless of labels. | |
| Never prune labeled | Cap applies only to unlabeled data. | |
| Demo, then unlabeled, then labeled | Keep useful real data longest. | |

**User's choice:** Unlabeled first
**Notes:** Confirmed training data preserved longest.

| Option | Description | Selected |
|--------|-------------|----------|
| Hard delete | Delete pruned rows; CSV export is the durable artifact. | ✓ |
| Archive then delete | Write to compressed archive first. | |
| Stop capture when full | Never delete; capture stalls. | |

**User's choice:** Hard delete
**Notes:** Capture DB is a rolling buffer.

| Option | Description | Selected |
|--------|-------------|----------|
| Opportunistic on write | Cheap prune every N inserts, failure-isolated. | ✓ |
| Background task | Periodic background prune. | |
| Startup + nightly | Prune at startup and nightly. | |

**User's choice:** Opportunistic on write
**Notes:** No background thread lifecycle.

---

## Sensitive fields

| Option | Description | Selected |
|--------|-------------|----------|
| Raw locally, omit from CSV | Keep IPs in DB for triage; exclude from training export. | ✓ |
| Raw everywhere | Include IPs in the CSV too. | |
| Hashed only | Store salted hashes. | |
| Omit entirely | Drop IPs from the store. | |

**User's choice:** Raw locally, omit from CSV
**Notes:** IPs are not model features; keeps shared datasets safer.

| Option | Description | Selected |
|--------|-------------|----------|
| Structured fields only | No raw request payload retained. | ✓ |
| Store raw payload too | Keep original JSON per flow. | |
| Redacted raw payload | Keep a redacted original JSON. | |

**User's choice:** Structured fields only
**Notes:** Avoids retaining payload-borne sensitive data.

---

## Failure visibility

| Option | Description | Selected |
|--------|-------------|----------|
| Log + /health counter | Log errors, count failures, expose capture health in /health. | ✓ |
| Log only | No health surface. | |
| Degrade /health status | Mark service degraded on repeated failures. | |

**User's choice:** Log + /health counter
**Notes:** Additive; must not confuse capture health with detection health.

---

## Re-score semantics

| Option | Description | Selected |
|--------|-------------|----------|
| Last-write upsert | One row per flow_id; update features/scores/model; most-restrictive source wins; label preserved. | ✓ |
| First write wins | Keep the first capture, ignore re-scores. | |
| Version by model | One row per (flow_id, model_id). | |

**User's choice:** Last-write upsert
**Notes:** Meets CAP-01 dedup and preserves labels.

---

## the agent's Discretion

- Env var names, SQLite pragmas/DDL, hook placement, prune interval, `/health` shape, stream-path handling, connection strategy.

## Deferred Ideas

- Labeling API (Phase 15), CSV export (Phase 16), dashboard UI (Phase 17), training proof (Phase 18).
- Archiving pruned rows — rejected (hard delete).
- Raw payload retention — rejected (structured fields only).
- IP hashing — not needed (raw local, omitted from CSV).
