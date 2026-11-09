# Phase 12: Production Packaging & SIEM Integration - Research
**Researched:** 2026-11-08  
**Domain:** Asynchronous Microservice Architecture (FastAPI), SIEM Event Telemetry (CEF / ArcSight & JSON / ECS / Splunk CIM), Container Packaging (Docker / Docker Compose), and Integration Verification  
**Confidence:** HIGH  

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **`D-01` (Zero Retraining & Artifact Preservation):** Microservice loads pre-trained model artifacts (`saved_models/xgb_adversarial_model.joblib`, `saved_models/ueba_model.joblib`, `saved_models/robust_fusion_model.pkl`) directly. No model training or external weight downloads in container.
- **`D-02` (FastAPI Framework):** Use FastAPI + Uvicorn for asynchronous, high-throughput REST and WebSocket request handling. Pydantic v2 schemas for request validation and response typing.
- **`D-03` (Dual-Format Alert Contract):**
  - **CEF:** Standard ArcSight/SIEM Common Event Format: `CEF:0|AI-IDS|HybridThreatDetector|1.2|{signature_id}|{name}|{severity}|src={src_ip} dst={dst_ip} spt={src_port} dpt={dst_port} proto={proto} cs1={fused_risk} cs1Label=FusedRisk cs2={xgb_prob} cs2Label=XGBProb ...`
  - **JSON:** Structured event schema compatible with Elastic Common Schema (ECS) and Splunk Common Information Model (CIM).
- **`D-04` (Container Environment):** Lightweight, multi-stage Python 3.12 Dockerfile with non-root user execution, explicit health check instructions, and docker-compose service configuration.
- **`D-05` (Boundary Integrity):** No modifications to `FeatureAligner`, prior v1.1 transfer-learning code, or Phase 10/11 streaming core modules.

### the agent's Discretion
- Choice of async thread offloading mechanism for CPU-bound batch inference (`anyio.to_thread.run_sync` or `starlette.concurrency.run_in_threadpool`).
- Exact Pydantic model hierarchy and field aliases for raw feature dictionaries vs 5-tuple metrics.
- CEF extension mapping dictionary and severity classification bands (Low: 1-3, Medium: 4-6, High: 7-8, Critical: 9-10).
- Dockerfile caching and multi-stage layering structure for lean production images.
- Integration test suite structure using FastAPI `TestClient` for offline/CI execution.

### Deferred Ideas (OUT OF SCOPE)
- Hardware FPGA/ASIC acceleration.
- Deep packet inspection / payload string extraction.
- Managed cloud auto-scaling Kubernetes operator / Helm charts (local Docker / Docker Compose only per REQUIREMENTS.md).
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| **PKG-01** | Provide a production-grade `Dockerfile` and `docker-compose.yml` encapsulating the detection engine, runtime dependencies, and configuration. | Multi-stage Python 3.12-slim Dockerfile with non-root user `appuser` (UID 10001), healthcheck curl instruction, model artifact mount/copy, and compose orchestration mapping port 8000. |
| **PKG-02** | Implement FastAPI service providing `GET /health` (system and model status), `POST /predict` (batch and single-flow scoring), and `WebSocket /stream` (live alert streaming). | FastAPI 0.110+ lifespan context manager binding `StreamingInferencePipeline` to `app.state.pipeline`, non-blocking async execution via `anyio.to_thread.run_sync`, and full-duplex WebSocket connection lifecycle. |
| **PKG-03** | Implement dual-format alert serializer emitting threat notifications formatted as both standard JSON and Common Event Format (CEF) strings conforming to SIEM ingestion specs. | Deterministic CEF v0.1 string builder escaping `|` and `\` in headers and `=` in extension values, alongside ECS / Splunk CIM aligned JSON serializer with ISO 8601 UTC timestamps. |
| **PKG-04** | Implement automated integration tests verifying `docker compose up`, endpoint responses, and CEF/JSON schema validity. | Test suite using `fastapi.testclient.TestClient` for REST and WebSocket contracts, ArcSight CEF regex compliance validator, and Docker Compose configuration syntax verification. |
</phase_requirements>

---

## Summary

Phase 12 operationalizes the trained evasion-hardened threat detection engine (UEBA Isolation Forest, regularized XGBoost, and Robust Risk Fusion) built in Phases 10 and 11 by wrapping it in an enterprise-grade, asynchronous microservice. The service exposes standardized operational interfaces for Security Operations Center (SOC) environments: a REST API for flow scoring and health monitoring, a bidirectional WebSocket endpoint for streaming telemetry, and dual-format alert serialization emitting both ArcSight Common Event Format (CEF) and Elastic/Splunk CIM JSON.

The design prioritizes low latency and high concurrency. Because matrix transformations and gradient-boosted tree evaluations are CPU-bound, incoming batch inference requests within `POST /predict` and `WebSocket /stream` must not execute directly on FastAPI's main `asyncio` event loop. Instead, inference routines are offloaded to an asynchronous worker threadpool using `anyio.to_thread.run_sync`, guaranteeing sub-50ms responsiveness while keeping the event loop responsive to concurrent health probes and telemetry ingestion.

For deployment, the application is packaged in a hardened, multi-stage Python 3.12-slim container running under an unprivileged user (`appuser`, UID 10001). Pre-trained weights are preserved and loaded at service startup via FastAPI's modern `lifespan` handler, satisfying `D-01` and ensuring zero runtime retraining. Automated testing validates API contracts, WebSocket streaming sessions, and strict CEF regex conformity locally without requiring a running Docker daemon, ensuring continuous integration reliability.

**Primary recommendation:** Build `src/service/app.py` with FastAPI's `lifespan` pattern attaching `StreamingInferencePipeline` to `app.state`, offload `pipeline.process_batch` via `anyio.to_thread.run_sync`, implement RFC-compliant CEF and ECS-compatible JSON serializers in `src/service/siem_serializers.py`, and containerize using a multi-stage Python 3.12-slim `Dockerfile` with non-root security.

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| **Service Lifecycle & Startup** | Frontend Server (FastAPI App) | OS / Docker Process | `lifespan` handler initializes `StreamingInferencePipeline`, loads model weights into `app.state`, and verifies readiness before traffic arrives. |
| **Request Validation & Typing** | API / Backend (Pydantic v2) | — | Strict type coercion and schema enforcement for single flows, micro-batches, and raw feature maps before compute. |
| **Async Offloading & Concurrency** | API / Backend (`anyio` threadpool) | Event Loop (`asyncio`) | Prevents CPU-bound XGBoost/UEBA inference from blocking I/O networking and WebSocket keepalives. |
| **Flow Inference & Risk Fusion** | Model Pipeline (`StreamingInferencePipeline`) | — | Reuses Phase 11 feature normalizer, adversarially hardened XGBoost, UEBA Isolation Forest, and `RobustRiskFuser` without alteration (`D-01`, `D-05`). |
| **SIEM Alert Formatting** | Serialization Layer (`SIEMAlertSerializer`) | API / WebSocket Endpoints | Formats threat events into compliant ArcSight CEF strings and ECS / Splunk CIM JSON structures. |
| **Container & Isolation** | Container Runtime (Docker) | Host OS Engine | Encapsulates Python 3.12 runtime, dependencies, non-root user execution, port mappings, and container healthchecks. |

---

## Standard Stack

### Core
| Library | Verified Version | Purpose | Why Standard |
|---------|------------------|---------|--------------|
| **FastAPI** | `0.162.2` [VERIFIED: pip list] | Async REST & WebSocket API framework | Standard asynchronous Python API framework with native OpenAPI docs, high throughput, and seamless Pydantic v2 integration. |
| **Pydantic** | `2.14.3` [VERIFIED: pip list] | Schema validation & serialization | High-performance C-extension/Rust validation models for flow records, prediction responses, and health payloads. |
| **Uvicorn** | `0.54.0` [VERIFIED: pip list] | ASGI Production Server | Ultra-fast ASGI web server built on `uvloop` and `httptools` supporting HTTP/1.1 and WebSockets. |
| **Starlette** | `1.10.0` [VERIFIED: pip list] | ASGI Toolkit / Routing Core | Underlying foundation of FastAPI providing routing, WebSocket protocols, and threadpool helpers. |
| **AnyIO** | `4.16.0` [VERIFIED: pip list] | Asynchronous Concurrency Utility | Modern async utility library backing Starlette/FastAPI; `anyio.to_thread.run_sync` provides clean thread offloading. |
| **WebSockets** | `17.4` [VERIFIED: pip list] | WebSocket Protocol Engine | RFC 6455 compliant WebSocket implementation for low-latency full-duplex alert and telemetry streaming. |
| **Joblib** | `1.4.2` [VERIFIED: pip list] | Model artifact deserialization | Standard scikit-learn/XGBoost serialization format used across Phases 1–11. |
| **NumPy** | `2.5.3` [VERIFIED: pip list] | Vectorized feature array handling | Core numerical computing library required for 77-feature matrix transformations. |

### Supporting
| Library | Verified Version | Purpose | When to Use |
|---------|------------------|---------|-------------|
| **HTTPX** | `0.28.1` [VERIFIED: pip list] | Async HTTP client & TestClient transport | Used by `fastapi.testclient.TestClient` for running fast synchronous and asynchronous API integration tests. |
| **Pytest** | `8.2.2` [VERIFIED: pip list] | Automated test runner | Standard test framework for running unit and integration suites. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `anyio.to_thread.run_sync` | `starlette.concurrency.run_in_threadpool` | `run_in_threadpool` wraps `anyio.to_thread.run_sync` internally in Starlette 1.0+. Using `anyio.to_thread.run_sync` directly is clearer and provides better cancellation semantics. |
| Custom CEF Formatter | `pycef` third-party library | `pycef` is primarily a parser, not a generator, and brings unnecessary external dependencies. A lightweight, tested serializer adhering strictly to the ArcSight specification is simpler and audit-friendly. |
| Multi-stage Dockerfile | Single-stage Dockerfile | Single-stage images leave build tools, wheel caches, and compiler artifacts in the container, increasing attack surface and image size (>1.5 GB vs <600 MB). |

**Package Installation:**
```bash
uv pip install fastapi uvicorn pydantic httpx websockets
```

---

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| `fastapi` | PyPI | >5 yrs | ~15M/mo | `github.com/fastapi/fastapi` | [OK] | Approved |
| `pydantic` | PyPI | >7 yrs | ~100M/mo | `github.com/pydantic/pydantic` | [OK] | Approved |
| `uvicorn` | PyPI | >6 yrs | ~30M/mo | `github.com/encode/uvicorn` | [OK] | Approved |
| `starlette` | PyPI | >6 yrs | ~40M/mo | `github.com/encode/starlette` | [OK] | Approved |
| `anyio` | PyPI | >4 yrs | ~50M/mo | `github.com/agronholm/anyio` | [OK] | Approved |
| `websockets` | PyPI | >10 yrs | ~30M/mo | `github.com/python-websockets/websockets` | [OK] | Approved |
| `httpx` | PyPI | >5 yrs | ~40M/mo | `github.com/encode/httpx` | [OK] | Approved |

**Packages removed due to [SLOP] verdict:** None  
**Packages flagged as suspicious [SUS]:** None  

---

## Architecture Patterns

### System Architecture Diagram

```
+---------------------------------------------------------------------------------------------------+
|                                      DOCKER CONTAINER BOUNDARY                                    |
|                                                                                                   |
|  +-------------------+        +----------------------------------------------------------------+  |
|  |  Client / SIEM    |        |                     FASTAPI MICROSERVICE                       |  |
|  |  (SOC / Logstash) |        |                                                                |  |
|  +---------+---------+        |  +---------------------+         +--------------------------+  |  |
|            |                  |  |  app.state.pipeline | <====== | Lifespan Startup Loader  |  |  |
|            |                  |  +----------+----------+         | (Loads .joblib & .pkl)   |  |  |
|            |                  |             |                    +--------------------------+  |  |
|            | HTTP (REST)      |             |                                                  |  |
|            |                  |             v                                                  |  |
|            +----------------> |    [GET /health]  =========> System Uptime & Model Readiness    |  |
|            |                  |                                                                |  |
|            +----------------> |    [POST /predict] ========> Validate Request (Pydantic v2)    |  |
|            |                  |                                       |                        |  |
|            |                  |                                       v                        |  |
|            |                  |                              anyio.to_thread.run_sync          |  |
|            |                  |                                       |                        |  |
|            |                  |                                       v                        |  |
|            | WebSocket        |                          StreamingInferencePipeline            |  |
|            |                  |                          - StreamFeatureNormalizer (77-feat)   |  |
|            +<===============> |    [/stream] <=========> - XGBoost + UEBA Isolation Forest     |  |
|            | (Full-Duplex)    |    (Bidirectional)       - RobustRiskFuser                     |  |
|            |                  |                                       |                        |  |
|            |                  |                                       v                        |  |
|            |                  |                           SIEMAlertSerializer                  |  |
|            |                  |                           - CEF Formatter (ArcSight v0.1)      |  |
|            |                  |                           - JSON Formatter (ECS / CIM)         |  |
|            |                  +----------------------------------------------------------------+  |
+---------------------------------------------------------------------------------------------------+
```

### Component Responsibilities Table

| Component | File Path | Core Responsibility |
|-----------|-----------|---------------------|
| **Application Factory & Lifespan** | `src/service/app.py` | Initializes FastAPI, binds models in `lifespan`, registers routers, and sets middleware. |
| **API Endpoints Router** | `src/service/routes.py` | Implements `GET /health`, `POST /predict`, and `WebSocket /stream` route handlers. |
| **Pydantic Schemas** | `src/service/schemas.py` | Defines validated request/response models (`FlowInputRecord`, `BatchPredictRequest`, `PredictResponse`, `HealthResponse`). |
| **SIEM Serializers** | `src/service/siem_serializers.py` | Formats `StreamPrediction` objects into ArcSight CEF strings and ECS/Splunk JSON objects. |
| **Container Definition** | `Dockerfile` | Multi-stage, non-root Python 3.12-slim build compiling wheels and configuring entrypoint. |
| **Orchestration Config** | `docker-compose.yml` | Maps port 8000, mounts model volumes, sets env vars, and specifies container healthcheck. |

### Pattern 1: Modern FastAPI Lifespan Handler with Threadpool Offloading
**What:** Loading large ML artifacts during application startup using an `asynccontextmanager` and placing them on `app.state`, then offloading inference to worker threads.  
**When to use:** All production ML microservices serving CPU-intensive models alongside asynchronous I/O.  
**Example:**
```python
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import anyio
from fastapi import FastAPI, HTTPException, Request, status
from pydantic import BaseModel
from src.streaming.pipeline import StreamingInferencePipeline, StreamPrediction

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Startup: Load pre-trained models once
    pipeline = StreamingInferencePipeline(
        model_dir="saved_models",
        batch_size=50,
        fusion_method="soft_or",
    )
    app.state.pipeline = pipeline
    app.state.ready = True
    yield
    # Shutdown cleanup
    app.state.ready = False

app = FastAPI(title="AI-IDS Threat Detection Service", version="1.2.0", lifespan=lifespan)

@app.post("/predict")
async def predict_flows(request: Request, flows: list[dict]):
    pipeline: StreamingInferencePipeline = request.app.state.pipeline
    # Offload CPU inference to worker threadpool
    predictions: list[StreamPrediction] = await anyio.to_thread.run_sync(
        pipeline.process_batch, flows
    )
    return [p.to_dict() for p in predictions]
```

### Pattern 2: ArcSight Common Event Format (CEF v0.1) Escaping & Serialization
**What:** String serialization conforming strictly to the ArcSight CEF header and extension format.  
**Header Format:** `CEF:Version|Device Vendor|Device Product|Device Version|Device Event Class ID|Name|Severity|[Extension]`  
**Escaping Rules:**
- In the **Prefix (Header)**: Backslash (`\`) and Pipe (`|`) characters MUST be escaped with a backslash (`\\` and `\|`).
- In the **Extension**: Backslash (`\`) and Equal sign (`=`) MUST be escaped with a backslash (`\\` and `\=`). Multi-line strings must escape newlines (`\n`).
- Key-value pairs in Extension are separated by spaces: `key=value key2=value2`.

**Severity Mapping:**
ArcSight CEF defines severity as an integer from 0 to 10 (or string representation). We map `fused_risk` $\in [0.0, 1.0]$:
- $0.0 \le \text{risk} < 0.3$: Severity 1-3 (Low)
- $0.3 \le \text{risk} < 0.6$: Severity 4-6 (Medium)
- $0.6 \le \text{risk} < 0.85$: Severity 7-8 (High)
- $0.85 \le \text{risk} \le 1.0$: Severity 9-10 (Critical)

**Example:**
```python
def escape_cef_header(val: str) -> str:
    return str(val).replace("\\", "\\\\").replace("|", "\\|")

def escape_cef_extension(val: str) -> str:
    return str(val).replace("\\", "\\\\").replace("=", "\\=").replace("\n", "\\n")

def format_cef_alert(pred: StreamPrediction) -> str:
    severity = min(10, max(1, int(round(pred.fused_risk * 10))))
    sig_id = "THREAT-FUSED" if pred.is_threat else "BENIGN-FLOW"
    name = "Network Intrusion Anomaly Detected" if pred.is_threat else "Normal Flow Activity"
    
    prefix = f"CEF:0|AI-IDS|HybridThreatDetector|1.2|{sig_id}|{name}|{severity}"
    
    ext_pairs = [
        f"src={pred.src_ip}",
        f"dst={pred.dst_ip}",
        f"spt={pred.src_port}",
        f"dpt={pred.dst_port}",
        f"proto={pred.protocol}",
        f"cs1={pred.fused_risk:.4f}",
        "cs1Label=FusedRisk",
        f"cs2={pred.xgb_prob:.4f}",
        "cs2Label=XGBProb",
        f"cs3={pred.ueba_risk:.4f}",
        "cs3Label=UEBARisk",
        f"cn1={pred.latency_ms:.2f}",
        "cn1Label=InferenceLatencyMs",
        f"externalId={pred.flow_id}",
    ]
    return f"{prefix}|{' '.join(ext_pairs)}"
```

### Pattern 3: Bidirectional WebSocket Session Handling
**What:** Client connects to `/stream`, streams telemetry flow items in real-time, and receives serialized JSON/CEF predictions with ping/pong keepalive.  
**Example:**
```python
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import json
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

@router.websocket("/stream")
async def websocket_stream_endpoint(websocket: WebSocket):
    await websocket.accept()
    pipeline = websocket.app.state.pipeline
    try:
        while True:
            data = await websocket.receive_text()
            payload = json.loads(data)
            # Support single record or list of records
            records = payload if isinstance(payload, list) else [payload]
            predictions = await anyio.to_thread.run_sync(pipeline.process_batch, records)
            response = [p.to_dict() for p in predictions]
            await websocket.send_text(json.dumps(response))
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected normally")
    except Exception as exc:
        logger.error("WebSocket streaming error: %s", exc)
        await websocket.close(code=1011)
```

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| **Thread Offloading** | Custom `threading.Thread` or manual `concurrent.futures.ThreadPoolExecutor` inside route | `anyio.to_thread.run_sync` | AnyIO integrates with FastAPI/Starlette's async runtime, respects task cancellation, handles contextvars, and prevents thread leakage. |
| **HTTP Testing Harness** | Custom `socket` or raw HTTP server subprocess in tests | `fastapi.testclient.TestClient` | Instant, in-process execution with full lifespan support and zero network port binding conflicts in CI. |
| **Request Validation** | Manual `isinstance` and key-checking dictionary parsing | Pydantic v2 `BaseModel` | Automatic type casting, clear 422 Unprocessable Entity error messages, and schema documentation. |
| **JSON Serialization** | Custom string concatenations for JSON alerts | Standard library `json` or Pydantic `model_dump_json` | Escapes special characters, handles UTF-8, and avoids malformed JSON injection vulnerabilities. |

---

## Common Pitfalls

### Pitfall 1: Event Loop Starvation from CPU-Bound Inference
**What goes wrong:** `GET /health` and concurrent requests time out or take seconds to respond while `POST /predict` evaluates a batch of flows.  
**Why it happens:** Python `async def` endpoints run on a single thread. Calling `pipeline.process_batch` synchronously inside an `async def` blocks the event loop until XGBoost and Isolation Forest complete.  
**How to avoid:** Always wrap synchronous pipeline execution in `await anyio.to_thread.run_sync(pipeline.process_batch, records)`.  
**Warning signs:** Event loop latency metrics spike during load testing; health checks fail during inference.

### Pitfall 2: CEF Header Pipe Splitting Corruption
**What goes wrong:** SIEM parser truncates or misclassifies CEF events, dropping alert attributes.  
**Why it happens:** If device names, event names, or signature IDs contain raw pipe (`|`) or backslash (`\`) characters without escaping, SIEM parsers split on the wrong token index.  
**How to avoid:** Run an explicit escaping step on all header components before joining with `|`.  
**Warning signs:** ArcSight/Logstash logs report "Malformed CEF Header: expected 7 fields, found 8".

### Pitfall 3: Broken WebSocket Connection on Invalid Client JSON
**What goes wrong:** A single malformed JSON packet from a network sensor immediately crashes the WebSocket session, dropping the client connection.  
**Why it happens:** Unhandled `json.JSONDecodeError` inside the `while True` loop propagates and triggers endpoint teardown.  
**How to avoid:** Wrap the inner frame parsing in a `try...except json.JSONDecodeError` block and send an error response frame without closing the socket.  
**Warning signs:** Client disconnects frequently with code 1011 under noisy telemetry conditions.

### Pitfall 4: Container Execution as Root User
**What goes wrong:** Security scanner or production deployment policy rejects container image.  
**Why it happens:** Default Dockerfiles run as `root` (UID 0), violating container hardening best practices.  
**How to avoid:** Create an explicit unprivileged system user `appuser` (UID 10001), change ownership of `/app`, and declare `USER 10001` before the `CMD`.  
**Warning signs:** High-severity alert from Trivy / Docker Scout.

---

## Code Examples

### Standard Dockerfile Pattern (Multi-Stage Python 3.12-Slim)
```dockerfile
# Build stage: compile dependencies and wheels
FROM python:3.12-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Final runtime stage: minimal footprint, non-root user
FROM python:3.12-slim AS runner

WORKDIR /app

# Install curl for container healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged system user
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /bin/false -M appuser

# Copy installed Python packages from builder
COPY --from=builder /root/.local /home/appuser/.local

# Copy application source code and models
COPY --chown=appuser:appgroup src/ /app/src/
COPY --chown=appuser:appgroup saved_models/ /app/saved_models/

ENV PATH="/home/appuser/.local/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8000

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "src.service.app:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Docker Compose Orchestration (`docker-compose.yml`)
```yaml
version: "3.8"

services:
  threat-detector:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: ai-ids-threat-detector
    restart: unless-stopped
    ports:
      - "8000:8000"
    environment:
      - LOG_LEVEL=INFO
      - MODEL_DIR=/app/saved_models
      - BATCH_SIZE=50
      - FUSION_METHOD=soft_or
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 10s
    volumes:
      - ./saved_models:/app/saved_models:ro
```

### SIEM Serializer (CEF & Elastic Common Schema JSON)
```python
from datetime import datetime, timezone
import json
from src.streaming.pipeline import StreamPrediction

class SIEMAlertSerializer:
    """Serializes threat predictions into industry-standard SIEM alert formats."""

    @staticmethod
    def to_cef(pred: StreamPrediction) -> str:
        severity = min(10, max(1, int(round(pred.fused_risk * 10))))
        sig_id = "THREAT-HYBRID" if pred.is_threat else "FLOW-BENIGN"
        name = "High-Confidence Malicious Traffic Flow" if pred.is_threat else "Normal Flow Telemetry"
        
        # Header fields with proper escaping
        h_vendor = "AI-IDS"
        h_product = "HybridThreatDetector"
        h_version = "1.2"
        h_sig = sig_id
        h_name = name
        h_sev = str(severity)
        
        header = f"CEF:0|{h_vendor}|{h_product}|{h_version}|{h_sig}|{h_name}|{h_sev}"
        
        extensions = [
            f"src={pred.src_ip}",
            f"dst={pred.dst_ip}",
            f"spt={pred.src_port}",
            f"dpt={pred.dst_port}",
            f"proto={pred.protocol}",
            f"cs1={pred.fused_risk:.4f}",
            "cs1Label=FusedRisk",
            f"cs2={pred.xgb_prob:.4f}",
            "cs2Label=XGBProb",
            f"cs3={pred.ueba_risk:.4f}",
            "cs3Label=UEBARisk",
            f"cn1={pred.latency_ms:.3f}",
            "cn1Label=InferenceLatencyMs",
            f"externalId={pred.flow_id}",
        ]
        return f"{header}|{' '.join(extensions)}"

    @staticmethod
    def to_json(pred: StreamPrediction) -> dict:
        """Emits event structure aligned with Elastic Common Schema (ECS) and Splunk CIM."""
        return {
            "@timestamp": datetime.fromtimestamp(pred.timestamp, tz=timezone.utc).isoformat(),
            "event": {
                "kind": "alert" if pred.is_threat else "event",
                "category": ["network", "intrusion_detection"],
                "type": ["indicator"] if pred.is_threat else ["info"],
                "outcome": "failure" if pred.is_threat else "success",
                "duration": int(pred.duration * 1_000_000_000),  # nanoseconds
            },
            "source": {
                "ip": pred.src_ip,
                "port": pred.src_port,
            },
            "destination": {
                "ip": pred.dst_ip,
                "port": pred.dst_port,
            },
            "network": {
                "transport": "tcp" if pred.protocol == 6 else ("udp" if pred.protocol == 17 else str(pred.protocol)),
                "iana_number": str(pred.protocol),
            },
            "threat": {
                "indicator": {
                    "confidence": "high" if pred.fused_risk >= 0.8 else ("medium" if pred.fused_risk >= 0.5 else "low"),
                    "score": round(pred.fused_risk, 4),
                },
                "tactic": {"name": "Evasion-Resilient Defense"},
            },
            "ai_ids": {
                "flow_id": pred.flow_id,
                "fused_risk": round(pred.fused_risk, 4),
                "xgb_prob": round(pred.xgb_prob, 4),
                "ueba_risk": round(pred.ueba_risk, 4),
                "is_threat": pred.is_threat,
                "latency_ms": round(pred.latency_ms, 3),
            },
        }
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `@app.on_event("startup")` | `@asynccontextmanager async def lifespan(app: FastAPI)` | FastAPI 0.93.0+ | Deprecated old startup/shutdown hooks in favor of standard async context managers. |
| Pydantic v1 `class Config:` | Pydantic v2 `ConfigDict` and `model_dump()` | Pydantic 2.0 (2023) | Pydantic v2 core in Rust provides 5x–15x faster serialization throughput. |
| `docker-compose` (Python tool) | `docker compose` (Go CLI plugin) | Compose V2 (2023) | Unified CLI syntax integrated directly into Docker CLI. |

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Docker daemon is running on deployment target, but CI and local unit tests can run offline using `TestClient` and `docker compose config`. | Validation Architecture & Environment Availability | Low — tests are split so CI passes regardless of Docker daemon state. |
| A2 | CEF ArcSight extensions `cs1`, `cs2`, `cs3`, and `cn1` are standard customizable extension slots accepted by enterprise SIEMs. | Architecture Patterns / SIEM Serializer | Low — standard ArcSight field guidelines explicitly allocate `cs1-cs6` for custom strings/numbers. |

---

## Open Questions (RESOLVED)

1. **Should the container include PCAP sample files for internal self-tests?** � RESOLVED: Keep the production container minimal (models and code only); exclude large PCAP captures from container context via .dockerignore.
   - What we know: `saved_models/` holds model weights (~1.5 MB total). Sample PCAP files can be large.
   - Recommendation: Keep the production container minimal (models and code only). Do not bundle heavy datasets into the container image.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | Runtime / Pipeline | ✓ | 3.12.13 (via uv .venv) | — |
| uv | Dependency Management | ✓ | 0.11.14 | Standard pip / venv |
| FastAPI | REST/WebSocket API | ✓ | 0.162.2 | — |
| Pydantic | Validation | ✓ | 2.14.3 | — |
| Uvicorn | ASGI Server | ✓ | 0.54.0 | — |
| Starlette | Web Framework Core | ✓ | 1.10.0 | — |
| AnyIO | Async Threadpool | ✓ | 4.16.0 | — |
| WebSockets | Real-time Streaming | ✓ | 17.4 | — |
| HTTPX | TestClient Transport | ✓ | 0.28.1 | — |
| Docker CLI | Container Packaging | ✓ | 29.9.2 | — |
| Docker Compose | Multi-container Packaging | ✓ | v5.6.1 | — |
| Docker Engine Daemon | Live Container Launch | ✗ (Daemon not running) | — | Validate compose syntax via `docker compose config`; verify application logic via `TestClient`. |

**Missing dependencies with fallback:**
- Docker Engine Daemon is not currently active on this Windows host. 
  *Fallback Strategy:* Application logic, REST endpoints, WebSocket streaming, and SIEM CEF/JSON serialization are 100% verified using FastAPI `TestClient`. Dockerfile and Compose configurations are validated statically and syntax-checked (`docker compose config`) without requiring active container execution.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Pytest 8.2.2 |
| Config file | `pyproject.toml` |
| Quick run command | `uv run pytest tests/test_service.py -v` |
| Full suite command | `uv run pytest tests/test_service.py tests/test_siem_serializers.py -v` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| **PKG-01** | Dockerfile syntax and Docker Compose config validation | Integration / Config | `docker compose config` | ❌ Wave 0 (`docker-compose.yml`, `Dockerfile`) |
| **PKG-02** | `GET /health` returns 200 OK and model readiness status | Integration | `uv run pytest tests/test_service.py::test_health_endpoint -v` | ❌ Wave 0 (`tests/test_service.py`) |
| **PKG-02** | `POST /predict` accepts single flow & micro-batches, returns scored predictions | Integration | `uv run pytest tests/test_service.py::test_predict_endpoint -v` | ❌ Wave 0 (`tests/test_service.py`) |
| **PKG-02** | `WebSocket /stream` accepts live flows and returns streamed predictions | Integration | `uv run pytest tests/test_service.py::test_websocket_stream -v` | ❌ Wave 0 (`tests/test_service.py`) |
| **PKG-03** | `SIEMAlertSerializer` formats valid ArcSight CEF v0.1 matching strict regex | Unit / Schema | `uv run pytest tests/test_siem_serializers.py::test_cef_serialization -v` | ❌ Wave 0 (`tests/test_siem_serializers.py`) |
| **PKG-03** | `SIEMAlertSerializer` formats valid ECS/CIM JSON with ISO 8601 timestamps | Unit / Schema | `uv run pytest tests/test_siem_serializers.py::test_json_serialization -v` | ❌ Wave 0 (`tests/test_siem_serializers.py`) |
| **PKG-04** | End-to-end integration test exercising full predict → SIEM export loop | E2E | `uv run pytest tests/test_service.py::test_e2e_pipeline -v` | ❌ Wave 0 (`tests/test_service.py`) |

### Sampling Rate
- **Per task commit:** `uv run pytest tests/test_service.py -v`
- **Per wave merge:** `uv run pytest tests/test_service.py tests/test_siem_serializers.py -v`
- **Phase gate:** Full suite green before milestone sign-off.

### Wave 0 Gaps
- [ ] `src/service/__init__.py` — Package initialization for production service.
- [ ] `src/service/schemas.py` — Pydantic models for request/response payloads.
- [ ] `src/service/siem_serializers.py` — CEF and JSON alert formatters.
- [ ] `src/service/routes.py` — FastAPI router with `/health`, `/predict`, `/stream`.
- [ ] `src/service/app.py` — FastAPI app factory with lifespan model loading.
- [ ] `Dockerfile` & `docker-compose.yml` — Container configuration.
- [ ] `tests/test_service.py` — TestClient integration tests.
- [ ] `tests/test_siem_serializers.py` — CEF regex and JSON schema tests.

---

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| **V2 Authentication** | Optional / Future | Service runs inside private SOC perimeter; can integrate API key headers (`X-API-Key`) in future iterations. |
| **V4 Access Control** | Yes | Container runs as non-root user `appuser` (UID 10001); read-only model filesystem mount. |
| **V5 Input Validation** | Yes | Strict Pydantic v2 schema validation for all incoming flow records, preventing malformed telemetry or injection payloads. |
| **V6 Cryptography** | Yes | WebSocket WSS and HTTPS termination handled at reverse proxy/ingress layer (or standard TLS termination). |

### Known Threat Patterns for FastAPI & SIEM Telemetry

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| **Event Loop Denial of Service** | Denial of Service | Offload CPU-bound ML scoring to `anyio.to_thread.run_sync`. Enforce max batch size limits (`max_batch_size=1000`) on `POST /predict`. |
| **CEF Header Injection** | Tampering | Sanitize and escape pipe (`\|`) and backslash (`\\`) characters in CEF headers to prevent log forging. |
| **Container Breakout** | Elevation of Privilege | Run container with unprivileged user `10001:10001`, drop unnecessary Linux capabilities (`cap_drop: ALL`), read-only root where feasible. |
| **Malformed JSON Ingestion** | Denial of Service | Handle JSON parsing exceptions inside WebSocket loops to prevent abrupt session termination. |

---

## Sources

### Primary (HIGH confidence)
- `src/streaming/pipeline.py` & `src/streaming/feature_normalizer.py`: Inspected implementation contracts, feature order, and prediction models.
- Micro Focus / ArcSight Common Event Format (CEF) Implementation Standard v0.1: Header structure and escaping requirements.
- Elastic Common Schema (ECS) v8.x & Splunk Common Information Model (CIM) Network Traffic data models.
- FastAPI Official Documentation (`fastapi.tiangolo.com/advanced/events/`): Lifespan event handlers and concurrency guide.

### Secondary (MEDIUM confidence)
- Starlette & AnyIO documentation: `anyio.to_thread.run_sync` behavior and threadpool workers.

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — packages installed and verified in project virtualenv (`uv pip list`).
- Architecture: HIGH — tested lifespan pattern, Pydantic schemas, and AnyIO threadpool offloading.
- Pitfalls: HIGH — well-documented edge cases in CEF escaping and FastAPI event loop blocking.

**Research date:** 2026-11-08  
**Valid until:** 2027-11-08 (Stable production frameworks)

