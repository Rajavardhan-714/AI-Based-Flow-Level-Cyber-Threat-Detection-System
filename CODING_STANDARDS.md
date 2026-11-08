# Coding Standards & Architecture Guardrails

This document defines architecture, API, and code quality standards enforced during review.

---

## 1. API & Request Validation (FastAPI & Pydantic v2)

### Pydantic Endpoint Union Models (`extra="forbid"`)
- **Rule:** When an endpoint accepts a `Union` of request models (e.g., `BatchPredictRequest | FlowInputRecord | list[FlowInputRecord]`), all constituent models **MUST** specify:
  ```python
  model_config = ConfigDict(extra="forbid")
  ```
- **Rationale:** Pydantic v2's default `extra="ignore"` causes models with default field values to match prematurely on unexpected or malformed payloads (e.g. `{"flows": []}` greedily matching `FlowInputRecord`), bypassing intended batch validation errors (HTTP 422).

### Async Event-Loop Responsiveness (CPU-Bound Inference Offloading)
- **Rule:** Any CPU-bound machine learning calculation (XGBoost tree traversal, Isolation Forest anomaly scoring, 77-feature array scaling) executed inside an `async def` route or WebSocket handler **MUST** be offloaded to worker threads:
  ```python
  predictions = await anyio.to_thread.run_sync(pipeline.process_batch, records)
  ```
- **Rationale:** Running CPU-intensive model evaluation directly on the async event loop starves concurrent `GET /health` probes and causes WebSocket ping/pong timeouts.

---

## 2. Codebase Boundary Integrity

- **Rule:** Do not modify `FeatureAligner` (`src/features/feature_aligner.py`) or prior v1.1 transfer-learning modules. All streaming and packaging features must consume aligned features as consumers without altering core alignment logic.
- **Rule:** Zero runtime model training. Pre-trained artifacts (`saved_models/`) must be loaded read-only via environment `MODEL_DIR`.

---

## 3. SIEM & Log Formatting Specifications

- **ArcSight CEF (v0.1):**
  - Headers must strictly escape `\` as `\\` and `|` as `\|`.
  - Extension values must strictly escape `\` as `\\`, `=` as `\=`, and `\n` as `\n`.
  - Severity must be quantized monotonically between 1 and 10 based on fused risk score (half-up rounding):
    `min(10, max(1, int(round(clamped_risk * 10.0 + 1e-9))))`.
- **Elastic Common Schema (ECS v8) / Splunk CIM:**
  - Timestamps must always be UTC formatted in RFC 3339 / ISO 8601 (`@timestamp`).

---

## 4. General Engineering Conventions

- **File Size:** Target files under 500 lines. Split distinct capabilities into cohesive submodules.
- **Imports:** Group standard library, third-party, and first-party imports with `from __future__ import annotations` enabled.
- **Testing:** Every new endpoint, serializer, or model pipeline must have unit tests with zero deprecation noise. Run `.\.venv\Scripts\pytest -v -p no:cov`.

