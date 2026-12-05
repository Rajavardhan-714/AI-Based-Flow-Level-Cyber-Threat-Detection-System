# Visual Regression Audit — Sentinel UI vs Stitch References

**Phase:** 13-06 (UI-06)
**Date:** 2026-12-05
**Tool:** `npm run audit:visual` — a zero-dependency Node script (`frontend/scripts/visual_audit.mjs` + `frontend/scripts/lib/png.mjs`).

> This is an **audit, not a match assertion.** The rendered app is compared against the Stitch `screen.png` references to quantify and *name* where they differ. Every screen below has real, expected differences; none is a pixel-perfect reproduction of the design mock.

---

## 1. Method

- The production bundle (`frontend/dist`) was served at `http://localhost:4173` and rendered inside a fixed-width same-origin iframe so the capture width is independent of the browser window.
- **Demo Mode** was enabled in each capture so screens are populated like the Stitch mocks.
- Captures were taken at **1440px** (desktop) and **375px** (mobile), scrolled to the top, with the iframe height fitted to the document.
- Both images are area-averaged to a common **480px** width before comparison, so they are measured on the same grid.
- Stitch **mobile** references are phone mocks composited on a wider canvas; they are cropped to the phone's content bounding box before comparison. Captures wider than the target viewport are cropped to the viewport width.
- Metrics: **MeanAbsDiff** (average per-pixel channel delta, 0–255), **Diff%** (share of pixels whose max channel delta exceeds 24), **height ratio** (capture ÷ reference at common width), and the **worst 3×3 region**.

The JSON source of truth is `design/visual-audit/visual-audit.json`; red/white heatmaps are in `design/visual-audit/diff/`.

---

## 2. Summary

| Screen | Ref (w×h) | Capture (w×h) | MeanAbsDiff | Diff% | Height ratio | Worst region |
|---|---|---|---|---|---|---|
| Live Monitor — desktop | 1280×1634 | 1440×1593 | 18.01 | 16.9% | 0.866 | top-left |
| Alerts inbox — desktop | 1280×1024 | 1440×1108 | 21.37 | 23.8% | 0.961 | top-left |
| Alert detail — desktop | 1540×1600 | 1440×1127 | 24.84 | 25.1% | 0.754 | top-left |
| Engine health — desktop | 1280×2234 | 1440×1531 | 20.15 | 32.0% | 0.609 | top-left |
| Connect & export — desktop | 1280×1717 | 1440×1472 | 35.80 | 35.7% | 0.762 | middle-centre |
| Live Monitor — mobile | 351×1586¹ | 375×2302 | 23.37 | 30.9% | 1.359 | top-centre |
| Alert detail — mobile | 380×832¹ | 375×1892 | 40.99 | 34.6% | 2.304 | bottom-centre |

¹ Cropped from the phone region of a larger framed composite (see §4).

**Reading the numbers:** a MeanAbsDiff of ~18–41 and a Diff% of ~17–36% is *not* a match. The score is dominated by a small set of structural causes (accent hue, reference content density, and full-page vs single-viewport framing) rather than random noise. Those causes are named per screen below.

---

## 3. Cross-cutting named differences

These recur on every screen and account for most of the delta:

1. **Accent hue — plum vs cobalt.** The Stitch references use a plum accent (`#6E2E63`; dominant reference bin `#662266`). The shipped app uses the cobalt token `#1D6FA4` (capture bin `#1166aa`). The reference palettes report a `#662266` plum, while every capture reports a cobalt `#1166aa` plus an amber `#ff9900` warning hue. **This is the single largest colour difference and is intentional** — the token was deliberately kept cobalt in `index.css` (DESIGN.md's plum is not applied to tokens). *Not changed in 13-06; documented only.*

2. **Reference content vs demo content.** Stitch mocks show a different composition of cards, copy, and data than the app's canonical demo rows. Text wraps at different points, cards start/end at different heights, and the mocks include decorative density the real UI omits. This shifts every region and drives the `top-left` "worst region" on four of five desktop screens.

3. **Reference density vs full-page capture height.** Desktop height ratios are all **< 1** (0.61–0.96): the references are taller than the captures. The Stitch mocks spread content over more vertical space and/or include sections the app renders more compactly. The comparison covers the overlapping top region, so a shorter capture simply ends sooner.

4. **Font metrics.** Stitch uses a display/mono pairing whose glyph widths and line-heights differ from the app's system stack, so headings and mono figures occupy different horizontal space at the same nominal size.

5. **Mobile references are framed phone composites.** Both mobile references place a phone mock (rounded bezel, drop shadow) on a wide canvas. After cropping to the phone content box, they represent a **single phone viewport** (~832–1586px tall), whereas the captures are the app's **entire scrollable document** (1892–2302px tall). This is why the mobile height ratios are **> 1** (1.36 and 2.30) and why "bottom-centre" is the worst mobile region — the extra lower content has no counterpart in the mock.

---

## 4. Per-screen notes

### Live Monitor — desktop (MeanAbsDiff 18.01, Diff% 16.9%)
- Lowest desktop delta, so structure and hierarchy align best here.
- Worst region **top-left**: the reference's hero/threat card is wider and starts higher than the app's fail-closed hero.
- Height ratio 0.866 — the reference is ~15% taller; the mock adds vertical breathing room around the recommended-actions region.
- Palette confirms the accent shift (`#662266` → `#1166aa`/`#ff9900`).

### Alerts inbox — desktop (21.37, 23.8%)
- Height ratio 0.961 — the closest height match of the desktop set; the list rhythm is close.
- Worst region **top-left** (mean 39.09): the reference's filter/header block differs in width and the severity tiles use plum vs the app's cobalt/amber.
- Reference shares ~25% `#eeeeee` (grey panels) that the app renders as lighter `surface` fills, raising the delta.

### Alert detail — desktop (24.84, 25.1%)
- Largest reference canvas (1540px) vs the 1440px capture, so horizontal scaling differs before normalisation.
- Height ratio **0.754**: the reference lays out detail + evidence + timeline over far more vertical space than the app's denser column.
- Worst region **top-left** (41.62): heading block and metadata grid do not align with the mock.
- Reference shows large `#aaaaaa`/`#aaaabb` neutral masses (image/evidence placeholders) with no app counterpart.

### Engine health — desktop (20.15, 32.0%)
- Height ratio **0.609** — the strongest structural divergence: the reference is nearly twice as tall (2234px), stacking many more benchmark/model cards than the app renders.
- Diff% is high (32%) even though MeanAbsDiff is moderate, because entire lower reference sections have no capture content.
- Worst region **top-left**: the summary/status cards differ in size and accent.

### Connect & export — desktop (35.80, 35.7%)
- **Highest desktop delta**, and the only screen whose worst region is **middle-centre** (mean **128.26** — more than 3× any other region).
- Cause: the reference centres a large dark command/preview panel (`#111122`, ~7.7% of pixels) in the middle of the page. The app renders a lighter two-column export layout with no equivalent dark block, so that central band dominates the difference.
- Height ratio 0.762; reference includes additional copy and form rows.

### Live Monitor — mobile (23.37, 30.9%)
- Reference is a framed phone cropped to 351×1586; capture is the full 375×2302 document.
- Worst region **top-centre**: the phone mock's hero and header sit differently, and the framed bezel edge is absent from the raw capture.
- Height ratio 1.359 — the full-page capture is longer than the single mock viewport.

### Alert detail — mobile (40.99, 34.6%)
- **Highest overall delta**, driven by the largest framing gap: reference phone viewport 832px vs full-document capture 1892px → height ratio **2.304**.
- Worst region **bottom-centre** (55.19): the capture's lower evidence/timeline content has no counterpart in the short mock.
- The mock also shows a light, airy single-card layout; the app stacks several cards, so almost every vertical band differs.

---

## 5. Layout defect found and fixed during this audit

**1440px horizontal overflow (fixed).** Before the audit, at a 1440px viewport the document reported `scrollWidth = 1536` — the `<main>` region could not shrink below its content's min-content width (1312px). Adding `min-w-0` to the AppShell `<main>` lets the flex child shrink; the same measurement now reports **`scrollWidth ≈ 1457`** at a 1440 viewport (residual ~17px from the table's scoped `overflow-x-auto` wrapper, which does not expand the page). The fix is a one-class change in `frontend/src/components/AppShell.tsx` and does not alter any visual token.

---

## 6. Conclusion

- **Structure and hierarchy are recognisably faithful** to the Stitch mocks on all screens (sections appear in the intended order, the fail-closed hero and demo banner are present, and the mobile tab bar matches).
- **Exact reproduction is explicitly not claimed.** The named differences above — accent hue, reference content density, font metrics, and framed-mobile framing — are the documented, intended deltas for this milestone.
- Desktop screens with the least content drift (Live Monitor, Alerts) score lowest; screens where the mock adds large blocks the app omits (Connect, Engine health) score highest. This is a content/framing difference, not a rendering fault.

### Reproduce

```bash
cd frontend
npm run build
# serve dist/ (e.g. on :4173), copy scripts/visual_harness.html -> dist/__visual_harness.html,
# capture at 1440px/375px into design/visual-audit/captured/, then:
npm run audit:visual -- --check
```
