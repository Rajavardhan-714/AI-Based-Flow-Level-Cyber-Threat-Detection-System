---
last_mapped_commit: d7ba0543e3215dc3aa23552dc4d522b56c388099
last_mapped_at: 2026-11-03
---
# Technology Stack

**Analysis Date:** 2026-11-03

## Languages

**Primary:**
- Python 3.12 / 3.13 - All core ML models, data pipelines, evaluation, and dashboard logic (`src/`, `scripts/`, `tests/`)

**Secondary:**
- Bash / Shell / PowerShell - Data download scripts and task automation (`scripts/download_data.sh`, `Makefile`)

## Runtime & Package Management

**Runtime:**
- CPython 3.12 / 3.13
- Windows 11 environment (`.venv` virtual environment)

**Package Manager:**
- `pip` with pinned requirements in `requirements.txt` and `requirements_frozen.txt`

## Core Frameworks & Libraries

**Machine Learning & Modeling:**
- `xgboost` (3.4.1) - Supervised gradient boosted trees for flow classification
- `scikit-learn` (1.9.1) - Unsupervised UEBA IsolationForest, metrics, preprocessing, stratification
- `imbalanced-learn` (0.14.2) - Minority oversampling (SMOTE, RandomOverSampler)
- `torch` (2.14.1) - Neural network backbone for deep generative models
- `ctgan` (0.12.1) & `sdv` (1.38.5) - Tabular generative synthetic data models (CTGAN, TVAE, GaussianCopula)

**Data Processing & Numerical:**
- `numpy` (2.5.3) & `pandas` (2.3.3) - High-performance tabular flow data manipulation
- `pyarrow` (25.0.1) - High-throughput Parquet read/write for multimillion-row splits
- `scipy` (1.18.1) - Statistical tests and distributions
- `joblib` (1.4.2) - Serialization for trained models and preprocessors

**Explainability & Dashboard:**
- `shap` (0.52.0) - TreeExplainer for per-alert feature attribution
- `streamlit` (1.37.0) - Interactive web UI for threat monitoring and SHAP visualization
- `plotly` (7.1.0), `altair` (5.3.0), `matplotlib` (3.11.2), `seaborn` (0.13.2) - Visualization suite

**Code Quality & Testing:**
- `pytest` (8.2.2) & `pytest-cov` (5.0.0) - Unit and regression test suite
- `ruff` (0.5.5) - Linter and formatter

## Configuration

- `configs/data_config.yaml` - Central dataset paths, split ratios, and class partition definitions
- `.gitignore` - Artifact exclusion for heavy model checkpoints, Parquet dumps, and raw data
