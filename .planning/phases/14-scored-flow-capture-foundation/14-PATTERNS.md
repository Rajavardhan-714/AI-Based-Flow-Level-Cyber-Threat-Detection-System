# Phase 14: Scored-Flow Capture Foundation - Pattern Map

**Mapped:** 2026-12-06
**Files analyzed:** 14 (9 new, 5 modified)
**Analogs found:** 11 exact/role-match / 14; 3 partial (SQLite store internals, feature-array encoding, `conftest.py` — see “No Analog Found”)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/service/capture/__init__.py` | package | — | `src/service/__init__.py` | exact |
| `src/service/capture/config.py` | config | transform | `src/service/app.py::get_cors_config` + `src/service/routes.py::_env_positive_int` | exact |
| `src/service/capture/source.py` | utility | transform | `src/service/siem_serializers.py` | role-match |
| `src/service/capture/model_id.py` | utility | file-I/O | `src/data/audit.py::compute_file_sha256` + `scripts/extract_sample_flows.py` | exact |
| `src/service/capture/records.py` | model | transform | `src/streaming/pipeline.py::StreamPrediction` + `siem_serializers._extract_prediction_fields` | role-match |
| `src/service/capture/store.py` | store | CRUD + file-I/O | `src/models/robust_fusion.py` (stateful class lifecycle) | role-match (no SQLite analog) |
| `src/service/app.py` (MODIFY) | config | event-driven (lifespan) | itself | exact |
| `src/service/routes.py` (MODIFY) | controller | request-response | itself | exact |
| `src/service/schemas.py` (MODIFY) | model | transform | itself | exact |
| `src/streaming/pipeline.py` (MODIFY) | service | transform | itself | exact |
| `docker-compose.yml` (DEFERRED — config, not modified this phase) | config | — | itself | exact |
| `tests/conftest.py` | test config | — | fixtures in `tests/test_service_api.py` / `tests/test_container_integration.py` | role-match |
| `tests/test_capture_store.py` | test | unit | `tests/test_streaming_pipeline.py`, `tests/test_audit_reproducibility.py` | role-match |
| `tests/test_capture_api.py` | test | integration | `tests/test_service_api.py` | exact |

---

## Pattern Assignments

### `src/service/capture/__init__.py` (package)

**Analog:** `src/service/__init__.py`

**Package re-export pattern** (lines 1-27):
```python
"""
Production Packaging & SIEM Microservice Package (Phase 12)
"""

from __future__ import annotations

from src.service.app import app, create_app
from src.service.schemas import (
    BatchPredictRequest,
    BatchPredictResponse,
    FlowInputRecord,
    HealthResponse,
    PredictionResponse,
)

__all__ = [
    "app",
    "create_app",
    "FlowInputRecord",
    "BatchPredictRequest",
    "PredictionResponse",
    "BatchPredictResponse",
    "HealthResponse",
]
```

**Conventions the new file must follow:**
- Triple-quoted package docstring naming the phase.
- `from __future__ import annotations` immediately after the docstring.
- Explicit `__all__` listing every public symbol.
- Re-export `CaptureStore`, `CaptureConfig`, `classify_source`, `compute_model_id` (per RESEARCH §Recommended Project Structure, line 166).

---

### `src/service/capture/config.py` (config, transform)

**Analogs:** `src/service/app.py::get_cors_config` (30-44) and `src/service/routes.py::_env_positive_int` (44-57).

**Env-parse-with-fallback pattern** (`src/service/app.py:30-44`):
```python
def get_cors_config() -> tuple[list[str], bool]:
    """
    Resolve CORS origins and credentials from ``CORS_ALLOW_ORIGINS``.

    The value is a comma-separated list of exact origins. A literal ``*`` is
    accepted for development, but credentials are then disabled because
    browsers reject wildcard origins combined with ``allow_credentials``.
    """
    raw = os.getenv("CORS_ALLOW_ORIGINS", DEFAULT_CORS_ORIGINS)
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    if not origins:
        origins = [origin.strip() for origin in DEFAULT_CORS_ORIGINS.split(",")]
    if "*" in origins:
        return ["*"], False
    return origins, True
```

**Positive-int guard to reuse** (`src/service/routes.py:44-57`):
```python
def _env_positive_int(name: str, default: int) -> int:
    """Read a positive integer environment variable, falling back safely."""
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        logger.warning("Ignoring invalid %s=%r; using %d.", name, raw, default)
        return default
    if value <= 0:
        logger.warning("Ignoring non-positive %s=%r; using %d.", name, raw, default)
        return default
    return value
```

**Conventions:**
- RESEARCH §8 (lines 873-908) recommends **moving** `_env_positive_int` into `capture/config.py` and importing it from `routes.py` (one rejection-logging behaviour). Keep `MAX_WS_FRAME_BYTES` / `MAX_STREAM_BATCH` module attributes in `routes.py` because `tests/test_service_api.py:395,405` monkeypatch them.
- Config is read **at startup only** (`CaptureConfig.from_env()`), never at import time (RESEARCH §2.3, lines 404-408).
- Unknown `CAPTURE_SOURCE_BASELINE` → `live` + warning (RESEARCH §4.3, line 683); do not raise at startup.
- Full env table: RESEARCH §8, lines 873-885.
- Parent dir creation (`mkdir(parents=True, exist_ok=True)`) before DB open; failure disables capture, not the service.

---

### `src/service/capture/source.py` (utility, transform)

**Analog:** `src/service/siem_serializers.py` — the repo’s established home for pure, module-level transformation helpers.

**Pure-helper style** (`src/service/siem_serializers.py:42-58`):
```python
def calculate_cef_severity(fused_risk: float) -> int:
    """
    Map continuous threat fused risk score in [0.0, 1.0] to CEF integer severity [1, 10].
    ...
    Clamped strictly to integer [1, 10].
    """
    try:
        val = float(fused_risk)
    except (TypeError, ValueError):
        val = 0.0
    clamped = max(0.0, min(1.0, val))
    return min(10, max(1, int(round(clamped * 10.0 + 1e-9))))
```

**Defensive-coercion style** (`src/service/siem_serializers.py:61-72`):
```python
def _extract_prediction_fields(pred: StreamPrediction | PredictionResponse | dict[str, Any]) -> dict[str, Any]:
    """Uniformly unpack threat prediction fields across dataclass, Pydantic model, or dict."""
    def get_attr(key: str, default: Any, alt_key: str | None = None) -> Any:
        if isinstance(pred, dict):
            val = pred.get(key)
            ...
```

**Conventions:**
- Module-level constants in CAPS at top (precedent: `siem_serializers.py`; also `PROTO_NAME_TO_INT` at `src/streaming/log_parser.py:18-26`).
- Implementation body: RESEARCH §4.1, lines 613-645 (`SOURCE_RANK`, `TEST_NET_V4`, `classify_source` returning `tuple[str, int, str]`).
- Fail-closed contract: rank is a **max** over baseline + declarations + auto markers; no branch lowers rank (RESEARCH §4.1, line 647).
- `_in_test_net` must catch `ValueError` → `False` (RESEARCH §4.2, line 666).
- Do **not** add loopback/RFC1918 to auto-downgrade (RESEARCH §4.2, line 667; A7).

---

### `src/service/capture/model_id.py` (utility, file-I/O)

**Analog:** `src/data/audit.py::compute_file_sha256` (22-45); exact repo precedent for hashing the three model artifacts is `scripts/extract_sample_flows.py` (73-74, 181-186).

**Hashing helper pattern** (`src/data/audit.py:22-45`):
```python
def compute_file_sha256(filepath: Path) -> str:
    """
    Compute SHA-256 hexdigest for a file using 64KB streaming chunks.

    Args:
        filepath: Path to file to hash.

    Returns:
        Lowercase hexadecimal SHA-256 digest string.

    Raises:
        FileNotFoundError: If filepath does not exist.
    """
    if not filepath.exists():
        raise FileNotFoundError(f"Cannot compute SHA-256: file not found at {filepath}")

    sha = hashlib.sha256()
    with open(filepath, "rb") as f:
        while True:
            chunk = f.read(65536)  # 64KB chunks
            if not chunk:
                break
            sha.update(chunk)
    return sha.hexdigest()
```

**Exact artifact-set precedent** (`scripts/extract_sample_flows.py:181-186`):
```python
    # Collect model hashes
    model_hashes = {
        "xgb_adversarial_model.joblib": sha256_file(MODELS_DIR / "xgb_adversarial_model.joblib"),
        "ueba_model.joblib": sha256_file(MODELS_DIR / "ueba_model.joblib"),
        "robust_fusion_model.pkl": sha256_file(MODELS_DIR / "robust_fusion_model.pkl"),
    }
```

**Conventions:**
- Implementation per RESEARCH §5.2 (lines 726-744): `compute_model_id(artifact_paths, fusion_method, threshold, *, override=None)` → `"m1-" + sha256[:16]`.
- Use `hashlib.file_digest(fh, "sha256")` (3.11+) rather than a manual chunk loop — RESEARCH “Don’t Hand-Roll”, line 254. The `audit.py` loop is the **style** analog; the stdlib helper is the recommended mechanism.
- Include missing artifacts explicitly (`f"{name}:missing\n"`) so a model swap changes the id.
- Compute once at startup; never per row (RESEARCH §5.2, line 750).
- Never use mtime/size (RESEARCH §5.2, line 752; Pitfall 8).

---

### `src/service/capture/records.py` (model, transform)

**Analogs:** `StreamPrediction` dataclass (`src/streaming/pipeline.py:29-51`) and `_extract_prediction_fields` (`src/service/siem_serializers.py:61-88`).

**Dataclass style** (`src/streaming/pipeline.py:29-51`):
```python
@dataclass(slots=True)
class StreamPrediction:
    """
    Enriched streaming threat prediction result for an individual flow.
    """

    flow_id: str
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: int
    timestamp: float
    duration: float
    xgb_prob: float
    ueba_risk: float
    fused_risk: float
    is_threat: bool
    latency_ms: float

    def to_dict(self) -> dict[str, object]:
        """Serialize prediction record to dictionary."""
        return asdict(self)
```

**Field-alignment reference** (`src/service/schemas.py:95-110`, `PredictionResponse`):
```python
class PredictionResponse(BaseModel):
    """Enriched scoring and threat verdict for an individual flow."""

    flow_id: str
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: int
    timestamp: float
    duration: float
    xgb_prob: float
    ueba_risk: float
    fused_risk: float
    is_threat: bool
    latency_ms: float
```

**Conventions:**
- `CaptureRecord` is a `@dataclass(slots=True)` with the same 14 fields plus `source`, `source_rank`, `source_reason`, `model_id`, `captured_at`, `features` (77-tuple/list), `feature_schema_hash` (RESEARCH §2.5, §3.1).
- `build_capture_records(...)` mirrors `_extract_prediction_fields`’s shape-tolerant unpacking (`StreamPrediction`, dict) and must **drop** rows whose feature length ≠ 77 with a warning (RESEARCH §3.3 rule 3, line 594).
- Truncate `flow_id` to 256 chars and IPs to 64 at build time, warning only — never reject the request (Pitfall 16, lines 1049-1053).
- Capture **raw** `StreamPrediction` floats, not `round(...)` values from `routes.py:187-191` (RESEARCH §3.1, line 503; A9).
- Feature order comes from `CIC_IDS2017_ORDERED_FEATURES` (`src/features/feature_aligner.py:25-104`) — never a local copy.

---

### `src/service/capture/store.py` (store, CRUD + file-I/O)

**Analog:** `src/models/robust_fusion.py` — the closest existing example of a long-lived, stateful, self-validating class with an explicit persist/reload lifecycle and module logger.

**Class lifecycle pattern** (`src/models/robust_fusion.py:23-67`):
```python
class RobustRiskFuser:
    """
    Evasion-resilient risk score fuser with nonlinear combination rules
    and dynamic threshold calibration.
    """

    SUPPORTED_METHODS = ("soft_or", "linear", "max")

    def __init__(
        self,
        weights: dict[str, float] | None = None,
        fusion_method: str = "soft_or",
        threshold: float = 0.5,
    ) -> None:
        """
        Initialize the RobustRiskFuser.

        Args:
            weights: Optional weight dictionary (e.g. {"ueba": 0.3, "supervised": 0.7}).
            ...
        """
        if fusion_method not in self.SUPPORTED_METHODS:
            raise ValueError(
                f"Unsupported fusion_method '{fusion_method}'. "
                f"Must be one of {self.SUPPORTED_METHODS}."
            )
        ...
        logger.info(
            "Initialized RobustRiskFuser: method=%s, threshold=%.3f, weights=%s",
            ...
        )
```

**Persist/load + directory creation** (`src/models/robust_fusion.py:180-194`):
```python
    def save(self, path: str | Path = "saved_models/robust_fusion_model.pkl") -> Path:
        """Serialize RobustRiskFuser to disk."""
        out_p = Path(path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, out_p)
        logger.info("Saved RobustRiskFuser to %s", out_p)
        return out_p

    @classmethod
    def load(cls, path: str | Path) -> "RobustRiskFuser":
        """Load serialized RobustRiskFuser from disk."""
        obj = joblib.load(path)
        if not isinstance(obj, cls):
            raise TypeError(f"Loaded object is of type {type(obj)}, expected {cls}.")
        return obj
```

**Conventions:**
- **No SQLite analog exists anywhere in the repo** (`rg sqlite3` → zero matches). Use RESEARCH §2 as the authority for DDL, upsert, pragmas, and connection lifecycle:
  - DDL: RESEARCH §2.1, lines 262-312.
  - Upsert: RESEARCH §2.2, lines 337-371.
  - `__init__` shape: RESEARCH §2.3, lines 381-392 (`threading.Lock`, `check_same_thread=False`, `isolation_level=None`).
  - Connection verdict: one writer + `threading.Lock` + separate read-only connection (RESEARCH §2.3, lines 394-400).
- **No `threading` usage exists in `src/` today** (`rg threading` → zero matches). Follow RESEARCH §2.3 / Pitfall 2 verbatim; there is no house style to copy.
- `record_batch_best_effort` is the only method routes import; it catches `Exception` (not `BaseException`) and never re-raises (RESEARCH §3.3, lines 576-596).
- `close()` must close writer **and** reader, called from lifespan shutdown (RESEARCH §2.3, line 413; Pitfall 11).
- Module surface Phases 15-18 depend on: RESEARCH §2.5, lines 430-447.
- Prune SQL and ordering: RESEARCH §6.2, lines 769-816. Commit inserts first, prune in its own transaction/`try` (Pitfall 10).
- Cached `row_count`; never `COUNT(*)` on the request path (RESEARCH §6.2, lines 809-814; Pitfall 9).
- SQL is fully parameterized; table/column names are compile-time constants (Security Domain, line 1333).

---

### `src/service/app.py` (MODIFY — config, lifespan/event-driven)

**Analog:** itself.

**Existing lifespan** (lines 47-78):
```python
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Asynchronous lifespan context manager managing model artifact loading on startup
    and clean state teardown on shutdown. Loads pre-trained models with zero retraining (D-01).
    """
    model_dir = os.getenv("MODEL_DIR", "saved_models")
    batch_size = int(os.getenv("BATCH_SIZE", "50"))
    fusion_method = os.getenv("FUSION_METHOD", "soft_or")

    logger.info("Initializing StreamingInferencePipeline from %s...", model_dir)
    app.state.start_time = time.time()
    app.state.ready = False

    try:
        pipeline = StreamingInferencePipeline(
            model_dir=model_dir,
            batch_size=batch_size,
            fusion_method=fusion_method,
        )
        app.state.pipeline = pipeline
        app.state.ready = True
        logger.info("StreamingInferencePipeline successfully attached to app.state. Ready for requests.")
    except Exception as exc:
        logger.error("Failed to initialize StreamingInferencePipeline: %s", exc)
        app.state.pipeline = None
        app.state.ready = False

    yield

    logger.info("Shutting down threat detection microservice.")
    app.state.ready = False
```

**Change set (additive only):**
- After the pipeline try/except and **before** `yield`, construct/attach the store inside its **own** `try/except Exception`; on failure `app.state.capture_store = None` + WARNING (RESEARCH §2.3, lines 404-416).
- After `yield`, close the store (RESEARCH §2.3, lines 410-413).
- Startup prune inside its own try/except, must not touch `app.state.ready` (RESEARCH §6.3, line 820).
- `create_app()` (lines 81-110) is unchanged.
- Keep the global singleton `app = create_app()` at line 110 — tests monkeypatch `src.service.app.StreamingInferencePipeline` (RESEARCH lines 1176-1184).

---

### `src/service/routes.py` (MODIFY — controller, request-response)

**Analog:** itself.

**Imports + module scaffolding** (lines 6-38):
```python
from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

import anyio
from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import JSONResponse

from src.service.schemas import (
    BatchPredictRequest,
    BatchPredictResponse,
    FlowInputRecord,
    HealthResponse,
    PredictionResponse,
)
from src.service.siem_serializers import SIEMAlertSerializer

logger = logging.getLogger(__name__)

router = APIRouter()
```

**Health composition** (lines 90-118) — extend, do not restructure:
```python
    is_ready = getattr(request.app.state, "ready", False)
    pipeline = getattr(request.app.state, "pipeline", None)

    models_loaded = {
        "xgboost_supervised": bool(pipeline and getattr(pipeline, "xgb_model", None) is not None),
        ...
    }

    all_models_ready = all(models_loaded.values())
    overall_healthy = is_ready and all_models_ready
    ...
    resp = HealthResponse(
        status="healthy" if overall_healthy else "degraded",
        model_readiness=overall_healthy,
        models_loaded=models_loaded,
        uptime_seconds=round(uptime, 2),
        timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    )

    if not overall_healthy:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=resp.model_dump(),
        )

    return resp
```
Add `capture = await anyio.to_thread.run_sync(store.health_snapshot)` **before** constructing `HealthResponse`, and pass `capture=capture` (RESEARCH §3.2, lines 560-571). `status`/`model_readiness`/HTTP code remain a function of `ready` + three model attrs only (RESEARCH §7.2, line 849).

**Offload idiom to reuse** (lines 172-175):
```python
    t0 = time.perf_counter()
    # Offload CPU inference to worker threadpool to preserve async event-loop responsiveness (T-12-04)
    raw_predictions = await anyio.to_thread.run_sync(pipeline.process_batch, records)
    total_batch_latency_ms = (time.perf_counter() - t0) * 1000.0
```
Change to `partial(pipeline.process_batch, with_features=True)` and unpack `(raw_predictions, feat_matrix)`; `total_batch_latency_ms` stays scoring-only (RESEARCH §3.2, lines 521-523). Insert capture after `prediction_responses` (line 194) and **before** the format branches at 197/201 (Pitfall 14).

**WebSocket scoring block** (lines 332-343) — capture in its **own** `try/except` before the format branches, so a capture error cannot fall into the “Inference execution error.” handler at 344-348 (RESEARCH §3.2, line 558).

**Envelope stripping** (line 282) — currently only `format`:
```python
                    flow_dict = {k: v for k, v in data.items() if k != "format"}
```
Must also strip `source` (Pitfall 13, lines 1031-1035).

**Signature additions:**
- `predict_flows(..., source: str | None = None)` as **query param without `pattern=`** — invalid values degrade to demo, never 422 (RESEARCH §4.3, line 674).
- `stream_telemetry_endpoint(websocket, format="standard", source: str | None = None)` mirroring the existing `format` param (RESEARCH §4.3, line 676).
- Connection rank computed at accept; frame rank = `max(connection_rank, frame, records, auto)` (RESEARCH §4.3, line 681).

---

### `src/service/schemas.py` (MODIFY — model, transform)

**Analog:** itself.

**Existing tail to extend** (lines 95-129):
```python
class PredictionResponse(BaseModel):
    """Enriched scoring and threat verdict for an individual flow."""
    flow_id: str
    ...
    latency_ms: float


class BatchPredictResponse(BaseModel):
    """Enriched response for a batch of scored flows."""
    predictions: list[PredictionResponse]
    count: int
    batch_latency_ms: float


class HealthResponse(BaseModel):
    """Microservice health, model readiness, and operational status payload."""

    status: str
    model_readiness: bool
    models_loaded: dict[str, bool]
    uptime_seconds: float
    timestamp: str
```

**Conventions:**
- Header block: module docstring + `from __future__ import annotations` + `import time` / `uuid` / `typing` + `from pydantic import BaseModel, ConfigDict, Field, model_validator` (lines 1-12).
- Add `CaptureHealth(BaseModel)` and `capture: CaptureHealth | None = None` exactly as RESEARCH §7.1 (lines 826-841).
- `None` default is load-bearing: `tests/test_service_api.py:107-117` constructs `HealthResponse` with five fields and must pass unchanged (Pitfall 15; RESEARCH line 845).
- Do not rename/reorder existing fields — frontend `validateEngineHealth` maps only the five (`frontend/src/services/api.ts:80-86`, RESEARCH lines 855-867).
- `FlowInputRecord` remains `extra="allow"` so per-record `source` is readable as `record.get("source")` (RESEARCH §4.3, line 675; `schemas.py:28,77-78`).

---

### `src/streaming/pipeline.py` (MODIFY — service, transform)

**Analog:** itself.

**Signature + matrix computation** (lines 143-161):
```python
    def process_batch(
        self, flow_records: Sequence[FlowRecord | RawFlowEvent]
    ) -> list[StreamPrediction]:
        """
        Score a micro-batch of flow records using vectorized feature extraction and model inference.

        Args:
            flow_records: Sequence of FlowRecord or RawFlowEvent objects.

        Returns:
            List of StreamPrediction objects with latency and threat metrics.
        """
        if not flow_records:
            return []

        t_start = time.perf_counter_ns()

        # Step 1: Canonical Feature Normalization into (N, 77) matrix
        feat_matrix = self.normalizer.to_feature_matrix(flow_records)
```

**Artifact path resolution** (lines 87-116, excerpt) — record choices here:
```python
        xgb_path = self.model_dir / "xgb_adversarial_model.joblib"
        if not xgb_path.exists():
            xgb_path = self.model_dir / "xgb_model.joblib"
        ...
        ueba_path = self.model_dir / "ueba_model.joblib"
        ...
        fusion_path = self.model_dir / "robust_fusion_model.pkl"
        if not fusion_path.exists():
            fusion_path = self.model_dir / "fusion_model.pkl"
```

**Change set (additive only):**
- `*, with_features: bool = False`; return `predictions, feat_matrix` when true (RESEARCH §3.1, lines 206-217). Empty-input early return at line 155-156 must stay behaviour-compatible.
- In `_load_models`, set `self.artifact_paths = {"xgb": ..., "ueba": ..., "fusion": ... or None}` once (RESEARCH §5.1, lines 712-720).
- **Do not** stash the matrix on `self` (RESEARCH §3.1 anti-pattern, line 221).
- Existing tests must pass with **zero edits**: `tests/test_streaming_pipeline.py:80-90` calls `process_batch(records)` positionally.

---

### `docker-compose.yml` (DEFERRED — config, NOT modified this phase)

**Status: DEFERRED.** This section is retained as the design note for the eventual writable-mount change, but no Phase 14 plan edits `docker-compose.yml`. The compose file ships `read_only: true` with no writable data mount, so capture is disabled at container startup (the store cannot create `data/capture/`). Durable capture in a container requires an operator-owned change (writable `./data/capture` volume + UID check), tracked in `14-CONTEXT.md § Deferred Ideas` and `14-RESEARCH.md § Open Questions (RESOLVED)` item 5 with the deployment operator as owner. Leaving the file untouched keeps Phase 14 inside `src/` + `tests/` and outside the packaging gate.

**Analog:** itself (lines 14-45).

**Current env + volume block** (lines 14-30):
```yaml
    environment:
      - LOG_LEVEL=INFO
      - MODEL_DIR=/app/saved_models
      - BATCH_SIZE=50
      - FUSION_METHOD=soft_or
      # Comma-separated exact origins; "*" disables credentials automatically.
      - CORS_ALLOW_ORIGINS=${CORS_ALLOW_ORIGINS:-http://localhost:3000,http://localhost:5173}
      - MAX_WS_FRAME_BYTES=${MAX_WS_FRAME_BYTES:-1048576}
      - MAX_STREAM_BATCH=${MAX_STREAM_BATCH:-1000}
    volumes:
      # Read-only model artifact mount prevents runtime tampering (D-01, T-12-02)
      - ./saved_models:/app/saved_models:ro
    # Runtime hardening: immutable root filesystem, no Linux capabilities,
    # and a small writable /tmp for Python/uvicorn scratch files.
    read_only: true
```

**Change set (only when the deferral is lifted, not in Phase 14):** add `CAPTURE_DB_PATH`, `CAPTURE_MAX_ROWS`, `CAPTURE_MAX_AGE_DAYS`, `CAPTURE_SOURCE_BASELINE` env entries and a `./data/capture:/app/data/capture` volume (RESEARCH §8.1). Keep the `saved_models:ro` volume and `read_only: true` untouched. Do not apply this in Phase 14.

**Verification constraint (for the future change):** `tests/test_container_integration.py:169-175` asserts `any("saved_models" in v and ":ro" in v)`; `:178-191` asserts env contains `MODEL_DIR`/`FUSION_METHOD`/`CORS_ALLOW_ORIGINS`/`MAX_WS_FRAME_BYTES`/`MAX_STREAM_BATCH`; `:194-199` asserts `read_only is True`, `cap_drop == ["ALL"]`, `no-new-privileges:true`. Additive changes would satisfy all; Phase 14 makes none.

`.gitignore` needs **no change**: `/data/` and `/data/**` are already ignored (`.gitignore:14-15`).

---

### `tests/conftest.py` (test config)

**Analog:** none exists (`tests/conftest.py` absent). Nearest fixture patterns: `tests/test_service_api.py:25-49` and `tests/test_container_integration.py:24-49`.

**Fixture-with-docstring style** (`tests/test_service_api.py:25-49`):
```python
@pytest.fixture
def client() -> TestClient:
    """Create a TestClient instance managing app lifespan."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def sample_flow_dict() -> dict:
    """Sample valid flow telemetry input record."""
    return {
        "flow_id": "test_flow_001",
        "src_ip": "192.168.1.100",
        ...
    }
```

**Repo-root constant pattern** (`tests/test_container_integration.py:21`):
```python
REPO_ROOT = Path(__file__).resolve().parent.parent
```

**Conventions (RESEARCH Pitfall 12 + Wave 0 gaps):**
- Autouse fixture setting `CAPTURE_DB_PATH=<tmp_path>/capture.db` and `CAPTURE_PRUNE_INTERVAL=1` (RESEARCH lines 1025-1029, 1301).
- Header docstring mirroring existing test modules; `from __future__ import annotations`.
- Do **not** import the singleton `src.service.app.app` in new phase tests — build from `create_app()` (RESEARCH anti-flake rule 4, line 1312).

---

### `tests/test_capture_store.py` (test, unit)

**Analog:** `tests/test_streaming_pipeline.py` (fixture + model load + assertions) and `tests/test_audit_reproducibility.py` (`tmp_path`-style temp dirs).

**Unit-test module style** (`tests/test_streaming_pipeline.py:1-44`):
```python
"""
Tests for End-to-End Streaming Inference Pipeline and Latency Benchmark (Phase 11 — STREAM-03, STREAM-04)
"""

from __future__ import annotations

import json

import pytest

from scripts.run_streaming_benchmark import run_benchmark
from src.streaming.flow_aggregator import FlowAggregator, FlowRecord
...

@pytest.fixture
def sample_flow_records() -> list[FlowRecord]:
    """Generate a sequence of synthetic FlowRecord objects for testing."""
    ...
```

**Conventions:**
- Test names in RESEARCH §Validation map (lines 1192-1213) — e.g. `test_rescore_upserts_without_duplicate_row`, `test_fixture_flow_id_auto_downgraded`.
- Each test gets a one-line docstring (repo-wide convention).
- No FastAPI imports; construct `CaptureConfig`/`CaptureStore` directly against `tmp_path`.
- Use `store.get_flow()` / `store.count()` / `store.count_by_source()`; never open the SQLite file directly (RESEARCH line 1186).
- Fault-injection matrix: RESEARCH lines 1281-1292.
- Assertion rules: count/order/equality, never “non-zero feature” (Pitfall 5); `abs=1e-5` for score comparisons (A9); `!=` for `captured_at` changes (anti-flake rule 1).

---

### `tests/test_capture_api.py` (test, integration)

**Analog:** `tests/test_service_api.py` — same role and data flow (FastAPI `TestClient` + `app.state` + `monkeypatch`).

**Client fixture + payload** (lines 25-49) as above; **env-mutation idiom** (lines 362-371):
```python
def test_cors_config_uses_explicit_origins(monkeypatch):
    """Verify CORS origins come from CORS_ALLOW_ORIGINS as an explicit list."""
    monkeypatch.setenv(
        "CORS_ALLOW_ORIGINS",
        "https://soc.example.com, https://ops.example.com",
    )
    origins, credentials = get_cors_config()
```

**Injected-failure idiom** (lines 419-432):
```python
def test_websocket_inference_error_is_sanitized(client, sample_flow_dict, monkeypatch):
    """Verify internal exception details are not returned to WebSocket clients."""
    pipeline = client.app.state.pipeline

    def _boom(_records):
        raise RuntimeError("internal-secret-detail")

    monkeypatch.setattr(pipeline, "process_batch", _boom)
    with client.websocket_connect("/stream") as websocket:
        websocket.send_json(sample_flow_dict)
        error_frame = websocket.receive_json()
        assert error_frame["status"] == 500
```

**Conventions:**
- Use the **session-scoped pipeline + per-test `create_app()`** recipe (RESEARCH lines 1161-1184) — a function-scoped `TestClient(app)` re-loads three joblib artifacts (~11 s each) and blows the 30 s quick-run budget.
- Store access via `client.app.state.capture_store` (RESEARCH line 1186).
- `with TestClient(...)` must exit before `tmp_path` cleanup (Windows WAL handles; Pitfall 11, anti-flake rule 5).
- Health assertions: unchanged five top-level fields, `capture` block shape, 503 path preserves `detail["capture"]` (RESEARCH lines 1279).
- Forced-failure tests: RESEARCH lines 1253-1272 (three injection levels).

---

## Shared Patterns

### Logging
**Source:** `src/service/routes.py:36`, `src/service/app.py:20`, `src/streaming/pipeline.py:26`
**Apply to:** every new `capture/*` module and every modified file
```python
logger = logging.getLogger(__name__)
```
- Lazy `%s` formatting, never f-strings in log calls: `logger.warning("Ignoring invalid %s=%r; using %d.", name, raw, default)` (`routes.py:52`).
- Exception context via `exc_info=True` on the best-effort capture path (RESEARCH §3.3, line 586; Security Domain line 1339 — log counts/types, not raw client strings).
- Existing style uses `logger.error("... : %s", exc)` for caught exceptions (`app.py:71`, `routes.py:345`).

### Error Handling / Boundary Discipline
**Source:** `src/service/routes.py:137-170`, `src/service/app.py:70-73`
**Apply to:** hooks in `routes.py`, store construction in `app.py`
- `getattr(request.app.state, "x", None)` + explicit `if not x: raise HTTPException(503, ...)` (`routes.py:137-142`).
- Startup failure is logged and recorded as `None` state; it never raises out of lifespan (`app.py:70-73`).
- Capture path adds a second layer: `record_batch_best_effort` swallows, hooks also wrap in `try/except` (RESEARCH §3.2, lines 526-536).
- Never leak exception text to `/health` or WebSocket frames (RESEARCH Security Domain, line 1341; `routes.py:344-348`).

### Offloading CPU/blocking work
**Source:** `src/service/routes.py:172-175`, `:332-334`
**Apply to:** both capture hooks and the `/health` snapshot
```python
raw_predictions = await anyio.to_thread.run_sync(pipeline.process_batch, records)
```
- `run_sync` accepts no keyword args — use `functools.partial(pipeline.process_batch, with_features=True)` (RESEARCH Sources, line 1360).
- Never call `sqlite3` directly in an `async def` body (Pitfall 1).

### Configuration
**Source:** `src/service/app.py:38-44`, `src/service/routes.py:44-61`
**Apply to:** `capture/config.py` (compose deferred — see the `docker-compose.yml` section)
- `os.getenv(name, default)` + safe parse + `logger.warning` fallback; never crash startup over a bad operator value.
- Module constants for defaults at top of file; env read at construction/startup.

### Typing & Docstrings
**Source:** all `src/service/*.py`, `src/streaming/*.py`
**Apply to:** every new file
- `from __future__ import annotations` first import.
- Builtin generics + PEP 604 unions (`list[str]`, `str | None`, `dict[str, Any]`).
- Module docstring names the phase and requirement IDs, e.g. `(Phase 12 — PKG-02, D-01, ...)`; Phase 14 files should follow with `(Phase 14 — CAP-01..CAP-04)`.
- Public functions/classes carry `Args:` / `Returns:` docstrings (`robust_fusion.py:37-44`, `audit.py:22-34`).

### Pydantic v2
**Source:** `src/service/schemas.py:25-92`
**Apply to:** `CaptureHealth` / `HealthResponse`
- `model_config = ConfigDict(...)` (not `class Config`).
- `Field(default=..., ge=..., le=..., description=...)` for bounds.
- Computed/serialized output via `model_dump()`; the 503 path relies on it (`routes.py:113-116`).

### Testing
**Source:** `tests/test_service_api.py`, `tests/test_container_integration.py`
**Apply to:** the three test files
- One-line docstring per test; `pytest.fixture` with docstring.
- `monkeypatch.setenv` / `delenv` / `setattr` for env and injection.
- `tmp_path` for any filesystem artifact; `with TestClient(app)` for lifespan.
- Compose assertions use tolerant `any(... in str(...))` checks so additive changes stay safe.

---

## No Analog Found

| File | Role | Data Flow | Reason | Fallback |
|------|------|-----------|--------|----------|
| `src/service/capture/store.py` (SQLite internals) | store | CRUD / file-I/O | Repo has **zero** `sqlite3` usage and **zero** `threading` usage (`rg sqlite3`, `rg threading` → no matches). | Copy DDL/upsert/pragmas/prune from RESEARCH §2.1-2.2, §2.4, §6.2 verbatim; copy class shape from `src/models/robust_fusion.py`. |
| `src/service/capture/records.py` (77-feature JSON array encoding) | model | transform | No existing code serializes the canonical vector to JSON. | `json.dumps(values, separators=(",", ":"))` per RESEARCH “Don’t Hand-Roll” line 251; order from `CIC_IDS2017_ORDERED_FEATURES`. |
| `tests/conftest.py` | test config | — | No `tests/conftest.py` exists; every module defines its own fixtures. | Autouse fixture per RESEARCH Wave 0 gap (lines 1299-1305); style from `tests/test_service_api.py:25-29`. |

---

## Files Considered But Not Modified

| File | Why no change |
|------|---------------|
| `.gitignore` | `/data/` and `/data/**` already ignored (lines 14-15) — capture DB path is covered. |
| `Dockerfile` | `CMD` already launches a single uvicorn process (line 66); healthcheck unchanged. |
| `src/service/__init__.py` | Research’s structure only requires `capture/__init__.py`; adding exports here is optional and not in the file list. |
| `src/features/feature_aligner.py` | `CIC_IDS2017_ORDERED_FEATURES` is read-only source of truth (lines 25-104). |
| `src/streaming/feature_normalizer.py` | `to_feature_matrix` is reused as-is; no edit. |
| `scripts/extract_sample_flows.py` | Hashing precedent only; no edit. |

---

## Metadata

**Analog search scope:** `src/service/`, `src/streaming/`, `src/models/`, `src/data/`, `src/features/`, `tests/`, `scripts/`, repo root config.
**Files scanned:** ~20 (full reads: routes.py, app.py, schemas.py, pipeline.py, siem_serializers.py, robust_fusion.py, test_service_api.py; targeted reads: feature_normalizer.py, log_parser.py, audit.py, extract_sample_flows.py, test_container_integration.py, test_streaming_pipeline.py, docker-compose.yml, Dockerfile, .gitignore, requirements.txt).
**Tracked-source gate:** all 14 named analog paths verified present via `git ls-files -- <path>` (non-empty). No `.gsd/capabilities/` mirror paths were considered.
**Negative searches:** `rg sqlite3` → 0; `rg threading` → 0; `tests/conftest.py` → absent.
**Pattern extraction date:** 2026-12-06
