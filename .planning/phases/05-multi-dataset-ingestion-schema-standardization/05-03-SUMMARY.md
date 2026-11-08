---
phase: 05-multi-dataset-ingestion-schema-standardization
plan: "03"
subsystem: dataset-split-auditing
tags: [stratified-splitter, sha256-audit, reproducibility, dataset-acquisition, cli]

requires:
  - phase: 05-multi-dataset-ingestion-schema-standardization
    provides: Concrete dataset loaders and declarative schemas (05-01, 05-02)
provides:
  - Deterministic 70/15/15 stratified partitioning with singleton-safe class isolation (split_dataset_stratified)
  - Cryptographic split audit logger producing audit.json with arithmetic checks and SHA-256 digests
  - End-to-end dataset acquisition CLI with public mirrors and zero-network mock fallback
  - Comprehensive verification test suite in tests/test_audit_reproducibility.py
affects: [phase-06-alignment, phase-07-transfer, phase-08-adaptation, phase-09-benchmark]

actuals:
  tokens: 16500
  tasks: 3
  commits: 3

plan_head_before: 08a5a1f
plan_head_after: 53a3267

tech-stack:
  added: []
  patterns: [Two-Step Stratified Splitter, Singleton Class Train Isolation, 64KB Chunked SHA-256 Hashing, Reconciled Split Audit Contract]

key-files:
  created:
    - src/data/splitters.py
    - src/data/audit.py
    - scripts/data/__init__.py
    - scripts/data/download_datasets.py
    - tests/test_audit_reproducibility.py
  modified:
    - src/data/loaders/__init__.py

key-decisions:
  - "Enforced 70/15/15 stratified split ratio across all target datasets (D-05)."
  - "Implemented singleton-safe class isolation: classes with <2 samples are routed to the training partition to avoid sklearn StratifiedShuffleSplit errors while maintaining zero train/val/test index overlap."
  - "Standardized split auditing in audit.json tracking raw counts, cleaned counts, dropped duplicates, split row totals, class distributions, arithmetic reconciliation, and SHA-256 hashes matching the Phase 1 benchmark standard."
  - "Provided download CLI in scripts/data/download_datasets.py with mirror fetchers and --mock fallback generating synthetic data offline."

patterns-established:
  - "Deterministic split reproducibility: identical random_state produces bit-for-bit identical parquet partitions and cryptographic hashes."
  - "Split audit contract: all future dataset splits generate audit.json alongside train/val/test parquets."

requirements-completed:
  - XDAT-01

verification-results:
  - "tests/test_audit_reproducibility.py: 9/9 tests passed in 6.63s"
  - "Full Phase 5 test suite (schemas + loaders + audit): 29/29 tests passed in 9.58s"
---

# Plan 05-03 Summary: Automated Dataset Acquisition & Split Auditing

Completed deterministic 70/15/15 stratified partitioning, cryptographic SHA-256 audit logging, and automated dataset acquisition CLI for Milestone v1.1 Phase 5.

## Accomplishments

1. **Deterministic 70/15/15 Stratified Splitter (`src/data/splitters.py`)**:
   - Implemented `split_dataset_stratified()` producing train (70%), validation (15%), and test (15%) partitions.
   - Enforces strict pairwise disjoint index sets across all splits.
   - Handles rare attack classes with counts < 2 by routing singletons into the training set, eliminating sklearn `ValueError` exceptions while preserving all rare attack signatures.

2. **Cryptographic SHA-256 Audit Logger (`src/data/audit.py`)**:
   - `compute_file_sha256()` computes 64KB streaming SHA-256 digests.
   - `generate_and_save_split_audit()` records raw rows, deduplicated rows, dropped duplicates, per-split counts, arithmetic reconciliation check, class distributions, and SHA-256 digests in `audit.json`.
   - `partition_and_persist_dataset()` provides an end-to-end pipeline: load -> deduplicate -> split -> persist parquets -> audit log.

3. **Automated Dataset Acquisition CLI (`scripts/data/download_datasets.py`)**:
   - Supports `--dataset [unsw_nb15|cic_ids2018|nsl_kdd|ciciot2023|all]`.
   - Implements mirror download routines for AWS S3 Open Data, UNB, and Hugging Face.
   - Provides `--mock` offline fallback generating conforming synthetic datasets without network calls.
   - Implements checksum verification logic.

4. **Reproducibility Test Suite (`tests/test_audit_reproducibility.py`)**:
   - 9 comprehensive tests verifying split disjointness, singleton safety, audit schema adherence, deterministic bit-for-bit reproducibility, and CLI mock execution.
   - All 9 tests passing.

