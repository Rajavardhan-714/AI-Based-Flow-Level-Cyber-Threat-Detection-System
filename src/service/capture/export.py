"""
Canonical CSV Export Mixin for CaptureStore (Phase 16 — EXP-01..EXP-04)

Streams operator-confirmed, live-only scored flows in canonical 95-column CSV
format (5 training-loader metadata columns + 13 provenance columns + 77
CIC_IDS2017_ORDERED_FEATURES columns) with CSV formula-injection neutralization
and zero full-result buffering.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import sqlite3
from typing import Iterator

from src.service.capture.records import EXPECTED_FEATURE_COUNT, FEATURE_NAMES

logger = logging.getLogger(__name__)

EXPORT_SOURCE_DATASET = "sentinel_captured_v1"
DEFAULT_EXPORT_BATCH_SIZE = 256

METADATA_COLUMNS: tuple[str, ...] = (
    "label_raw",
    "label_binary",
    "label_multiclass",
    "protocol_standard",
    "source_dataset",
)

PROVENANCE_COLUMNS: tuple[str, ...] = (
    "flow_id",
    "captured_at",
    "labeled_at",
    "label_source",
    "src_ip",
    "dst_ip",
    "src_port",
    "dst_port",
    "protocol",
    "xgb_prob",
    "ueba_risk",
    "fused_risk",
    "is_threat",
)

EXPORT_CSV_COLUMNS: tuple[str, ...] = (
    METADATA_COLUMNS + PROVENANCE_COLUMNS + FEATURE_NAMES
)

_FORMULA_PREFIX_CHARS: tuple[str, ...] = ("=", "+", "-", "@", "\t", "\r")
_PROTOCOL_MAP: dict[int, str] = {6: "TCP", 17: "UDP", 1: "ICMP"}

_EXPORT_COUNT_SQL = (
    "SELECT COUNT(*) FROM flows f "
    "JOIN labels l ON l.flow_id = f.flow_id "
    "WHERE f.is_training_eligible = 1 AND l.label_source = 'operator' "
    "AND f.feature_schema_hash = ?"
)

_EXPORT_STALE_COUNT_SQL = (
    "SELECT COUNT(*) FROM flows f "
    "JOIN labels l ON l.flow_id = f.flow_id "
    "WHERE f.is_training_eligible = 1 AND l.label_source = 'operator' "
    "AND f.feature_schema_hash != ?"
)

_EXPORT_SELECT_SQL = """
SELECT
  l.label_raw,
  l.label_binary,
  l.label_multiclass,
  f.protocol,
  f.flow_id,
  f.captured_at,
  l.labeled_at,
  l.label_source,
  f.src_ip,
  f.dst_ip,
  f.src_port,
  f.dst_port,
  f.xgb_prob,
  f.ueba_risk,
  f.fused_risk,
  f.is_threat,
  f.features_json
FROM flows f
JOIN labels l ON l.flow_id = f.flow_id
WHERE f.is_training_eligible = 1 AND l.label_source = 'operator'
  AND f.feature_schema_hash = ?
ORDER BY f.captured_at ASC, f.flow_id ASC
"""


def map_protocol_standard(protocol: int) -> str:
    """Map an IANA integer protocol number to canonical protocol string."""
    return _PROTOCOL_MAP.get(int(protocol), "OTHER")


def sanitize_csv_cell(value: str | None) -> str:
    """
    Neutralize CSV formula injection on string cells without altering numbers.

    Prefixes any string whose raw or left-trimmed value begins with ``=``, ``+``,
    ``-``, ``@``, ``\\t``, or ``\\r`` with a single quote ``'``.
    """
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    stripped = text.lstrip(" \t\r\n")
    if text[0] in _FORMULA_PREFIX_CHARS or (
        stripped and stripped[0] in _FORMULA_PREFIX_CHARS
    ):
        return "'" + text
    return text


def _format_export_row(row: sqlite3.Row | tuple) -> list[object]:
    """Convert one joined SQLite row into the 95-column export row list."""
    (
        label_raw,
        label_binary,
        label_multiclass,
        protocol,
        flow_id,
        captured_at,
        labeled_at,
        label_source,
        src_ip,
        dst_ip,
        src_port,
        dst_port,
        xgb_prob,
        ueba_risk,
        fused_risk,
        is_threat,
        features_json,
    ) = tuple(row)

    features_raw = json.loads(features_json)
    if len(features_raw) != EXPECTED_FEATURE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_FEATURE_COUNT} features for flow {flow_id!r}, got {len(features_raw)}"
        )

    proto_int = int(protocol)
    return [
        sanitize_csv_cell(label_raw),
        int(label_binary),
        sanitize_csv_cell(label_multiclass),
        sanitize_csv_cell(map_protocol_standard(proto_int)),
        EXPORT_SOURCE_DATASET,
        sanitize_csv_cell(flow_id),
        sanitize_csv_cell(captured_at),
        sanitize_csv_cell(labeled_at),
        sanitize_csv_cell(label_source),
        sanitize_csv_cell(src_ip),
        sanitize_csv_cell(dst_ip),
        int(src_port),
        int(dst_port),
        proto_int,
        float(xgb_prob),
        float(ueba_risk),
        float(fused_risk),
        int(is_threat),
        *(float(v) for v in features_raw),
    ]


class ExportStoreMixin:
    """Mixin adding gated, streaming canonical CSV export to CaptureStore."""

    def count_exportable_flows(self) -> int:
        """Return count of eligible (live) flows with confirmed operator labels."""
        connection = self._read_connection()
        if connection is None:
            return 0
        with self._read_lock:
            return int(
                connection.execute(
                    _EXPORT_COUNT_SQL, (self.feature_schema_hash,)
                ).fetchone()[0]
            )

    def iter_export_csv_chunks(
        self,
        batch_size: int = DEFAULT_EXPORT_BATCH_SIZE,
    ) -> Iterator[str]:
        """
        Lazily stream canonical CSV chunks (header first, then batched rows).

        Uses a dedicated read-only WAL connection with ``fetchmany(batch_size)``
        inside a single read snapshot so full exports are never buffered in
        memory and ``_read_lock`` is never held across slow HTTP consumers.
        """
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1.")
        if not self.enabled or self._conn is None:
            return

        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(EXPORT_CSV_COLUMNS)
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)

        uri = self.config.db_path.resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(
            uri,
            uri=True,
            timeout=self.config.busy_timeout_s,
            check_same_thread=False,
        )
        try:
            conn.execute("PRAGMA query_only = ON")
            conn.execute("BEGIN")
            stale_count = int(
                conn.execute(
                    _EXPORT_STALE_COUNT_SQL, (self.feature_schema_hash,)
                ).fetchone()[0]
            )
            if stale_count:
                logger.warning(
                    "export_skipped_stale_schema_rows count=%d current_hash=%s",
                    stale_count,
                    self.feature_schema_hash,
                )
            cursor = conn.execute(_EXPORT_SELECT_SQL, (self.feature_schema_hash,))
            while True:
                batch = cursor.fetchmany(batch_size)
                if not batch:
                    break
                for row in batch:
                    writer.writerow(_format_export_row(row))
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate(0)
            if conn.in_transaction:
                conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    logger.warning("export_rollback_failed", exc_info=True)
            raise
        finally:
            conn.close()
