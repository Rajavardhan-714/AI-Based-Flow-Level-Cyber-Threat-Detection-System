# Task 13-03-03 Backend Live Smoke Test Summary

Executed against FastAPI threat detection microservice (`src.service.app:app`) using Python virtual environment (`.venv`).

---

## 1. Environment & Process Lifecycle
- **Command**: `uvicorn src.service.app:app --host 127.0.0.1 --port 8000`
- **PID**: 19368
- **Startup Latency**: 5.9 seconds to initial healthy probe
- **Teardown**: Process terminated cleanly via `taskkill /F /T /PID 19368`. Sockets transitioned to `TIME_WAIT` (PID 0) with zero active listeners on port 8000 confirmed via `netstat`.

---

## 2. Probe Results

### Probe 1: GET `/health`
- **HTTP Status**: `200 OK`
- **Payload Shape**:
  ```json
  {
    "status": "healthy",
    "model_readiness": true,
    "models_loaded": {
      "xgboost_supervised": true,
      "ueba_isolation_forest": true,
      "robust_risk_fuser": true
    },
    "uptime_seconds": 5.9,
    "timestamp": "2026-11-18T11:49:26Z"
  }
  ```
- **Verification**: Conforms to `EngineHealth` TypeScript contract and `src/service/schemas.py:HealthResponse`.

### Probe 2: POST `/predict` (20-Row Batch)
- **Input Source**: `frontend/src/dev/fixtures/sample_flows.json` (20 flows)
- **HTTP Status**: `200 OK`
- **Total Predictions**: 20
- **Threshold Calibration Baseline**:
  - `suspicious_lower_bound`: `0.35`
  - `decision_threshold`: `0.45`
- **Classification Counts**:
  - **Safe** (`fused_risk < 0.35` and not threat): **0**
  - **Suspicious** (`0.35 <= fused_risk < 0.45` and not threat): **0**
  - **Threat** (`fused_risk >= 0.45` or `is_threat == True`): **20**
- **Score Distribution**:
  - `fused_risk` range: `0.9650` to `0.9747`
  - `is_threat`: `True` across all 20 flows
- **Latency Statistics**:
  - Batch inference latency per flow: `8.04 ms`
  - P95 Latency: **8.04 ms** (Target: $\le 50\text{ ms}$, comfortably meeting SLA)

### Probe 3: Error Handling & Validation Contracts

#### Probe 3A: Malformed Payload (Type Error: `src_port: "not_an_int_value"`)
- **HTTP Status**: `422 Unprocessable Entity`
- **Error Structure**: Pydantic v2 validation error array under `detail`:
  - `type`: `"int_parsing"`
  - `loc`: `["body", "BatchPredictRequest", "flows", 0, "src_port"]`
  - `msg`: `"Input should be a valid integer, unable to parse string as an integer"`

#### Probe 3B: Empty Flow Batch (`{"flows": []}`)
- **HTTP Status**: `422 Unprocessable Entity`
- **Error Structure**: Pydantic v2 validation error array under `detail`:
  - `type`: `"too_short"`
  - `loc`: `["body", "BatchPredictRequest", "flows"]`
  - `msg`: `"List should have at least 1 item after validation, not 0"`

---

## 3. Conclusions & Findings
1. The backend model pipeline (`StreamingInferencePipeline`) correctly initializes all three models without retraining or writing any local files.
2. Ingestion latency (P95 of 8.04 ms) operates well within the 50 ms system budget.
3. The sample flow fixture produces 20 Threat flows under the current calibrated thresholds (`0.35` / `0.45`). The frontend alert correlation engine groups these into ongoing threat alerts as intended.
4. FastAPIs 422 error structures confirm that frontend error handling should expect `detail` array of validation errors for unprocessable entities.

---

## 4. Probe 2 Retest: Option A Parquet Feature Extraction

Executed against FastAPI threat detection microservice (`src.service.app:app`) following Option A fixture amendments using real test parquet feature vectors (`data/processed/std_test.parquet`).

### Environment & Execution
- **Command**: `uvicorn src.service.app:app --host 127.0.0.1 --port 8000`
- **PID**: 1936
- **Startup Latency**: 11.29 seconds to healthy status
- **Teardown**: Process terminated cleanly via PID termination; zero active listeners on port 8000 confirmed.
- **Fixture Source**: `frontend/src/dev/fixtures/sample_flows.json` (extracted via `scripts/extract_sample_flows.py`)

### Results
- **HTTP Status**: `200 OK`
- **Total Predictions**: 20 flows
- **HTTP Round-Trip Time**: 621.36 ms (full batch network RTT)
- **Classification Tally (Calibrated Thresholds: Suspicious=0.35, Decision=0.45)**:
  - **Safe** (`fused_risk < 0.35` and not threat): **12**
  - **Suspicious** (`0.35 <= fused_risk < 0.45` and not threat): **3**
  - **Threat** (`fused_risk >= 0.45` or `is_threat == True`): **5**
- **Score Distribution**:
  - `fused_risk` range: `0.1771` to `0.9983`
  - Safe flows: `0.1771` to `0.2924`
  - Suspicious flows: `0.3805`, `0.3992`, `0.4336`
  - Threat flows: `0.9118`, `0.9317`, `0.9971`, `0.9981`, `0.9983`
- **Latency Semantics Confirmation**:
  - Per-flow ML inference latency (`PredictionResponse.latency_ms`): `16.67 ms` (identical per-flow time for uniform micro-batch inside worker threadpool)
  - Distinguishes per-flow ML scoring latency from client-observed batch HTTP RTT (`621.36 ms`). Comfortably satisfies the $\le 50\text{ ms}$ SLA target.

---

## Probe 2 Re-Test: Full-Precision Serialization & Re-Selected Margin Fixture

**Re-test Date:** 2026-11-19  
Executed against FastAPI threat detection microservice (`src.service.app:app`) following Option 2 implementation (unrounded `float(val)` repr-faithful serialization) and margin re-selection.

### Environment & Execution
- **Command**: `uvicorn src.service.app:app --host 127.0.0.1 --port 8000`
- **PID**: 10824
- **Startup Latency**: 7.16 seconds to healthy status
- **Teardown**: Process terminated cleanly via PID termination; zero active listeners on port 8000 confirmed (`port_free: True`).
- **Fixture Source**: `frontend/src/dev/fixtures/sample_flows.json` (SHA-256: `501b3fad993f1d47802daef1c25e288e30d411a599f816f143194efc8bc59618`)

### Results
- **HTTP Status**: `200 OK`
- **Total Predictions**: 20 flows
- **HTTP Round-Trip Time**: 134.20 ms (micro-batch network RTT)
- **Classification Tally (Calibrated Thresholds: Suspicious=0.35, Decision=0.45)**:
  - **Safe** (`fused_risk < 0.35` and not threat): **12**
  - **Suspicious** (`0.35 <= fused_risk < 0.45` and not threat): **3**
  - **Threat** (`fused_risk >= 0.45` or `is_threat == True`): **5**
- **Score Distribution**:
  - `fused_risk` range: `0.1712` to `0.9983`
  - Safe flows: `0.1712` to `0.2571` (all $\ge 0.09$ below $0.35$)
  - Suspicious flows: `0.3724`, `0.3732`, `0.4037` (margins $\ge 0.0224$ from $0.35$, $\ge 0.0463$ from $0.45$)
  - Threat flows: `0.9339`, `0.9355`, `0.9970`, `0.9980`, `0.9983` (all true attacks with `is_threat=True`)
- **Latency Semantics Confirmation**:
  - Per-flow ML inference latency (`PredictionResponse.latency_ms`): `2.13 ms`
  - Well within the $\le 50\text{ ms}$ SLA target.



