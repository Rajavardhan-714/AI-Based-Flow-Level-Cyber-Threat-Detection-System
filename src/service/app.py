"""
FastAPI Microservice Application Factory and Lifespan Initialization
(Phase 12 — PKG-02, D-01, D-02, D-05)
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.service.action_routes import ActionRegistry, action_router
from src.service.auth import load_operator_tokens
from src.service.capture import CaptureConfig, CaptureStore, compute_model_id
from src.service.label_routes import label_router
from src.service.routes import router
from src.service.stream_bus import StreamBroadcaster
from src.streaming.pipeline import StreamingInferencePipeline

logger = logging.getLogger(__name__)

# Local development origins for the Vite dev server and preview server.
# Production deployments must set CORS_ALLOW_ORIGINS explicitly.
DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000,http://localhost:4173,http://localhost:5173,"
    "http://127.0.0.1:3000,http://127.0.0.1:4173,http://127.0.0.1:5173"
)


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


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Asynchronous lifespan context manager managing model artifact loading on startup
    and clean state teardown on shutdown. Loads pre-trained models with zero retraining (D-01).
    """
    model_dir = os.getenv("MODEL_DIR", "saved_models")
    batch_size = int(os.getenv("BATCH_SIZE", "50"))
    fusion_method = os.getenv("FUSION_METHOD", "soft_or")

    # Fail fast on a malformed operator token configuration instead of raising a
    # JSONDecodeError (HTTP 500) on the first authenticated request.
    try:
        load_operator_tokens()
    except RuntimeError as exc:
        logger.error("Operator authentication misconfigured: %s", exc)
        raise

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

    # Capture is a best-effort sidecar: construction failure leaves the store
    # None and never touches app.state.ready (CAP-03, D-11). A disabled config
    # skips construction entirely so CAPTURE_ENABLED=0 never touches disk.
    app.state.capture_store = None
    try:
        capture_config = CaptureConfig.from_env()
        if capture_config.enabled:
            active_pipeline = getattr(app.state, "pipeline", None)
            if active_pipeline is not None:
                model_id = compute_model_id(
                    active_pipeline.artifact_paths,
                    active_pipeline.fusion_method,
                    getattr(active_pipeline.fuser, "threshold", None),
                    override=capture_config.model_id_override,
                )
            else:
                model_id = compute_model_id(
                    {},
                    fusion_method,
                    None,
                    override=capture_config.model_id_override,
                )
            app.state.capture_store = CaptureStore(capture_config, model_id)
            logger.info("Capture store attached to app.state (model_id=%s).", model_id)
    except Exception:
        logger.warning("Failed to initialize capture store; continuing without capture.", exc_info=True)
        app.state.capture_store = None

    # Bound downtime at boot: one retention pass outside the interval. Its own
    # guard keeps a prune failure from changing app.state.ready (D-08).
    active_store = getattr(app.state, "capture_store", None)
    if active_store is not None:
        try:
            active_store.prune_now()
        except Exception:
            logger.warning("Failed to prune capture store at startup; continuing.", exc_info=True)

    yield

    logger.info("Shutting down threat detection microservice.")
    app.state.ready = False
    capture_store = getattr(app.state, "capture_store", None)
    if capture_store is not None:
        try:
            capture_store.close()
        except Exception:
            logger.warning("Failed to close capture store during shutdown.", exc_info=True)
        app.state.capture_store = None


def create_app() -> FastAPI:
    """
    Construct and configure FastAPI microservice instance with CORS and routers.
    """
    application = FastAPI(
        title="AI-IDS Threat Detection Microservice",
        description="High-throughput flow-level cyber threat inference with calibrated risk fusion.",
        version="1.2.0",
        lifespan=lifespan,
    )

    # Restrict CORS to configured dashboard origins. Wildcard origins never
    # carry credentials, per the CORS specification.
    allowed_origins, allow_credentials = get_cors_config()
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=allow_credentials,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Accept", "Authorization", "Content-Type", "X-Requested-With"],
    )

    # Register API endpoints
    application.state.stream_bus = StreamBroadcaster()
    application.state.action_registry = ActionRegistry()
    application.include_router(router)
    application.include_router(label_router)
    application.include_router(action_router)

    return application


# Global ASGI application instance
app = create_app()

