"""
Capture Store Configuration (Phase 14 — CAP-01..CAP-04, D-05)

Resolves the scored-flow capture settings from the process environment once at
startup. Every operator value falls back safely: a malformed number, an unknown
source baseline, or an unwritable database directory degrades capture instead of
failing the service (D-11).
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from src.service.capture.source import DEFAULT_DEMO_PREFIXES

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = "data/capture/capture.db"
DEFAULT_MAX_ROWS = 100_000
DEFAULT_MAX_AGE_DAYS = 30
DEFAULT_PRUNE_INTERVAL = 500
DEFAULT_SOURCE_BASELINE = "live"
VALID_SOURCE_BASELINES = ("live", "replay", "demo")
_DISABLED_VALUES = frozenset({"0", "false", "no", "off"})


def env_positive_int(name: str, default: int) -> int:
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


def _env_enabled(name: str, default: bool = True) -> bool:
    """Read a boolean environment flag; the default is capture enabled."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() not in _DISABLED_VALUES


def _env_source_baseline(name: str, default: str = DEFAULT_SOURCE_BASELINE) -> str:
    """Read the server source baseline, degrading unknown values to the default."""
    raw = os.getenv(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value not in VALID_SOURCE_BASELINES:
        logger.warning("Ignoring invalid %s=%r; using %s.", name, raw, default)
        return default
    return value


def _env_demo_prefixes(name: str, default: tuple[str, ...] = DEFAULT_DEMO_PREFIXES) -> tuple[str, ...]:
    """Read the comma-separated fixture flow-id prefixes, lower-cased once."""
    raw = os.getenv(name)
    if raw is None:
        return default
    prefixes = tuple(part.strip().lower() for part in raw.split(",") if part.strip())
    if not prefixes:
        logger.warning("Ignoring empty %s; using default prefixes.", name)
        return default
    return prefixes


@dataclass(slots=True)
class CaptureConfig:
    """Runtime configuration for the durable scored-flow capture store."""

    enabled: bool = True
    db_path: Path = field(default_factory=lambda: Path(DEFAULT_DB_PATH))
    max_rows: int = DEFAULT_MAX_ROWS
    max_age_days: int = DEFAULT_MAX_AGE_DAYS
    prune_interval: int = DEFAULT_PRUNE_INTERVAL
    source_baseline: str = DEFAULT_SOURCE_BASELINE
    demo_prefixes: tuple[str, ...] = DEFAULT_DEMO_PREFIXES
    model_id_override: str | None = None
    busy_timeout_s: float = 2.0

    @classmethod
    def from_env(cls) -> "CaptureConfig":
        """
        Build a configuration from the CAPTURE_* environment variables.

        Returns:
            A CaptureConfig. When capture is enabled the database parent
            directory is created; an unwritable location disables capture
            rather than raising (CAP-03).
        """
        config = cls(
            enabled=_env_enabled("CAPTURE_ENABLED", True),
            db_path=Path(os.getenv("CAPTURE_DB_PATH", DEFAULT_DB_PATH)),
            max_rows=env_positive_int("CAPTURE_MAX_ROWS", DEFAULT_MAX_ROWS),
            max_age_days=env_positive_int("CAPTURE_MAX_AGE_DAYS", DEFAULT_MAX_AGE_DAYS),
            prune_interval=env_positive_int("CAPTURE_PRUNE_INTERVAL", DEFAULT_PRUNE_INTERVAL),
            source_baseline=_env_source_baseline("CAPTURE_SOURCE_BASELINE"),
            demo_prefixes=_env_demo_prefixes("CAPTURE_DEMO_FLOW_PREFIXES"),
            model_id_override=os.getenv("CAPTURE_MODEL_ID") or None,
        )
        if config.enabled:
            try:
                config.db_path.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                logger.warning(
                    "Capture database directory %s is not writable (%s); disabling capture.",
                    config.db_path.parent,
                    exc,
                )
                config.enabled = False
        return config
