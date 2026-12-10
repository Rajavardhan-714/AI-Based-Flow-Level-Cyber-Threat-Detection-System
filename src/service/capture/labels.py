"""
Operator Labeling Persistence Mixin for CaptureStore (Phase 15 — LBL-01..LBL-03)

Provides atomic alert-level verdict persistence (`apply_labels`) and label lookup
(`get_label`) for `CaptureStore`, keeping `store.py` modular and under target size.
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Any, Sequence

logger = logging.getLogger(__name__)

# Matches STANDARD_META_CATEGORIES in src/data/loaders/base.py
CANONICAL_LABEL_CATEGORIES: tuple[str, ...] = (
    "Benign",
    "DoS_DDoS",
    "Recon_Probe",
    "Brute_Force",
    "Exploit_Infiltration",
    "Botnet",
    "Web_Attack",
    "Other_Attack",
)

MAX_FLOW_IDS_PER_REQUEST = 1000
MAX_FLOW_ID_LENGTH = 256
MAX_LABEL_RAW_LENGTH = 512
MAX_OPERATOR_NOTE_LENGTH = 2048
_EXISTING_FLOW_ID_CHUNK = 500

_SELECT_KNOWN_FLOW_IDS_SQL = "SELECT flow_id FROM flows WHERE flow_id IN ({placeholders})"

_LABEL_UPSERT_SQL = """
INSERT INTO labels (
  flow_id, label_binary, label_multiclass, label_raw,
  labeled_at, label_source, operator_id, operator_note
) VALUES (?, ?, ?, ?, ?, 'operator', ?, ?)
ON CONFLICT(flow_id) DO UPDATE SET
  label_binary     = excluded.label_binary,
  label_multiclass = excluded.label_multiclass,
  label_raw        = excluded.label_raw,
  labeled_at       = excluded.labeled_at,
  label_source     = 'operator',
  operator_id      = excluded.operator_id,
  operator_note    = excluded.operator_note
"""

_LABEL_SELECT_SQL = (
    "SELECT flow_id, label_binary, label_multiclass, label_raw, "
    "labeled_at, label_source, operator_id, operator_note "
    "FROM labels WHERE flow_id = ?"
)

_STATUS_CAPTURED_SQL = "SELECT COUNT(*) FROM flows"
_STATUS_LABELED_SQL = (
    "SELECT COUNT(*) FROM labels l JOIN flows f ON f.flow_id = l.flow_id"
)
_STATUS_UNLABELED_SQL = (
    "SELECT COUNT(*) FROM flows f "
    "WHERE NOT EXISTS (SELECT 1 FROM labels l WHERE l.flow_id = f.flow_id)"
)
_STATUS_ELIGIBLE_SQL = "SELECT COUNT(*) FROM flows WHERE is_training_eligible = 1"
_STATUS_ELIGIBLE_LABELED_SQL = (
    "SELECT COUNT(*) FROM labels l "
    "JOIN flows f ON f.flow_id = l.flow_id "
    "WHERE f.is_training_eligible = 1"
)
_STATUS_PER_CATEGORY_SQL = (
    "SELECT l.label_multiclass, COUNT(*) "
    "FROM labels l JOIN flows f ON f.flow_id = l.flow_id "
    "WHERE f.is_training_eligible = 1 "
    "GROUP BY l.label_multiclass"
)
_STATUS_EXCLUDED_SQL = (
    "SELECT source, COUNT(*) FROM flows "
    "WHERE source IN ('demo', 'replay') "
    "GROUP BY source"
)


class LabelStoreMixin:
    """Mixin adding operator label persistence and lookup to CaptureStore."""

    def _existing_flow_ids(self, flow_ids: Sequence[str]) -> set[str]:
        """Return the subset of flow_ids present in flows; caller holds writer lock/txn."""
        ids = [str(flow_id) for flow_id in flow_ids]
        known: set[str] = set()
        for start in range(0, len(ids), _EXISTING_FLOW_ID_CHUNK):
            chunk = ids[start : start + _EXISTING_FLOW_ID_CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            rows = self._conn.execute(
                _SELECT_KNOWN_FLOW_IDS_SQL.format(placeholders=placeholders), chunk
            ).fetchall()
            known.update(str(row[0]) for row in rows)
        return known

    def apply_labels(
        self,
        flow_ids: Sequence[str],
        *,
        label_binary: int,
        label_multiclass: str,
        label_raw: str | None = None,
        operator_note: str | None = None,
        operator_id: str = "operator",
    ) -> dict[str, Any]:
        """
        Atomically upsert an operator verdict for all known flow_ids.

        Unknown flow_ids never create phantom rows in flows or labels.
        Returns {"applied": [...], "unknown": [...], "labeled_at": ...}.
        """
        ids = list(dict.fromkeys(str(fid) for fid in flow_ids))
        if not self.enabled or self._conn is None or not ids:
            return {"applied": [], "unknown": ids, "labeled_at": None}

        resolved_raw = (
            label_raw
            if (label_raw is not None and label_raw != "")
            else label_multiclass
        )
        labeled_at = self._now_utc().strftime("%Y-%m-%dT%H:%M:%S.%fZ")

        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                known_set = self._existing_flow_ids(ids)
                known = [fid for fid in ids if fid in known_set]
                if known:
                    params = [
                        (
                            fid,
                            int(label_binary),
                            label_multiclass,
                            resolved_raw,
                            labeled_at,
                            str(operator_id or "operator"),
                            operator_note,
                        )
                        for fid in known
                    ]
                    self._conn.executemany(_LABEL_UPSERT_SQL, params)
                self._conn.execute("COMMIT")
            except BaseException:
                if self._conn.in_transaction:
                    try:
                        self._conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        logger.warning("label_rollback_failed", exc_info=True)
                raise

        unknown = [fid for fid in ids if fid not in known_set]
        return {"applied": known, "unknown": unknown, "labeled_at": labeled_at}

    def get_label(self, flow_id: str) -> dict[str, Any] | None:
        """Return the persisted label row for one flow_id, or None if unlabeled."""
        connection = self._read_connection()
        if connection is None:
            return None
        with self._read_lock:
            row = connection.execute(_LABEL_SELECT_SQL, (str(flow_id),)).fetchone()
        return dict(row) if row is not None else None

    def label_status(self) -> dict[str, Any]:
        """Return aggregate capture and operator-labeling counts from one read snapshot."""
        per_category: dict[str, int] = {cat: 0 for cat in CANONICAL_LABEL_CATEGORIES}
        excluded: dict[str, int] = {"demo": 0, "replay": 0}
        connection = self._read_connection()
        if connection is None:
            return {
                "captured": 0,
                "labeled": 0,
                "unlabeled": 0,
                "eligible": 0,
                "eligible_labeled": 0,
                "per_category": per_category,
                "excluded": excluded,
            }

        with self._read_lock:
            try:
                connection.execute("BEGIN")
                captured = int(connection.execute(_STATUS_CAPTURED_SQL).fetchone()[0])
                labeled = int(connection.execute(_STATUS_LABELED_SQL).fetchone()[0])
                unlabeled = int(connection.execute(_STATUS_UNLABELED_SQL).fetchone()[0])
                eligible = int(connection.execute(_STATUS_ELIGIBLE_SQL).fetchone()[0])
                eligible_labeled = int(
                    connection.execute(_STATUS_ELIGIBLE_LABELED_SQL).fetchone()[0]
                )
                cat_rows = connection.execute(_STATUS_PER_CATEGORY_SQL).fetchall()
                excl_rows = connection.execute(_STATUS_EXCLUDED_SQL).fetchall()
                if connection.in_transaction:
                    connection.execute("COMMIT")
            except BaseException:
                if connection.in_transaction:
                    try:
                        connection.execute("ROLLBACK")
                    except sqlite3.Error:
                        logger.warning("label_status_rollback_failed", exc_info=True)
                raise

        for row in cat_rows:
            key = str(row[0])
            if key in per_category:
                per_category[key] = int(row[1])
        for row in excl_rows:
            key = str(row[0])
            if key in excluded:
                excluded[key] = int(row[1])

        return {
            "captured": captured,
            "labeled": labeled,
            "unlabeled": unlabeled,
            "eligible": eligible,
            "eligible_labeled": eligible_labeled,
            "per_category": per_category,
            "excluded": excluded,
        }
