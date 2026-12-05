#!/usr/bin/env node
/**
 * check_a11y.mjs
 *
 * Zero-dependency accessibility audit for requirement UI-05.
 *
 * Verifies:
 *   1. Preference media queries exist (reduced motion, more contrast,
 *      reduced transparency) plus the one-shot Status Settle keyframes.
 *   2. No looping animation utilities remain in source.
 *   3. The hero keeps exactly one live region and wires Status Settle.
 *   4. The alert sheet traps focus and Escape; popovers announce state.
 *   5. The app shell exposes a skip link and current-page navigation.
 *   6. Every interactive source file has a visible focus-visible ring.
 *   7. Each screen renders at most one h1 (AlertDetail has two mutually
 *      exclusive branches: detail and not-found).
 *
 * Exit 0 when every check passes, 1 otherwise.
 *
 * Usage: npm run check:a11y
 */

import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, relative, resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = resolve(__dirname, '..');
const SRC_DIR = join(FRONTEND_ROOT, 'src');

const failures = [];

function check(condition, message) {
  if (!condition) failures.push(message);
}

function read(relativePath) {
  return readFileSync(join(FRONTEND_ROOT, relativePath), 'utf8');
}

function collectSourceFiles(dir) {
  let files = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      files = files.concat(collectSourceFiles(full));
    } else if (
      (entry.endsWith('.tsx') || entry.endsWith('.ts')) &&
      !entry.endsWith('.test.tsx') &&
      !entry.endsWith('.test.ts') &&
      !entry.endsWith('.d.ts')
    ) {
      files.push(full);
    }
  }
  return files;
}

const css = read('src/index.css');
const sourceFiles = collectSourceFiles(SRC_DIR);

// ─── 1. Preference media queries & Status Settle ────────────────────────────
check(
  css.includes('@media (prefers-reduced-motion: reduce)'),
  'index.css is missing @media (prefers-reduced-motion: reduce)'
);
check(
  css.includes('@media (prefers-contrast: more)'),
  'index.css is missing @media (prefers-contrast: more)'
);
check(
  css.includes('@media (prefers-reduced-transparency: reduce)'),
  'index.css is missing @media (prefers-reduced-transparency: reduce)'
);
check(
  css.includes('@keyframes status-settle'),
  'index.css is missing the one-shot @keyframes status-settle'
);
check(
  css.includes('.status-settle-mark'),
  'index.css is missing the .status-settle-mark class'
);
check(
  css.includes('animation-iteration-count: 1'),
  'Reduced-motion block must cap animation-iteration-count at 1'
);

// ─── 2. No looping animation utilities ──────────────────────────────────────
const loopPattern = /animate-(pulse|bounce|ping|spin)\b/;
for (const file of sourceFiles) {
  const content = readFileSync(file, 'utf-8');
  if (loopPattern.test(content)) {
    failures.push(
      `Looping animation class found in ${relative(FRONTEND_ROOT, file)} (UI-05 forbids infinite motion)`
    );
  }
}

// ─── 3. Hero live region & Status Settle ────────────────────────────────────
const hero = read('src/components/StatusHero.tsx');
const liveRegions = (hero.match(/aria-live=/g) || []).length;
check(liveRegions === 1, `StatusHero must have exactly one aria-live region (found ${liveRegions})`);
check(hero.includes('role="region"'), 'StatusHero visible card must keep role="region"');
check(hero.includes('useStatusSettle'), 'StatusHero must consume useStatusSettle');
check(hero.includes('status-settle-mark'), 'StatusHero must apply the status-settle-mark class');

// ─── 4. Sheet & popover keyboard contracts ──────────────────────────────────
const sheet = read('src/components/AlertSheet.tsx');
check(sheet.includes('useFocusTrap'), 'AlertSheet must use useFocusTrap');
check(sheet.includes('role="dialog"'), 'AlertSheet must render role="dialog"');
check(sheet.includes('aria-modal="true"'), 'AlertSheet must render aria-modal="true"');

const focusTrap = read('src/hooks/useFocusTrap.ts');
check(focusTrap.includes("'Escape'"), 'useFocusTrap must handle Escape');
check(focusTrap.includes("'Tab'"), 'useFocusTrap must handle Tab trapping');
check(
  focusTrap.includes('previouslyFocused'),
  'useFocusTrap must restore focus to the previously focused element'
);

const popover = read('src/components/InfoPopover.tsx');
check(popover.includes('aria-expanded'), 'InfoPopover trigger must expose aria-expanded');
check(popover.includes('aria-controls'), 'InfoPopover trigger must expose aria-controls');
check(popover.includes('role="dialog"'), 'InfoPopover panel must be role="dialog"');
check(popover.includes("'Escape'"), 'InfoPopover must close on Escape');
check(popover.includes('tabIndex={-1}'), 'InfoPopover panel must be focusable programmatically');

// ─── 5. Skip link & current-page navigation ─────────────────────────────────
const shell = read('src/components/AppShell.tsx');
check(shell.includes('Skip to main content'), 'AppShell must render a "Skip to main content" link');
check(shell.includes('aria-current'), 'AppShell navigation must set aria-current');

// ─── 6. Focus-ring coverage on interactive files ────────────────────────────
const interactiveFiles = [
  'src/components/Button.tsx',
  'src/components/AppShell.tsx',
  'src/components/AlertSheet.tsx',
  'src/components/InfoPopover.tsx',
  'src/components/TrafficTable.tsx',
  'src/screens/Alerts.tsx',
  'src/screens/Connect.tsx',
  'src/screens/AlertDetail.tsx',
];
for (const file of interactiveFiles) {
  const content = read(file);
  check(
    content.includes('focus-visible:ring-2') &&
      content.includes('focus-visible:ring-focus-ring'),
    `${file} is missing a visible focus-visible ring`
  );
}

// ─── 7. One h1 per rendered screen ──────────────────────────────────────────
const h1Expectations = [
  { file: 'src/components/StatusHero.tsx', count: 1 },
  { file: 'src/screens/LiveMonitor.tsx', count: 0 },
  { file: 'src/screens/Alerts.tsx', count: 1 },
  // AlertDetail has two mutually exclusive returns: detail and not-found.
  { file: 'src/screens/AlertDetail.tsx', count: 2 },
  { file: 'src/screens/ModelHealth.tsx', count: 1 },
  { file: 'src/screens/Connect.tsx', count: 1 },
];
for (const { file, count } of h1Expectations) {
  const actual = (read(file).match(/<h1[\s>]/g) || []).length;
  check(
    actual === count,
    `${file} must contain ${count} <h1> element(s) for the one-h1-per-screen rule (found ${actual})`
  );
}

// ─── Report ──────────────────────────────────────────────────────────────────
console.log('\n[a11y] UI-05 Accessibility Audit');
console.log('─'.repeat(64));
console.log(`  Source files scanned: ${sourceFiles.length}`);
console.log(`  Media queries:        reduced-motion, contrast, reduced-transparency`);
console.log(`  Live regions (hero):  ${liveRegions}`);

if (failures.length > 0) {
  console.error(`\n  ✗ ${failures.length} accessibility check(s) failed:`);
  for (const failure of failures) {
    console.error(`    - ${failure}`);
  }
  console.error('\n[a11y] FAIL\n');
  process.exit(1);
}

console.log('\n  ✓ Preference media queries present');
console.log('  ✓ No looping animation utilities');
console.log('  ✓ Single hero live region + Status Settle');
console.log('  ✓ Modal focus trap, Escape & focus restoration');
console.log('  ✓ Popover ARIA state & focus');
console.log('  ✓ Skip link and aria-current navigation');
console.log('  ✓ Focus-visible rings on interactive controls');
console.log('  ✓ One h1 per rendered screen');
console.log('\n[a11y] PASS\n');
