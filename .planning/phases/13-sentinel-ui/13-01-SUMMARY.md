# Plan 13-01 Summary: Scaffolding, Design Tokens, Benchmark Packaging & WCAG Contrast Audit

**Phase:** 13-sentinel-ui  
**Plan:** 13-01  
**Status:** ✅ Complete  
**Date:** 2026-11-10  

---

## 1. Work Completed

1. **Scaffolded `frontend/` Architecture**:
   - Initialized React 18+ with TypeScript in `frontend/` powered by Vite 5.
   - Pinned Tailwind CSS to `3.4.19` (within approved `~3.4.17` range) with PostCSS and Autoprefixer. Explicitly omitted forbidden plugins (`@tailwindcss/forms`, `@tailwindcss/container-queries`).
   - Sourced variable fonts: `@fontsource-variable/manrope`, `@fontsource-variable/geist`, and `@fontsource-variable/geist-mono`.
   - Populated standard HTML shell (`frontend/index.html`) with `lang="en"`, `<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />`, and `<title>Sentinel AI - Network Threat Intelligence</title>`.
   - Configured Vite dev reverse proxy (`frontend/vite.config.ts`) routing `/health`, `/predict`, and `/stream` (`ws: true`) to backend (`http://127.0.0.1:8000`) with zero modifications to `src/service/`.

2. **Design Tokens from `design/DESIGN.md` Frontmatter**:
   - `frontend/src/index.css`: Declared CSS custom properties for all 28 colors, radii, spacing, breakpoints, and motion curves matching the Mist & Plum palette.
   - `frontend/tailwind.config.js`: Mapped Tailwind theme extensions directly to the CSS variables and font families without copying any code or classes from `design/stitch/*.html`.

3. **Deterministic Benchmark Data Packaging (`frontend/scripts/copy_benchmarks.mjs`)**:
   - Copies exactly the 5 approved JSON benchmark files from `reports/benchmarks/` into `frontend/public/data/`:
     1. `evasion_hardening_benchmark.json`
     2. `streaming_latency_benchmark.json`
     3. `cross_dataset_generalization_matrix.json`
     4. `aligned_zeroshot_benchmark.json`
     5. `threshold_calibration.json`
   - Verifies SHA-256 hashes and asserts byte-for-byte equality (`Buffer.compare(src, dst) === 0`).
   - Wired into `package.json` under `"copy:benchmarks"`, `"predev"`, and `"prebuild"`.
   - `frontend/public/data/` is treated as a generated build asset and ignored in `frontend/.gitignore`.

4. **Automated WCAG 2.x Contrast Verification (`frontend/scripts/audit_contrast.js`)**:
   - Dynamically parses CSS custom properties from `frontend/src/index.css` (zero retyped hex literals).
   - Computes standard WCAG 2.x relative luminance and contrast ratios across 37 foreground/background pairings.
   - Evaluated 36 pairs as passing or exempt. Documented 1 known design constraint (`chart-baseline` on `surface-sunken` at 2.55:1) with the explicit UI rule: **"charts must sit on surface (white) cards only"**.

---

## 2. Deviations and Resolutions

1. **TypeScript Emit and TSConfig Configuration**:
   - *Issue*: An initial configuration with project references caused TS6310 and emitted stray files (`App.js`, `main.js`, `vite.config.js`, `vite.config.d.ts`, `*.tsbuildinfo`) in the project tree.
   - *Resolution*: Identified and deleted all 6 emitted files. Restored the standard Vite 3-tier structure:
     - `tsconfig.json`: Root orchestrator referencing `tsconfig.app.json` and `tsconfig.node.json`.
     - `tsconfig.app.json`: App code with `"noEmit": true` and `"tsBuildInfoFile": "./node_modules/.tmp/tsconfig.app.tsbuildinfo"`.
     - `tsconfig.node.json`: Tooling code with `"composite": true`, `"emitDeclarationOnly": true`, `"outDir": "./node_modules/.tmp"`, and `"tsBuildInfoFile": "./node_modules/.tmp/tsconfig.node.tsbuildinfo"`.
   - Added `*.tsbuildinfo` to `frontend/.gitignore`. Re-running the search confirmed 0 emitted files outside `node_modules/` and `dist/`.

2. **Tailwind Version Resolution**:
   - Installed `tailwindcss@3.4.19`, which satisfies the approved `~3.4.17` specification.

---

## 3. WCAG 2.x Contrast Audit Results (37 Pairs)

- **Normal Text ($\ge 4.5:1$)**:
  - `ink` on `background`: 13.96:1 (PASS)
  - `ink` on `surface`: 15.73:1 (PASS)
  - `ink` on `surface-sunken`: 12.95:1 (PASS)
  - `ink-muted` on `background`: 5.61:1 (PASS)
  - `ink-muted` on `surface`: 6.32:1 (PASS)
  - `ink-muted` on `surface-sunken`: 5.21:1 (PASS)
  - `on-accent` on `accent`: 9.40:1 (PASS)
  - `on-accent` on `accent-hover`: 11.74:1 (PASS)
  - `on-accent` on `accent-pressed`: 13.61:1 (PASS)
  - `accent` on `accent-soft`: 7.89:1 (PASS)
  - `accent` on `surface`: 9.40:1 (PASS)
  - `safe-text` on `safe-fill`: 5.62:1 (PASS)
  - `safe-text` on `surface`: 6.45:1 (PASS)
  - `safe-text` on `background`: 5.72:1 (PASS)
  - `suspicious-text` on `suspicious-fill`: 5.72:1 (PASS)
  - `suspicious-text` on `surface`: 6.39:1 (PASS)
  - `suspicious-text` on `background`: 5.67:1 (PASS)
  - `on-accent` on `threat-solid`: 6.64:1 (PASS)
  - `threat-text` on `threat-fill`: 5.61:1 (PASS)
  - `threat-text` on `surface`: 6.64:1 (PASS)
  - `threat-text` on `background`: 5.90:1 (PASS)
  - `ink` on `accent-soft`: 13.20:1 (PASS)
  - `ink-muted` on `accent-soft`: 5.31:1 (PASS)
  - `ink` on `surface-glass` (85% composite ~#FCFDFD): 15.43:1 (PASS)
  - `ink-muted` on `surface-glass` (85% composite ~#FCFDFD): 6.21:1 (PASS)

- **Large Text / Graphical Objects ($\ge 3.0:1$)**:
  - `safe` on `safe-fill` (icon): 4.59:1 (PASS)
  - `suspicious` on `suspicious-fill` (icon): 4.86:1 (PASS)
  - `threat` on `surface` (icon/large text): 5.73:1 (PASS)
  - `chart-primary` on `surface`: 9.40:1 (PASS)
  - `chart-baseline` on `surface`: 3.10:1 (PASS)
  - `focus-ring` on `background`: 8.35:1 (PASS)
  - `focus-ring` on `surface`: 9.40:1 (PASS)
  - `safe` on `surface` (icon): 5.26:1 (PASS)
  - `suspicious` on `surface` (icon): 5.43:1 (PASS)
  - `chart-primary` on `surface-sunken`: 7.74:1 (PASS)

- **Documented Design Constraint**:
  - `chart-baseline` on `surface-sunken`: **2.55:1** (DESIGN⚠).
  - *Rule*: Per design decision, charts must sit on `surface` (`#FFFFFF`) cards only. No tokens modified.

- **Exempt / Informative**:
  - `disabled-ink` on `disabled-fill`: 3.59:1 (EXEMPT per WCAG 2.x SC 1.4.3).

---

## 4. `npm audit` Findings

An audit report revealed 6 vulnerabilities (3 moderate, 1 high, 2 critical) residing exclusively in dev-only test and tooling dependencies (`tinypool`, `@vitest/mocker`, `vite`, `esbuild`). None affect runtime code or production build bundles. Remained unaddressed per instruction (no `audit fix --force`).

---

## 5. Verification Commands

1. `npm run copy:benchmarks`: Exit code 0 (5/5 verified).
2. `npm run audit:contrast`: Exit code 0 (36 pass/exempt, 1 documented design constraint, 0 failures).
3. `npm run typecheck`: Exit code 0 (clean).
4. `npm run build`: Exit code 0 (`dist/` generated in 3.39s).

Git repository remains clean of automated commits (`commit_docs: false`).

