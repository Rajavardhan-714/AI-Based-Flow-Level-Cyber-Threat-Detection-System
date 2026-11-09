---
phase: "12"
slug: "production-packaging-siem-integration"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-11-08"
---

# Phase 12 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.2.2 + fastapi.testclient.TestClient |
| **Config file** | none (standard pytest discovery) |
| **Quick run command** | `.\.venv\Scripts\pytest tests/test_service_api.py -v -p no:cov` |
| **Full suite command** | `.\.venv\Scripts\pytest tests/test_service_api.py tests/test_siem_serializers.py tests/test_container_integration.py -v -p no:cov` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.\.venv\Scripts\pytest tests/test_service_api.py -v -p no:cov`
- **After every plan wave:** Run `.\.venv\Scripts\pytest tests/test_service_api.py tests/test_siem_serializers.py tests/test_container_integration.py -v -p no:cov`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 20 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 12-01-01 | 01 | 1 | PKG-01 | T-12-01 | Multi-stage Dockerfile runs as unprivileged non-root user `appuser` (UID 10001) | integration | `docker compose config` | ❌ W1 | ⬜ pending |
| 12-01-02 | 01 | 1 | PKG-01 | T-12-02 | Docker Compose exposes port 8000, mounts saved_models read-only, sets healthcheck | integration | `.\.venv\Scripts\pytest tests/test_container_integration.py -v -p no:cov` | ❌ W1 | ⬜ pending |
| 12-02-01 | 02 | 2 | PKG-02 | T-12-03 | FastAPI service provides GET /health with model readiness and pipeline state | API unit | `.\.venv\Scripts\pytest tests/test_service_api.py -k "test_health" -v -p no:cov` | ❌ W2 | ⬜ pending |
| 12-02-02 | 02 | 2 | PKG-02 | T-12-04 | POST /predict accepts single and batch flows, offloading compute to worker threadpool | API unit | `.\.venv\Scripts\pytest tests/test_service_api.py -k "test_predict" -v -p no:cov` | ❌ W2 | ⬜ pending |
| 12-02-03 | 02 | 2 | PKG-02 | T-12-05 | WebSocket /stream handles bidirectional telemetry, streaming predictions and disconnects | API unit | `.\.venv\Scripts\pytest tests/test_service_api.py -k "test_stream" -v -p no:cov` | ❌ W2 | ⬜ pending |
| 12-03-01 | 03 | 3 | PKG-03 | T-12-06 | CEF serializer emits valid ArcSight strings with strict pipe/backslash escaping | unit | `.\.venv\Scripts\pytest tests/test_siem_serializers.py -k "test_cef" -v -p no:cov` | ❌ W3 | ⬜ pending |
| 12-03-02 | 03 | 3 | PKG-03 | T-12-07 | JSON serializer formats events conforming to ECS and Splunk CIM schemas | unit | `.\.venv\Scripts\pytest tests/test_siem_serializers.py -k "test_json" -v -p no:cov` | ❌ W3 | ⬜ pending |
| 12-03-03 | 03 | 3 | PKG-04 | T-12-08 | End-to-end integration test validates API endpoints, CEF/JSON schemas, and compose configuration | integration | `.\.venv\Scripts\pytest tests/test_container_integration.py -v -p no:cov` | ❌ W3 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- Verify `fastapi`, `uvicorn`, `pydantic`, `anyio`, `httpx`, `websockets` installed in `.venv` (already verified in research).
- Ensure `tests/test_service_api.py`, `tests/test_siem_serializers.py`, `tests/test_container_integration.py` scaffolded.

