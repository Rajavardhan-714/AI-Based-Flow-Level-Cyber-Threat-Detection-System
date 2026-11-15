#!/usr/bin/env node
/**
 * audit_contrast.js
 *
 * WCAG 2.x color contrast audit for Sentinel AI design tokens.
 *
 * SOURCE OF TRUTH: Parses CSS custom properties from frontend/src/index.css
 * — does NOT use retyped hex literals.
 *
 * Thresholds:
 *   Normal text / UI text:          4.5:1  (WCAG 2.x SC 1.4.3 AA)
 *   Large text / graphical objects: 3.0:1  (WCAG 2.x SC 1.4.11 / 1.4.3)
 *   Disabled states:                Exempt (WCAG 2.x SC 1.4.3 exception)
 *
 * Exit 0 = all required pairs pass (design constraints are documented, not fatal).
 * Exit 1 = any required pair fails (excluding design constraints and exemptions).
 *
 * Known design constraint:
 *   chart-baseline on surface-sunken computes to ~2.55:1.
 *   Per design decision: "charts must sit on surface (white) cards only."
 *   Flagged but NOT counted as a build-breaking failure.
 */

import { readFileSync } from 'node:fs';
import { resolve, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = resolve(__dirname, '..');
const CSS_FILE = join(FRONTEND_ROOT, 'src', 'index.css');

// ─── 1. Parse CSS custom properties from :root ────────────────────────────────

function parseCSSTokens(cssText) {
  const tokens = {};
  // Match :root { ... } block (non-greedy, handles multiline)
  const rootBlock = cssText.match(/:root\s*\{([^}]+)\}/s);
  if (!rootBlock) throw new Error('Could not locate :root { } block in index.css');

  const propRe = /--([\w-]+)\s*:\s*([^;]+);/g;
  let m;
  while ((m = propRe.exec(rootBlock[1])) !== null) {
    tokens[m[1].trim()] = m[2].trim();
  }
  return tokens;
}

// ─── 2. Color parsing ─────────────────────────────────────────────────────────

/** Parse #RRGGBB or #RGB to [r, g, b] in 0-255. */
function hexToRgb(hex) {
  const h = hex.replace('#', '');
  if (h.length === 3) {
    return [
      parseInt(h[0] + h[0], 16),
      parseInt(h[1] + h[1], 16),
      parseInt(h[2] + h[2], 16),
    ];
  }
  return [
    parseInt(h.slice(0, 2), 16),
    parseInt(h.slice(2, 4), 16),
    parseInt(h.slice(4, 6), 16),
  ];
}

/** Parse rgba(r, g, b, a) to { r, g, b, a }. */
function parseRgba(val) {
  const m = val.match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+))?\s*\)/i);
  if (!m) return null;
  return { r: +m[1], g: +m[2], b: +m[3], a: m[4] !== undefined ? +m[4] : 1 };
}

/**
 * Resolve a CSS token value to [r, g, b].
 * Handles: #hex, rgba(), and alpha-composite rgba over a named background key.
 */
function resolveColor(value, tokens, bgTokenName) {
  const v = value.trim();

  if (v.startsWith('#')) {
    return hexToRgb(v);
  }

  const rgba = parseRgba(v);
  if (rgba) {
    if (rgba.a < 1) {
      // Alpha blend over bg
      const bgVal = tokens[bgTokenName || 'color-bg'] || '#EEF2F4';
      const bg = resolveColor(bgVal, tokens);
      return [
        Math.round(rgba.a * rgba.r + (1 - rgba.a) * bg[0]),
        Math.round(rgba.a * rgba.g + (1 - rgba.a) * bg[1]),
        Math.round(rgba.a * rgba.b + (1 - rgba.a) * bg[2]),
      ];
    }
    return [rgba.r, rgba.g, rgba.b];
  }

  throw new Error(`Cannot parse color value: "${v}"`);
}

// ─── 3. WCAG 2.x luminance & contrast ────────────────────────────────────────

function linearize(c8) {
  const c = c8 / 255;
  return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
}

function relativeLuminance([r, g, b]) {
  return 0.2126 * linearize(r) + 0.7152 * linearize(g) + 0.0722 * linearize(b);
}

function contrastRatio(fg, bg) {
  const l1 = relativeLuminance(fg);
  const l2 = relativeLuminance(bg);
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

// ─── 4. Pair definitions ──────────────────────────────────────────────────────

/**
 * Each entry: [fgTokenKey, bgTokenKey, threshold, label, constraint?]
 * constraint = 'exempt' | 'design' | undefined
 * threshold: 4.5 for normal text, 3.0 for large/graphical
 *
 * For surface-glass (rgba over bg), bgTokenName is passed explicitly in resolveColor calls.
 */
const PAIRS = [
  // ── Original 21 ──────────────────────────────────────────────────────────
  ['color-ink',             'color-bg',               4.5, 'ink on background'],
  ['color-ink',             'color-surface',          4.5, 'ink on surface'],
  ['color-ink',             'color-surface-sunken',   4.5, 'ink on surface-sunken'],
  ['color-ink-muted',       'color-bg',               4.5, 'ink-muted on background'],
  ['color-ink-muted',       'color-surface',          4.5, 'ink-muted on surface'],
  ['color-ink-muted',       'color-surface-sunken',   4.5, 'ink-muted on surface-sunken'],
  ['color-on-accent',       'color-accent',           4.5, 'on-accent on accent'],
  ['color-on-accent',       'color-accent-hover',     4.5, 'on-accent on accent-hover'],
  ['color-on-accent',       'color-accent-pressed',   4.5, 'on-accent on accent-pressed'],
  ['color-accent',          'color-accent-soft',      4.5, 'accent on accent-soft'],
  ['color-accent',          'color-surface',          4.5, 'accent on surface'],
  ['color-disabled-ink',    'color-disabled-fill',    4.5, 'disabled-ink on disabled-fill (EXEMPT: WCAG 2.x SC 1.4.3)', 'exempt'],
  ['color-safe-text',       'color-safe-fill',        4.5, 'safe-text on safe-fill'],
  ['color-safe',            'color-safe-fill',        3.0, 'safe on safe-fill (icon/graphical)'],
  ['color-suspicious-text', 'color-suspicious-fill',  4.5, 'suspicious-text on suspicious-fill'],
  ['color-suspicious',      'color-suspicious-fill',  3.0, 'suspicious on suspicious-fill (icon/graphical)'],
  ['color-on-accent',       'color-threat-solid',     4.5, 'on-accent on threat-solid'],
  ['color-threat-text',     'color-threat-fill',      4.5, 'threat-text on threat-fill'],
  ['color-threat',          'color-surface',          3.0, 'threat on surface (icon/large text)'],
  ['color-chart-primary',   'color-surface',          3.0, 'chart-primary on surface'],
  ['color-chart-baseline',  'color-surface',          3.0, 'chart-baseline on surface'],
  // ── Additional required pairs ─────────────────────────────────────────────
  ['color-safe-text',       'color-surface',          4.5, 'safe-text on surface'],
  ['color-safe-text',       'color-bg',               4.5, 'safe-text on background'],
  ['color-suspicious-text', 'color-surface',          4.5, 'suspicious-text on surface'],
  ['color-suspicious-text', 'color-bg',               4.5, 'suspicious-text on background'],
  ['color-threat-text',     'color-surface',          4.5, 'threat-text on surface'],
  ['color-threat-text',     'color-bg',               4.5, 'threat-text on background'],
  ['color-ink',             'color-accent-soft',      4.5, 'ink on accent-soft'],
  ['color-ink-muted',       'color-accent-soft',      4.5, 'ink-muted on accent-soft'],
  ['color-focus-ring',      'color-bg',               3.0, 'focus-ring on background (graphical)'],
  ['color-focus-ring',      'color-surface',          3.0, 'focus-ring on surface (graphical)'],
  ['color-safe',            'color-surface',          3.0, 'safe on surface (icon)'],
  ['color-suspicious',      'color-surface',          3.0, 'suspicious on surface (icon)'],
  // surface-glass (alpha-composite): handled specially below
  ['color-chart-primary',   'color-surface-sunken',   3.0, 'chart-primary on surface-sunken (graphical)'],
  // Known design constraint — chart-baseline on surface-sunken ~2.55:1
  ['color-chart-baseline',  'color-surface-sunken',   3.0, 'chart-baseline on surface-sunken (graphical)', 'design'],
];

// ─── 5. Main audit ────────────────────────────────────────────────────────────

function main() {
  const cssText = readFileSync(CSS_FILE, 'utf-8');
  const tokens = parseCSSTokens(cssText);

  // Build quick lookup: token name -> rgb
  function rgb(key, bgKey) {
    const val = tokens[key];
    if (!val) throw new Error(`Token not found in index.css: --${key}`);
    return resolveColor(val, tokens, bgKey || 'color-bg');
  }

  const results = [];
  let failures = 0;

  // Regular pairs
  for (const [fgKey, bgKey, threshold, label, constraint] of PAIRS) {
    const fgRgb = rgb(fgKey);
    const bgRgb = rgb(bgKey);
    const ratio = contrastRatio(fgRgb, bgRgb);
    const pass = ratio >= threshold;
    const status =
      constraint === 'exempt' ? 'EXEMPT'
      : constraint === 'design' ? 'DESIGN⚠'
      : pass ? 'PASS'
      : 'FAIL';

    if (status === 'FAIL') failures++;

    results.push({ label, ratio, threshold, status });
  }

  // Surface-glass pairs (alpha-composite: rgba(255,255,255,0.85) over #EEF2F4 → effective #FCFDFD)
  const glassRaw = tokens['color-surface-glass'];
  if (!glassRaw) throw new Error('Token --color-surface-glass not found in index.css');
  // Composite against background
  const bgRgbForGlass = rgb('color-bg');
  const glassParsed = parseRgba(glassRaw);
  const glassComposite = [
    Math.round(glassParsed.a * glassParsed.r + (1 - glassParsed.a) * bgRgbForGlass[0]),
    Math.round(glassParsed.a * glassParsed.g + (1 - glassParsed.a) * bgRgbForGlass[1]),
    Math.round(glassParsed.a * glassParsed.b + (1 - glassParsed.a) * bgRgbForGlass[2]),
  ];

  const glassPairs = [
    ['color-ink',      4.5, 'ink on surface-glass (hero, 85% white over bg → ~#FCFDFD)'],
    ['color-ink-muted',4.5, 'ink-muted on surface-glass (hero, 85% white over bg → ~#FCFDFD)'],
  ];
  for (const [fgKey, threshold, label] of glassPairs) {
    const fgRgb = rgb(fgKey);
    const ratio = contrastRatio(fgRgb, glassComposite);
    const pass = ratio >= threshold;
    const status = pass ? 'PASS' : 'FAIL';
    if (!pass) failures++;
    results.push({ label, ratio, threshold, status });
  }

  // Threat row tint composite over surface (rgba(253, 231, 228, 0.30) over #FFFFFF)
  const rowTintRaw = tokens['color-threat-row-tint'];
  if (rowTintRaw) {
    const bgRgbForSurface = rgb('color-surface');
    const tintParsed = parseRgba(rowTintRaw);
    const tintComposite = [
      Math.round(tintParsed.a * tintParsed.r + (1 - tintParsed.a) * bgRgbForSurface[0]),
      Math.round(tintParsed.a * tintParsed.g + (1 - tintParsed.a) * bgRgbForSurface[1]),
      Math.round(tintParsed.a * tintParsed.b + (1 - tintParsed.a) * bgRgbForSurface[2]),
    ];
    const tintPairs = [
      ['color-ink', 4.5, 'ink on threat-row-tint (30% tint over surface)'],
      ['color-threat-text', 4.5, 'threat-text on threat-row-tint (30% tint over surface)'],
    ];
    for (const [fgKey, threshold, label] of tintPairs) {
      const fgRgb = rgb(fgKey);
      const ratio = contrastRatio(fgRgb, tintComposite);
      const pass = ratio >= threshold;
      const status = pass ? 'PASS' : 'FAIL';
      if (!pass) failures++;
      results.push({ label, ratio, threshold, status });
    }
  }

  // Surface sheet composite over surface (rgba(255, 255, 255, 0.95) over #FFFFFF)
  const sheetRaw = tokens['color-surface-sheet'];
  if (sheetRaw) {
    const bgRgbForSurface = rgb('color-surface');
    const sheetParsed = parseRgba(sheetRaw);
    const sheetComposite = [
      Math.round(sheetParsed.a * sheetParsed.r + (1 - sheetParsed.a) * bgRgbForSurface[0]),
      Math.round(sheetParsed.a * sheetParsed.g + (1 - sheetParsed.a) * bgRgbForSurface[1]),
      Math.round(sheetParsed.a * sheetParsed.b + (1 - sheetParsed.a) * bgRgbForSurface[2]),
    ];
    const sheetPairs = [
      ['color-ink', 4.5, 'ink on surface-sheet (modal sheet background)'],
      ['color-ink-muted', 4.5, 'ink-muted on surface-sheet (modal sheet background)'],
    ];
    for (const [fgKey, threshold, label] of sheetPairs) {
      const fgRgb = rgb(fgKey);
      const ratio = contrastRatio(fgRgb, sheetComposite);
      const pass = ratio >= threshold;
      const status = pass ? 'PASS' : 'FAIL';
      if (!pass) failures++;
      results.push({ label, ratio, threshold, status });
    }
  }

  // ── Report ────────────────────────────────────────────────────────────────
  const colW = 58;
  const hdr = `  ${'Pair'.padEnd(colW)} ${'Ratio'.padStart(7)}  ${'Min'.padStart(5)}  Status`;
  const sep = '─'.repeat(hdr.length);

  console.log('\n[audit:contrast] WCAG 2.x Color Contrast Audit — Sentinel AI');
  console.log(`  Source: ${CSS_FILE}`);
  console.log(sep);
  console.log(hdr);
  console.log(sep);

  for (const { label, ratio, threshold, status } of results) {
    const icon =
      status === 'PASS'    ? '✓' :
      status === 'EXEMPT'  ? '—' :
      status === 'DESIGN⚠' ? '⚠' :
                             '✗';
    const ratioStr = ratio.toFixed(2) + ':1';
    const minStr = threshold.toFixed(1) + ':1';
    console.log(`  ${icon} ${label.padEnd(colW)} ${ratioStr.padStart(7)}  ${minStr.padStart(5)}  ${status}`);
  }

  console.log(sep);

  // Known design constraint notice
  console.log('\n  ⚠  DESIGN CONSTRAINT — chart-baseline on surface-sunken:');
  console.log('     Computed ratio is below 3:1. This is a documented design constraint.');
  console.log('     Rule: "charts must sit on surface (white) cards only."');
  console.log('     No design token has been modified. No action required beyond placement.');

  const passCount = results.filter(r => r.status === 'PASS' || r.status === 'EXEMPT').length;
  const designCount = results.filter(r => r.status === 'DESIGN⚠').length;
  console.log(`\n  ${results.length} pairs checked: ${passCount} pass/exempt, ${designCount} design constraint, ${failures} fail.\n`);

  if (failures > 0) {
    console.error(`[audit:contrast] FAIL — ${failures} pair(s) did not meet WCAG threshold.\n`);
    process.exit(1);
  }

  console.log('[audit:contrast] All required pairs pass. Build safe to continue.\n');
}

main();

