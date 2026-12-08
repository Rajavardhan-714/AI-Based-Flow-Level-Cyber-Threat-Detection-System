---
phase: 14
review: 14-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "`CAPTURE_DEMO_FLOW_PREFIXES` is parsed but never applied"
  - id: IN-01
    severity: info
    disposition: open
    title: "`_last_prune_at` is write-only dead state"
  - id: IN-02
    severity: info
    disposition: open
    title: "`record_batch` reports input rows, not distinct rows upserted"
open: 2
total: 3
recorded: 2026-12-08T08:40:00Z
---

# Phase 14: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | fixed | 14-REVIEW-FIX.md |
| IN-01 | info | open | - |
| IN-02 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently.
