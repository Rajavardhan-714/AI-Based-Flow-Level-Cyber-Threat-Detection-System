---
phase: 06-semantic-feature-alignment-engine
plan: "01"
subsystem: semantic-feature-alignment
tags: [feature-alignment, semantic-mapping, tcp-flags, iat-statistics, multi-dataset]

requires:
  - phase: 05-multi-dataset-ingestion-schema-standardization
    provides: Declarative dataset schemas and concrete loaders
provides:
  - Declarative alignment YAML contracts in configs/feature_alignments/ for all 4 target datasets
  - Expanded feature taxonomy expanding common feature set from 11 to 28-73 features per dataset
  - Domain proxy rules for TCP flag and IAT inference
  - Schema test suite in tests/test_feature_alignment_schemas.py verifying 17/17 tests
affects: [06-02-PLAN, 06-03-PLAN, phase-07-transfer, phase-08-adaptation]

actuals:
  tokens: 18500
  tasks: 3
  commits: 2

plan_head_before: 2a730c1
plan_head_after: a56dbd5

tech-stack:
  added: []
  patterns: [Four-Tier Feature Alignment Hierarchy, Declarative YAML Mapping, Protocol Proxy Inference]

key-files:
  created:
    - configs/feature_alignments/unsw_nb15.yaml
    - configs/feature_alignments/cic_ids2018.yaml
    - configs/feature_alignments/ciciot2023.yaml
    - configs/feature_alignments/nsl_kdd.yaml
    - tests/test_feature_alignment_schemas.py

key-decisions:
  - "Targeted CIC-IDS2017's 77-feature space as canonical reference ontology (D-01)."
  - "Categorized mappings into 4 explicit tiers: direct (Tier 1), derived mathematical (Tier 2), protocol domain proxy (Tier 3), and unmappable (Tier 4) (D-02)."
  - "Recovered 73 features (94.8% coverage) for CSE-CIC-IDS2018 by translating abbreviated headers."
  - "Expanded UNSW-NB15 from 11 raw features to 28 features (36.4% coverage) using state machine flags and jitter/timing proxies."
  - "Recovered 34 features (44.2% coverage) for CIC-IoT-2023 leveraging explicit bitflag counters and rate distributions."
  - "Derived 20 features (26.0% coverage) for NSL-KDD from connection duration, byte counts, and status flags."

requirements-completed:
  - ALIGN-01

verification-results:
  - "tests/test_feature_alignment_schemas.py: 17/17 tests passed in 0.57s"
---

# Plan 06-01 Summary: Semantic Feature Taxonomy & Declarative Alignment Specifications

Completed declarative feature alignment contracts across all 4 target datasets for Milestone v1.1 Phase 6.

## Accomplishments

1. **UNSW-NB15 Declarative Contract (`configs/feature_alignments/unsw_nb15.yaml`)**:
   - Expanded from 11 overlapping features in v1.0 to 28 features.
   - Formalized TCP flag inference (`SYN`, `FIN`, `RST`, `ACK`) from connection `state` and handshake latencies (`synack`, `ackdat`).
   - Derived IAT statistics from `sinpkt`, `dinpkt`, `sjit`, and `djit`.

2. **CSE-CIC-IDS2018 Declarative Contract (`configs/feature_alignments/cic_ids2018.yaml`)**:
   - Mapped 73 of 77 features (94.8% coverage) by systematically translating abbreviated CICFlowMeter headers (`Dst Port`, `Tot Fwd Pkts`, `Flow Byts/s`, `Init Fwd Win Byts`, etc.).

3. **CIC-IoT-2023 Declarative Contract (`configs/feature_alignments/ciciot2023.yaml`)**:
   - Mapped 34 features (44.2% coverage) utilizing explicit TCP bitflag indicators (`syn_flag_number`, `fin_flag_number`, `rst_flag_number`, `psh_flag_number`, `ack_flag_number`, `ece_flag_number`, `cwr_flag_number`), packet length statistics (`Min`, `Max`, `AVG`, `Std`), and throughput rates (`Rate`, `Srate`, `Drate`).

4. **NSL-KDD Declarative Contract (`configs/feature_alignments/nsl_kdd.yaml`)**:
   - Mapped 20 features (26.0% coverage) translating connection status codes (`flag`) into TCP handshake flags, byte throughput into packet approximations, and host counts into packet rate proxies.

5. **Schema Test Suite (`tests/test_feature_alignment_schemas.py`)**:
   - 17 unit tests validating schema syntax, tier declarations, target feature validity against CIC-IDS2017 ontology, and coverage thresholds per Decision D-05.

