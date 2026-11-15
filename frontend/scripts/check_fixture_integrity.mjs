/**
 * check_fixture_integrity.mjs
 *
 * Verifies that frontend/src/dev/fixtures/sample_flows.json is byte-identical
 * to the output of scripts/generate_sample_flows.py run with its committed seed.
 *
 * Python resolution order (no hard-coded personal paths):
 *   1. process.env.PYTHON
 *   2. python3
 *   3. python
 *   4. py -3
 *
 * Exit 0 — fixture matches generator output.
 * Exit 1 — mismatch, Python not found, or any other error (never exits 0 silently).
 *
 * Usage:
 *   node scripts/check_fixture_integrity.mjs
 *   PYTHON=/path/to/python node scripts/check_fixture_integrity.mjs
 */

import { execFileSync, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync, unlinkSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));

// Paths relative to this script's location (frontend/scripts/)
const FRONTEND_ROOT = resolve(__dirname, '..');
const REPO_ROOT = resolve(FRONTEND_ROOT, '..');
const COMMITTED_FIXTURE = resolve(FRONTEND_ROOT, 'src', 'dev', 'fixtures', 'sample_flows.json');
const GENERATOR_SCRIPT = resolve(REPO_ROOT, 'scripts', 'generate_sample_flows.py');

// ---------------------------------------------------------------------------
// Step 1 — resolve Python interpreter
// ---------------------------------------------------------------------------
function findPython() {
  const candidates = [
    process.env.PYTHON,
    'python3',
    'python',
    null, // sentinel for `py -3`
  ].filter(Boolean);

  for (const cmd of candidates) {
    const result = spawnSync(cmd, ['--version'], { encoding: 'utf8' });
    if (result.status === 0) {
      return { cmd, args: [] };
    }
  }

  // Try `py -3` as final fallback (Windows py launcher)
  const pyResult = spawnSync('py', ['-3', '--version'], { encoding: 'utf8' });
  if (pyResult.status === 0) {
    return { cmd: 'py', args: ['-3'] };
  }

  return null;
}

// ---------------------------------------------------------------------------
// Step 2 — SHA-256 helper
// ---------------------------------------------------------------------------
function sha256File(filePath) {
  const content = readFileSync(filePath);
  return createHash('sha256').update(content).digest('hex');
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------
function main() {
  // Guard: committed fixture must exist
  if (!existsSync(COMMITTED_FIXTURE)) {
    console.error(
      `[check_fixture_integrity] FAIL: committed fixture not found:\n  ${COMMITTED_FIXTURE}`
    );
    process.exit(1);
  }

  // Guard: generator script must exist
  if (!existsSync(GENERATOR_SCRIPT)) {
    console.error(
      `[check_fixture_integrity] FAIL: generator script not found:\n  ${GENERATOR_SCRIPT}`
    );
    process.exit(1);
  }

  // Resolve Python
  const python = findPython();
  if (!python) {
    console.error(
      '[check_fixture_integrity] FAIL: no Python interpreter found.\n' +
      'Set the PYTHON environment variable to the interpreter path, or ensure\n' +
      'python3 / python / py -3 is available on PATH.\n' +
      'Example: PYTHON=.venv/Scripts/python node scripts/check_fixture_integrity.mjs'
    );
    process.exit(1);
  }
  console.log(`[check_fixture_integrity] Using Python: ${python.cmd} ${python.args.join(' ')}`);

  // Generate to a temp file
  const tmpPath = join(tmpdir(), `sentinel_fixture_check_${Date.now()}.json`);
  try {
    execFileSync(
      python.cmd,
      [...python.args, GENERATOR_SCRIPT, tmpPath],
      { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }
    );
  } catch (err) {
    console.error(
      `[check_fixture_integrity] FAIL: generator script exited with an error.\n${err.stderr || err.message}`
    );
    if (existsSync(tmpPath)) unlinkSync(tmpPath);
    process.exit(1);
  }

  // Compare hashes
  const committedHash = sha256File(COMMITTED_FIXTURE);
  const generatedHash = sha256File(tmpPath);
  unlinkSync(tmpPath);

  if (committedHash === generatedHash) {
    console.log(
      `[check_fixture_integrity] PASS: fixture is byte-identical to generator output.\n  SHA-256: ${committedHash}`
    );
    process.exit(0);
  } else {
    console.error(
      '[check_fixture_integrity] FAIL: fixture does not match generator output.\n' +
      `  Committed:  ${committedHash}\n` +
      `  Generated:  ${generatedHash}\n\n` +
      'Re-run the generator to update the fixture:\n' +
      '  python scripts/generate_sample_flows.py\n' +
      'Then commit the updated frontend/src/dev/fixtures/sample_flows.json.'
    );
    process.exit(1);
  }
}

main();

