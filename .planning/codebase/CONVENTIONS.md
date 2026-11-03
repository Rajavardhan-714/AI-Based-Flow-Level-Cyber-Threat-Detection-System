---
last_mapped_commit: d7ba0543e3215dc3aa23552dc4d522b56c388099
last_mapped_at: 2026-11-03
---
# Coding Conventions & Standards

**Analysis Date:** 2026-11-03

## Code Style & Formatting

- **PEP 8 Compliance:** Follows standard Python conventions with formatting managed via `ruff`.
- **Typing:** Explicit type annotations encouraged for function arguments and return signatures in `src/`.
- **Docstrings:** Google-style / Sphinx docstrings detailing purpose, parameters, returns, and exceptions raised.
- **File Length Guideline:** Keep functional modules cohesive and preferably under 500 lines.

## Architectural & Data Conventions

- **Random Seed Control:** Always accept an explicit `random_state` or `seed` parameter across all data splitters, augmentors, and estimators to guarantee deterministic execution.
- **Safe Splitting:** Strict separation of train, validation, and test sets. Preprocessing statistics (mean, std, scalers) must fit strictly on the training partition to prevent data leakage.
- **Integrity Validation:** Use SHA-256 hashes or row count checks (e.g. `audit.json`) to confirm dataset split reproducibility.
- **Logging & Progress:** Use `tqdm` for long-running batch iterations and structured Python logging over raw print statements.

## Error Handling & Boundaries

- Validate file paths and existence of input Parquet data before running heavy training loops.
- Fallback paths for missing optional models or datasets (e.g. stubbing cross-dataset UNSW-NB15 evaluations gracefully if files are unavailable).
