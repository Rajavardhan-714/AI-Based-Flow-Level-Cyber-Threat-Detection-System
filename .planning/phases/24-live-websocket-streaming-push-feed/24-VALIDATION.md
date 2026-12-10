---
phase: "24"
slug: "live-websocket-streaming-push-feed"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-08"
---

# Phase 24 — Validation Strategy

| Property | Value |
|----------|-------|
| **Backend Command** | `.\.venv\Scripts\python.exe -m pytest tests/test_stream_push.py tests/test_capture_api.py tests/test_service_api.py -q -p no:cov` |
| **Frontend Command** | `npm --prefix frontend run typecheck; npm --prefix frontend test -- src/services/streamClient.test.ts` |
