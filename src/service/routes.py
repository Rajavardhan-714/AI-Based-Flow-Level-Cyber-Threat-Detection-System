"""
FastAPI REST and WebSocket Endpoint Route Handlers
(Phase 12 — PKG-02, D-01, D-02, T-12-03, T-12-04, T-12-05)
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from functools import partial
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

from src.service.capture.config import env_positive_int
from src.service.capture.records import build_capture_records
from src.service.capture.source import classify_source
from src.service.schemas import (
    BatchPredictRequest,
    BatchPredictResponse,
    CaptureHealth,
    FlowInputRecord,
    HealthResponse,
    PredictionResponse,
)
from src.service.siem_serializers import SIEMAlertSerializer

logger = logging.getLogger(__name__)

router = APIRouter()

DEFAULT_MAX_WS_FRAME_BYTES = 1024 * 1024  # 1 MiB per WebSocket frame
DEFAULT_MAX_STREAM_BATCH = 1000  # mirrors the REST batch ceiling

MAX_WS_FRAME_BYTES = env_positive_int("MAX_WS_FRAME_BYTES", DEFAULT_MAX_WS_FRAME_BYTES)
MAX_STREAM_BATCH = env_positive_int("MAX_STREAM_BATCH", DEFAULT_MAX_STREAM_BATCH)

DISABLED_CAPTURE_BLOCK: dict[str, Any] = {
    "enabled": False,
    "last_write_at": None,
    "failure_count": 0,
    "row_count": 0,
}


def serialize_predictions(
    predictions: list[Any],
    fmt: str,
) -> tuple[Any, str]:
    """Serialize predictions into the requested SIEM or standard format."""
    normalized_fmt = fmt.lower().strip()
    if normalized_fmt == "cef":
        cef_lines = "\n".join(SIEMAlertSerializer.to_cef(p) for p in predictions)
        return cef_lines, "text/plain"
    if normalized_fmt in ("json", "siem"):
        ecs_events = [SIEMAlertSerializer.to_json(p) for p in predictions]
        return ecs_events, "application/json"
    return [p.to_dict() if hasattr(p, "to_dict") else p for p in predictions], "application/json"


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service Health & Model Readiness Probe",
    status_code=status.HTTP_200_OK,
)
async def health_probe(request: Request) -> HealthResponse:
    """
    Check microservice operational status and pre-trained model readiness.
    Fails with HTTP 503 if models are not loaded or pipeline is not ready.
    """
    is_ready = getattr(request.app.state, "ready", False)
    pipeline = getattr(request.app.state, "pipeline", None)

    models_loaded = {
        "xgboost_supervised": bool(pipeline and getattr(pipeline, "xgb_model", None) is not None),
        "ueba_isolation_forest": bool(pipeline and getattr(pipeline, "ueba_model", None) is not None),
        "robust_risk_fuser": bool(pipeline and getattr(pipeline, "fuser", None) is not None),
    }

    all_models_ready = all(models_loaded.values())
    overall_healthy = is_ready and all_models_ready

    uptime = time.time() - getattr(request.app.state, "start_time", time.time())

    # Capture health is additive: it never influences status/model_readiness or
    # the HTTP code, and it is always a schema-valid, non-null object (D-11).
    store = getattr(request.app.state, "capture_store", None)
    if store is not None and store.enabled:
        try:
            capture = await anyio.to_thread.run_sync(store.health_snapshot)
        except Exception:
            logger.warning("capture health snapshot failed; reporting counters only.", exc_info=True)
            capture = {"enabled": True, "last_write_at": None, "failure_count": 0, "row_count": 0}
    else:
        capture = DISABLED_CAPTURE_BLOCK

    resp = HealthResponse(
        status="healthy" if overall_healthy else "degraded",
        model_readiness=overall_healthy,
        models_loaded=models_loaded,
        uptime_seconds=round(uptime, 2),
        timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        capture=CaptureHealth(**capture),
    )

    if not overall_healthy:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=resp.model_dump(),
        )

    return resp


@router.post(
    "/predict",
    summary="Score Network Flows for Cyber Threat Indicators",
    status_code=status.HTTP_200_OK,
)
async def predict_flows(
    payload: BatchPredictRequest | FlowInputRecord | list[FlowInputRecord],
    request: Request,
    format: str = Query(default="standard", pattern="^(standard|cef|json|siem)$"),
    source: str | None = Query(default=None),
) -> Any:
    """
    Evaluate single or micro-batch flow telemetry records through the hybrid ensemble.
    Offloads CPU-bound gradient-boosted tree and Isolation Forest calculations
    to worker threads via anyio.to_thread.run_sync per T-12-04.
    Supports format selection: standard, cef, json/siem (PKG-03).
    An optional ``source`` declaration can only downgrade the stored source (D-01).
    """
    pipeline = getattr(request.app.state, "pipeline", None)
    if not pipeline:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Inference pipeline not initialized.",
        )

    store = getattr(request.app.state, "capture_store", None)
    baseline = store.config.source_baseline if store is not None else "live"

    is_single = False
    records: list[dict[str, Any]] = []

    if isinstance(payload, BatchPredictRequest):
        records = [f.to_record_dict() for f in payload.flows]
    elif isinstance(payload, FlowInputRecord):
        is_single = True
        records = [payload.to_record_dict()]
    elif isinstance(payload, list):
        records = [item.to_record_dict() for item in payload]
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unsupported payload format.",
        )

    if not records:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No flow records provided for prediction.",
        )

    if len(records) > 1000:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Batch size {len(records)} exceeds maximum allowed limit of 1000 flows.",
        )

    t0 = time.perf_counter()
    # Offload CPU inference to worker threadpool to preserve async event-loop responsiveness (T-12-04)
    raw_predictions, feat_matrix = await anyio.to_thread.run_sync(
        partial(pipeline.process_batch, with_features=True), records
    )
    total_batch_latency_ms = (time.perf_counter() - t0) * 1000.0

    prediction_responses = [
        PredictionResponse(
            flow_id=p.flow_id,
            src_ip=p.src_ip,
            dst_ip=p.dst_ip,
            src_port=p.src_port,
            dst_port=p.dst_port,
            protocol=p.protocol,
            timestamp=p.timestamp,
            duration=p.duration,
            xgb_prob=round(p.xgb_prob, 5),
            ueba_risk=round(p.ueba_risk, 5),
            fused_risk=round(p.fused_risk, 5),
            is_threat=p.is_threat,
            latency_ms=round(p.latency_ms, 4),
        )
        for p in raw_predictions
    ]

    # Best-effort capture before the early format returns so every transport
    # path is durable (Pitfall 14). A capture error never reaches the response.
    if store is not None and store.enabled:
        try:
            captured_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            rows = build_capture_records(
                records=records,
                predictions=raw_predictions,
                features=feat_matrix,
                baseline=baseline,
                model_id=store.model_id,
                captured_at=captured_at,
                declared_sources=[source] * len(records) if source else None,
                prefixes=store.config.demo_prefixes,
            )
            await anyio.to_thread.run_sync(store.record_batch_best_effort, rows)
        except Exception:
            logger.warning("capture hook failed; continuing", exc_info=True)

    # Best-effort autonomous push to /stream?mode=push subscribers (STREAM-UI-01).
    stream_bus = getattr(request.app.state, "stream_bus", None)
    if stream_bus is not None:
        try:
            corr_id = request.headers.get("X-Correlation-ID") or uuid.uuid4().hex[:12]
            stream_bus.publish_batch(
                [p.to_dict() for p in raw_predictions],
                correlation_id=corr_id,
            )
        except Exception:
            logger.warning("stream_bus publish failed; continuing", exc_info=True)

    # Handle SIEM export format requests (PKG-03, D-03)
    if format == "cef":
        cef_body, media_type = serialize_predictions(prediction_responses, "cef")
        return Response(content=cef_body, media_type=media_type)

    if format in ("json", "siem"):
        ecs_records, _ = serialize_predictions(prediction_responses, "json")
        return JSONResponse(content=ecs_records)

    if is_single and len(prediction_responses) == 1:
        return prediction_responses[0]

    return BatchPredictResponse(
        predictions=prediction_responses,
        count=len(prediction_responses),
        batch_latency_ms=round(total_batch_latency_ms, 3),
    )


@router.websocket("/stream")
async def stream_telemetry_endpoint(
    websocket: WebSocket,
    format: str = "standard",
    source: str | None = None,
    mode: str = "standard",
    heartbeat_s: float = 15.0,
) -> None:
    """
    Full-duplex WebSocket endpoint for continuous real-time telemetry streaming and threat alerting.
    Handles malformed JSON without closing connection (T-12-05) and cleanly exits on disconnect.
    Supports standard JSON, ArcSight CEF, and ECS/Splunk CIM output formats (PKG-03).
    A connection-level ``source`` is the authority for every frame it carries (D-01, D-02).
    """
    await websocket.accept()
    pipeline = getattr(websocket.app.state, "pipeline", None)

    if not pipeline:
        await websocket.send_json({"error": "Inference pipeline not initialized", "status": 503})
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
        return

    # The connection is the security boundary: resolve its source once at accept
    # through the same fail-closed helper as /predict (D-01, D-02). An unknown
    # non-empty value such as ?source=demoo degrades to demo, never live.
    store = getattr(websocket.app.state, "capture_store", None)
    store_config = getattr(store, "config", None)
    baseline = getattr(store_config, "source_baseline", "live") or "live"
    connection_source, connection_rank, connection_reason = classify_source(
        baseline=baseline,
        declared=[source] if source else [],
        flow_id="",
        src_ip=None,
        dst_ip=None,
    )
    logger.info(
        "Client connected to /stream WebSocket with default format: %s, source: %s (%s), mode: %s.",
        format,
        connection_source,
        connection_reason,
        mode,
    )

    stream_bus = getattr(websocket.app.state, "stream_bus", None)
    push_queue = stream_bus.subscribe() if (mode == "push" and stream_bus is not None) else None
    send_lock = asyncio.Lock()
    sender_task: asyncio.Task[None] | None = None

    async def _push_sender() -> None:
        assert push_queue is not None
        interval = max(0.05, float(heartbeat_s))
        while True:
            try:
                event = await asyncio.wait_for(push_queue.get(), timeout=interval)
            except asyncio.TimeoutError:
                event = {
                    "type": "heartbeat",
                    "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                    "correlation_id": uuid.uuid4().hex[:12],
                }
            async with send_lock:
                await websocket.send_json(event)

    if push_queue is not None:
        sender_task = asyncio.create_task(_push_sender())

    try:
        while True:
            try:
                raw_text = await websocket.receive_text()
            except WebSocketDisconnect:
                logger.info("Client disconnected from /stream.")
                break

            frame_bytes = len(raw_text.encode("utf-8"))
            if frame_bytes > MAX_WS_FRAME_BYTES:
                logger.warning(
                    "Rejecting oversized WebSocket frame (%d bytes > %d byte limit).",
                    frame_bytes,
                    MAX_WS_FRAME_BYTES,
                )
                await websocket.send_json(
                    {
                        "error": f"Frame exceeds maximum allowed size of {MAX_WS_FRAME_BYTES} bytes.",
                        "status": 413,
                    }
                )
                await websocket.close(code=1009)  # WS_1009_MESSAGE_TOO_BIG
                return

            # Handle malformed JSON frames with 400 error message without dropping socket (T-12-05)
            try:
                data = json.loads(raw_text)
            except json.JSONDecodeError as err:
                logger.warning("Received malformed JSON frame: %s", err)
                async with send_lock:
                    await websocket.send_json(
                        {"error": "Invalid JSON payload.", "status": 400}
                    )
                continue

            if isinstance(data, dict) and data.get("type") == "ping":
                async with send_lock:
                    await websocket.send_json(
                        {
                            "type": "pong",
                            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                            "correlation_id": str(
                                data.get("correlation_id") or uuid.uuid4().hex[:12]
                            ),
                        }
                    )
                continue

            # A frame-level declaration can only downgrade the connection source (D-02).
            frame_source = data.get("source") if isinstance(data, dict) else None

            current_format = format
            # Allow frame payload to specify or override format
            if isinstance(data, dict) and "format" in data:
                current_format = str(data["format"]).lower()

            # Parse and validate incoming items through boundary schema FlowInputRecord
            raw_items: list[Any] = []
            if isinstance(data, list):
                raw_items = data
            elif isinstance(data, dict):
                if "flows" in data and isinstance(data["flows"], list):
                    raw_items = data["flows"]
                else:
                    # Strip envelope-only keys so they never become flow features (D-10).
                    flow_dict = {
                        k: v for k, v in data.items() if k not in ("format", "source")
                    }
                    if flow_dict:
                        raw_items = [flow_dict]

            if not raw_items:
                await websocket.send_json(
                    {"error": "Empty or unrecognized flow payload", "status": 400}
                )
                continue

            if len(raw_items) > MAX_STREAM_BATCH:
                await websocket.send_json(
                    {
                        "error": (
                            f"Batch size {len(raw_items)} exceeds maximum allowed "
                            f"limit of {MAX_STREAM_BATCH} flows."
                        ),
                        "status": 422,
                    }
                )
                continue

            records: list[Any] = []
            validation_failed = False
            for idx, item in enumerate(raw_items):
                try:
                    if isinstance(item, FlowInputRecord):
                        rec = item.to_record_dict()
                    elif isinstance(item, dict):
                        rec = FlowInputRecord(**item).to_record_dict()
                    else:
                        raise ValueError(f"Flow item at index {idx} must be a dictionary or flow record.")
                    records.append(rec)
                except Exception as val_err:
                    logger.warning("Flow validation failed at index %d: %s", idx, val_err)
                    validation_failed = True
                    await websocket.send_json(
                        {
                            "error": (
                                f"Validation failed at index {idx}: "
                                "request does not match the flow schema."
                            ),
                            "status": 422,
                        }
                    )
                    break

            if validation_failed:
                continue

            # Offload CPU scoring to threadpool
            try:
                predictions, feat_matrix = await anyio.to_thread.run_sync(
                    partial(pipeline.process_batch, with_features=True), records
                )
            except Exception as exc:
                logger.error("Error evaluating stream batch: %s", exc)
                await websocket.send_json(
                    {"error": "Inference execution error.", "status": 500}
                )
                continue

            # Best-effort capture in its own try/except, before the format branches
            # and outside the inference error path: a capture failure must never
            # alter or replace the frame the client receives (CAP-03, D-11, T-14-09).
            if store is not None and store.enabled:
                try:
                    captured_at = datetime.now(timezone.utc).strftime(
                        "%Y-%m-%dT%H:%M:%S.%fZ"
                    )
                    rows = build_capture_records(
                        records=records,
                        predictions=predictions,
                        features=feat_matrix,
                        baseline=connection_source,
                        model_id=store.model_id,
                        captured_at=captured_at,
                        declared_sources=[frame_source] * len(records),
                        prefixes=store.config.demo_prefixes,
                    )
                    await anyio.to_thread.run_sync(store.record_batch_best_effort, rows)
                except Exception:
                    logger.warning("stream capture hook failed", exc_info=True)

            try:
                if current_format == "cef":
                    cef_output, _ = serialize_predictions(predictions, "cef")
                    await websocket.send_text(cef_output)
                elif current_format in ("json", "siem"):
                    ecs_output, _ = serialize_predictions(predictions, "json")
                    await websocket.send_json(ecs_output)
                else:
                    response_payload = [p.to_dict() for p in predictions]
                    await websocket.send_json(response_payload)
            except Exception as exc:
                logger.error("Error evaluating stream batch: %s", exc)
                await websocket.send_json(
                    {"error": "Inference execution error.", "status": 500}
                )

    except Exception as exc:
        logger.error("Unexpected WebSocket exception: %s", exc)
    finally:
        if sender_task is not None:
            sender_task.cancel()
            try:
                await sender_task
            except (asyncio.CancelledError, Exception):
                pass
        if push_queue is not None and stream_bus is not None:
            stream_bus.unsubscribe(push_queue)
        logger.info("/stream WebSocket connection closed.")

