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

