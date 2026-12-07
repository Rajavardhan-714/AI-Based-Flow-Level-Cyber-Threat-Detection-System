"""
Per-Row Model Provenance Identifier (Phase 14 — CAP-01, D-04)

Identifies the model artifact set that produced a captured score by hashing the
bytes actually loaded. Directory names, file mtimes, and file sizes are never
used: they change on deploy without a model change and cannot distinguish two
checkpoints that happen to share a size.
"""

from __future__ import annotations

import hashlib
from pathlib import Path


def compute_model_id(
    artifact_paths: dict[str, str | None],
    fusion_method: str,
    threshold: float | None,
    *,
    override: str | None = None,
) -> str:
    """
    Compute a stable identifier for the loaded model artifact set.

    Args:
        artifact_paths: Mapping of artifact role (``xgb``, ``ueba``, ``fusion``)
            to its resolved path, or ``None`` when the artifact is absent.
        fusion_method: Fusion strategy used by the risk fuser.
        threshold: Decision threshold, or ``None`` when the fuser default applies.
        override: Optional operator-supplied identifier that wins over the hash.

    Returns:
        ``"m1-"`` followed by the first 16 hex characters of the artifact hash.
    """
    if override:
        return override
    digest = hashlib.sha256()
    for name in sorted(artifact_paths):
        path = artifact_paths[name]
        if not path:
            digest.update(f"{name}:missing\n".encode("utf-8"))
            continue
        with open(path, "rb") as handle:
            file_digest = hashlib.file_digest(handle, "sha256").hexdigest()
        digest.update(f"{name}:{Path(path).name}:{file_digest}\n".encode("utf-8"))
    digest.update(f"fusion:{fusion_method}:threshold={threshold}\n".encode("utf-8"))
    return "m1-" + digest.hexdigest()[:16]
