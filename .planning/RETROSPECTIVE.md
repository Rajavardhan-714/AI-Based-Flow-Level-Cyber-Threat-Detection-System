# Project Retrospective

## Milestone: v1.3 — Sentinel AI Mist & Plum Web Frontend

**Shipped:** 2026-12-05  
**Phases:** 13 (1 phase) | **Plans:** 6 total plans  
**Verification:** 196 frontend tests / 26 files passing; all gates green  

### What Was Built
- Vite/React/TypeScript/Tailwind 3.4.19 dashboard implementing the 7 Stitch screens across 5 dependency-free hash routes.
- 10-primitive component library with focus-visible, motion, and contrast hardening.
- Fail-closed telemetry layer: dynamic thresholds, 5s health polling, 60s/15m `src_ip` correlation, and a simulated-flow safety invariant.
- Zero-dependency visual regression pixel diff (`audit:visual`) at 1440px/375px with named differences.

### What Worked
- **Gate-first delivery:** Each plan ended behind an automated gate (classes, fixture, assets, contrast, a11y, visual), so regressions were caught immediately.
- **Source-level guards over screenshots:** `check:a11y` and `check:classes` are fast, browser-free, and catch the exact classes of regression visual review misses.
- **Zero-dependency tooling:** The PNG codec + pixel diff proved an image library was unnecessary; Node's `zlib` was enough.
- **Explicit demo gating:** A single `gateReason(isDemoMode)` authority kept endpoint-less controls honest.

### What Was Inefficient
- **Missing phase VERIFICATION.md:** Execute-phase never emitted one for Phase 13, so the audit reconstructed it from the gate run at close.
- **Unchecked requirement boxes:** UI-01/UI-02 and UI-03/UI-04 were built but their checkboxes lagged; reconciled at close.
- **Capture geometry fiddling:** Framed mobile references and late async content required a re-fitting harness and crop-to-content logic.

### Patterns Established
- **Fixed-width iframe capture harness:** Render the built app at an exact viewport width independent of the host window.
- **Normalise-to-common-width diffing:** Area-average both images to 480px, measure overlap, report height ratios rather than claiming a match.
- **Name the differences:** Visual audits report named causes (accent hue, content density, framing) — not a single opaque score.

### Key Lessons
- **Audit the audit:** A gate that runs in seconds beats manual screenshot review; wire class/fixture/asset/a11y/visual checks into one suite.
- **Crop the frame, not just the content:** Stitch mobile exports are phone mocks on wide canvases; crop to the content bounding box before comparing.
- **Flex children need `min-w-0`:** The 1440px overflow was a min-content flex trap, not a token or breakpoint problem.
- **Safety invariants belong in the reducer:** Deriving the hero from `hasLiveFlows` makes "never safe on simulated data" a property of the data, not a render branch.

---

## Milestone: v1.1 — Cross-Dataset Generalization

**Shipped:** 2026-11-07  
**Phases:** 5–9 (5 phases) | **Plans:** 15 total plans  
**Verification:** 114/114 tests passing (100% green)  

### What Was Built
- Data loaders for UNSW-NB15, CIC-IDS2018, NSL-KDD, and CICIOT2023 with unified 5-column contract (`flow_id`, `timestamp`, `label_binary`, `label_category`, `source_dataset`) and 8 canonical cyber meta-categories.
- Declarative 4-tier semantic alignment engine (`FeatureAligner`) expanding shared feature overlap up to 73 features (100% on CIC-IDS2018).
- Supervised transfer trainer benchmarking scratch vs warm-start XGBoost fine-tuning and benign-only UEBA Isolation Forest quantile re-calibration.
- Closed-form analytical CORAL covariance adaptation and PyTorch DANN with Gradient Reversal Layer for unsupervised representation learning.
- Cross-paradigm comparative benchmark matrix and synthesis report detailing domain shift diagnostics.

### What Worked
- **Wave-based TDD Execution:** Every plan had unit tests and synthetic fixtures implemented in Wave 1 before model training, allowing rapid, zero-network verification.
- **Declarative YAML Schemas:** Keeping dataset-specific column mappings, transformations, and domain proxies in `configs/` decoupled domain knowledge from code logic.
- **Unsupervised Representation Learning (DANN):** Succeeded where supervised fine-tuning failed on IoT traffic, demonstrating the strength of domain invariance penalties.
- **Dual-Rank Winner Selection:** Distinguishing between supervised theoretical upper bound and field-deployable unsupervised operational models provided clear architectural decision criteria.

### What Was Inefficient
- **Single-Dataset CLI Overwrite Pitfall:** Single-dataset benchmark runs overwrote multi-dataset JSON caches rather than merging, requiring careful orchestration of `--datasets` flags.
- **PyTorch/XGBoost NumPy Shape Warnings:** Deprecation warnings in joblib and NumPy 2.x required suppression filtering to keep test logs concise.

### Patterns Established
- **Zero-Network Mock Generators:** `tests/fixtures/synthetic_datasets.py` generated deterministic synthetic data matching exact column types and distributions, enabling sub-second unit test execution.
- **Standardized Metadata Contract:** Enforcing `label_binary`, `label_category`, `protocol_standard`, and `source_dataset` across all loaders prevented downstream key mismatches.

### Key Lessons
- **The Inductive Bias Trap:** Never use warm-start booster continuation when transferring between divergent domain manifolds (e.g. enterprise LAN to IoT). Tree split lock-in leads to gradient dead zones and negative transfer ($\Delta F_1 = -1.0$).
- **Covariance and MMD Alignment:** CORAL is computationally lightweight and provides substantial covariance contraction (~70%) for linear/Gaussian feature shifts, but deep adversarial alignment (DANN) is necessary for non-linear structural distribution shifts.

---

## Milestone: v1.0 — AI-Based Flow-Level Threat Detection System

**Shipped:** 2026-11-03  
**Phases:** 1–4 (4 phases) | **Plans:** 4 GSD plans (Phases 3–4)  

### What Was Built
- 8-file CIC-IDS2017 ingestion with leak-free 70/15/15 stratified partitioning.
- Hybrid detection engine combining benign-trained UEBA Isolation Forest and supervised XGBoost classifier.
- SHAP TreeExplainer feature attributions and Streamlit analyst dashboard.
- 5-seed statistical ablation across CTGAN, TVAE, GaussianCopula, and SMOTE.
- Centroid-directed evasion perturbation robustness benchmarking.

### Key Lessons
- Deep generative models (CTGAN/TVAE) can fail discriminator AUC quality gates and risk memorization on network flow tabular data; classical interpolation (SMOTE) proved superior.
- Cross-dataset generalization drops to near-zero ($F_1 = 0.0056$) without explicit semantic feature alignment.

