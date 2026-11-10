#!/usr/bin/env node
/**
 * copy_benchmarks.mjs
 *
 * Copies the 5 approved benchmark JSON files from reports/benchmarks/ into
 * frontend/public/data/ and verifies byte-for-byte equality (SHA-256) for each.
 *
 * Run from: frontend/ (or root with node frontend/scripts/copy_benchmarks.mjs)
 * Exit 0 = success. Exit 1 = any missing file, byte mismatch, or unexpected file.
 */

import { createHash } from 'node:crypto';
import { readFileSync, copyFileSync, mkdirSync, existsSync, readdirSync } from 'node:fs';
import { resolve, dirname, basename, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = resolve(__dirname, '..');
const REPO_ROOT = resolve(FRONTEND_ROOT, '..');
const SRC_DIR = join(REPO_ROOT, 'reports', 'benchmarks');
const DEST_DIR = join(FRONTEND_ROOT, 'public', 'data');

/** Approved whitelist — exactly 5 files, no more, no less. */
const APPROVED = [
  'evasion_hardening_benchmark.json',
  'streaming_latency_benchmark.json',
  'cross_dataset_generalization_matrix.json',
  'aligned_zeroshot_benchmark.json',
  'threshold_calibration.json',
];

function sha256(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

function fail(msg) {
  console.error(`\n[copy:benchmarks] FAIL — ${msg}\n`);
  process.exit(1);
}

// Ensure destination directory exists
mkdirSync(DEST_DIR, { recursive: true });

// 1. Verify no unauthorized files exist in public/data/
const existing = readdirSync(DEST_DIR).filter((f) => f !== '.gitkeep');
const unauthorized = existing.filter((f) => !APPROVED.includes(f));
if (unauthorized.length > 0) {
  fail(`Unauthorized file(s) found in public/data/: ${unauthorized.join(', ')}\nRemove them and re-run.`);
}

// 2. Copy and verify each approved file
let allOk = true;
const rows = [];

for (const filename of APPROVED) {
  const srcPath = join(SRC_DIR, filename);
  const destPath = join(DEST_DIR, filename);

  if (!existsSync(srcPath)) {
    fail(`Source file not found: ${srcPath}`);
  }

  copyFileSync(srcPath, destPath);

  const srcBuf = readFileSync(srcPath);
  const destBuf = readFileSync(destPath);

  const srcHash = sha256(srcBuf);
  const destHash = sha256(destBuf);
  const byteMatch = Buffer.compare(srcBuf, destBuf) === 0;

  const ok = srcHash === destHash && byteMatch;
  if (!ok) {
    allOk = false;
    rows.push({ filename, status: 'FAIL', srcHash, destHash, byteMatch });
  } else {
    rows.push({ filename, status: 'OK', hash: srcHash.slice(0, 16) + '...' });
  }
}

// 3. Report
console.log('\n[copy:benchmarks] Benchmark packaging results:');
console.log('─'.repeat(72));
for (const row of rows) {
  if (row.status === 'OK') {
    console.log(`  ✓  ${row.filename.padEnd(50)} sha256: ${row.hash}`);
  } else {
    console.log(`  ✗  ${row.filename.padEnd(50)} BYTE MISMATCH`);
    console.log(`       src:  ${row.srcHash}`);
    console.log(`       dest: ${row.destHash}`);
  }
}
console.log('─'.repeat(72));

if (!allOk) {
  fail('One or more files failed byte-for-byte verification.');
}

console.log(`[copy:benchmarks] All ${APPROVED.length} files verified OK.\n`);

