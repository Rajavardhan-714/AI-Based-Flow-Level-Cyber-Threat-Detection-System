"""
Collector & Containment Action Endpoints (Phase 25 — ACT-01, AUTH-01)

Provides authenticated endpoints for SIEM collector configuration, connection
testing, API secret rotation, and source-IP containment auditing.
"""

from __future__ import annotations

import ipaddress
import secrets
import threading
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.service.auth import require_operator

action_router = APIRouter()

COLLECTOR_TEST_TIMEOUT_S = 5.0
COLLECTOR_TEST_PAYLOAD: dict[str, object] = {
    "source": "sentinel-ai",
    "event": "collector_connection_test",
}


def _probe_destination_blocked(destination_url: str) -> bool:
    """Reject literal probe targets that reach host metadata or non-routable space."""
    host = urlsplit(destination_url).hostname
    if not host:
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (
        address.is_link_local
        or address.is_multicast
        or address.is_unspecified
        or address.is_reserved
    )


class CollectorConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_url: str = Field(..., min_length=1, max_length=512)
    format: Literal["json", "cef"] = "json"

    @field_validator("destination_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        trimmed = value.strip()
        if not (trimmed.startswith("https://") or trimmed.startswith("http://")):
            raise ValueError("destination_url must begin with http:// or https://")
        return trimmed


class BlockSourceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    src_ip: str = Field(..., min_length=1, max_length=64)
    alert_id: str | None = Field(default=None, max_length=128)
    reason: str | None = Field(default=None, max_length=512)

    @field_validator("src_ip")
    @classmethod
    def validate_ip(cls, value: str) -> str:
        trimmed = value.strip()
        ipaddress.ip_address(trimmed)
        return trimmed


class ActionRegistry:
    """Thread-safe in-memory registry for collector config, secret, and blocked IPs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.destination_url: str | None = None
        self.format: str = "json"
        self.secret_preview: str = f"****{secrets.token_hex(2)}"
        self.secret_rotated_at: str | None = None
        self.updated_by: str | None = None
        self.blocked_sources: list[dict[str, str]] = []

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "configured": self.destination_url is not None,
                "destination_url": self.destination_url,
                "format": self.format,
                "secret_preview": self.secret_preview,
                "secret_rotated_at": self.secret_rotated_at,
                "updated_by": self.updated_by,
                "blocked_count": len(self.blocked_sources),
            }


def _get_registry(request: Request) -> ActionRegistry:
    registry = getattr(request.app.state, "action_registry", None)
    if registry is None:
        registry = ActionRegistry()
        request.app.state.action_registry = registry
    return registry


@action_router.get("/actions/collector", status_code=status.HTTP_200_OK)
async def get_collector_config(
    request: Request,
    _operator_id: str = Depends(require_operator),
) -> dict[str, object]:
    return _get_registry(request).snapshot()


@action_router.post("/actions/collector", status_code=status.HTTP_200_OK)
async def configure_collector(
    payload: CollectorConfigRequest,
    request: Request,
    operator_id: str = Depends(require_operator),
) -> dict[str, object]:
    registry = _get_registry(request)
    with registry._lock:
        registry.destination_url = payload.destination_url
        registry.format = payload.format
        registry.updated_by = operator_id
    return registry.snapshot()


@action_router.post("/actions/collector/test", status_code=status.HTTP_200_OK)
async def test_collector_connection(
    request: Request,
    operator_id: str = Depends(require_operator),
) -> dict[str, object]:
    """Send a probe payload to the configured collector and report what happened."""
    registry = _get_registry(request)
    with registry._lock:
        destination_url = registry.destination_url
        collector_format = registry.format

    if not destination_url:
        return {
            "ok": False,
            "status": "unconfigured",
            "detail": "No collector destination configured.",
            "operator_id": operator_id,
        }

    if _probe_destination_blocked(destination_url):
        return {
            "ok": False,
            "status": "blocked",
            "destination_url": destination_url,
            "format": collector_format,
            "status_code": None,
            "detail": "Collector destination points at a link-local or reserved address.",
            "operator_id": operator_id,
        }

    try:
        async with httpx.AsyncClient(
            timeout=COLLECTOR_TEST_TIMEOUT_S, follow_redirects=False
        ) as client:
            response = await client.post(destination_url, json=COLLECTOR_TEST_PAYLOAD)
    except httpx.HTTPError as exc:
        return {
            "ok": False,
            "status": "unreachable",
            "destination_url": destination_url,
            "format": collector_format,
            "status_code": None,
            "detail": f"{type(exc).__name__}: {exc}",
            "operator_id": operator_id,
        }

    accepted = 200 <= response.status_code < 400
    return {
        "ok": accepted,
        "status": "reachable" if accepted else "error",
        "destination_url": destination_url,
        "format": collector_format,
        "status_code": response.status_code,
        "detail": (
            f"Collector responded with HTTP {response.status_code}."
            if accepted
            else f"Collector returned HTTP {response.status_code}."
        ),
        "operator_id": operator_id,
    }


@action_router.post("/actions/collector/rotate-secret", status_code=status.HTTP_200_OK)
async def rotate_collector_secret(
    request: Request,
    operator_id: str = Depends(require_operator),
) -> dict[str, object]:
    registry = _get_registry(request)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new_secret = secrets.token_hex(16)
    with registry._lock:
        registry.secret_preview = f"****{new_secret[-4:]}"
        registry.secret_rotated_at = now
        registry.updated_by = operator_id
        preview = registry.secret_preview
    return {
        "status": "rotated",
        "secret_preview": preview,
        "rotated_at": now,
        "operator_id": operator_id,
    }


@action_router.post("/actions/block-source", status_code=status.HTTP_200_OK)
async def block_source_ip(
    payload: BlockSourceRequest,
    request: Request,
    operator_id: str = Depends(require_operator),
) -> dict[str, object]:
    registry = _get_registry(request)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = {
        "src_ip": payload.src_ip,
        "alert_id": payload.alert_id,
        "blocked_at": now,
        "operator_id": operator_id,
        "reason": payload.reason or "Operator containment",
    }
    with registry._lock:
        registry.blocked_sources.append(entry)
    return {"status": "blocked", **entry}
