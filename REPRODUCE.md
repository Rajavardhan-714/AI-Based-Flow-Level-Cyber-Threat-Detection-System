# Reproduction Guide: 5-Seed Augmentation Ablation (v2)

This document provides exact commands, random seed provenance, and environment requirements to reproduce the findings reported in the v2 ablation audit.

---

## 1. Environment & Setup

- **Python Version**: Python 3.12 (Virtual Environment located at `.venv`)
- **Key Packages**:
  - `scikit-learn==1.8.2`
  - `xgboost==3.2.0`
  - `imbalanced-learn==0.14.2`
  - `ctgan==0.12.1`
  - `copulas==0.14.1`
  - `pandas==2.3.3`
  - `numpy==2.5.3`
- **Installation**:
  ```powershell
  & ".venv\Scripts\python.exe" -m pip install -r requirements_frozen.txt
  ```

---

## 2. Seed Provenance & Experimental Design

The ablation uses a paired experimental design across 5 seeds (`0, 1, 2, 3, 4`):
- **Benign Subsampling**: For each seed $s$, exactly 200,000 benign training rows are sampled from the 1.32M pool using `train_df[train_df["Label"] == "Benign"].sample(n=200000, random_state=s)`.
- **Paired Design**: In each seed $s$, conditions C0, C1, C2, and C6 receive the identical benign subsample.
- **Oversampling**: SMOTE and Random Oversampling (ROS) both use `random_state=s`.
- **Model Random State**: Random Forest and XGBoost both initialize with `random_state=s`.

### Precomputed Benign Subsample Hashes (Sorted Indices, N=200,000)
- **Seed 0**: `41f69e238a1235a2690c7beeebaf537338be5d52d72f303be44cf88adccd8d4e`
- **Seed 1**: `733a365bbfbeb412a109b6c8d58438aa8cd1632d420d4391e3a97bb25a2c42ae`
- **Seed 2**: `12874cf55e77dc4fbb2d272c7e4fa3f18c0dabf355b68a07e52523ab4d921438`
- **Seed 3**: `78faa52d3dff37fdf7c6f91a601912d86225832321f7e0245f8386171be19f30`
- **Seed 4**: `ec27aa5543d84413d3cd76262545938f35427ea2f0b00dd78f936aefb5603cc6`

---

## 3. Running the Ablation

To execute the full ablation across all conditions and seeds:
```powershell
& ".venv\Scripts\python.exe" scripts/run_5seed_ablation_v2.py
```
Results are incrementally saved and checkpointed to:
`reports/aug_checkpoints/ablation_5seed_v2_results.json`

---

## 4. Running Independent Verification

To verify validation row sums, FPR calculations, merged Web Attack counts (319 flows), and non-zero standard deviations:
```powershell
& ".venv\Scripts\python.exe" scripts/independent_check.py
```

---

## 5. Running Feature Dependency Verification

To inspect feature dependency violation rates and column constancy:
```powershell
& ".venv\Scripts\python.exe" scripts/check_feature_dependencies.py
```
