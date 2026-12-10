# Sentinel AI — Frontend

React + Vite + TypeScript frontend for the Sentinel AI threat detection dashboard.

## Development

```bash
npm install
npm run dev        # start Vite dev server
```

## Available Scripts

| Script | Description |
|--------|-------------|
| `npm run dev` | Start Vite dev server (copies benchmark assets first) |
| `npm run build` | TypeScript compile + Vite production build |
| `npm run typecheck` | TypeScript type-check without emitting |
| `npm test` | Run Vitest unit tests |
| `npm run check:classes` | Audit Tailwind class usage |
| `npm run audit:contrast` | Colour contrast audit |
| `npm run check:fixture` | Verify sample_flows.json matches provenance & 77-feature schema |
| `npm run check:assets` | Verify no fixture data leaked into production build |

## Fixture Integrity Check (`check:fixture`)

`npm run check:fixture` runs a pure Node.js verification script (`frontend/scripts/check_fixture_integrity.mjs`)
that validates:
1. `sample_flows.json` SHA-256 matches `sample_flows_provenance.json` exactly.
2. All 20 rows contain the 9 required keys and conform to the canonical 77-feature schema in authoritative order.
3. Class distribution matches expected bounds (12 Safe, 2-3 Suspicious, 5-6 Threat).
4. Model drift check: verifies current `saved_models/` hashes match provenance (or skips if absent).

The check is **pure Node.js** — zero external or Python dependencies required.

**To re-extract the fixture from test dataset parquet vectors:**

```bash
python scripts/extract_sample_flows.py
# Updates frontend/src/dev/fixtures/sample_flows.json and sample_flows_provenance.json
```

> [!NOTE]
> The fixture uses TEST-NET-2 addresses (198.51.100.0/24, RFC 5737) and is
> excluded from the production build. Run `npm run check:assets` after
> `npm run build` to confirm no fixture data is bundled.

## Mutation checks

To guarantee that tests catch real regressions and fail closed, mutation checks are executed against key safety invariants.

### Strict Baseline Protocol

A restored file equal to its ad-hoc backup proves nothing if the backup was taken from a stale or already mutated state. Therefore, mutation checks must follow this protocol:

1. **Establish a Trusted Baseline:** Run the full test suite, typecheck, and build. Only when everything is 100% green, compute SHA-256 hashes of all project files into a baseline manifest stored outside the repository.
2. **Pre-Mutation Copy:** Take a temporary backup of the target file immediately before mutating.
3. **Mutate:** Introduce the specific regression (e.g., bypass a guard, drop an error check).
4. **Demonstrate Test Failure:** Run the targeted test to prove it goes red and catches the regression.
5. **Restore & Baseline Verification:** Restore the file from backup and verify that its SHA-256 matches the **trusted baseline manifest entry** (not just the ad-hoc backup).
6. **Full Suite Re-run:** Run the **entire** test suite (`npm test -- --run`) after every restore, not just the single test file, to confirm zero unintended side effects or cross-suite regressions.
7. **Post-Audit Comparison:** Compare all project files against the baseline manifest at the end of the run to verify that no files drifted.

## Resolved Limitations (Milestone v1.6)

All four limitations previously tracked for Milestone v1.6 are now resolved:

1. **Live WebSocket `/stream` push telemetry (Phase 24):** `src/service/stream_broadcaster.py` and `WebSocket /stream?mode=push` emit periodic heartbeats, `correlation_id` values, and autonomous scored-flow pushes; `frontend/src/services/streamClient.ts` and `TelemetryContext` consume the live push feed with exponential reconnect/backoff and clean fallback to health polling.
2. **Bidirectional endpoint-pair alert correlation (Phase 23):** `frontend/src/services/alertCorrelation.ts` normalizes bidirectional endpoint pairs (`canonicalFlowPair`) so responder flows merge into the same correlated incident rather than splitting into two alerts.
3. **Authenticated operator triage & `operator_id` auditing (Phase 25):** `src/service/auth.py` enforces constant-time token verification (`X-Operator-Token` / Bearer) when `OPERATOR_API_TOKENS` or `OPERATOR_API_TOKEN` is configured, and `labels.operator_id` records the acting operator on `POST /capture/labels`, `GET /capture/stats`, and `GET /capture/export.csv`.
4. **Live collector & containment action endpoints (Phase 25):** `src/service/action_routes.py` provides `GET/POST /actions/collector`, `POST /actions/collector/test`, `POST /actions/collector/rotate-secret`, and `POST /actions/block-source`, wired into `Connect` and `AlertDetail` when connected outside Demo Mode (while preserving Demo Mode notices and disconnected gating).

