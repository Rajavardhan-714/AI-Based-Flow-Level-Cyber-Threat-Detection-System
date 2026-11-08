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

from src.service.routes import router
from src.streaming.pipeline import StreamingInferencePipeline

logger = logging.getLogger(__name__)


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

    # Enable CORS for SOC dashboards and local development
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register API endpoints
    application.include_router(router)

    return application


# Global ASGI application instance
app = create_app()

