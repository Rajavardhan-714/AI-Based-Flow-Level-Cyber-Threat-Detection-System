/**
 * check_fixture_integrity.mjs
 *
 * Verifies that frontend/src/dev/fixtures/sample_flows.json matches its recorded
 * provenance and conforms to the canonical 77-feature schema.
 * Pure Node.js — zero external or Python dependencies.
 *
 * Checks performed:
 *   1. Fixture SHA-256 equals provenance.fixture_sha256.
 *   2. Exactly 20 rows present.
 *   3. Every row has the 9 required top-level keys.
 *   4. Every row's features dictionary contains exactly the 77 canonical CIC-IDS2017
 *      features in the authoritative order from src/streaming/feature_normalizer.py.
 *   5. All 77 feature values are finite numbers.
 *   6. Class distribution in provenance matches expected bounds: 12 Safe, 2-3 Suspicious, 5-6 Threat.
 *   7. Model drift check: if saved_models/ artifacts exist, assert their SHA-256s match
 *      provenance.model_sha256. If absent, logs that the check was skipped and continues.
 *
 * Exit 0 — all checks passed.
 * Exit 1 — any structural violation or hash mismatch (never exits 0 on failure).
 */

import { createHash } from 'node:crypto';
import { readFileSync, existsSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));

const FRONTEND_ROOT = resolve(__dirname, '..');
const REPO_ROOT = resolve(FRONTEND_ROOT, '..');
const COMMITTED_FIXTURE = resolve(FRONTEND_ROOT, 'src', 'dev', 'fixtures', 'sample_flows.json');
const PROVENANCE_FILE = resolve(FRONTEND_ROOT, 'src', 'dev', 'fixtures', 'sample_flows_provenance.json');
const MODELS_DIR = resolve(REPO_ROOT, 'saved_models');

/**
 * Authoritative 77 CIC-IDS2017 features in canonical order
 * Cross-checked against src/streaming/feature_normalizer.py line 29 and
 * src/features/feature_aligner.py lines 26-104.
 */
export const CANONICAL_77_FEATURES = [
  'Destination Port',
  'Flow Duration',
  'Total Fwd Packets',
  'Total Backward Packets',
  'Fwd Packets Length Total',
  'Bwd Packets Length Total',
  'Fwd Packet Length Max',
  'Fwd Packet Length Min',
  'Fwd Packet Length Mean',
  'Fwd Packet Length Std',
  'Bwd Packet Length Max',
  'Bwd Packet Length Min',
  'Bwd Packet Length Mean',
  'Bwd Packet Length Std',
  'Flow Bytes/s',
  'Flow Packets/s',
  'Flow IAT Mean',
  'Flow IAT Std',
  'Flow IAT Max',
  'Flow IAT Min',
  'Fwd IAT Total',
  'Fwd IAT Mean',
  'Fwd IAT Std',
  'Fwd IAT Max',
  'Fwd IAT Min',
  'Bwd IAT Total',
  'Bwd IAT Mean',
  'Bwd IAT Std',
  'Bwd IAT Max',
  'Bwd IAT Min',
  'Fwd PSH Flags',
  'Bwd PSH Flags',
  'Fwd URG Flags',
  'Bwd URG Flags',
  'Fwd Header Length',
  'Bwd Header Length',
  'Fwd Packets/s',
  'Bwd Packets/s',
  'Min Packet Length',
  'Max Packet Length',
  'Packet Length Mean',
  'Packet Length Std',
  'Packet Length Variance',
  'FIN Flag Count',
  'SYN Flag Count',
  'RST Flag Count',
  'PSH Flag Count',
  'ACK Flag Count',
  'URG Flag Count',
  'CWE Flag Count',
  'ECE Flag Count',
  'Down/Up Ratio',
  'Average Packet Size',
  'Avg Fwd Segment Size',
  'Avg Bwd Segment Size',
  'Fwd Avg Bytes/Bulk',
  'Fwd Avg Packets/Bulk',
  'Fwd Avg Bulk Rate',
  'Bwd Avg Bytes/Bulk',
  'Bwd Avg Packets/Bulk',
  'Bwd Avg Bulk Rate',
  'Subflow Fwd Packets',
  'Subflow Fwd Bytes',
  'Subflow Bwd Packets',
  'Subflow Bwd Bytes',
  'Init_Win_bytes_forward',
  'Init_Win_bytes_backward',
  'act_data_pkt_fwd',
  'min_seg_size_forward',
  'Active Mean',
  'Active Std',
  'Active Max',
  'Active Min',
  'Idle Mean',
  'Idle Std',
  'Idle Max',
  'Idle Min',
];

export const REQUIRED_ROW_KEYS = [
  'flow_id',
  'src_ip',
  'dst_ip',
  'src_port',
  'dst_port',
  'protocol',
  'timestamp',
  'duration',
  'features',
];

function sha256Buffer(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

function sha256File(path) {
  return sha256Buffer(readFileSync(path));
}

function fail(msg) {
  console.error(`[check_fixture_integrity] FAIL: ${msg}`);
  process.exit(1);
}

function main() {
  // 1. Verify existence of fixture and provenance files
  if (!existsSync(COMMITTED_FIXTURE)) {
    fail(`committed fixture not found: ${COMMITTED_FIXTURE}`);
  }
  if (!existsSync(PROVENANCE_FILE)) {
    fail(`provenance file not found: ${PROVENANCE_FILE}`);
  }

  // 2. Load and verify fixture SHA-256 against provenance
  const fixtureBytes = readFileSync(COMMITTED_FIXTURE);
  const actualFixtureHash = sha256Buffer(fixtureBytes);

  let provenance;
  try {
    provenance = JSON.parse(readFileSync(PROVENANCE_FILE, 'utf-8'));
  } catch (err) {
    fail(`failed to parse provenance JSON: ${err.message}`);
  }

  if (actualFixtureHash !== provenance.fixture_sha256) {
    fail(
      `Fixture SHA-256 mismatch!\n` +
      `  Computed:   ${actualFixtureHash}\n` +
      `  Provenance: ${provenance.fixture_sha256}\n` +
      `Re-run scripts/extract_sample_flows.py to regenerate.`
    );
  }

  // 3. Parse fixture JSON and validate row structure
  let rows;
  try {
    rows = JSON.parse(fixtureBytes.toString('utf-8'));
  } catch (err) {
    fail(`failed to parse fixture JSON: ${err.message}`);
  }

  if (!Array.isArray(rows) || rows.length !== 20) {
    fail(`expected array of exactly 20 flows, got ${Array.isArray(rows) ? rows.length : typeof rows}`);
  }

  // 4. Validate schema for every row
  for (let i = 0; i < rows.length; i++) {
    const row = rows[i];
    if (typeof row !== 'object' || row === null) {
      fail(`row ${i} is not a valid object`);
    }

    // Verify 9 required keys
    for (const key of REQUIRED_ROW_KEYS) {
      if (!(key in row)) {
        fail(`row ${i} (${row.flow_id || 'unknown'}) missing required key: '${key}'`);
      }
    }

    // Verify scalar types
    if (typeof row.flow_id !== 'string' || !row.flow_id.trim()) {
      fail(`row ${i} has invalid flow_id: ${JSON.stringify(row.flow_id)}`);
    }
    if (typeof row.src_ip !== 'string' || !row.src_ip.trim()) {
      fail(`row ${i} has invalid src_ip: ${JSON.stringify(row.src_ip)}`);
    }
    if (typeof row.dst_ip !== 'string' || !row.dst_ip.trim()) {
      fail(`row ${i} has invalid dst_ip: ${JSON.stringify(row.dst_ip)}`);
    }
    if (!Number.isFinite(row.src_port) || row.src_port < 0 || row.src_port > 65535) {
      fail(`row ${i} has invalid src_port: ${row.src_port}`);
    }
    if (!Number.isFinite(row.dst_port) || row.dst_port < 0 || row.dst_port > 65535) {
      fail(`row ${i} has invalid dst_port: ${row.dst_port}`);
    }
    if (!Number.isFinite(row.protocol) || row.protocol < 0 || row.protocol > 255) {
      fail(`row ${i} has invalid protocol: ${row.protocol}`);
    }
    if (!Number.isFinite(row.timestamp)) {
      fail(`row ${i} has non-finite timestamp: ${row.timestamp}`);
    }
    if (!Number.isFinite(row.duration) || row.duration < 0) {
      fail(`row ${i} has invalid duration: ${row.duration}`);
    }

    // Verify features dictionary
    const feats = row.features;
    if (typeof feats !== 'object' || feats === null || Array.isArray(feats)) {
      fail(`row ${i} features is not a valid object`);
    }

    const featKeys = Object.keys(feats);
    if (featKeys.length !== 77) {
      fail(`row ${i} features count mismatch: expected 77, got ${featKeys.length}`);
    }

    // Verify feature names and canonical ordering
    for (let f = 0; f < 77; f++) {
      const expectedFeatName = CANONICAL_77_FEATURES[f];
      const actualFeatName = featKeys[f];
      if (actualFeatName !== expectedFeatName) {
        fail(
          `row ${i} feature order mismatch at index ${f}:\n` +
          `  Expected: '${expectedFeatName}'\n` +
          `  Actual:   '${actualFeatName}'`
        );
      }
      const val = feats[expectedFeatName];
      if (!Number.isFinite(val)) {
        fail(`row ${i} feature '${expectedFeatName}' has non-finite value: ${val}`);
      }
    }
  }

  // 5. Verify class distribution in provenance
  const dist = provenance.class_distribution || {};
  const safeCount = Number(dist.Safe || 0);
  const suspCount = Number(dist.Suspicious || 0);
  const threatCount = Number(dist.Threat || 0);

  if (safeCount !== 12 || (suspCount < 2 || suspCount > 3) || (threatCount < 5 || threatCount > 6)) {
    fail(
      `class distribution outside acceptable bounds (expected 12 Safe, 2-3 Suspicious, 5-6 Threat):\n` +
      `  Safe: ${safeCount}, Suspicious: ${suspCount}, Threat: ${threatCount}`
    );
  }

  // 6. Score drift check: check saved_models if present
  const modelFiles = [
    'xgb_adversarial_model.joblib',
    'ueba_model.joblib',
    'robust_fusion_model.pkl',
  ];

  const modelsExist = modelFiles.every((name) => existsSync(resolve(MODELS_DIR, name)));

  if (modelsExist) {
    const recordedHashes = provenance.model_sha256 || {};
    for (const name of modelFiles) {
      const actualModelHash = sha256File(resolve(MODELS_DIR, name));
      const expectedHash = recordedHashes[name];
      if (actualModelHash !== expectedHash) {
        fail(
          `fixture scores may be stale; re-run scripts/extract_sample_flows.py\n` +
          `  Model ${name} hash mismatch:\n` +
          `    Current:  ${actualModelHash}\n` +
          `    Recorded: ${expectedHash}`
        );
      }
    }
    console.log('[check_fixture_integrity] model hashes verified against saved_models (no score drift).');
  } else {
    console.log('[check_fixture_integrity] score drift check NOT RUN (model files absent)');
  }

  console.log(
    `[check_fixture_integrity] PASS: 20 rows verified against canonical 77-feature schema, ` +
    `SHA-256 matches provenance, class distribution verified (${safeCount} Safe, ${suspCount} Suspicious, ${threatCount} Threat).`
  );
  process.exit(0);
}

// Only run main if executed directly via CLI
if (process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url))) {
  main();
}
