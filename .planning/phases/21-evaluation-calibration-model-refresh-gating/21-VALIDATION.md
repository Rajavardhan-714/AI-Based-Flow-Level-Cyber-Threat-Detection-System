---
phase: "21"
slug: "evaluation-calibration-model-refresh-gating"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-08"
---

# Phase 21 — Validation Strategy

| Property | Value |
|----------|-------|
| **Framework** | pytest (`testpaths = tests` in `pytest.ini`) |
| **Quick run command** | `.\.venv\Scripts\python.exe -m pytest tests/test_promotion_gate.py -v -p no:cov` |
| **Full suite command** | `.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov` |
