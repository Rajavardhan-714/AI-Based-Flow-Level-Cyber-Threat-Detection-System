# Phase 12 Context: Production Packaging & SIEM Integration

**Phase:** 12 — Production Packaging & SIEM Integration  
**Milestone:** v1.2 (Pillar 3: `PKG-01`)  
**Date:** 2026-11-08  
**Status:** In Planning  

---

## 1. Phase Goals & Scope

Package the hybrid evasion-hardened threat detection engine and streaming pipeline into a production-ready, containerized microservice running FastAPI with dual-format CEF/JSON alert logging and Docker Compose orchestration.

### Target Requirements
- **`PKG-01`**: Production-grade `Dockerfile` and `docker-compose.yml` encapsulating runtime dependencies, environment isolation, and pre-trained models.
- **`PKG-02`**: High-performance FastAPI service providing `GET /health`, `POST /predict`, and `WebSocket /stream`.
- **`PKG-03`**: SIEM alert serialization emitting threat alerts in both Common Event Format (CEF) and Elastic/Splunk-compatible JSON.
- **`PKG-04`**: Automated integration test suite validating container composition, API endpoints, WebSocket streaming, and alert schema conformance.

---

## 2. Decisions

- **D-01 — Zero Retraining & Artifact Preservation:** Microservice loads pre-trained model artifacts (`saved_models/xgb_adversarial_model.joblib`, `saved_models/ueba_model.joblib`, `saved_models/robust_fusion_model.pkl`) directly. No model training or external weight downloads in container.
- **D-02 — FastAPI Framework:** Use FastAPI + Uvicorn for asynchronous, high-throughput REST and WebSocket request handling. Pydantic v2 schemas for request validation and response typing.
- **D-03 — Dual-Format Alert Contract:**
  - **CEF:** Standard ArcSight/SIEM Common Event Format: `CEF:0|AI-IDS|HybridThreatDetector|1.2|{signature_id}|{name}|{severity}|src={src_ip} dst={dst_ip} spt={src_port} dpt={dst_port} proto={proto} cs1={fused_risk} cs1Label=FusedRisk cs2={xgb_prob} cs2Label=XGBProb ...`
  - **JSON:** Structured event schema compatible with Elastic Common Schema (ECS) and Splunk Common Information Model (CIM).
- **D-04 — Container Environment:** Lightweight, multi-stage Python 3.12 Dockerfile with non-root user execution, explicit health check instructions, and docker-compose service configuration.
- **D-05 — Boundary Integrity:** No modifications to `FeatureAligner`, prior v1.1 transfer-learning code, or Phase 10/11 streaming core modules.

---

## 3. Assumptions & Guardrails

- Telemetry inputs to `POST /predict` can be submitted as raw flow feature dictionaries, 5-tuple flow metrics, or micro-batches.
- `WebSocket /stream` endpoint supports bidirectional client sessions: clients can send flow records and receive real-time predictions / alerts.
- Testing includes `TestClient` API tests that execute in CI/local environment without requiring a running Docker daemon, plus Docker configuration validation (`docker compose config`).

