#!/usr/bin/env node
/**
 * check_classes.mjs
 *
 * Verifies that token-based Tailwind classes used in src/**\/*.tsx
 * actually exist in the compiled CSS bundle under dist/assets/*.css,
 * and verifies that all variant prefixes match an approved allow-list.
 *
 * Run via: npm run check:classes
 *
 * HOW TAILWIND ESCAPES CLASS SELECTORS IN MINIFIED CSS:
 *   - Decimal:  py-3.5  → .py-3\.5   (single backslash before the dot)
 *   - Colon:    hover:bg-accent → .hover\:bg-accent
 *   - Brackets: min-h-[44px] → .min-h-\[44px\]
 *   - Slash:    bg-black/50 → .bg-black\/50
 * We therefore escape these chars (with ONE backslash) before matching.
 *
 * BOUNDARY RULE: we check that the character immediately following .<token>
 * is NOT a continuing class-name char ([a-zA-Z0-9_\-\\]). This prevents
 * `.rounded` from falsely matching inside `.rounded-lg{`.
 */

import { readFileSync, readdirSync, statSync, existsSync } from 'node:fs';
import { resolve, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = resolve(__dirname, '..');
const SRC_DIR = join(FRONTEND_ROOT, 'src');
const DIST_ASSETS = join(FRONTEND_ROOT, 'dist', 'assets');

if (!existsSync(DIST_ASSETS)) {
  console.error('[check:classes] FAIL: dist/assets does not exist. Run "npm run build" first.');
  process.exit(1);
}

// ─── 1. Collect all non-test .tsx / .ts files ───────────────────────────────
function getFiles(dir) {
  let results = [];
  for (const file of readdirSync(dir)) {
    const fullPath = join(dir, file);
    if (statSync(fullPath).isDirectory()) {
      results = results.concat(getFiles(fullPath));
    } else if (
      (file.endsWith('.tsx') || file.endsWith('.ts')) &&
      !file.endsWith('.test.tsx') &&
      !file.endsWith('.test.ts')
    ) {
      results.push(fullPath);
    }
  }
  return results;
}

// ─── 2. Extract className tokens ────────────────────────────────────────────
const sourceFiles = getFiles(SRC_DIR);
const classNames = new Set();
const classToFiles = new Map();

function addToken(tok, file) {
  classNames.add(tok);
  if (!classToFiles.has(tok)) {
    classToFiles.set(tok, new Set());
  }
  classToFiles.get(tok).add(file);
}

for (const file of sourceFiles) {
  const content = readFileSync(file, 'utf-8');

  // Match: className="..." or className='...' (static strings)
  const staticRe = /className\s*=\s*["']([^"']+)["']/g;
  let m;
  while ((m = staticRe.exec(content)) !== null) {
    for (const tok of splitTokens(m[1])) addToken(tok, file);
  }

  // Match: className={`...`} (template literals, possibly with ${expr})
  const tplRe = /className\s*=\s*\{`([^`]+)`\}/g;
  while ((m = tplRe.exec(content)) !== null) {
    // Strip template expressions — but keep the surrounding static text
    const stripped = m[1].replace(/\$\{[^}]*\}/g, ' ');
    for (const tok of splitTokens(stripped)) addToken(tok, file);
  }

  // Match: className={clsx(...)} or className={cn(...)} or className={...} with string literals inside
  const exprRe = /className\s*=\s*\{[^}]*["']([^"']+)["'][^}]*\}/g;
  while ((m = exprRe.exec(content)) !== null) {
    for (const tok of splitTokens(m[1])) addToken(tok, file);
  }
}

/** Split a raw className string into individual tokens, stripping stray quotes */
function splitTokens(raw) {
  return raw
    .split(/\s+/)
    .map((t) => t.replace(/^['"]|['"]$/g, '').trim()) // strip stray leading/trailing quotes
    .filter(Boolean);
}

// ─── 2b. Variant-prefix allow-list check ────────────────────────────────────
/**
 * A "variant prefix" is the substring before the colon in a class token,
 * e.g. `hover` in `hover:bg-accent`, `tablet` in `tablet:flex-row`,
 * `focus-visible` in `focus-visible:ring-2`.
 *
 * Screens: mobile, tablet, desktop, wide (defined in tailwind.config.js screens).
 * Standard sm, md, lg, xl, 2xl are FORBIDDEN.
 * State variants actually used in src/**\/*.tsx:
 *   active, disabled, focus-visible, hover, last
 */
const ALLOWED_VARIANT_PREFIXES = new Set([
  // Responsive breakpoints
  'mobile',
  'tablet',
  'desktop',
  'wide',
  // State variants actually used
  'active',
  'disabled',
  'focus-visible',
  'hover',
  'last',
]);

const usedPrefixes = new Set();
const invalidPrefixOccurrences = [];

for (const cls of classNames) {
  if (!cls.includes(':')) continue;
  const parts = cls.split(':');
  // All parts except the utility name itself are variant prefixes
  const prefixes = parts.slice(0, -1);
  for (const prefix of prefixes) {
    if (!prefix) continue;
    usedPrefixes.add(prefix);
    if (!ALLOWED_VARIANT_PREFIXES.has(prefix)) {
      invalidPrefixOccurrences.push({ prefix, cls, files: [...(classToFiles.get(cls) || [])] });
    }
  }
}

console.log('\n[check:classes] Variant Prefix Verification');
console.log('────────────────────────────────────────────────────────────────────────');
console.log(`  Variant prefixes used:  ${[...usedPrefixes].sort().join(', ') || '(none)'}`);
console.log(`  Allow-list:             ${[...ALLOWED_VARIANT_PREFIXES].sort().join(', ')}`);

if (invalidPrefixOccurrences.length > 0) {
  console.error('\n  ✗ Disallowed variant prefix(es) detected:');
  for (const item of invalidPrefixOccurrences) {
    console.error(`    - "${item.prefix}" in class "${item.cls}"`);
  }
  console.error('\n  Forbidden prefixes include legacy sm:, md:, lg:, xl:, 2xl:.');
  console.error('  Allowed responsive breakpoints: mobile, tablet, desktop, wide.');
  console.error('\n[check:classes] FAIL — Disallowed variant prefixes detected.\n');
  process.exit(1);
}

console.log('  ✓ All variant prefixes are allow-listed\n');

// ─── 3. Read compiled CSS bundle(s) ─────────────────────────────────────────
const cssFiles = readdirSync(DIST_ASSETS).filter((f) => f.endsWith('.css'));
if (cssFiles.length === 0) {
  console.error('[check:classes] FAIL: No .css file found in dist/assets.');
  process.exit(1);
}

let bundledCss = '';
for (const f of cssFiles) {
  bundledCss += readFileSync(join(DIST_ASSETS, f), 'utf-8') + '\n';
}

// ─── 4. Build CSS selector escape helper ────────────────────────────────────
function cssSelectorToken(cls) {
  return cls
    .replace(/\./g, '\\.')   // decimal classes: 3.5 → 3\.5
    .replace(/:/g,  '\\:')   // variants: hover: → hover\:
    .replace(/\[/g, '\\[')   // arbitrary: [44px] → \[44px\]
    .replace(/\]/g, '\\]')
    .replace(/\//g, '\\/');  // opacity-modifier or fraction utilities
}

// ─── 5. Token-class filter ───────────────────────────────────────────────────
const tokenPrefixes = [
  'bg-', 'text-', 'border-', 'ring-', 'fill-', 'stroke-',
  'font-', 'rounded', 'shadow-', 'gap-', 'space-',
  'w-', 'h-', 'min-h-', 'min-w-', 'max-h-', 'max-w-',
  'p-', 'px-', 'py-', 'pt-', 'pb-', 'pl-', 'pr-',
  'm-', 'mx-', 'my-', 'mt-', 'mb-', 'ml-', 'mr-',
];

function isTokenClass(cls) {
  // Strip variant prefixes (e.g. hover:, focus-visible:, tablet:) for prefix check
  const base = cls.replace(/^([a-z-]+:)+/, '');
  return tokenPrefixes.some((p) => base.startsWith(p)) || tokenPrefixes.some((p) => cls.startsWith(p));
}

// ─── 5.5. Boundary-aware CSS presence check ─────────────────────────────────
function presentInCss(css, prefix) {
  let idx = 0;
  while ((idx = css.indexOf(prefix, idx)) !== -1) {
    const nextChar = css[idx + prefix.length];
    // End of string OR not a continuing class-name char → real boundary
    if (nextChar === undefined || !/[a-zA-Z0-9_\-\\]/.test(nextChar)) {
      return true;
    }
    idx++;
  }
  return false;
}

// ─── 6. Verify each token class ─────────────────────────────────────────────
const checkedClasses = [];
const missingClasses = [];

for (const cls of classNames) {
  if (!isTokenClass(cls)) continue;

  checkedClasses.push(cls);
  const selectorToken = cssSelectorToken(cls);
  const found = presentInCss(bundledCss, '.' + selectorToken);

  if (!found) {
    missingClasses.push(cls);
  }
}

// ─── 7. Report ───────────────────────────────────────────────────────────────
console.log('[check:classes] Tailwind Class Verification');
console.log('────────────────────────────────────────────────────────────────────────');
console.log(`  Source files scanned:    ${sourceFiles.length}`);
console.log(`  Token classes evaluated: ${checkedClasses.length}`);
console.log(`  Missing / uncompiled:    ${missingClasses.length}`);

if (missingClasses.length > 0) {
  console.error('\n  ✗ The following classes were not found in the built CSS bundle:');
  for (const c of missingClasses) {
    console.error(`    - ${c}`);
  }
  console.error('\n[check:classes] FAIL — Dead or invalid Tailwind classes detected.');
  process.exit(1);
}

console.log('  ✓ All token classes verified present in dist/assets/*.css\n');
