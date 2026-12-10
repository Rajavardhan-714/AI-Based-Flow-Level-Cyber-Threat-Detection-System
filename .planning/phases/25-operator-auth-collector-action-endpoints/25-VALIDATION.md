---
phase: "25"
slug: "operator-auth-collector-action-endpoints"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-08"
---

# Phase 25 — Validation Strategy

| Property | Value |
|----------|-------|
| **Backend Command** | `.\.venv\Scripts\python.exe -m pytest tests/test_operator_auth_actions.py tests/test_capture_labels_api.py tests/test_capture_export_api.py -q -p no:cov` |
| **Frontend Command** | `npm --prefix frontend run typecheck; npm --prefix frontend run check:classes; npm --prefix frontend test; npm --prefix frontend run build` |
