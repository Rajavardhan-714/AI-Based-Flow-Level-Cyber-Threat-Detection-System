---
last_mapped_commit: d7ba0543e3215dc3aa23552dc4d522b56c388099
last_mapped_at: 2026-11-03
---
# Project Structure

**Analysis Date:** 2026-11-03

## Directory Layout

```text
Software Project/
├── .agents/                   # GSD / Antigravity agent skills, tools, and hooks
├── .claude/                   # Claude Code commands, settings, and workflows
├── .planning/                 # GSD spec-driven planning and project state
│   ├── codebase/              # Codebase maps (STACK, ARCHITECTURE, etc.)
│   └── config.json            # GSD configuration
├── configs/                   # Configuration files
│   └── data_config.yaml       # Dataset paths, split ratios, class lists
├── data/                      # Local data directory (gitignored)
│   ├── processed/splits/      # Canonical train/val/test Parquet files
│   └── raw/                   # Raw captures and external sets
├── evaluation_results/        # Benchmark metrics and ablation outputs
├── notebooks/                 # Exploratory Jupyter notebooks
├── reports/                   # Checkpoints, figures, and summary reports
├── saved_models/              # Serialized joblib model artifacts
├── scripts/                   # Executable scripts for pipelines & ablations
│   ├── audit/                 # Data and citation provenance audits
│   ├── run_5seed_ablation_v2.py
│   ├── run_augmentation_ablation.py
│   └── synth_quality_eval.py
├── src/                       # Core Python package modules
│   ├── dashboard/             # Streamlit application (app.py)
│   ├── data_generation/       # Data ingestion, splits, and synthetic augmentors
│   ├── evaluation/            # Metrics, TSTR, evasion tests, quality checks
│   ├── explain/               # SHAP explainability engine
│   ├── features/              # Feature extraction, cross-dataset splitting
│   └── models/                # Baseline trainer, UEBA, XGBoost, late fusion
├── tests/                     # Pytest unit tests (test_splits.py)
├── Makefile                   # Make target shortcuts
├── README.md                  # Comprehensive system documentation
├── REPRODUCE.md               # End-to-end experiment replication instructions
└── requirements.txt           # Pinned Python package dependencies
```

## Key File Locations & Entry Points

- **Data Ingestion & Split Generation:** `src/data_generation/audit_and_split.py`
- **Model Training Pipeline:** `src/models/baseline_trainer.py`, `src/models/train.py`
- **Ablation Studies:** `scripts/run_5seed_ablation_v2.py`
- **Streamlit Dashboard Entry:** `src/dashboard/app.py`
- **Unit Tests:** `tests/test_splits.py`
