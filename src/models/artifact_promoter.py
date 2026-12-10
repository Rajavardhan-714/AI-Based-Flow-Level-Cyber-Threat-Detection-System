"""
Safe Staged Model-Artifact Promotion & Rollback (Phase 22 — ROLL-01, ROLL-02)

Stages candidate model artifacts, verifies promotion gate passage, snapshots any
existing production directory, promotes atomically with a SHA-256 manifest
(active_manifest.json), and supports clean rollback to the prior backup.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REQUIRED_ARTIFACT_FILES: tuple[str, ...] = (
    "supervised_xgb.joblib",
    "ueba_isoforest.joblib",
    "scaler.joblib",
    "threshold_calibration.json",
    "retrain_manifest.json",
)
OPTIONAL_ARTIFACT_FILES: tuple[str, ...] = ("evaluation_report.json",)


class PromotionError(RuntimeError):
    """Raised when candidate promotion or rollback cannot proceed safely."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_dir_contents(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        target = dst / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)


def _atomic_swap_dir(staged_dir: Path, prod_dir: Path, backup_dir: Path | None) -> None:
    """
    Swap staged_dir into prod_dir on the same parent filesystem, moving any
    existing prod_dir into backup_dir (or a temporary path removed on success).
    """
    if prod_dir.exists():
        if backup_dir is not None:
            backup_dir.parent.mkdir(parents=True, exist_ok=True)
            os.replace(str(prod_dir), str(backup_dir))
            try:
                os.replace(str(staged_dir), str(prod_dir))
            except BaseException:
                if not prod_dir.exists() and backup_dir.exists():
                    os.replace(str(backup_dir), str(prod_dir))
                raise
        else:
            temp_old = prod_dir.parent / f".old_{prod_dir.name}_{uuid.uuid4().hex[:8]}"
            os.replace(str(prod_dir), str(temp_old))
            try:
                os.replace(str(staged_dir), str(prod_dir))
            except BaseException:
                if not prod_dir.exists() and temp_old.exists():
                    os.replace(str(temp_old), str(prod_dir))
                raise
            shutil.rmtree(temp_old, ignore_errors=True)
    else:
        os.replace(str(staged_dir), str(prod_dir))


def promote_candidate(
    candidate_dir: str | Path,
    prod_dir: str | Path,
    *,
    gate_verdict: dict[str, Any] | None = None,
    backup_root: str | Path | None = None,
) -> dict[str, Any]:
    """
    Promote staged candidate artifacts into ``prod_dir`` atomically.
    """
    if gate_verdict is not None and not gate_verdict.get("passed", False):
        reasons = "; ".join(gate_verdict.get("reasons", [])) or "gate failed"
        raise PromotionError(f"Promotion blocked by evaluation gate: {reasons}")

    cdir = Path(candidate_dir)
    pdir = Path(prod_dir)
    pdir.parent.mkdir(parents=True, exist_ok=True)

    missing = [name for name in REQUIRED_ARTIFACT_FILES if not (cdir / name).is_file()]
    if missing:
        raise PromotionError(f"Missing required candidate artifacts: {missing}")

    retrain_manifest = json.loads(
        (cdir / "retrain_manifest.json").read_text(encoding="utf-8")
    )
    model_id = str(retrain_manifest["model_id"])

    staged_dir = pdir.parent / f".staging_{pdir.name}_{uuid.uuid4().hex[:8]}"
    staged_dir.mkdir(parents=True, exist_ok=True)

    backup_dir: Path | None = None
    try:
        artifact_hashes: dict[str, str] = {}
        for name in REQUIRED_ARTIFACT_FILES + OPTIONAL_ARTIFACT_FILES:
            src_file = cdir / name
            if src_file.is_file():
                dst_file = staged_dir / name
                shutil.copy2(src_file, dst_file)
                artifact_hashes[name] = _sha256_file(dst_file)

        if pdir.exists():
            b_root = Path(backup_root) if backup_root is not None else (pdir.parent / ".backups")
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            backup_dir = b_root / f"{stamp}_{uuid.uuid4().hex[:8]}"

        active_manifest = {
            "model_id": model_id,
            "promoted_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "previous_backup": str(backup_dir) if backup_dir is not None else None,
            "artifact_hashes": artifact_hashes,
            "gate_verdict": gate_verdict,
        }
        (staged_dir / "active_manifest.json").write_text(
            json.dumps(active_manifest, indent=2), encoding="utf-8"
        )

        _atomic_swap_dir(staged_dir, pdir, backup_dir)
        return active_manifest
    except BaseException:
        if staged_dir.exists():
            shutil.rmtree(staged_dir, ignore_errors=True)
        raise


def rollback_promotion(
    prod_dir: str | Path,
    *,
    backup_dir: str | Path | None = None,
) -> dict[str, Any]:
    """
    Restore the previous production artifact set and manifest into ``prod_dir``.
    """
    pdir = Path(prod_dir)
    resolved_backup: Path | None = Path(backup_dir) if backup_dir is not None else None

    if resolved_backup is None:
        manifest_path = pdir / "active_manifest.json"
        if not manifest_path.is_file():
            raise PromotionError("No active_manifest.json found for rollback.")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        prev = manifest.get("previous_backup")
        if not prev:
            raise PromotionError("No previous backup recorded in active_manifest.json.")
        resolved_backup = Path(prev)

    if not resolved_backup.is_dir():
        raise PromotionError(f"Backup directory does not exist: {resolved_backup}")

    staged_restore = pdir.parent / f".restore_{pdir.name}_{uuid.uuid4().hex[:8]}"
    try:
        _copy_dir_contents(resolved_backup, staged_restore)
        _atomic_swap_dir(staged_restore, pdir, None)
    except BaseException:
        if staged_restore.exists():
            shutil.rmtree(staged_restore, ignore_errors=True)
        raise

    restored_manifest_path = pdir / "active_manifest.json"
    if restored_manifest_path.is_file():
        return json.loads(restored_manifest_path.read_text(encoding="utf-8"))
    return {"restored_from": str(resolved_backup)}
