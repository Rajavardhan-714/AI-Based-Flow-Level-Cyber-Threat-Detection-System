---
last_mapped_commit: d7ba0543e3215dc3aa23552dc4d522b56c388099
last_mapped_at: 2026-11-03
---
# Testing Strategy & Guidelines

**Analysis Date:** 2026-11-03

## Test Framework

- **Runner:** `pytest` (8.2.2)
- **Coverage:** `pytest-cov` (5.0.0)
- **Configuration:** Invoked via `pytest` or `make test`

## Test Structure

- Located in `tests/`:
  - `tests/test_splits.py` - Validates split ratios (70/15/15), stratifications, absence of row overlap, and non-empty classes across partitions.

## Synthetic & Model Validation Gates

- **Quality Discriminator Gate (`src/evaluation/quality_checks.py`):**
  - Trains a classifier to distinguish real from synthetic samples on disjoint A/B halves.
  - Acceptance threshold: Held-out AUC must be <= 0.95.
- **Privacy Leakage Test:**
  - Distance-to-Closest-Record (DCR) check to ensure synthetic generators do not emit near-exact duplicates of training records.
- **Evasion Perturbation Robustness (`src/evaluation/evasion_test.py`):**
  - Evaluates classifier stability when features are shifted toward the benign centroid across a 0%–50% perturbation gradient.

## Running Tests

```bash
pytest tests/ -v
pytest --cov=src tests/
```
