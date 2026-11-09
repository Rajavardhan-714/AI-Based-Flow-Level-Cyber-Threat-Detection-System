---
phase: 05-multi-dataset-ingestion-schema-standardization
plan: "02"
subsystem: data-ingestion-loaders
tags: [data-loaders, schema-standardization, chunked-streaming, stratified-subsampling, multi-dataset]

requires:
  - phase: 05-multi-dataset-ingestion-schema-standardization
    provides: declarative YAML schema contracts under configs/dataset_schemas/ and synthetic mock fixtures
provides:
  - BaseDatasetLoader abstract class defining unified ingestion and standard 5-column metadata contract
  - Concrete loaders for UNSW-NB15, CSE-CIC-IDS2018, NSL-KDD, and CIC-IoT-2023 with chunked streaming and mock fallback
  - Memory downcasting (float32/int32) and attack-preserving stratified subsampling with minority class protection floors
  - Comprehensive unit test suite in tests/test_dataset_loaders.py verifying schema conformance and sanitization
affects: [05-03-PLAN, phase-06-alignment, phase-07-transfer, phase-08-adaptation]

actuals:
  tokens: 14303
  tasks: 3
  commits: 3

plan_head_before: 7e18bb3ef87376044fa925c4efc8d626353d2bf2
plan_head_after: 0126802e3b8a6aebcf051ee2bc4b76e10db86f5f

tech-stack:
  added: []
  patterns: [Abstract Base Class Ingestion, 5-Column Metadata Standard, Chunked Streaming Sanitization, Minority Class Protection Floor Subsampling]

key-files:
  created:
    - src/data/__init__.py
    - src/data/loaders/__init__.py
    - src/data/loaders/base.py
    - src/data/loaders/unsw_nb15.py
    - src/data/loaders/cic_ids2018.py
    - src/data/loaders/nsl_kdd.py
    - src/data/loaders/ciciot2023.py
    - tests/test_dataset_loaders.py
  modified:
    - .gitignore

key-decisions:
  - "Strictly preserved all original raw dataset feature columns without modification or deletion, appending 5 standard metadata columns: label_raw, label_binary, label_multiclass, protocol_standard, source_dataset (D-02)."
  - "Enforced minority class protection floor in stratified subsampling (<100 samples retained 100%, and proportional quota floor for larger classes) to ensure rare attack classes are never starved (D-03)."
  - "Implemented streaming chunked ingestion (50,000 rows) with inline sanitization for CIC-IDS2018 and CICIOT2023, replacing 'Infinity' strings with NaN and filtering duplicate CSV header rows."
  - "Corrected raw dataset quirks in ingestion: 'Infilteration' typo normalized to 'Infiltration' in CIC-IDS2018 and trailing periods stripped in NSL-KDD class labels."

patterns-established:
  - "Standard metadata contract: Every loader returns a DataFrame containing all raw features plus label_raw (str), label_binary (int8), label_multiclass (8-class category), protocol_standard (TCP/UDP/ICMP/OTHER category), and source_dataset (str)."
  - "Offline mock resilience: Concrete loaders load from local files when present and seamlessly degrade to synthetic mock generators when offline or in CI runners."

requirements-completed:
  - XDAT-01

coverage:
  - id: L1
    description: "BaseDatasetLoader abstract class with standard 5-column metadata contract and stratified subsampling"
    requirement: "XDAT-01"
    verification:
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_base_loader_standardize_metadata"
        status: pass
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_base_loader_subsample_stratified"
        status: pass
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_base_loader_downcast_numeric_types"
        status: pass
    human_judgment: false
  - id: L2
    description: "Concrete UNSWNB15Loader supporting local Parquet loading and synthetic fallback"
    requirement: "XDAT-01"
    verification:
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_unsw_nb15_loader_real_or_mock"
        status: pass
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_unsw_nb15_loader_mock_fallback_toggle"
        status: pass
    human_judgment: false
  - id: L3
    description: "Concrete CICIDS2018Loader with chunked CSV streaming, header filtering, and inf coercion"
    requirement: "XDAT-01"
    verification:
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_cic2018_loader_mock_and_metadata"
        status: pass
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_cic2018_chunk_sanitization"
        status: pass
    human_judgment: false
  - id: L4
    description: "Concrete NSLKDDLoader with headerless text reading and class label period stripping"
    requirement: "XDAT-01"
    verification:
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_nsl_kdd_loader_mock_and_metadata"
        status: pass
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_nsl_kdd_loader_headerless_file_reading"
        status: pass
    human_judgment: false
  - id: L5
    description: "Concrete CICIOT2023Loader with streaming IoT flow ingestion and protocol indicator mapping"
    requirement: "XDAT-01"
    verification:
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_ciciot2023_loader_mock_and_metadata"
        status: pass
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_ciciot2023_protocol_mapping"
        status: pass
      - kind: unit
        ref: "tests/test_dataset_loaders.py#test_all_four_loaders_contract_conformance"
        status: pass
    human_judgment: false

duration: 15m
completed: 2026-11-05
status: complete
---

# Phase 05 Plan 02: Unified Dataset Loaders and Schema Standardization Summary

**Unified, memory-efficient dataset loaders for UNSW-NB15, CSE-CIC-IDS2018, NSL-KDD, and CIC-IoT-2023 emitting standardized flow metadata while preserving all raw feature dimensions.**

## Performance

- **Duration:** 15 min
- **Started:** 2026-11-05T04:13:25Z
- **Completed:** 2026-11-05T04:28:30Z
- **Tasks:** 3
- **Files modified:** 8 created, 1 modified

## Accomplishments

- Implemented `BaseDatasetLoader` (`src/data/loaders/base.py`) providing declarative schema parsing, mandatory 5-column standard metadata appending (`label_raw`, `label_binary`, `label_multiclass`, `protocol_standard`, `source_dataset`), float32/int32 downcasting, and attack-preserving stratified subsampling with minority class protection floors (<100 samples retained 100%) (D-02, D-03, D-06).
- Implemented `UNSWNB15Loader` (`src/data/loaders/unsw_nb15.py`) loading local Parquet files from `Data Sets/UNSW-NB15/` (257,673 rows, 36 features) and seamlessly falling back to synthetic mock generators when offline (D-01).
- Implemented `CICIDS2018Loader` (`src/data/loaders/cic_ids2018.py`) with chunked CSV streaming (50k rows), duplicate header line filtering (`Label == 'Label'`), numeric coercion converting 'Infinity' tokens to NaN, and normalizing the 'Infilteration' label typo.
- Implemented `NSLKDDLoader` (`src/data/loaders/nsl_kdd.py`) parsing headerless text files with 43 schema columns assigned, stripping trailing periods from class names, and standardizing protocols.
- Implemented `CICIOT2023Loader` (`src/data/loaders/ciciot2023.py`) streaming 47-column IoT network flows and normalizing protocol indicators to TCP/UDP/ICMP/OTHER.
- Built comprehensive unit test suite in `tests/test_dataset_loaders.py` with 14 automated tests executing in 4.17s with a 100% pass rate. Verified full backward compatibility across all 39 tests in the repository.

## Task Commits

Each task was committed atomically:

1. **Task 1: BaseDatasetLoader abstract class with metadata standardization and stratified subsampling** - `1a796a1` (feat)
2. **Task 2: Concrete loaders for UNSW-NB15 and CSE-CIC-IDS2018 with streaming sanitization** - `353ce3d` (feat)
3. **Task 3: Concrete loaders for NSL-KDD and CICIOT2023 with full loader test suite** - `0126802` (feat)

## Files Created/Modified

- `src/data/__init__.py` - Package initializer for data pipeline
- `src/data/loaders/__init__.py` - Package initializer exporting all 4 loaders and schema constants
- `src/data/loaders/base.py` - Abstract base loader class with metadata standardization and subsampling
- `src/data/loaders/unsw_nb15.py` - UNSW-NB15 concrete loader (Parquet and mock fallback)
- `src/data/loaders/cic_ids2018.py` - CSE-CIC-IDS2018 chunked streaming loader with CSV sanitization
- `src/data/loaders/nsl_kdd.py` - NSL-KDD headerless text loader with column mapping
- `src/data/loaders/ciciot2023.py` - CIC-IoT-2023 streaming loader with protocol indicator mapping
- `tests/test_dataset_loaders.py` - 14-test suite covering metadata contract, downcasting, subsampling, and sanitization
- `.gitignore` - Anchored `/data/` to root directory so `src/data/` source files are properly tracked

## Decisions Made

- Strictly preserved all raw dataset feature columns without modification or deletion, appending 5 standard metadata columns: `label_raw`, `label_binary`, `label_multiclass`, `protocol_standard`, and `source_dataset` (D-02).
- Enforced minority class protection floor in stratified subsampling (<100 samples retained 100%, and proportional quota floor for larger classes) to ensure rare attack classes are never starved (D-03).
- Implemented streaming chunked ingestion (50,000 rows) with inline sanitization for CIC-IDS2018 and CICIOT2023, replacing 'Infinity' strings with NaN and filtering duplicate CSV header rows.
- Standardized 'Infilteration' typo to 'Infiltration' in CIC-IDS2018 and stripped trailing periods from NSL-KDD labels.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Anchored data/ pattern to root in .gitignore**
- **Found during:** Task 1 (Staging)
- **Issue:** `.gitignore` contained an unanchored `data/` rule, which caused git to ignore the newly created `src/data/` source directory.
- **Fix:** Changed `data/` to `/data/` in `.gitignore` so only the root datasets directory is ignored while Python source package `src/data/` is tracked.
- **Files modified:** `.gitignore`
- **Commit:** `1a796a1` (Task 1 commit)

**2. [Rule 1 - Bug] Coerced IEEE inf strings to NaN in CIC-IDS2018 chunk sanitization**
- **Found during:** Task 2 (Unit testing)
- **Issue:** `pd.to_numeric('Infinity', errors='coerce')` produces IEEE `np.inf`, which failed `np.isnan()` checks in sanitization verification.
- **Fix:** Added `.replace([np.inf, -np.inf], np.nan)` in numeric coercion for CIC-IDS2018 and CICIOT2023 loaders.
- **Files modified:** `src/data/loaders/cic_ids2018.py`, `src/data/loaders/ciciot2023.py`
- **Commit:** `353ce3d` (Task 2 commit)

**3. [Rule 1 - Bug] Dynamic floor scaling in subsample_stratified for small sample_n**
- **Found during:** Task 2 (Testing real UNSW-NB15 dataset)
- **Issue:** Real UNSW-NB15 has 6 majority classes with >100 samples each; a rigid `min_floor=50` produced 300 rows minimum, exceeding `sample_n=200`.
- **Fix:** Scaled down `min_floor` when `remaining_quota < len(majority_classes) * 50` and allowed reduction down to 1 during quota reconciliation.
- **Files modified:** `src/data/loaders/base.py`
- **Commit:** `353ce3d` (Task 2 commit)

Total deviations: 3 auto-fixed (1 Rule 3 Blocking issue, 2 Rule 1 Bugs). Scope boundaries fully respected.

## Self-Check: PASSED

1. Created files exist on disk:
   - `src/data/__init__.py`: FOUND
   - `src/data/loaders/__init__.py`: FOUND
   - `src/data/loaders/base.py`: FOUND
   - `src/data/loaders/unsw_nb15.py`: FOUND
   - `src/data/loaders/cic_ids2018.py`: FOUND
   - `src/data/loaders/nsl_kdd.py`: FOUND
   - `src/data/loaders/ciciot2023.py`: FOUND
   - `tests/test_dataset_loaders.py`: FOUND
2. Commits exist in history:
   - `1a796a1`: FOUND
   - `353ce3d`: FOUND
   - `0126802`: FOUND
3. Automated test verification:
   - `.\.venv\Scripts\pytest tests/test_dataset_loaders.py -v`: 14 passed in 4.17s
   - `.\.venv\Scripts\pytest tests/ -v`: 39 passed in 24.84s

## User Setup Required

None - no external service configuration required. All loaders operate cleanly against local disk files or offline synthetic mock generators.

## Next Phase Readiness

- All four concrete loaders (`UNSWNB15Loader`, `CICIDS2018Loader`, `NSLKDDLoader`, `CICIOT2023Loader`) are verified and operational under the unified 5-column metadata contract.
- Ready for Plan 03: Canonical 70/15/15 stratified train/val/test partitioning with SHA-256 cryptographic audit logs (`audit.json`) and automated dataset acquisition CLI scripts (`scripts/data/`).
