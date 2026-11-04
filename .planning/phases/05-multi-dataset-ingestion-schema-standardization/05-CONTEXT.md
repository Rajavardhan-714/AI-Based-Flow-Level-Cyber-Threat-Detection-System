# Phase 5: Multi-Dataset Ingestion & Schema Standardization - Context

**Gathered:** 2026-11-04  
**Status:** Ready for planning  

<domain>
## Phase Boundary

Ingest network flow data from four target datasets (**UNSW-NB15**, **CIC-IDS2018**, **NSL-KDD**, and **CICIOT2023**), standardizing their ingestion interfaces, audit logging, multi-class label harmonization, and generating formal schema dictionaries in `configs/dataset_schemas/`.

Requirements covered: **XDAT-01**, **XDAT-02**.
</domain>

<decisions>
## Implementation Decisions

### Dataset Acquisition & Missing Data Handling
- **D-01: Public Mirror / API Download Scripts with Mock Fallbacks** — Provide automated acquisition scripts (Kaggle / Hugging Face / Zenodo / public mirrors) for missing datasets (CIC-IDS2018, NSL-KDD, CICIOT2023). Include synthetic lightweight mock fixtures for automated testing/CI when full multi-GB files are not yet downloaded locally.
  — **Reversibility:** reversible — modular scripts and tests in `scripts/data/` and `tests/fixtures/`.

### Loader Interface & Output Schema
- **D-02: Preserved Features with Standard Metadata Columns** — Each dataset loader returns a DataFrame preserving original dataset-specific feature names while appending standard metadata columns:
  - `label_binary`: 0 (Benign) / 1 (Attack)
  - `label_multiclass`: Mapped to cyber meta-categories (see D-05)
  - `label_raw`: Original unmodified label string
  - `protocol_standard`: Normalized protocol name (TCP, UDP, ICMP, OTHER)
  - `source_dataset`: String identifier (`unsw_nb15`, `cic_ids2018`, `nsl_kdd`, `ciciot2023`)
  — **Reversibility:** costly — standard contract used across all downstream alignment and evaluation phases.

### Memory & Volume Strategy
- **D-03: Stratified Subsampling & Chunking Option** — Support `sample_n` parameter with default (e.g., 100k or 200k rows) and stratified sampling by attack category to ensure memory efficiency on developer workstations, with streaming chunked processing for large raw parquets/CSVs.
  — **Reversibility:** reversible.

### Schema Documentation
- **D-04: YAML Schema Configurations** — Store per-dataset schema definitions in `configs/dataset_schemas/<dataset>.yaml` detailing columns, dtypes, attack class mappings, known feature gaps, and dataset description.
  — **Reversibility:** reversible.

### Train/Val/Test Splitting Policy
- **D-05: Unified 70/15/15 Stratified Splits with SHA-256 Audit Logs** — Generate canonical 70/15/15 splits stratified by attack class, writing row counts and SHA-256 hashes to `audit.json` (identical to Phase 1 CIC-IDS2017 discipline).
  — **Reversibility:** costly — canonical split hashes establish benchmark integrity.

### Attack Class Harmonization
- **D-06: Cyber Threat Meta-Categories** — In addition to binary and raw labels, map target attack types into unified cyber meta-categories:
  - `Benign`
  - `DoS_DDoS`
  - `Recon_Probe`
  - `Brute_Force`
  - `Exploit_Infiltration`
  - `Botnet`
  - `Web_Attack`
  - `Other_Attack`
  — **Reversibility:** costly — affects multi-class reporting in downstream evaluation.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Dataset Specs & Configurations
- `configs/cross_dataset_mapping.yaml` — Existing UNSW-NB15 to CIC-IDS2017 mapping definitions and unmappable features
- `src/features/cross_dataset_split.py` — Existing UNSW-NB15 loader and preprocessing implementation
- `tests/test_cross_dataset.py` — Current test fixtures and assertions for cross-dataset mapping
- `data/processed/splits/audit.json` — Phase 1 canonical split audit structure reference

</canonical_refs>

<deferred>
## Deferred Ideas

- Cross-dataset feature alignment beyond 11 features (explicitly scoped to Phase 6)
- Supervised transfer learning fine-tuning (Phase 7)
- Unsupervised domain adaptation via CORAL/DANN (Phase 8)
- Evasion hardening via adversarial training (Milestone v1.2)
</deferred>

