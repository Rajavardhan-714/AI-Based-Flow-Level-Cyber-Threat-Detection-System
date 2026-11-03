# Milestones

## v1.0 — AI-Based Flow-Level Cyber Threat Detection System

**Shipped:** 2026-11-03
**Phases:** 1–4 (4 total)
**GSD Plans:** 4 (Phases 3–4; Phases 1–2 were pre-GSD onboarding work)
**Closeout type:** `override_closeout` (Phases 1–2 have no GSD phase directories — pre-existed GSD installation)

### Accomplishments

- Built end-to-end ML intrusion detection pipeline on CIC-IDS2017 dataset
- UEBA Isolation Forest + XGBoost late-fusion achieves Fused F1=0.9935 on in-distribution test set
- SHAP TreeExplainer provides per-alert feature attribution; Streamlit dashboard for interactive review
- SMOTE is the only augmentor to pass the synthetic quality gate (discriminator AUC ≤ 0.95) and DCR privacy check; GAN-based augmentors rejected
- 5-seed statistical ablation confirms augmentation benefit with mean ± std reporting
- Evasion robustness: F1 degrades at α=0.1 and collapses at α≥0.2 (adversarial sensitivity confirmed)
- Cross-dataset: UNSW-NB15 zero-shot F1=0.0056 (domain shift confirmed; feature schema incompatibility documented)

### Archive Files

- [v1.0-ROADMAP.md](v1.0-ROADMAP.md) — Full phase details, decisions, and closeout notes
- [v1.0-REQUIREMENTS.md](v1.0-REQUIREMENTS.md) — All 13 requirements with outcome notes

---

_Next milestone: run `/gsd-new-milestone` to begin planning v1.1 or v2.0_

