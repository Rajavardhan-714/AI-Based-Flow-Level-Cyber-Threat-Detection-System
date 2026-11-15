/**
 * check_build_assets.mjs
 *
 * Post-build guard: verifies that the production bundle (frontend/dist/)
 * contains NO reference to the sample fixture or TEST-NET-2 addresses.
 *
 * Rules checked:
 *   1. The string "sample_flows.json" must not appear in any file under dist/
 *   2. The prefix "198.51.100." (TEST-NET-2, RFC 5737) must not appear in any
 *      file under dist/
 *
 * Exit 0 — no fixture data leaked into production assets.
 * Exit 1 — leak detected, or dist/ does not exist (run `npm run build` first).
 *
 * Usage:
 *   npm run build
 *   node scripts/check_build_assets.mjs
 */

import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve, dirname, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = resolve(__dirname, '..');
const DIST_DIR = resolve(FRONTEND_ROOT, 'dist');

// Patterns that must NOT appear in any production asset.
const FORBIDDEN_PATTERNS = [
  { label: 'fixture filename', pattern: 'sample_flows.json' },
  { label: 'TEST-NET-2 prefix (RFC 5737)',  pattern: '198.51.100.' },
];

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/** Recursively collect all files under a directory. */
function collectFiles(dir, files = []) {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      collectFiles(full, files);
    } else {
      files.push(full);
    }
  }
  return files;
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------
function main() {
  if (!existsSync(DIST_DIR)) {
    console.error(
      `[check_build_assets] FAIL: dist/ directory not found at:\n  ${DIST_DIR}\n` +
      'Run "npm run build" before this check.'
    );
    process.exit(1);
  }

  const allFiles = collectFiles(DIST_DIR);
  if (allFiles.length === 0) {
    console.error(
      `[check_build_assets] FAIL: dist/ exists but is empty. Run "npm run build" first.`
    );
    process.exit(1);
  }

  const findings = [];

  for (const file of allFiles) {
    let content;
    try {
      content = readFileSync(file, 'utf8');
    } catch {
      // Binary files (images, wasm, etc.) — skip gracefully
      continue;
    }

    for (const { label, pattern } of FORBIDDEN_PATTERNS) {
      if (content.includes(pattern)) {
        findings.push({
          file: relative(FRONTEND_ROOT, file),
          label,
          pattern,
        });
      }
    }
  }

  if (findings.length === 0) {
    console.log(
      `[check_build_assets] PASS: no fixture data leaked into ${allFiles.length} production asset(s).`
    );
    process.exit(0);
  }

  console.error('[check_build_assets] FAIL: fixture data found in production build:');
  for (const { file, label, pattern } of findings) {
    console.error(`  ${file} — contains ${label} ("${pattern}")`);
  }
  console.error('\nFix: ensure sample_flows.json is imported only under a dev-only code path');
  console.error('and that the vite config excludes it from the production bundle.');
  process.exit(1);
}

main();

