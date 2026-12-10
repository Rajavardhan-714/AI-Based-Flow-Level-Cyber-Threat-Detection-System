# Phase 23 Research: Bidirectional Alert Correlation

**Phase:** 23 — Bidirectional Alert Correlation (milestone v1.6)
**Requirements:** CORR-01
**Researched:** 2026-12-08

---

## Findings

1. **Current Limitation (`frontend/src/services/alertCorrelation.ts:64-66`):** `correlateFlows` matches only `a.status === 'Ongoing' && a.src_ip === flow.src_ip`. Responder flows (`server -> client`) split a single bidirectional incident into two alerts.
2. **Bidirectional Match Rule:** Match `a.status === 'Ongoing' && a.src_ip === flow.src_ip` first (preserving multi-destination grouping from a single `src_ip`), and fall back to `a.status === 'Ongoing' && a.src_ip === flow.dst_ip && a.destination_ips.includes(flow.src_ip)` for responder flows.
3. **Destination Tracking:** When a responder flow merges into an initiator alert, `flow.dst_ip === existing.src_ip` is the initiator, so `destination_ips` / `destination_count` need not be inflated with the initiator's own IP.
