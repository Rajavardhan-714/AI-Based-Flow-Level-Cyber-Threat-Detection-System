---
phase: 05-multi-dataset-ingestion-schema-standardization
plan: "01"
subsystem: data-ingestion-schemas
tags: [schemas, yaml, tabular-ingestion, synthetic-fixtures, cyber-threat-taxonomy]

requires:
  - phase: 01-cross-dataset-generalization
    provides: cross_dataset_mapping.yaml specification and initial UNSW-NB15 alignment findings
provides:
  - Declarative YAML schema contracts for UNSW-NB15, CSE-CIC-IDS2018, NSL-KDD, and CIC-IoT-2023 under configs/dataset_schemas/
  - Complete mapping of 100% of raw attack classes across all 4 datasets to binary and the 8 standard cyber threat meta-categories
  - Zero-network synthetic mock dataset generators and multi-format disk serializers under tests/fixtures/synthetic_datasets.py
  - Comprehensive schema validation and fixture conformance test suite in tests/test_dataset_schemas.py
affects: [05-02-PLAN, 05-03-PLAN, phase-06-alignment, phase-07-transfer, phase-08-adaptation]

actuals:
  tokens: 14510
  tasks: 3
  commits: 3

plan_head_before: e7d63b1f592f9d1f2e80831ad162d53e998fdee7
plan_head_after: ab27c46f01428e8ebac4ed7e04d88d4d5c526104

tech-stack:
  added: []
  patterns: [Declarative YAML Schema Contracts, Synthetic Fixture Generation, 8-Class Cyber Threat Harmonization]

key-files:
  created:
    - configs/dataset_schemas/unsw_nb15.yaml
    - configs/dataset_schemas/cic_ids2018.yaml
    - configs/dataset_schemas/nsl_kdd.yaml
    - configs/dataset_schemas/ciciot2023.yaml
    - tests/fixtures/synthetic_datasets.py
    - tests/test_dataset_schemas.py
    - tests/fixtures/__init__.py
    - tests/__init__.py
  modified: []

key-decisions:
  - "Established immutable YAML schema definitions under configs/dataset_schemas/ documenting 100% of raw feature names, dtypes, target labels, and known feature gaps (D-04)."
  - "Harmonized all raw attack categories across UNSW-NB15 (10 classes), CIC-IDS2018 (15 classes), NSL-KDD (40 classes), and CICIOT2023 (34 classes) into binary and the 8 standard cyber meta-categories (Benign, DoS_DDoS, Recon_Probe, Brute_Force, Exploit_Infiltration, Botnet, Web_Attack, Other_Attack) (D-06)."
  - "Implemented offline synthetic dataset generators matching schema columns and native persistence formats (Parquet, CSV, headerless text) for sub-second, zero-network CI testing (D-01)."

patterns-established:
  - "Schema-first contract design: All data loaders in Plan 02 are bound directly to configs/dataset_schemas/*.yaml rather than hardcoded logic."
  - "Native-format disk simulation: save_mock_dataset_to_disk writes native file structures so downstream loaders and acquisition scripts test real IO pipelines without downloading gigabytes of raw data."

requirements-completed:
  - XDAT-02
  - XDAT-01

coverage:
  - id: D1
    description: "Declarative YAML schema contracts for UNSW-NB15, CIC-IDS2018, NSL-KDD, and CICIOT2023"
    requirement: "XDAT-02"
    verification:
      - kind: unit
        ref: "tests/test_dataset_schemas.py#test_all_schema_yaml_validity"
        status: pass
      - kind: unit
        ref: "tests/test_dataset_schemas.py#test_schema_files_exist"
        status: pass
    human_judgment: false
  - id: D2
    description: "Harmonization of all raw attack labels across 4 datasets into 8 canonical cyber meta-categories"
    requirement: "XDAT-02"
    verification:
      - kind: unit
        ref: "tests/test_dataset_schemas.py#test_attack_mapping_meta_categories"
        status: pass
    human_judgment: false
  - id: D3
    description: "Zero-network synthetic mock dataset generators matching exact schemas and persistence formats"
    requirement: "XDAT-01"
    verification:
      - kind: unit
        ref: "tests/test_dataset_schemas.py#test_mock_fixtures_generate_conforming_frames"
        status: pass
      - kind: unit
        ref: "tests/test_dataset_schemas.py#test_mock_fixture_file_persistence"
        status: pass
    human_judgment: false

duration: 10m
completed: 2026-11-05
status: complete
---

# Phase 05 Plan 01: Declarative Schemas and Synthetic Test Fixtures Summary

**Declarative YAML schema contracts and synthetic mock fixtures for UNSW-NB15, CSE-CIC-IDS2018, NSL-KDD, and CIC-IoT-2023 with 8-class cyber meta-category harmonization.**

## Performance

- **Duration:** 10 min
- **Started:** 2026-11-05T04:01:40Z
- **Completed:** 2026-11-05T04:11:45Z
- **Tasks:** 3
- **Files modified:** 8 created

## Accomplishments

- Delivered declarative YAML schema contracts under `configs/dataset_schemas/` capturing 100% of raw feature names, data types, and target columns across all 4 datasets (UNSW-NB15: 36 cols, CSE-CIC-IDS2018: 80 cols, NSL-KDD: 43 cols, CIC-IoT-2023: 47 cols).
- Mapped all disparate attack classes to binary (0/1) and the 8 unified cyber threat meta-categories (`Benign`, `DoS_DDoS`, `Recon_Probe`, `Brute_Force`, `Exploit_Infiltration`, `Botnet`, `Web_Attack`, `Other_Attack`) honoring decisions D-04 and D-06.
- Implemented lightweight synthetic mock generators and native-format disk persistence (`save_mock_dataset_to_disk`) in `tests/fixtures/synthetic_datasets.py` supporting zero-network offline CI testing (D-01).
- Developed comprehensive test suite in `tests/test_dataset_schemas.py` executing 6 automated unit checks in 2.04 seconds with 100% pass rate.

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end tracer schema and synthetic fixture for UNSW-NB15** - `2ad402a` (feat)
2. **Task 2: Declarative schema contracts for CIC-IDS2018, NSL-KDD, and CICIOT2023** - `56a61b2` (feat)
3. **Task 3: Synthetic mock dataset generators and comprehensive schema test suite** - `ab27c46` (feat)

**Plan metadata commit:** pending (docs: complete declarative schemas and synthetic test fixtures plan)

## Files Created/Modified

- `configs/dataset_schemas/unsw_nb15.yaml` - 36-column schema contract for UNSW-NB15 with 10 attack classes mapped
- `configs/dataset_schemas/cic_ids2018.yaml` - 80-column schema contract for CSE-CIC-IDS2018 with 15 attack classes and ingestion quirks documented
- `configs/dataset_schemas/nsl_kdd.yaml` - 43-column ordered schema contract for NSL-KDD with 40 classes mapped
- `configs/dataset_schemas/ciciot2023.yaml` - 47-column schema contract for CIC-IoT-2023 with 34 classes mapped
- `tests/fixtures/synthetic_datasets.py` - Synthetic mock dataset generators and native format serializers
- `tests/test_dataset_schemas.py` - Validation test suite for schema YAML syntax, key requirements, attack categories, and mock fixtures
- `tests/fixtures/__init__.py` - Fixture package initializer
- `tests/__init__.py` - Test package initializer

## Decisions Made

- Standardized protocol mapping to four canonical categories: `TCP`, `UDP`, `ICMP`, and `OTHER`.
- Mapped UNSW-NB15 `Generic` and CICIOT2023 `DNS_Spoofing`/`MITM-ArpSpoofing` to `Other_Attack` to maintain strict taxonomy boundaries.
- Formatted NSL-KDD mock disk persistence as headerless comma-separated text to faithfully replicate UNB distribution files (`KDDTrain+.txt`, `KDDTest+.txt`).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added workspace root path to test suite sys.path**

- **Found during:** Task 1 (Verification run)
- **Issue:** Running pytest directly on `tests/test_dataset_schemas.py` failed with `ModuleNotFoundError: No module named 'tests'`.
- **Fix:** Added `sys.path.insert(0, str(Path(__file__).resolve().parent.parent))` and created `tests/__init__.py`.
- **Files modified:** `tests/test_dataset_schemas.py`, `tests/__init__.py`
- **Verification:** Pytest collects and imports all test fixtures cleanly.
- **Committed in:** `2ad402a` (Task 1 commit)

Total deviations: 1 auto-fixed (Rule 3 - Blocking issue). Scope boundaries fully respected.

## Self-Check: PASSED

1. Created files exist:
   - `configs/dataset_schemas/unsw_nb15.yaml`: FOUND
   - `configs/dataset_schemas/cic_ids2018.yaml`: FOUND
   - `configs/dataset_schemas/nsl_kdd.yaml`: FOUND
   - `configs/dataset_schemas/ciciot2023.yaml`: FOUND
   - `tests/fixtures/synthetic_datasets.py`: FOUND
   - `tests/test_dataset_schemas.py`: FOUND
2. Commits exist in history:
   - `2ad402a`: FOUND
   - `56a61b2`: FOUND
   - `ab27c46`: FOUND
3. Automated test verification:
   - `.\.venv\Scripts\pytest tests/test_dataset_schemas.py -v`: 6 passed in 2.04s

## User Setup Required

None - no external service configuration required. All fixtures and schemas operate entirely offline.

## Next Phase Readiness

- All schema contracts and synthetic fixtures are established and validated.
- Ready for Plan 02: concrete dataset loader implementations (`src/data/loaders/`) adhering to the 5-column standard metadata interface and chunked streaming.
