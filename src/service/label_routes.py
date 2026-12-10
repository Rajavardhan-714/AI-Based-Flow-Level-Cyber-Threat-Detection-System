"""
FastAPI Operator Triage & Labeling Route Handlers (Phase 15 — LBL-01..LBL-03)
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from functools import partial

import anyio
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from starlette.concurrency import iterate_in_threadpool

from src.service.auth import require_operator

from src.service.schemas import (
    CaptureStatusResponse,
    LabelApplyResponse,
    LabelRequest,
    LabelVerdict,
)

logger = logging.getLogger(__name__)

label_router = APIRouter()


@label_router.post(
    "/capture/labels",
    response_model=LabelApplyResponse,
    status_code=status.HTTP_200_OK,
    summary="Apply an alert-level operator verdict to contributing flows",
)
async def apply_operator_labels(
    payload: LabelRequest,
    request: Request,
    operator_id: str = Depends(require_operator),
) -> LabelApplyResponse:
    """Persist an operator verdict across all known contributing flow_ids."""
    store = getattr(request.app.state, "capture_store", None)
    if store is None or not store.enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Capture store is not enabled.",
        )

    raw = (
        payload.label_raw
        if (payload.label_raw is not None and payload.label_raw != "")
        else payload.label_multiclass
    )

    try:
        result = await anyio.to_thread.run_sync(
            partial(
                store.apply_labels,
                payload.flow_ids,
                label_binary=payload.label_binary,
                label_multiclass=payload.label_multiclass,
                label_raw=raw,
                operator_note=payload.operator_note,
                operator_id=operator_id,
            )
        )
    except Exception:
        logger.warning("capture_label_write_failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist operator labels.",
        )

    if not result["applied"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": "No matching flows found for provided flow_ids.",
                "unknown_flow_ids": result["unknown"],
            },
        )

    return LabelApplyResponse(
        applied=len(result["applied"]),
        applied_flow_ids=result["applied"],
        unknown_flow_ids=result["unknown"],
        label=LabelVerdict(
            label_binary=payload.label_binary,
            label_multiclass=payload.label_multiclass,
            label_raw=raw,
            labeled_at=result["labeled_at"],
            label_source="operator",
            operator_id=operator_id,
            operator_note=payload.operator_note,
        ),
    )


@label_router.get(
    "/capture/stats",
    response_model=CaptureStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get capture and operator-labeling status counts",
)
async def get_capture_stats(
    request: Request,
    _operator_id: str = Depends(require_operator),
) -> CaptureStatusResponse:
    """Return single-snapshot aggregate capture and operator-labeling counts."""
    store = getattr(request.app.state, "capture_store", None)
    if store is None or not store.enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Capture store is not enabled.",
        )

    try:
        stats = await anyio.to_thread.run_sync(store.label_status)
    except Exception:
        logger.warning("capture_status_read_failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to read capture status.",
        )

    return CaptureStatusResponse(**stats)


@label_router.get(
    "/capture/export.csv",
    status_code=status.HTTP_200_OK,
    summary="Stream confirmed operator-labeled live flows as canonical CSV",
)
async def export_capture_csv(
    request: Request,
    _operator_id: str = Depends(require_operator),
) -> StreamingResponse:
    """Stream eligible operator-labeled live captures as a canonical 95-column CSV."""
    store = getattr(request.app.state, "capture_store", None)
    if store is None or not store.enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Capture store is not enabled.",
        )

    try:
        eligible_count = await anyio.to_thread.run_sync(store.count_exportable_flows)
    except Exception:
        logger.warning("capture_export_gate_failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to check exportable capture rows.",
        )

    if eligible_count == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No confirmed operator-labeled live flows are available for export.",
        )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filename = f"sentinel_captured_v1_{stamp}.csv"
    return StreamingResponse(
        iterate_in_threadpool(store.iter_export_csv_chunks()),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
