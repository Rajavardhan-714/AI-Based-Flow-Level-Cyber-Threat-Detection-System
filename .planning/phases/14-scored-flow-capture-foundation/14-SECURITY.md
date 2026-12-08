---
phase: "14"
slug: "scored-flow-capture-foundation"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-08"
---

# Phase 14 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| client flow payload -> capture store | `flow_id`, `src_ip`, `dst_ip`, `source` are untrusted client strings that reach SQL and durable storage | identifiers, IP addresses, declared provenance |
| scoring pipeline -> capture store | the 77-value matrix crosses from inference into persistence; a mismatch silently changes the training vector | model inputs, model scores |
| test process -> repository filesystem | an unisolated default DB path would let tests write into the shipped `data/capture/` tree | local filesystem state |
| client HTTP request -> /predict | query params, headers, and body fields (`source`, `flow_id`, IPs) are attacker-controlled | request payloads |
| /predict scoring path -> capture write | an unbounded sync write here would degrade availability for every concurrent request | latency budget |
| capture store -> /health | operational counters are rendered to an unauthenticated probe endpoint | counters and timestamps |
| process -> model artifacts | provenance claims are only trustworthy if they come from the bytes actually loaded | model metadata |
| WebSocket client -> /stream frame envelope | frame-level `source` and per-record fields can be forged to escalate trust | frame envelopes |
| WebSocket connection -> frame loop | connection state (query source) must dominate later frames | connection provenance |
| capture write -> frame emission | a slow or broken store must not delay or alter what the client receives | response frames |
| host disk -> capture store | unbounded growth is a local denial-of-service against the machine running detection | disk capacity |
| prune transaction -> insert transaction | a shared transaction would let a prune failure destroy the row a request just scored | committed rows |
| retention policy -> labeled data | aggressive pruning can silently destroy confirmed operator labels | operator labels |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-14-01 | Tampering | `classify_source` / `flows.source` | high | mitigate | Rank-max fail-closed classifier (`source.py`); server baseline ceiling; auto-downgrade of RFC 5737 IPs, fixture prefixes, and unknown declarations; DB `CHECK (is_training_eligible = (source = 'live'))` and `CHECK (source_rank = (CASE source ...))` | closed |
| T-14-02 | Tampering | `CaptureStore` SQL statements | high | mitigate | Every value bound with `?`; table/column names are module literals; only integer-formatted `PRAGMA busy_timeout` uses interpolation from a validated config float | closed |
| T-14-03 | Information Disclosure | `GET /health` capture block | medium | mitigate | Exposes only `enabled`, `last_write_at`, `failure_count`, `row_count` (`routes.py:99-117`); never exception text, paths, or row contents | closed |
| T-14-04 | Denial of Service | `build_capture_records` / `flows` row size | high | mitigate | `flow_id` truncated to 256, IPs to 64 with a warning (`records.py:25-26`, `_truncate`); vectors not exactly 77 features are dropped; retention caps in Plan 14-04 | closed |
| T-14-06 | Information Disclosure | raw IPs and scores at rest | low | accept | Single-operator local deployment; DB under gitignored `data/`; raw IPs needed for triage and excluded from the Phase 16 CSV (D-09) | closed |
| T-14-07 | Denial of Service | `/predict` capture hook | high | mitigate | Awaited best-effort write via `anyio.to_thread.run_sync(store.record_batch_best_effort, rows)` outside the response success path; `busy_timeout` 2.0 s default | closed |
| T-14-08 | Tampering | `/stream` source envelope | high | mitigate | Envelope-only keys stripped before schema validation (`routes.py:338`); connection source computed once at accept and used as the classifier baseline so frame declarations only increase restrictiveness | closed |
| T-14-09 | Tampering | stream capture error path | medium | mitigate | Capture runs in its own try/except before format branches (`routes.py:420-422`); sanitized inference error frame unchanged, no exception text emitted | closed |
| T-14-10 | Denial of Service | `CaptureStore._prune` / disk growth | high | mitigate | `CAPTURE_MAX_ROWS` / `CAPTURE_MAX_AGE_DAYS` enforced on each interval and at startup; `PRUNE_DELETE_LIMIT = 5000`; `busy_timeout`; defaults 100,000 rows / 30 days | closed |
| T-14-11 | Tampering / Data loss | unlabeled-first deletion ordering | medium | mitigate | Row cap deletes oldest unlabeled before any labeled row (`_UNLABELED_PRUNE_SQL`); age expiry is the only path that removes labeled rows and is the literal CAP-04 bound; no archive created | closed |
| T-14-SC | Tampering | dependency installs | high | mitigate | No package installs in this phase: only stdlib `sqlite3`, `json`, `ipaddress`, `hashlib`, `threading`, `datetime`, `csv` plus existing FastAPI/Pydantic/AnyIO/pandas/numpy; `requirements*.txt` unchanged across the phase diff | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-14-01 | T-14-06 | Single-operator local deployment; the capture DB lives under gitignored `data/`, raw IPs are required for triage, and the Phase 16 CSV explicitly excludes raw IPs (D-09). | operator (config `security_block_on: high`; low severity) | 2026-12-08 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-08 | 11 | 11 | 0 | GSD security auditor (inline, ASVS L1 grep-depth) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-08
