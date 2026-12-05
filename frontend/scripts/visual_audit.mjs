#!/usr/bin/env node
/**
 * visual_audit.mjs — zero-dependency visual regression pixel diff.
 *
 * Compares the built app's captured screenshots (1440px desktop / 375px mobile)
 * against the reference Stitch `screen.png` files in design/stitch/.
 *
 * It does NOT claim a pixel-perfect match. It normalises both images to a common
 * width, measures the difference, writes heatmaps, and emits a JSON report plus a
 * Markdown summary. Named differences belong in design/VISUAL-AUDIT.md.
 *
 * Usage:
 *   node scripts/visual_audit.mjs            # analyse + write report data
 *   node scripts/visual_audit.mjs --check    # fail if a capture is missing/blank
 */

import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { join, resolve, dirname, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  decodePNG,
  encodePNG,
  resizeBox,
  crop,
  contentBoundingBox,
  dominantColors,
} from './lib/png.mjs';

const __dirname = dirname(fileURLToPath(import.meta.url));
const FRONTEND = resolve(__dirname, '..');
const ROOT = resolve(FRONTEND, '..');
const OUT_DIR = join(ROOT, 'design', 'visual-audit');
const DIFF_DIR = join(OUT_DIR, 'diff');

const NORMAL_WIDTH = 480;
const DIFF_THRESHOLD = 24;

/**
 * Each entry maps one Stitch reference to the capture that should resemble it.
 * `kind: 'mobile'` tells the analyser that the reference is a phone mock inside a
 * larger canvas and that the capture should be cropped to its viewport width.
 */
const PAIRS = [
  {
    id: 'live-monitor-1440',
    label: 'Live Monitor — desktop',
    reference: 'design/stitch/live_monitor_mist_plum/screen.png',
    capture: 'design/visual-audit/captured/live-monitor-1440.png',
    kind: 'desktop',
    viewport: 1440,
  },
  {
    id: 'alerts-1440',
    label: 'Alerts inbox — desktop',
    reference: 'design/stitch/alerts_mist_plum/screen.png',
    capture: 'design/visual-audit/captured/alerts-1440.png',
    kind: 'desktop',
    viewport: 1440,
  },
  {
    id: 'alert-detail-1440',
    label: 'Alert detail — desktop',
    reference: 'design/stitch/alert_detail_mist_plum/screen.png',
    capture: 'design/visual-audit/captured/alert-detail-1440.png',
    kind: 'desktop',
    viewport: 1440,
  },
  {
    id: 'model-health-1440',
    label: 'Engine health — desktop',
    reference: 'design/stitch/model_health/screen.png',
    capture: 'design/visual-audit/captured/model-health-1440.png',
    kind: 'desktop',
    viewport: 1440,
  },
  {
    id: 'connect-1440',
    label: 'Connect & export — desktop',
    reference: 'design/stitch/connect_and_export/screen.png',
    capture: 'design/visual-audit/captured/connect-1440.png',
    kind: 'desktop',
    viewport: 1440,
  },
  {
    id: 'live-monitor-375',
    label: 'Live Monitor — mobile',
    reference: 'design/stitch/live_monitor_mobile_mist_plum/screen.png',
    capture: 'design/visual-audit/captured/live-monitor-375.png',
    kind: 'mobile',
    viewport: 375,
  },
  {
    id: 'alert-detail-375',
    label: 'Alert detail — mobile',
    reference: 'design/stitch/alert_detail_mobile_mist_plum/screen.png',
    capture: 'design/visual-audit/captured/alert-detail-375.png',
    kind: 'mobile',
    viewport: 375,
  },
];

function loadImage(path) {
  return decodePNG(readFileSync(path));
}

function regionName(col, row, cols, rows) {
  const vertical = ['top', 'middle', 'bottom'][Math.min(row, 2)];
  const horizontal = ['left', 'centre', 'right'][Math.min(col, 2)];
  return `${vertical}-${horizontal}`;
}

function compare(refImage, capImage) {
  const refH = Math.round((refImage.height * NORMAL_WIDTH) / refImage.width);
  const capH = Math.round((capImage.height * NORMAL_WIDTH) / capImage.width);
  const overlapH = Math.min(refH, capH);

  const ref = resizeBox(refImage, NORMAL_WIDTH, overlapH);
  const cap = resizeBox(capImage, NORMAL_WIDTH, overlapH);

  let sum = 0;
  let differing = 0;
  let pixels = 0;
  const grid = Array.from({ length: 9 }, () => ({ sum: 0, count: 0 }));

  for (let y = 0; y < overlapH; y += 1) {
    const row = Math.min(2, Math.floor((y / overlapH) * 3));
    for (let x = 0; x < NORMAL_WIDTH; x += 1) {
      const i = (y * NORMAL_WIDTH + x) * 4;
      const dr = Math.abs(ref.data[i] - cap.data[i]);
      const dg = Math.abs(ref.data[i + 1] - cap.data[i + 1]);
      const db = Math.abs(ref.data[i + 2] - cap.data[i + 2]);
      const delta = (dr + dg + db) / 3;
      sum += delta;
      if (Math.max(dr, dg, db) > DIFF_THRESHOLD) differing += 1;
      pixels += 1;
      const col = Math.min(2, Math.floor((x / NORMAL_WIDTH) * 3));
      const cell = grid[row * 3 + col];
      cell.sum += delta;
      cell.count += 1;
    }
  }

  let worst = { region: 'n/a', mean: 0 };
  for (let r = 0; r < 3; r += 1) {
    for (let c = 0; c < 3; c += 1) {
      const cell = grid[r * 3 + c];
      const mean = cell.count ? cell.sum / cell.count : 0;
      if (mean > worst.mean) worst = { region: regionName(c, r, 3, 3), mean };
    }
  }

  // Diff heatmap: differing pixels red, everything else capture luma.
  const diff = new Uint8Array(NORMAL_WIDTH * overlapH * 4);
  for (let y = 0; y < overlapH; y += 1) {
    for (let x = 0; x < NORMAL_WIDTH; x += 1) {
      const i = (y * NORMAL_WIDTH + x) * 4;
      const dr = Math.abs(ref.data[i] - cap.data[i]);
      const dg = Math.abs(ref.data[i + 1] - cap.data[i + 1]);
      const db = Math.abs(ref.data[i + 2] - cap.data[i + 2]);
      const o = i;
      if (Math.max(dr, dg, db) > DIFF_THRESHOLD) {
        diff[o] = 220;
        diff[o + 1] = 40;
        diff[o + 2] = 40;
        diff[o + 3] = 255;
      } else {
        const luma = Math.round(
          0.299 * cap.data[i] + 0.587 * cap.data[i + 1] + 0.114 * cap.data[i + 2]
        );
        diff[o] = luma;
        diff[o + 1] = luma;
        diff[o + 2] = luma;
        diff[o + 3] = 255;
      }
    }
  }

  return {
    normalized: { width: NORMAL_WIDTH, referenceHeight: refH, captureHeight: capH, overlapHeight: overlapH },
    metrics: {
      meanAbsDiff: Number((sum / pixels).toFixed(2)),
      pctDiffering: Number((differing / pixels).toFixed(4)),
      worstRegion: worst.region,
      worstRegionMean: Number(worst.mean.toFixed(2)),
      heightRatio: Number((capH / refH).toFixed(3)),
    },
    diff,
  };
}

function analysePair(pair) {
  const refPath = join(ROOT, pair.reference);
  const capPath = join(ROOT, pair.capture);

  if (!existsSync(refPath)) {
    return { ...pair, status: 'missing-reference', referencePath: pair.reference };
  }
  if (!existsSync(capPath)) {
    return { ...pair, status: 'missing-capture', capturePath: pair.capture };
  }

  const rawRef = loadImage(refPath);
  let rawCap = loadImage(capPath);

  // Stitch mobile exports place a phone mock inside a wide canvas.
  let ref = rawRef;
  let refBox = { x: 0, y: 0, width: rawRef.width, height: rawRef.height };
  if (pair.kind === 'mobile') {
    refBox = contentBoundingBox(rawRef);
    ref = crop(rawRef, refBox);
  }

  // Captures are wider than the app when the browser viewport exceeds the target.
  let cap = rawCap;
  if (rawCap.width > pair.viewport) {
    cap = crop(rawCap, { x: 0, y: 0, width: pair.viewport, height: rawCap.height });
  }

  const { normalized, metrics, diff } = compare(ref, cap);

  const diffName = `${pair.id}.png`;
  writeFileSync(join(DIFF_DIR, diffName), encodePNG(NORMAL_WIDTH, normalized.overlapHeight, diff));

  return {
    ...pair,
    status: 'compared',
    reference: {
      path: pair.reference,
      source: { width: rawRef.width, height: rawRef.height },
      analysed: { width: ref.width, height: ref.height },
      cropped: pair.kind === 'mobile',
      box: refBox,
    },
    capture: {
      path: pair.capture,
      source: { width: rawCap.width, height: rawCap.height },
      analysed: { width: cap.width, height: cap.height },
    },
    normalized,
    metrics,
    palette: {
      reference: dominantColors(ref),
      capture: dominantColors(cap),
    },
    diffImage: `design/visual-audit/diff/${diffName}`,
  };
}

function main() {
  const check = process.argv.includes('--check');
  mkdirSync(DIFF_DIR, { recursive: true });

  const results = PAIRS.map(analysePair);

  const missing = results.filter((r) => r.status !== 'compared');
  const compared = results.filter((r) => r.status === 'compared');

  const report = {
    generatedAt: new Date().toISOString(),
    method:
      'Both images resized to ' +
      NORMAL_WIDTH +
      'px wide (area average). Mobile references are cropped to the phone content box; captures are cropped to their viewport width. Metrics cover the overlapping top region.',
    threshold: DIFF_THRESHOLD,
    pairs: results,
  };
  writeFileSync(join(OUT_DIR, 'visual-audit.json'), JSON.stringify(report, null, 2));

  console.log('\n[visual-audit] Stitch reference vs rendered capture');
  console.log('─'.repeat(96));
  console.log(
    '  ' +
      'Screen'.padEnd(26) +
      'Ref'.padEnd(13) +
      'Capture'.padEnd(13) +
      'MeanDiff'.padStart(9) +
      'Diff%'.padStart(8) +
      '  Worst region'
  );
  for (const r of compared) {
    const ref = `${r.reference.analysed.width}x${r.reference.analysed.height}`;
    const cap = `${r.capture.analysed.width}x${r.capture.analysed.height}`;
    console.log(
      '  ' +
        r.label.padEnd(26) +
        ref.padEnd(13) +
        cap.padEnd(13) +
        String(r.metrics.meanAbsDiff).padStart(9) +
        (r.metrics.pctDiffering * 100).toFixed(1).padStart(7) + '%' +
        '  ' + r.metrics.worstRegion
    );
  }
  for (const r of missing) {
    console.log(`  ${r.label.padEnd(26)} ${r.status}`);
  }
  console.log('─'.repeat(96));
  console.log(`  Report: ${relative(ROOT, join(OUT_DIR, 'visual-audit.json'))}`);

  if (check && missing.length > 0) {
    console.error(`\n[visual-audit] FAIL: ${missing.length} pair(s) missing a reference or capture.`);
    process.exit(1);
  }

  // Guard against blank captures masquerading as a pass.
  const blank = compared.filter(
    (r) => r.capture.analysed.height < 300 || r.palette.capture.length < 3
  );
  if (check && blank.length > 0) {
    console.error(`\n[visual-audit] FAIL: ${blank.length} capture(s) look blank or degenerate.`);
    process.exit(1);
  }

  console.log('\n[visual-audit] PASS\n');
}

main();
