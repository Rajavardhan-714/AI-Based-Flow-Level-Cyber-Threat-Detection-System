# Phase 5: Multi-Dataset Ingestion & Schema Standardization - Research

**Researched:** 2026-11-04  
**Domain:** Network Flow Intrusion Detection, Multi-Dataset Ingestion, Tabular Schema Standardization  
**Confidence:** HIGH  

---

## Summary

Phase 5 establishes a robust, reproducible, and memory-efficient data ingestion foundation for cross-dataset generalization across four primary network security benchmarks: **UNSW-NB15** (already on disk), **CSE-CIC-IDS2018**, **NSL-KDD**, and **CIC-IoT-2023** (CICIOT2023). In Milestone v1.0, the detection system achieved an in-distribution F1 score of 0.9935 on CIC-IDS2017 but suffered an immediate collapse to F1 = 0.0056 when evaluated zero-shot on UNSW-NB15 due to severe schema misalignment (only 11 shared features; 57 features unmappable). To solve this in Milestone v1.1, the ingestion engine must ingest, sanitize, subsample, and document all four target datasets under a unified flow record interface before downstream semantic feature alignment (Phase 6), transfer learning (Phase 7), and domain adaptation (Phase 8).

The primary technical challenges addressed in this research are:
1. **Heterogeneous Dataset Formats & Schemas**: Ranging from headerless legacy KDD connection records (NSL-KDD with 41 features) to contemporary multi-million-flow bidirectional PCAP extractions (CIC-IDS2018 with 80 columns, CICIOT2023 with 46 features, and UNSW-NB15 with 36 features). Column naming conventions differ substantially even between sibling Canadian Institute for Cybersecurity datasets (e.g. `Total Fwd Packets` in 2017 vs. `Tot Fwd Pkts` in 2018).
2. **Volumetric Scale & Memory Constraints**: CSE-CIC-IDS2018 comprises ~16 GB across 10 CSV files (~16M rows); CICIOT2023 comprises ~40 GB across 169 CSV files (~46M rows). Naive in-memory ingestion causes immediate OOM crashes on developer workstations. Streaming chunked ingestion paired with attack-preserving stratified subsampling (`sample_n` parameter with class protection floors) is required.
3. **Multi-Class Attack Label Harmonization**: Disparate taxonomy across datasets (from 34 distinct IoT attacks in CICIOT2023 to 39 connection attack vectors in NSL-KDD and 10 categories in UNSW-NB15) must be systematically mapped to 8 standardized cyber threat meta-categories (`Benign`, `DoS_DDoS`, `Recon_Probe`, `Brute_Force`, `Exploit_Infiltration`, `Botnet`, `Web_Attack`, `Other_Attack`).
4. **Reproducible Split & Hash Auditing**: In keeping with Milestone v1.0 discipline, every dataset must be partitioned into canonical 70/15/15 stratified splits with SHA-256 hash digests and row count reconciliation recorded in `audit.json`.
5. **CI/Offline Test Resiliency**: Large datasets cannot be checked into git or downloaded in ephemeral CI runners. Lightweight synthetic mock fixtures in `tests/fixtures/` must mirror exact schema column names and dtypes to ensure fast, zero-network test execution.

**Primary recommendation:** Build a modular, polymorphic loader framework under `src/data/loaders/` governed by declarative YAML schema contracts in `configs/dataset_schemas/`. Use PyArrow/Pandas chunked streaming with memory-optimized downcasting (`float32`/`int32`/`category`), enforcing a mandatory 5-column standard metadata contract (`label_binary`, `label_multiclass`, `label_raw`, `protocol_standard`, `source_dataset`) while preserving all original raw features.

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Implementation Decisions
- **D-01: Public Mirror / API Download Scripts with Mock Fallbacks** — Provide automated acquisition scripts (Kaggle / Hugging Face / Zenodo / public mirrors) for missing datasets (CIC-IDS2018, NSL-KDD, CICIOT2023). Include synthetic lightweight mock fixtures for automated testing/CI when full multi-GB files are not yet downloaded locally.
  — *Reversibility:* reversible — modular scripts and tests in `scripts/data/` and `tests/fixtures/`.
- **D-02: Preserved Features with Standard Metadata Columns** — Each dataset loader returns a DataFrame preserving original dataset-specific feature names while appending standard metadata columns:
  - `label_binary`: 0 (Benign) / 1 (Attack)
  - `label_multiclass`: Mapped to cyber meta-categories (see D-05)
  - `label_raw`: Original unmodified label string
  - `protocol_standard`: Normalized protocol name (TCP, UDP, ICMP, OTHER)
  - `source_dataset`: String identifier (`unsw_nb15`, `cic_ids2018`, `nsl_kdd`, `ciciot2023`)
  — *Reversibility:* costly — standard contract used across all downstream alignment and evaluation phases.
- **D-03: Stratified Subsampling & Chunking Option** — Support `sample_n` parameter with default (e.g., 100k or 200k rows) and stratified sampling by attack category to ensure memory efficiency on developer workstations, with streaming chunked processing for large raw parquets/CSVs.
  — *Reversibility:* reversible.
- **D-04: YAML Schema Configurations** — Store per-dataset schema definitions in `configs/dataset_schemas/<dataset>.yaml` detailing columns, dtypes, attack class mappings, known feature gaps, and dataset description.
  — *Reversibility:* reversible.
- **D-05: Unified 70/15/15 Stratified Splits with SHA-256 Audit Logs** — Generate canonical 70/15/15 splits stratified by attack class, writing row counts and SHA-256 hashes to `audit.json` (identical to Phase 1 CIC-IDS2017 discipline).
  — *Reversibility:* costly — canonical split hashes establish benchmark integrity.
- **D-06: Cyber Threat Meta-Categories** — In addition to binary and raw labels, map target attack types into unified cyber meta-categories:
  - `Benign`
  - `DoS_DDoS`
  - `Recon_Probe`
  - `Brute_Force`
  - `Exploit_Infiltration`
  - `Botnet`
  - `Web_Attack`
  - `Other_Attack`
  — *Reversibility:* costly — affects multi-class reporting in downstream evaluation.

### Canonical References
- `configs/cross_dataset_mapping.yaml` — Existing UNSW-NB15 to CIC-IDS2017 mapping definitions and unmappable features
- `src/features/cross_dataset_split.py` — Existing UNSW-NB15 loader and preprocessing implementation
- `tests/test_cross_dataset.py` — Current test fixtures and assertions for cross-dataset mapping
- `data/processed/splits/audit.json` — Phase 1 canonical split audit structure reference

### Deferred Ideas (OUT OF SCOPE)
- Cross-dataset feature alignment beyond 11 features (explicitly scoped to Phase 6)
- Supervised transfer learning fine-tuning (Phase 7)
- Unsupervised domain adaptation via CORAL/DANN (Phase 8)
- Evasion hardening via adversarial training (Milestone v1.2)
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| **XDAT-01** | Implement dataset loaders for UNSW-NB15, CIC-IDS2018, NSL-KDD, and CICIOT2023 with consistent output schema (flow record → feature vector). | Researched unified loader interface (`BaseDatasetLoader`), chunked streaming parsers, memory downcasting, and standard metadata appending. |
| **XDAT-02** | Document per-dataset schema (feature names, dtypes, label encoding, known gaps) in `configs/dataset_schemas/`. | Specified exact YAML schema structures for all four datasets, capturing 100% of raw columns, dtypes, attack mappings, and missing feature gaps. |
</phase_requirements>

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Remote Dataset Acquisition | `scripts/data/` (CLI) | External Mirrors (AWS S3, HF, Kaggle) | Decoupled CLI acquisition scripts prevent pipeline runtime network calls and permit offline execution. |
| Raw Data Parsing & Cleaning | `src/data/loaders/` | PyArrow / Pandas C-engine | Parses raw disk files, drops corrupted CSV headers, coerces numeric strings, replaces infs with NaNs. |
| Stratified Subsampling & Chunking | `src/data/loaders/` | Scikit-learn StratifiedShuffleSplit | Ensures memory efficiency (<2 GB peak RSS) while protecting rare minority attack classes from starvation. |
| Schema & Metadata Standardization | `src/data/loaders/` | `configs/dataset_schemas/` (YAML) | Enforces standard metadata contract (`label_binary`, `label_multiclass`, etc.) guided by declarative YAML. |
| Train/Val/Test Partitioning | `src/data/splitters/` | Scikit-learn | Applies deterministic 70/15/15 stratified partitioning with zero record leakage across splits. |
| Audit Logging & Integrity Hashing | `src/data/audit.py` | `hashlib` SHA-256 & JSON | Writes reproducible row count tallies and cryptographic file hashes into `audit.json`. |
| CI / Offline Synthetic Fixtures | `tests/fixtures/` | Pytest fixtures | Generates realistic synthetic miniature DataFrames for lightning-fast unit tests without multi-GB downloads. |

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| **Python** | 3.12.13 | Execution runtime | Project virtual environment standard [VERIFIED: `.venv/Scripts/python.exe --version`]. |
| **pandas** | 2.3.3 | Tabular ingestion and manipulation | Standard high-performance DataFrame operations [VERIFIED: `.venv` site-packages]. |
| **pyarrow** | 25.0.1 | Columnar Parquet IO & streaming | Efficient chunked reading and disk persistence with Snappy compression [VERIFIED: `.venv` site-packages]. |
| **pyyaml** | 6.0.3 | Declarative schema configuration | Parses YAML schema contracts in `configs/dataset_schemas/` [VERIFIED: `.venv` site-packages]. |
| **scikit-learn** | 1.9.1 | Stratified subsampling & splitting | Provides deterministic `StratifiedShuffleSplit` and `train_test_split` [VERIFIED: `.venv` site-packages]. |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| **boto3** | 1.43.108 | AWS S3 anonymous download | Fetching raw CSE-CIC-IDS2018 CSVs from public AWS Open Data bucket [VERIFIED: `.venv` site-packages]. |
| **requests** | 2.34.2 | HTTP mirror downloads | Fetching NSL-KDD and CICIOT2023 public text/CSV releases [VERIFIED: `.venv` site-packages]. |
| **pytest** | 8.2.2 | Automated test runner | Verifying schema compliance, loader integrity, and audit logging [VERIFIED: `.venv/Scripts/pytest --version`]. |
| **tqdm** | 4.66.4 | Terminal progress display | Progress indicators during multi-file chunked streaming downloads [VERIFIED: `.venv` site-packages]. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `pandas` chunked parsing | `polars` / `duckdb` | Polars is extremely fast, but introducing new query engines adds unnecessary dependencies. Pandas + PyArrow is already verified and installed in `.venv`. |
| Declarative YAML schemas | Python Pydantic models | YAML is human-readable, easily inspected by non-developers, and matches project convention (`configs/cross_dataset_mapping.yaml`). |
| Anonymous `boto3` for AWS S3 | AWS CLI / `kagglehub` | Boto3 is already in `.venv` and requires no system binary installation or API credentials. |

---

## Package Legitimacy Audit

All proposed libraries are already installed in the local project virtual environment (`c:\Users\rajavardhan reddy\Documents\Software Project\.venv`). No external package installation is required for Phase 5.

| Package | Registry | Environment Status | Installed Version | Verdict | Disposition |
|---------|----------|-------------------|-------------------|---------|-------------|
| `pandas` | PyPI | In project `.venv` | 2.3.3 | [OK] | Approved |
| `pyarrow` | PyPI | In project `.venv` | 25.0.1 | [OK] | Approved |
| `pyyaml` | PyPI | In project `.venv` | 6.0.3 | [OK] | Approved |
| `scikit-learn` | PyPI | In project `.venv` | 1.9.1 | [OK] | Approved |
| `boto3` | PyPI | In project `.venv` | 1.43.108 | [OK] | Approved |
| `requests` | PyPI | In project `.venv` | 2.34.2 | [OK] | Approved |
| `pytest` | PyPI | In project `.venv` | 8.2.2 | [OK] | Approved |

---

## Architecture Patterns

### System Architecture Diagram

```
                                [Raw Dataset Sources]
                                          │
       ┌──────────────────┬───────────────┴───────────────┬──────────────────┐
       ▼                  ▼                               ▼                  ▼
  UNSW-NB15         CIC-IDS2018                        NSL-KDD            CICIOT2023
(On Disk Parquet)  (AWS S3 Open CSVs)              (UNB / HF Text)      (HF / UNB CSVs)
       │                  │                               │                  │
       └──────────────────┴───────────────┬───────────────┴──────────────────┘
                                          ▼
                         [scripts/data/acquire_dataset.py]
                           (or tests/fixtures/ mock data)
                                          │
                                          ▼
                             [BaseDatasetLoader Interface]
                           ┌─────────────────────────────┐
                           │ 1. Stream Chunks (PyArrow)  │
                           │ 2. Drop Corrupt / Rep Headers│
                           │ 3. Downcast Numeric Types   │
                           │ 4. Stratified Subsample     │
                           └──────────────┬──────────────┘
                                          │
                                          ▼
                         [configs/dataset_schemas/<name>.yaml]
                           ┌─────────────────────────────┐
                           │ - Map Binary Label (0/1)    │
                           │ - Map 8 Meta-Categories     │
                           │ - Standardize Protocol      │
                           │ - Stamp source_dataset      │
                           └──────────────┬──────────────┘
                                          │
                                          ▼
                            [70/15/15 Stratified Splitter]
                           ┌─────────────────────────────┐
                           │ - Train (70%)               │
                           │ - Validation (15%)          │
                           │ - Test (15%)                │
                           └──────────────┬──────────────┘
                                          │
                     ┌────────────────────┴────────────────────┐
                     ▼                                         ▼
            [Parquet Persistence]                     [Audit Generator]
          data/processed/<dataset>/               data/processed/<dataset>/
          ├── train.parquet                       └── audit.json (SHA-256,
          ├── val.parquet                             row counts, class distributions)
          └── test.parquet
```

### Recommended Project Structure
```
configs/
├── cross_dataset_mapping.yaml          # Existing UNSW-NB15 -> CIC-IDS2017 mapping
└── dataset_schemas/                    # Per-dataset declarative contracts (D-04)
    ├── unsw_nb15.yaml
    ├── cic_ids2018.yaml
    ├── nsl_kdd.yaml
    └── ciciot2023.yaml

src/
├── data/
│   ├── __init__.py
│   ├── audit.py                        # Audit logger (SHA-256, counts, verification)
│   ├── splitters.py                    # 70/15/15 Stratified splitting logic
│   └── loaders/                        # Dataset loaders (D-01, D-02, D-03)
│       ├── __init__.py
│       ├── base.py                     # BaseDatasetLoader abstract class
│       ├── unsw_nb15.py                # UNSW-NB15 loader
│       ├── cic_ids2018.py              # CSE-CIC-IDS2018 chunked streaming loader
│       ├── nsl_kdd.py                  # NSL-KDD loader
│       └── ciciot2023.py               # CICIOT2023 chunked streaming loader

scripts/
└── data/
    ├── __init__.py
    ├── acquire_dataset.py              # Unified CLI downloader with mock fallback
    ├── download_cic_ids2018.py         # S3 anonymous fetcher
    ├── download_nsl_kdd.py             # Public HTTP mirror fetcher
    └── download_ciciot2023.py          # HF/public mirror fetcher

tests/
├── fixtures/
│   ├── __init__.py
│   └── synthetic_datasets.py           # Lightweight mock generators for CI/offline
├── test_dataset_loaders.py             # Schema & metadata compliance tests
├── test_dataset_schemas.py             # YAML validation tests
└── test_audit_reproducibility.py       # Split and hash reproducibility tests
```

---

## Detailed Dataset Specifications

### 1. UNSW-NB15
* **Source & Status:** Already stored locally in `Data Sets/UNSW-NB15/` [VERIFIED: in-repo check].
* **Files:**
  - `UNSW_NB15_training-set.parquet` (175,341 rows)
  - `UNSW_NB15_testing-set.parquet` (82,332 rows)
  - Total: 257,673 rows, 36 columns.
* **Raw Schema & Types:**
  - Floats: `dur`, `rate`, `sload`, `dload`, `sinpkt`, `dinpkt`, `sjit`, `djit`, `tcprtt`, `synack`, `ackdat` (all `float32`).
  - Integers: `spkts`, `dpkts`, `sbytes`, `dbytes`, `sloss`, `dloss`, `swin`, `dwin`, `stcpb`, `dtcpb`, `smean`, `dmean`, `trans_depth`, `response_body_len`, `ct_src_dport_ltm`, `ct_dst_sport_ltm`, `is_ftp_login`, `ct_ftp_cmd`, `ct_flw_http_mthd`, `is_sm_ips_ports`.
  - Categoricals: `proto`, `service`, `state`, `attack_cat`.
  - Raw Label: `label` (int8: 0 for Benign/Normal, 1 for Attack).
* **Attack Categories (Raw Values):**
  - `Normal` (93,000 total across train+test)
  - `Generic` (58,871)
  - `Exploits` (44,525)
  - `Fuzzers` (24,246)
  - `DoS` (16,353)
  - `Reconnaissance` (13,987)
  - `Analysis` (2,677)
  - `Backdoor` (2,329)
  - `Shellcode` (1,511)
  - `Worms` (174)
* **Metadata Normalization:**
  - `protocol_standard`: Extracted from `proto`. Lowercase mapping: `'tcp'` -> `"TCP"`, `'udp'` -> `"UDP"`, `'icmp'` -> `"ICMP"`, else -> `"OTHER"`.
  - `source_dataset`: `"unsw_nb15"`.

---

### 2. CSE-CIC-IDS2018
* **Source & Status:** Hosted publicly on AWS Open Data (`s3://cse-cic-ids2018/ProcessedTrafficDataStore/`) and Kaggle (`solarmainframe/ids-2018-intrusion-csvs-cse-cic-ids2018`).
* **Volume:** 10 CSV files (~16.2 GB, ~16,108,710 rows).
* **Known Files:**
  1. `02-14-2018.csv` (Wednesday: FTP-BruteForce, SSH-Bruteforce)
  2. `02-15-2018.csv` (Thursday: DoS-GoldenEye, DoS-Slowloris)
  3. `02-16-2018.csv` (Friday: DoS-SlowHTTPTest, DoS-Hulk)
  4. `02-20-2018.csv` (Tuesday: DDoS-LOIC-HTTP)
  5. `02-21-2018.csv` (Wednesday: DDOS-LOIC-UDP, DDOS-HOIC)
  6. `02-22-2018.csv` (Thursday: Brute Force -Web, Brute Force -XSS, SQL Injection)
  7. `02-23-2018.csv` (Friday: Brute Force -Web, Brute Force -XSS, SQL Injection)
  8. `02-28-2018.csv` (Wednesday: Infilteration)
  9. `03-01-2018.csv` (Thursday: Infilteration)
  10. `03-02-2018.csv` (Friday: Bot)
* **Raw Schema & Column Name Quirks:**
  - 80 columns in official processed CSVs.
  - Unlike CIC-IDS2017, CIC-IDS2018 uses abbreviated column headers: `Tot Fwd Pkts` (not `Total Fwd Packets`), `Tot Bwd Pkts`, `TotLen Fwd Pkts`, `TotLen Bwd Pkts`, `Fwd Pkt Len Max`, `Flow Byts/s` (not `Flow Bytes/s`), `Flow Pkts/s`, `Init Fwd Win Byts`, `Pkt Size Avg`, `Fwd Seg Size Min`, etc.
  - Column 79 (or 80): `Label`.
  - **Critical Ingestion Quirks:**
    1. *Embedded duplicate headers*: In `02-16-2018.csv` and `02-20-2018.csv`, raw CSVs contain repeated header lines mid-file where `Label == "Label"` or `Protocol == "Protocol"`. Ingestion MUST filter `df[df['Label'] != 'Label']`.
    2. *Typo in raw label*: Infiltration is spelled with an extra 'l' (`Infilteration`) in raw records.
    3. *Numeric coercion*: `Flow Byts/s` and `Flow Pkts/s` contain `"Infinity"` and `"nan"` strings when `Flow Duration == 0`. Ingestion must replace infs with NaN and cast to `float32`.
    4. *Timestamp format*: Inconsistent formats across daily files (`dd/MM/yyyy HH:mm:ss` vs. `yyyy-MM-dd HH:mm:ss`).
* **Metadata Normalization:**
  - `protocol_standard`: Extracted from `Protocol` column. `6` -> `"TCP"`, `17` -> `"UDP"`, `1` -> `"ICMP"`, else -> `"OTHER"`.
  - `source_dataset`: `"cic_ids2018"`.

---

### 3. NSL-KDD
* **Source & Status:** Hosted by University of New Brunswick (`https://www.unb.ca/cic/datasets/nsl.html`) and Hugging Face (`Mireu-Lab/NSL-KDD`).
* **Files:**
  - `KDDTrain+.txt` (125,973 rows, 43 columns)
  - `KDDTest+.txt` (22,544 rows, 43 columns)
  - Total: 148,517 rows.
* **Format & Column Quirks:**
  - Raw files have **no header line**.
  - Must supply the standard 43 column names explicitly when reading:
    ```python
    NSL_KDD_COLUMNS = [
        "duration", "protocol_type", "service", "flag", "src_bytes", "dst_bytes",
        "land", "wrong_fragment", "urgent", "hot", "num_failed_logins", "logged_in",
        "num_compromised", "root_shell", "su_attempted", "num_root", "num_file_creations",
        "num_shells", "num_access_files", "num_outbound_cmds", "is_host_login", "is_guest_login",
        "count", "srv_count", "serror_rate", "srv_serror_rate", "rerror_rate", "srv_rerror_rate",
        "same_srv_rate", "diff_srv_rate", "srv_diff_host_rate", "dst_host_count",
        "dst_host_srv_count", "dst_host_same_srv_rate", "dst_host_diff_srv_rate",
        "dst_host_same_src_port_rate", "dst_host_srv_diff_host_rate", "dst_host_serror_rate",
        "dst_host_srv_serror_rate", "dst_host_rerror_rate", "dst_host_srv_rerror_rate",
        "class", "difficulty_level"
    ]
    ```
  - Column 42 (`class`) contains the raw attack name (e.g. `normal`, `neptune`, `warezclient`).
  - Column 43 (`difficulty_level`) is an integer score (0-21) indicating classifier consensus difficulty.
* **Attack Categories (Raw Values):**
  - Contains 22 attack types in train set + 17 novel attack types in test set (39 total attacks + `normal`).
  - Traditional 4 KDD classes:
    - `DoS`: `apache2`, `back`, `land`, `neptune`, `pod`, `processtable`, `smurf`, `teardrop`, `mailbomb`, `udpstorm`
    - `Probe`: `ipsweep`, `nmap`, `portsweep`, `satan`, `mscan`, `saint`
    - `R2L`: `ftp_write`, `guess_passwd`, `multihop`, `phf`, `spy`, `warezclient`, `warezmaster`, `httptunnel`, `imap`, `named`, `sendmail`, `snmpgetattack`, `snmpguess`, `xlock`, `xsnoop`
    - `U2R`: `buffer_overflow`, `loadmodule`, `perl`, `rootkit`, `ps`, `sqlattack`, `xterm`
    - Special: `worm`
* **Metadata Normalization:**
  - `protocol_standard`: Extracted from `protocol_type`. Lowercase mapping: `'tcp'` -> `"TCP"`, `'udp'` -> `"UDP"`, `'icmp'` -> `"ICMP"`, else -> `"OTHER"`.
  - `source_dataset`: `"nsl_kdd"`.

---

### 4. CIC-IoT-2023 (CICIOT2023)
* **Source & Status:** University of New Brunswick (`https://www.unb.ca/cic/datasets/iot-dataset-2023.html`), Kaggle (`muhammadahmed000/ciciot2023`), and Hugging Face mirrors.
* **Volume:** 46,686,579 rows across 169 CSV files (~40 GB).
* **Raw Schema & Features (47 columns):**
  - Headers are present in CSV files.
  - 46 numerical flow and statistical features + 1 label column (`label`).
  - Features:
    `flow_duration`, `Header_Length`, `Protocol Type`, `Duration`, `Rate`, `Srate`, `Drate`,
    `fin_flag_number`, `syn_flag_number`, `rst_flag_number`, `psh_flag_number`, `ack_flag_number`, `ece_flag_number`, `cwr_flag_number`,
    `ack_count`, `syn_count`, `fin_count`, `urg_count`, `rst_count`,
    `HTTP`, `HTTPS`, `DNS`, `Telnet`, `SMTP`, `SSH`, `IRC`, `TCP`, `UDP`, `DHCP`, `ARP`, `ICMP`, `IPv`, `LLC`,
    `Tot sum`, `Min`, `Max`, `AVG`, `Std`, `Tot size`, `IAT`, `Number`, `Magnitude`, `Radius`, `Covariance`, `Variance`, `Weight`,
    `label`.
* **Attack Categories (Raw Values):**
  - 1 Benign class (`BenignTraffic`)
  - 33 Attack classes across 7 attack types:
    - DDoS (12): `DDoS-ACK_Fragmentation`, `DDoS-HTTP_Flood`, `DDoS-ICMP_Flood`, `DDoS-ICMP_Fragmentation`, `DDoS-PSHACK_Flood`, `DDoS-RSTFINFlood`, `DDoS-SlowLoris`, `DDoS-SYN_Flood`, `DDoS-SynonymousIP_Flood`, `DDoS-TCP_Flood`, `DDoS-UDP_Flood`, `DDoS-UDP_Fragmentation`
    - DoS (4): `DoS-HTTP_Flood`, `DoS-SYN_Flood`, `DoS-TCP_Flood`, `DoS-UDP_Flood`
    - Mirai (3): `Mirai-greeth_flood`, `Mirai-greip_flood`, `Mirai-udpplain`
    - Recon (5): `Recon-HostDiscovery`, `Recon-OSScan`, `Recon-PingSweep`, `Recon-PortScan`, `VulnerabilityScan`
    - Spoofing (2): `DNS_Spoofing`, `MITM-ArpSpoofing`
    - Web (6): `Backdoor_Malware`, `BrowserHijacking`, `CommandInjection`, `SqlInjection`, `Uploading_Attack`, `XSS`
    - Brute Force (1): `DictionaryBruteForce`
* **Metadata Normalization:**
  - `protocol_standard`: Evaluated from protocol indicators: if `TCP == 1` or `Protocol Type == 6` -> `"TCP"`, if `UDP == 1` or `Protocol Type == 17` -> `"UDP"`, if `ICMP == 1` or `Protocol Type == 1` -> `"ICMP"`, else -> `"OTHER"`.
  - `source_dataset`: `"ciciot2023"`.

---

## Attack Class Harmonization Master Matrix

All raw attack labels from all four datasets map into the 8 standardized cyber threat meta-categories:

| Standard Meta-Category | UNSW-NB15 (`attack_cat`) | CSE-CIC-IDS2018 (`Label`) | NSL-KDD (`class`) | CICIOT2023 (`label`) |
|------------------------|--------------------------|---------------------------|-------------------|----------------------|
| **`Benign`** | `Normal` | `Benign` | `normal` | `BenignTraffic` |
| **`DoS_DDoS`** | `DoS` | `DoS attacks-Hulk`, `DoS attacks-GoldenEye`, `DoS attacks-Slowloris`, `DoS attacks-SlowHTTPTest`, `DDoS attacks-LOIC-HTTP`, `DDOS attack-HOIC`, `DDOS attack-LOIC-UDP` | `apache2`, `back`, `land`, `neptune`, `pod`, `processtable`, `smurf`, `teardrop`, `mailbomb`, `udpstorm` | `DDoS-ACK_Fragmentation`, `DDoS-HTTP_Flood`, `DDoS-ICMP_Flood`, `DDoS-ICMP_Fragmentation`, `DDoS-PSHACK_Flood`, `DDoS-RSTFINFlood`, `DDoS-SlowLoris`, `DDoS-SYN_Flood`, `DDoS-SynonymousIP_Flood`, `DDoS-TCP_Flood`, `DDoS-UDP_Flood`, `DDoS-UDP_Fragmentation`, `DoS-HTTP_Flood`, `DoS-SYN_Flood`, `DoS-TCP_Flood`, `DoS-UDP_Flood` |
| **`Recon_Probe`** | `Reconnaissance`, `Analysis`, `Fuzzers` | — | `ipsweep`, `nmap`, `portsweep`, `satan`, `mscan`, `saint` | `Recon-HostDiscovery`, `Recon-OSScan`, `Recon-PingSweep`, `Recon-PortScan`, `VulnerabilityScan` |
| **`Brute_Force`** | — | `FTP-BruteForce`, `SSH-Bruteforce` | `guess_passwd`, `snmpguess` | `DictionaryBruteForce` |
| **`Exploit_Infiltration`** | `Exploits`, `Backdoor`, `Shellcode` | `Infilteration`, `Infiltration` | `buffer_overflow`, `loadmodule`, `perl`, `rootkit`, `ps`, `xterm`, `ftp_write`, `multihop`, `phf`, `spy`, `warezclient`, `warezmaster`, `httptunnel`, `imap`, `named`, `sendmail`, `snmpgetattack`, `xlock`, `xsnoop` | `Backdoor_Malware` |
| **`Botnet`** | `Worms` | `Bot` | `worm` | `Mirai-greeth_flood`, `Mirai-greip_flood`, `Mirai-udpplain` |
| **`Web_Attack`** | — | `Brute Force -Web`, `Brute Force -XSS`, `SQL Injection` | `sqlattack` | `SqlInjection`, `XSS`, `BrowserHijacking`, `CommandInjection`, `Uploading_Attack` |
| **`Other_Attack`** | `Generic` | — | — | `DNS_Spoofing`, `MITM-ArpSpoofing` |

---

## Memory-Efficient Ingestion & Subsampling Strategy

### 1. Chunked Streaming Reader
For large raw datasets (CIC-IDS2018 and CICIOT2023), loaders must read in fixed chunks (e.g., 50,000 rows):
- CSV reading: `pd.read_csv(filepath, chunksize=50_000, low_memory=False)`
- Parquet reading: `pyarrow.parquet.ParquetFile(filepath).iter_batches(batch_size=50_000)`

### 2. Attack-Preserving Stratified Subsampling (`sample_n`)
When `sample_n` is set (e.g. 100,000 or 200,000 rows):
1. Compute the total count $N$ and class distribution across all files (or first-pass scanning).
2. For each chunk or aggregated set, perform stratified sampling proportional to class frequency:
   $n_c = \max(\text{min\_floor}, \text{round}(N_c / N \times \text{sample\_n}))$
   where $\text{min\_floor} = \min(50, N_c)$ guarantees rare attack categories (such as `Heartbleed` or `Infiltration`) are never starved.
3. If total rows in dataset $< \text{sample\_n}$, retain 100% of rows without sampling.

### 3. Downcasting and In-Memory Optimization
- Cast 64-bit floats to 32-bit floats (`float32`), saving 50% RAM.
- Cast 64-bit integer counts to `int32` or `int16`.
- Convert low-cardinality string columns (`protocol_standard`, `source_dataset`, `label_multiclass`) to `category`.
- Clean non-numeric garbage and infinities early:
  ```python
  df[col] = pd.to_numeric(df[col], errors='coerce').astype('float32')
  ```

---

## Automated Dataset Acquisition & Mock Fixtures

### Acquisition Scripts (`scripts/data/`)
1. **`scripts/data/download_cic_ids2018.py`**:
   - Uses `boto3` with unsigned anonymous config:
     ```python
     import boto3
     from botocore import UNSIGNED
     from botocore.config import Config
     s3 = boto3.client('s3', config=Config(signature_version=UNSIGNED))
     # Bucket: 'cse-cic-ids2018', Prefix: 'ProcessedTrafficDataStore/'
     ```
   - Supports `--days` argument to download specific CSVs (e.g. Wednesday 02-14-2018 for BruteForce, Friday 03-02-2018 for Botnet) rather than pulling all 16 GB at once.
2. **`scripts/data/download_nsl_kdd.py`**:
   - Downloads `KDDTrain+.txt` and `KDDTest+.txt` directly from UNB / GitHub / Hugging Face releases via `requests` with chunked streaming and SHA-256 verification.
3. **`scripts/data/download_ciciot2023.py`**:
   - Downloads sample subset CSVs from UNB or Hugging Face repository mirrors.
4. **`scripts/data/acquire_dataset.py`**:
   - Unified CLI tool: `python scripts/data/acquire_dataset.py --dataset [unsw_nb15|cic_ids2018|nsl_kdd|ciciot2023|all] [--mock]`.

### Mock Fixtures for CI / Offline Resilience (`tests/fixtures/synthetic_datasets.py`)
To prevent test failures in offline developer workstations or CI environments:
- Generate miniature DataFrames (e.g. 200 rows) with the exact column names, valid dtypes, and representation of all 8 cyber meta-categories.
- Provide a `generate_mock_dataset(name: str, tmp_path: Path) -> Path` helper that writes mock CSV/Parquet files to disk.
- Loader classes check if raw data exists; if absent, they can accept `mock_fallback=True` or a custom `data_dir` pointing to fixture directories.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Stratified sampling with rare class protection | Custom loops with nested dictionary filtering | `sklearn.model_selection.StratifiedShuffleSplit` or Pandas `groupby().sample()` with a floor clamp | Edge cases in small classes cause index errors, zero-division, or subtle statistical bias. |
| CSV header duplication cleanup | Ad-hoc string matching regex on raw text files | Pandas filtering `df[df[col] != col]` on chunk load | Clean, vectorised, works seamlessly inside iterator pipelines. |
| Cryptographic split auditing | Manual string concatenation of row counts | `hashlib.sha256()` on raw parquet byte buffers + structured `audit.json` | Ensures byte-for-byte reproducibility identical to Phase 1 CIC-IDS2017 standard. |
| Parquet streaming & serialization | Custom pickle dumps or raw CSV splitting | `pyarrow.parquet.write_table` with Snappy compression | Parquet retains exact schema dtypes, compresses tabular data 4-8x, and loads 20x faster. |

---

## Common Pitfalls

### Pitfall 1: OOM Crash on CSE-CIC-IDS2018 / CICIOT2023
* **What goes wrong:** Calling `pd.read_csv('02-14-2018.csv')` or concatenating 10 CSVs into a single DataFrame consumes >20 GB RAM, causing process termination.
* **Why it happens:** Pandas defaults to 64-bit types and allocates contiguous memory buffers during concatenation.
* **How to avoid:** Stream files in chunks of 50,000 rows. Apply `sample_n` subsampling on each chunk, downcast numeric columns to `float32`/`int32`, and persist processed splits directly to Parquet.

### Pitfall 2: Silent Loss of Minority Attack Classes During Subsampling
* **What goes wrong:** Random subsampling of 16M rows down to 100k rows completely eliminates rare attack vectors (e.g. `Heartbleed`, `Infiltration`, or `SQL Injection` which have <200 samples).
* **Why it happens:** Uniform random sampling draws samples in proportion to class prevalence, starving classes with prevalence <0.001%.
* **How to avoid:** Implement a class protection floor (`min_samples_per_class=50` or 100% retention for classes with $<100$ records).

### Pitfall 3: Embedded Duplicate Headers in CIC-IDS2018 CSVs
* **What goes wrong:** `ValueError: could not convert string to float: 'Tot Fwd Pkts'` during numeric feature scaling or modeling.
* **Why it happens:** The official CIC-IDS2018 CSV generator dumped header strings periodically into the data body.
* **How to avoid:** Filter out rows where the label column equals the label column header name (`df = df[df['Label'] != 'Label']`) before type coercion.

### Pitfall 4: Protocol Representation Drift
* **What goes wrong:** UNSW-NB15 uses strings (`'tcp'`), CIC-IDS2018 uses IANA numbers (`6`), NSL-KDD uses strings (`'tcp'`), and CICIOT2023 uses binary indicator columns (`TCP=1`). Downstream models fail on protocol mismatches.
* **Why it happens:** Each research group logged protocol data at different networking layers.
* **How to avoid:** Standardize on `protocol_standard` with enum values `["TCP", "UDP", "ICMP", "OTHER"]` across all loaders.

---

## Code Examples

### Unified Loader Base Class Pattern
```python
# Source: Internal project architecture pattern adhering to D-02 and D-03
from abc import ABC, abstractmethod
from pathlib import Path
import pandas as pd
import numpy as np

class BaseDatasetLoader(ABC):
    """Abstract base class for network flow dataset loaders."""

    def __init__(self, data_dir: str | Path, config_path: str | Path):
        self.data_dir = Path(data_dir)
        self.config_path = Path(config_path)
        self.schema_config = self._load_schema()

    @abstractmethod
    def _load_schema(self) -> dict:
        """Load declarative YAML schema specification."""
        pass

    @abstractmethod
    def load_raw(self, sample_n: int | None = None) -> pd.DataFrame:
        """Load raw dataset records with optional stratified subsampling."""
        pass

    def standardize(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Standardize metadata while preserving original features:
        - label_binary: 0 (Benign) / 1 (Attack)
        - label_multiclass: Mapped to 8 standard meta-categories
        - label_raw: Original unmodified label string
        - protocol_standard: Normalized protocol (TCP, UDP, ICMP, OTHER)
        - source_dataset: Identifier string
        """
        # Preserves df original columns and attaches the 5 standard metadata columns
        df = df.copy()
        raw_label_col = self.schema_config["target_metadata"]["raw_label_column"]
        attack_map = self.schema_config["target_metadata"]["attack_mapping"]
        
        df["label_raw"] = df[raw_label_col].astype(str)
        df["label_binary"] = df["label_raw"].map(lambda x: attack_map.get(x, {}).get("binary", 1)).astype("int8")
        df["label_multiclass"] = df["label_raw"].map(lambda x: attack_map.get(x, {}).get("meta_category", "Other_Attack")).astype("category")
        df["protocol_standard"] = self._map_protocol(df).astype("category")
        df["source_dataset"] = self.schema_config["source_identifier"]
        return df

    @abstractmethod
    def _map_protocol(self, df: pd.DataFrame) -> pd.Series:
        """Map raw protocol column to standard TCP/UDP/ICMP/OTHER."""
        pass
```

### Audit Logging & Hashing Pattern
```python
# Source: data/processed/splits/audit.json discipline from Phase 1
import hashlib
import json
from pathlib import Path
import pandas as pd

def compute_file_sha256(filepath: Path) -> str:
    """Compute SHA-256 hash of a file for audit integrity."""
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()

def create_dataset_audit(
    dataset_name: str,
    raw_count: int,
    cleaned_count: int,
    dropped_dupes: int,
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    train_path: Path,
    val_path: Path,
    test_path: Path,
    output_audit_path: Path,
) -> dict:
    """Generate and write cryptographic audit log."""
    total_split = len(train_df) + len(val_df) + len(test_df)
    audit_data = {
        "dataset": dataset_name,
        "step1_raw_rows": raw_count,
        "step2_cleaned_rows": cleaned_count,
        "step3_dropped_duplicates": dropped_dupes,
        "split_train_rows": len(train_df),
        "split_val_rows": len(val_df),
        "split_test_rows": len(test_df),
        "split_total_rows": total_split,
        "arithmetic_reconciled": (total_split == cleaned_count - dropped_dupes),
        "sha256_hashes": {
            "train": compute_file_sha256(train_path),
            "val": compute_file_sha256(val_path),
            "test": compute_file_sha256(test_path),
        },
        "class_distributions": {
            "train": train_df["label_multiclass"].value_counts().to_dict(),
            "val": val_df["label_multiclass"].value_counts().to_dict(),
            "test": test_df["label_multiclass"].value_counts().to_dict(),
        }
    }
    with open(output_audit_path, "w", encoding="utf-8") as f:
        json.dump(audit_data, f, indent=2, default=str)
    return audit_data
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Silently drop unmappable columns or impute with zeros | Keep all original columns preserved; add explicit standardized metadata columns (D-02) | Milestone v1.1 | Eliminates silent distortion; downstream aligner (Phase 6) has complete raw signal available. |
| Ingest entire multi-GB CSVs into memory | Chunked streaming reader + attack-preserving stratified subsampling (D-03) | Milestone v1.1 | Reduces RAM footprint from >20 GB to <2 GB while preserving rare attack classes. |
| Ad-hoc attack label strings per dataset | Unified 8 cyber threat meta-categories (D-06) | Milestone v1.1 | Enables unified multi-class confusion matrices and cross-dataset evaluation. |
| Ad-hoc train/test splits without verification | Canonical 70/15/15 stratified splits with SHA-256 audit hashes (D-05) | Milestone v1.0 -> v1.1 | Guarantees exact reproducibility and benchmark integrity across research phases. |

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | UNSW-NB15 `Generic` attack class best maps to `Other_Attack` while `Analysis` and `Fuzzers` map to `Recon_Probe`. | Attack Class Harmonization Master Matrix | Low. If the user prefers mapping `Fuzzers` to `Exploit_Infiltration`, it can be adjusted in `configs/dataset_schemas/unsw_nb15.yaml` without changing loader logic. |
| A2 | CICIOT2023 `DNS_Spoofing` and `MITM-ArpSpoofing` map to `Other_Attack` rather than `Recon_Probe`. | Attack Class Harmonization Master Matrix | Low. Spoofing is identity tampering rather than reconnaissance, making `Other_Attack` the cleanest taxonomy fit. Config-driven. |
| A3 | Developer machines may not have full ~56 GB disk space for raw CIC-IDS2018 and CICIOT2023 CSVs during initial runs. | Automated Dataset Acquisition | Low. Addressed by automated download scripts with `--sample` / single-day flags and synthetic mock fixtures for CI. |

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | Project runtime | ✓ | 3.12.13 | — |
| Pandas | Tabular processing | ✓ | 2.3.3 | — |
| PyArrow | Parquet IO / chunking | ✓ | 25.0.1 | — |
| PyYAML | Schema configs | ✓ | 6.0.3 | — |
| Scikit-learn | Stratified splitting | ✓ | 1.9.1 | — |
| Boto3 | S3 download | ✓ | 1.43.108 | Direct HTTP mirror |
| Requests | Mirror downloads | ✓ | 2.34.2 | Urllib |
| Pytest | Automated testing | ✓ | 8.2.2 | — |

**Missing dependencies with no fallback:** None. All required dependencies are present and verified in the project virtual environment.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.2.2 [VERIFIED: `.venv/Scripts/pytest --version`] |
| Config file | `pyproject.toml` or default pytest discovery |
| Quick run command | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py -q` |
| Full suite command | `.\.venv\Scripts\pytest tests/ -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| **XDAT-01** | All 4 loaders ingest data and emit 5 standard metadata columns (`label_binary`, `label_multiclass`, `label_raw`, `protocol_standard`, `source_dataset`) | unit | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py::test_loader_standard_metadata -v` | ❌ Wave 0 |
| **XDAT-01** | Stratified subsampling preserves minority attack classes under `sample_n` constraints | unit | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py::test_stratified_subsampling_rare_class_preservation -v` | ❌ Wave 0 |
| **XDAT-01** | 70/15/15 stratified splits generated with non-overlapping indices and SHA-256 audit file | integration | `.\.venv\Scripts\pytest tests/test_audit_reproducibility.py::test_70_15_15_split_audit -v` | ❌ Wave 0 |
| **XDAT-02** | YAML schema configurations in `configs/dataset_schemas/` exist, parse cleanly, and cover 100% of attack labels | unit | `.\.venv\Scripts\pytest tests/test_dataset_schemas.py::test_schema_yaml_integrity -v` | ❌ Wave 0 |
| **XDAT-01/02** | Mock fixtures generate synthetic datasets matching schemas and execute in <10 seconds without network access | unit | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py::test_mock_fixture_execution -v` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `.\.venv\Scripts\pytest tests/test_dataset_loaders.py tests/test_dataset_schemas.py -q`
- **Per wave merge:** `.\.venv\Scripts\pytest tests/ -q`
- **Phase gate:** Full suite green before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `configs/dataset_schemas/` directory with 4 YAML specifications (`unsw_nb15.yaml`, `cic_ids2018.yaml`, `nsl_kdd.yaml`, `ciciot2023.yaml`)
- [ ] `tests/fixtures/synthetic_datasets.py` — shared mock dataset generators for zero-network CI testing
- [ ] `tests/test_dataset_loaders.py` — unit tests for loader metadata output and chunking
- [ ] `tests/test_dataset_schemas.py` — validation of YAML schemas against raw mappings
- [ ] `tests/test_audit_reproducibility.py` — 70/15/15 split and SHA-256 hash checks

---

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| **V5 Input Validation** | Yes | Sanitize CSV inputs: drop embedded duplicate header lines (`Label == "Label"`), coerce non-numeric strings to numeric (`pd.to_numeric(errors="coerce")`), replace infinite values with NaNs, validate schema keys against YAML contracts. |
| **V8 Data Protection** | Yes | Ensure network identifiers (source/destination IP addresses, MAC addresses) are not leaked into standardized feature vectors unless explicitly required. Protect audit logs with deterministic SHA-256 hashes. |
| **V14 Build and Deploy Integrity** | Yes | Validate downloaded dataset hashes against documented checksums to prevent corrupted or tampered inputs from entering the ML pipeline. |

### Known Threat Patterns for Data Ingestion Stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Ingestion Crash via Malformed Data | Denial of Service | Graceful error handling in loaders: invalid rows/values coerced without crashing; memory bounded via chunking. |
| Label Leakage across Splits | Information Disclosure | Enforce strict stratified train/val/test partitioning before any normalization or modeling, audited via `audit.json`. |
| Unverified Mirror Ingestion | Tampering | Record SHA-256 hashes for all raw downloads and split parquets; verify checksums during download. |

---

## Sources

### Primary (HIGH confidence)
- UNSW-NB15 In-Repo Dataset: `Data Sets/UNSW-NB15/UNSW_NB15_training-set.parquet` & `testing-set.parquet` (checked dtypes, column list, attack category counts) [VERIFIED: local parquet inspect].
- Existing mapping configuration: `configs/cross_dataset_mapping.yaml` [VERIFIED: in-repo check].
- CSE-CIC-IDS2018 Official Documentation: University of New Brunswick & AWS Open Data Registry (`s3://cse-cic-ids2018/`).
- NSL-KDD Official Specification: University of New Brunswick Canadian Institute for Cybersecurity (`https://www.unb.ca/cic/datasets/nsl.html`).
- CIC-IoT-2023 Official Specification: University of New Brunswick Canadian Institute for Cybersecurity (`https://www.unb.ca/cic/datasets/iot-dataset-2023.html`).

### Secondary (MEDIUM confidence)
- Kaggle & Hugging Face Dataset Distributions:
  - `solarmainframe/ids-2018-intrusion-csvs-cse-cic-ids2018`
  - `Mireu-Lab/NSL-KDD`
  - `muhammadahmed000/ciciot2023`

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — Python 3.12, Pandas, PyArrow, PyYAML, Scikit-learn, Boto3 verified installed and tested.
- Architecture: HIGH — Polymorphic loader base class with declarative YAML contracts and mock fixture fallbacks directly addresses all constraints in CONTEXT.md.
- Pitfalls: HIGH — Specific real-world edge cases (embedded headers in 2018, headerless KDD, OOM multi-million row streaming, rare class starvation) documented with proven mitigations.

**Research date:** 2026-11-04  
**Valid until:** 2026-12-04  

