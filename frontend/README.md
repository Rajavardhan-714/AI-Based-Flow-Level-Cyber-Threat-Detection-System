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
| `npm run check:fixture` | Verify sample_flows.json matches generator (see below) |
| `npm run check:assets` | Verify no fixture data leaked into production build |

## Fixture Integrity Check (`check:fixture`)

`npm run check:fixture` regenerates `frontend/src/dev/fixtures/sample_flows.json`
to a temp file using `scripts/generate_sample_flows.py` and compares SHA-256 hashes
against the committed copy. If they differ, the check fails and prints the expected
regeneration command.

The script is **stdlib-only** — it runs on any Python ≥ 3.8 without installing
packages. The check resolves the Python interpreter in this order:

1. `$PYTHON` environment variable (if set)
2. `python3`
3. `python`
4. `py -3` (Windows py launcher)

If none of these work, the check exits 1 with a clear message.

**To specify a custom interpreter:**

```bash
# Unix
PYTHON=/path/to/python npm run check:fixture

# Windows PowerShell
$env:PYTHON = ".\.venv\Scripts\python.exe"; npm run check:fixture
```

**To regenerate the fixture after editing the generator:**

```bash
python scripts/generate_sample_flows.py
# Then commit frontend/src/dev/fixtures/sample_flows.json
```

> [!NOTE]
> The fixture uses TEST-NET-2 addresses (198.51.100.0/24, RFC 5737) and is
> excluded from the production build. Run `npm run check:assets` after
> `npm run build` to confirm no fixture data is bundled.

