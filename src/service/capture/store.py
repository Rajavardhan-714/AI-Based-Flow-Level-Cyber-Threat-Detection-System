"""
Durable Scored-Flow Capture Store (Phase 14 — CAP-01..CAP-04, D-01, D-03, D-12)

Owns the SQLite schema, the idempotent last-write upsert, the fail-closed
eligibility flag, and the read surface later phases consume. One writer
connection behind a lock plus a separate read-only connection keeps writes
atomic and health/count reads off the writer (WAL).
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Sequence

from src.service.capture.config import CaptureConfig
from src.service.capture.export import ExportStoreMixin
from src.service.capture.labels import LabelStoreMixin
from src.service.capture.records import (
    FEATURE_NAMES,
    CaptureRecord,
    feature_schema_hash,
)

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1
SOURCE_NAMES: tuple[str, ...] = ("live", "replay", "demo")

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS flows (
  flow_id               TEXT    PRIMARY KEY,
  first_captured_at     TEXT    NOT NULL,
  captured_at           TEXT    NOT NULL,
  source                TEXT    NOT NULL CHECK (source IN ('live','replay','demo')),
  source_rank           INTEGER NOT NULL CHECK (source_rank BETWEEN 0 AND 2),
  source_reason         TEXT    NOT NULL DEFAULT 'server_baseline',
  is_training_eligible  INTEGER NOT NULL,
  model_id              TEXT    NOT NULL,
  src_ip                TEXT    NOT NULL DEFAULT '',
  dst_ip                TEXT    NOT NULL DEFAULT '',
  src_port              INTEGER NOT NULL DEFAULT 0,
  dst_port              INTEGER NOT NULL DEFAULT 0,
  protocol              INTEGER NOT NULL DEFAULT 0,
  flow_timestamp        REAL    NOT NULL DEFAULT 0,
  duration              REAL    NOT NULL DEFAULT 0,
  xgb_prob              REAL    NOT NULL,
  ueba_risk             REAL    NOT NULL,
  fused_risk            REAL    NOT NULL,
  is_threat             INTEGER NOT NULL CHECK (is_threat IN (0,1)),
  latency_ms            REAL    NOT NULL,
  features_json         TEXT    NOT NULL,
  feature_count         INTEGER NOT NULL CHECK (feature_count = 77),
  feature_schema_hash   TEXT    NOT NULL,
  schema_version        INTEGER NOT NULL DEFAULT 1,
  CHECK (is_training_eligible = (source = 'live')),
  CHECK (source_rank = (CASE source WHEN 'demo' THEN 2 WHEN 'replay' THEN 1 ELSE 0 END))
);

CREATE TABLE IF NOT EXISTS labels (
  flow_id           TEXT PRIMARY KEY REFERENCES flows(flow_id) ON DELETE CASCADE,
  label_binary      INTEGER NOT NULL CHECK (label_binary IN (0,1)),
  label_multiclass  TEXT    NOT NULL,
  label_raw         TEXT    NOT NULL,
  labeled_at        TEXT    NOT NULL,
  label_source      TEXT    NOT NULL DEFAULT 'operator',
  operator_id       TEXT    NOT NULL DEFAULT 'operator',
  operator_note     TEXT
);

CREATE INDEX IF NOT EXISTS idx_flows_captured_at
  ON flows(captured_at);
CREATE INDEX IF NOT EXISTS idx_flows_eligible_captured
  ON flows(is_training_eligible, captured_at);
"""

_UPSERT_SQL = """
INSERT INTO flows (
  flow_id, first_captured_at, captured_at, source, source_rank, source_reason,
  is_training_eligible, model_id, src_ip, dst_ip, src_port, dst_port, protocol,
  flow_timestamp, duration, xgb_prob, ueba_risk, fused_risk, is_threat, latency_ms,
  features_json, feature_count, feature_schema_hash, schema_version
) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
ON CONFLICT(flow_id) DO UPDATE SET
  captured_at          = excluded.captured_at,
  source               = CASE WHEN excluded.source_rank > flows.source_rank
                              THEN excluded.source ELSE flows.source END,
  source_reason        = CASE WHEN excluded.source_rank > flows.source_rank
                              THEN excluded.source_reason ELSE flows.source_reason END,
  source_rank          = MAX(flows.source_rank, excluded.source_rank),
  is_training_eligible = (CASE WHEN (CASE WHEN excluded.source_rank > flows.source_rank
                                          THEN excluded.source ELSE flows.source END) = 'live'
                               THEN 1 ELSE 0 END),
  model_id             = excluded.model_id,
  src_ip               = excluded.src_ip,
  dst_ip               = excluded.dst_ip,
  src_port             = excluded.src_port,
  dst_port             = excluded.dst_port,
  protocol             = excluded.protocol,
  flow_timestamp       = excluded.flow_timestamp,
  duration             = excluded.duration,
  xgb_prob             = excluded.xgb_prob,
  ueba_risk            = excluded.ueba_risk,
  fused_risk           = excluded.fused_risk,
  is_threat            = excluded.is_threat,
  latency_ms           = excluded.latency_ms,
  features_json        = excluded.features_json,
  feature_count        = excluded.feature_count,
  feature_schema_hash  = excluded.feature_schema_hash,
  schema_version       = excluded.schema_version;
"""

_FLOW_SELECT_SQL = "SELECT * FROM flows WHERE flow_id = ?"
_ELIGIBLE_SELECT_SQL = (
    "SELECT * FROM flows WHERE is_training_eligible = 1 "
    "ORDER BY captured_at ASC, flow_id ASC LIMIT ? OFFSET ?"
)
_COUNT_SQL = "SELECT COUNT(*) FROM flows"
_COUNT_BY_SOURCE_SQL = "SELECT source, COUNT(*) FROM flows GROUP BY source"
# Counts rows that already exist before an upsert so the exact row count can be
# maintained without a full-table scan on every write (SQLITE_MAX_VARIABLE_NUMBER
# is 32766 in current builds; 500 keeps the statement well inside older limits).
_EXISTING_FLOW_IDS_SQL = "SELECT COUNT(*) FROM flows WHERE flow_id IN ({placeholders})"
_EXISTING_FLOW_IDS_CHUNK = 500

# Retention (CAP-04, D-05..D-08). Constant table/column names, bound values only.
_AGE_PRUNE_SQL = """
DELETE FROM flows WHERE rowid IN (
  SELECT rowid FROM flows
  WHERE captured_at < ?
  ORDER BY captured_at ASC
  LIMIT ?
);
"""
_UNLABELED_PRUNE_SQL = """
DELETE FROM flows WHERE rowid IN (
  SELECT f.rowid FROM flows f
  WHERE NOT EXISTS (SELECT 1 FROM labels l WHERE l.flow_id = f.flow_id)
  ORDER BY f.captured_at ASC
  LIMIT ?
);
"""
_LABELED_PRUNE_SQL = """
DELETE FROM flows WHERE rowid IN (
  SELECT f.rowid FROM flows f
  WHERE EXISTS (SELECT 1 FROM labels l WHERE l.flow_id = f.flow_id)
  ORDER BY f.captured_at ASC
  LIMIT ?
);
"""


class CaptureStore(LabelStoreMixin, ExportStoreMixin):
    """SQLite-backed durable store for scored flows and their labels."""

    # Bound a single prune to tens of milliseconds instead of a multi-second
    # delete after a long idle (RESEARCH §6.1).
    PRUNE_DELETE_LIMIT = 5000

    def __init__(
        self,
        config: CaptureConfig,
        model_id: str,
        feature_names: Sequence[str] = FEATURE_NAMES,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """
        Open the capture database and ensure the schema exists.

        Args:
            config: Resolved capture configuration.
            model_id: Per-row model provenance identifier.
            feature_names: Canonical feature ordering (defaults to the 77 names).
            clock: Optional UTC clock; defaults to ``datetime.now(timezone.utc)``.
        """
        self.config = config
        self.model_id = str(model_id)
        self.feature_names: tuple[str, ...] = tuple(feature_names)
        self.feature_schema_hash = feature_schema_hash(self.feature_names)
        self.enabled = bool(config.enabled)
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._clock_injected = clock is not None
        self._lock = threading.Lock()
        self._read_lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None
        self._reader: sqlite3.Connection | None = None
        self._last_write_at: str | None = None
        self._failure_count = 0
        self._row_count = 0
        self._writes_since_prune = 0
        self._last_prune_at: datetime | None = None

        if not self.enabled:
            logger.info("Capture store disabled by configuration.")
            return

        self._conn = sqlite3.connect(
            str(config.db_path),
            timeout=config.busy_timeout_s,
            check_same_thread=False,
            isolation_level=None,
        )
        self._apply_pragmas()
        self._ensure_schema()
        self._row_count = self._count_rows()

    # -- schema and connections -------------------------------------------

    def _apply_pragmas(self) -> None:
        """Apply WAL and safety pragmas on the writer connection."""
        timeout_ms = max(0, int(round(float(self.config.busy_timeout_s) * 1000)))
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.execute("PRAGMA synchronous = NORMAL")
        # SQLite does not accept a bound parameter in PRAGMA; the value is a
        # validated integer derived from configuration, never request input.
        self._conn.execute(f"PRAGMA busy_timeout = {timeout_ms:d}")
        self._conn.execute("PRAGMA foreign_keys = ON")

    def _ensure_schema(self) -> None:
        """Create the flows/labels tables and indexes when they are absent."""
        self._conn.executescript(_SCHEMA_SQL)
        cols = {
            str(row[1])
            for row in self._conn.execute("PRAGMA table_info(labels)").fetchall()
        }
        if "operator_id" not in cols:
            self._conn.execute(
                "ALTER TABLE labels ADD COLUMN operator_id TEXT NOT NULL DEFAULT 'operator'"
            )

    def _count_rows(self) -> int:
        """Return the exact current row count (startup/prune bookkeeping only)."""
        row = self._conn.execute(_COUNT_SQL).fetchone()
        return int(row[0]) if row is not None else 0

    def _count_existing_flow_ids(self, flow_ids: Sequence[str]) -> int:
        """Return how many ids already exist; caller holds the writer lock/txn."""
        ids = [str(flow_id) for flow_id in flow_ids]
        existing = 0
        for start in range(0, len(ids), _EXISTING_FLOW_IDS_CHUNK):
            chunk = ids[start : start + _EXISTING_FLOW_IDS_CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            row = self._conn.execute(
                _EXISTING_FLOW_IDS_SQL.format(placeholders=placeholders), chunk
            ).fetchone()
            existing += int(row[0]) if row is not None else 0
        return existing

    def _now_utc(self) -> datetime:
        """Return UTC now from the injected clock, else the system wall clock."""
        if self._clock_injected:
            return self._clock()
        return datetime.now(timezone.utc)

    def _read_connection(self) -> sqlite3.Connection | None:
        """Lazily open the read-only WAL reader connection."""
        if not self.enabled or self._conn is None:
            return None
        if self._reader is None:
            with self._read_lock:
                if self._reader is None:
                    uri = self.config.db_path.resolve().as_uri() + "?mode=ro"
                    reader = sqlite3.connect(
                        uri,
                        uri=True,
                        timeout=self.config.busy_timeout_s,
                        check_same_thread=False,
                    )
                    reader.row_factory = sqlite3.Row
                    self._reader = reader
        return self._reader

    # -- writes -----------------------------------------------------------

    def record_batch(self, rows: Sequence[CaptureRecord]) -> int:
        """
        Upsert a batch of capture rows in one transaction.

        Returns:
            The number of rows written. An empty batch is a no-op.

        Raises:
            Exception: Any SQLite failure after rolling the transaction back.
        """
        if not self.enabled or self._conn is None or not rows:
            return 0
        batch = list(rows)
        params = [self._row_params(row) for row in batch]
        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                existing = self._count_existing_flow_ids(
                    [row.flow_id for row in batch]
                )
                self._conn.executemany(_UPSERT_SQL, params)
                self._conn.execute("COMMIT")
            except BaseException:
                if self._conn.in_transaction:
                    try:
                        self._conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        logger.warning("capture_rollback_failed", exc_info=True)
                raise
            # Exact live count: upserts of existing flow ids are not new rows.
            self._row_count = max(0, self._row_count + len(batch) - existing)
            self._last_write_at = max(row.captured_at for row in batch)

        # Retention runs strictly after the insert commit, in its own
        # transaction, and never propagates into the write path (CAP-03, D-08).
        self._writes_since_prune += len(batch)
        if self._writes_since_prune >= self.config.prune_interval:
            self._writes_since_prune = 0
            try:
                self._prune()
            except Exception:
                logger.warning("capture_prune_failed", exc_info=True)
        return len(batch)

    def record_batch_best_effort(self, rows: Sequence[CaptureRecord]) -> None:
        """Write a batch, logging and counting failures instead of raising (CAP-03)."""
        if not self.enabled or not rows:
            return
        try:
            self.record_batch(rows)
        except Exception:
            self._failure_count += 1
            logger.warning("capture_write_failed row_count=%d", len(rows), exc_info=True)

    # -- retention --------------------------------------------------------

    def prune_now(self) -> int:
        """
        Force one retention pass, ignoring the write interval.

        Safe for the lifespan startup hook and tests: failures are logged and
        return 0 instead of raising (CAP-04, D-08).
        """
        if not self.enabled or self._conn is None:
            return 0
        self._writes_since_prune = 0
        try:
            return self._prune()
        except Exception:
            logger.warning("capture_prune_failed", exc_info=True)
            return 0

    def _prune(self) -> int:
        """
        Delete age-expired rows, then enforce the row cap unlabeled-first.

        Runs in its own ``BEGIN IMMEDIATE`` transaction under the writer lock.
        Callers own failure handling; this rolls back before re-raising so a
        failed statement never leaves the writer inside an explicit transaction.
        """
        if not self.enabled or self._conn is None:
            return 0
        cutoff = (self._now_utc() - timedelta(days=self.config.max_age_days)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ"
        )
        deleted_total = 0
        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")

                # (a) Age bound: hard cutoff, labeled and unlabeled alike.
                cursor = self._conn.execute(
                    _AGE_PRUNE_SQL, (cutoff, self.PRUNE_DELETE_LIMIT)
                )
                deleted_total += max(0, cursor.rowcount)

                # (b) Row cap: oldest unlabeled first (D-06).
                current = self._count_rows()
                excess = current - int(self.config.max_rows)
                while excess > 0:
                    cursor = self._conn.execute(
                        _UNLABELED_PRUNE_SQL,
                        (min(excess, self.PRUNE_DELETE_LIMIT),),
                    )
                    deleted = max(0, cursor.rowcount)
                    if deleted == 0:
                        break
                    deleted_total += deleted
                    excess -= deleted

                # (c) Only once unlabeled rows are exhausted, oldest labeled.
                while excess > 0:
                    cursor = self._conn.execute(
                        _LABELED_PRUNE_SQL,
                        (min(excess, self.PRUNE_DELETE_LIMIT),),
                    )
                    deleted = max(0, cursor.rowcount)
                    if deleted == 0:
                        break
                    deleted_total += deleted
                    excess -= deleted

                # Exact refresh inside the prune transaction (D-11).
                self._row_count = self._count_rows()
                if deleted_total > 0:
                    self._last_prune_at = self._now_utc()
                self._conn.execute("COMMIT")
            except BaseException:
                if self._conn.in_transaction:
                    try:
                        self._conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        logger.warning("capture_prune_rollback_failed", exc_info=True)
                raise
        return deleted_total

    @staticmethod
    def _row_params(row: CaptureRecord) -> tuple[Any, ...]:
        """Flatten one CaptureRecord into the upsert's bind parameters."""
        return (
            row.flow_id,
            row.first_captured_at,
            row.captured_at,
            row.source,
            row.source_rank,
            row.source_reason,
            int(bool(row.is_training_eligible)),
            row.model_id,
            row.src_ip,
            row.dst_ip,
            int(row.src_port),
            int(row.dst_port),
            int(row.protocol),
            float(row.flow_timestamp),
            float(row.duration),
            float(row.xgb_prob),
            float(row.ueba_risk),
            float(row.fused_risk),
            int(bool(row.is_threat)),
            float(row.latency_ms),
            json.dumps(list(row.features), separators=(",", ":")),
            len(row.features),
            row.feature_schema_hash,
            SCHEMA_VERSION,
        )

    # -- reads ------------------------------------------------------------

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        """Decode one stored row, restoring the canonical feature mapping."""
        data: dict[str, Any] = dict(row)
        raw_features = data.pop("features_json", "[]")
        try:
            values = json.loads(raw_features)
        except (TypeError, ValueError):
            logger.warning("capture_features_decode_failed flow_id=%s", data.get("flow_id"))
            values = []
        data["timestamp"] = data.pop("flow_timestamp", 0.0)
        data["features"] = {
            name: float(value) for name, value in zip(self.feature_names, values)
        }
        data["is_training_eligible"] = bool(data.get("is_training_eligible"))
        data["is_threat"] = bool(data.get("is_threat"))
        return data

    def get_flow(self, flow_id: str) -> dict[str, Any] | None:
        """Return one captured flow by id, with a canonical 77-key features mapping."""
        connection = self._read_connection()
        if connection is None:
            return None
        with self._read_lock:
            row = connection.execute(_FLOW_SELECT_SQL, (str(flow_id),)).fetchone()
        return self._row_to_dict(row) if row is not None else None

    def query_training_eligible(
        self, limit: int = 100, offset: int = 0
    ) -> list[dict[str, Any]]:
        """Return live rows in deterministic (captured_at, flow_id) order."""
        connection = self._read_connection()
        if connection is None:
            return []
        safe_limit = max(0, int(limit))
        safe_offset = max(0, int(offset))
        with self._read_lock:
            rows = connection.execute(
                _ELIGIBLE_SELECT_SQL, (safe_limit, safe_offset)
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def count(self) -> int:
        """Return the exact current row count, queried on demand."""
        connection = self._read_connection()
        if connection is None:
            return 0
        with self._read_lock:
            row = connection.execute(_COUNT_SQL).fetchone()
        return int(row[0]) if row is not None else 0

    def count_by_source(self) -> dict[str, int]:
        """Return exact per-source row tallies, including zero-valued sources."""
        counts = {name: 0 for name in SOURCE_NAMES}
        connection = self._read_connection()
        if connection is None:
            return counts
        with self._read_lock:
            rows = connection.execute(_COUNT_BY_SOURCE_SQL).fetchall()
        for row in rows:
            counts[str(row[0])] = int(row[1])
        return counts

    def health_snapshot(self) -> dict[str, Any]:
        """Return the exact capture health counters (never raises)."""
        return {
            "enabled": self.enabled,
            "last_write_at": self._last_write_at,
            "failure_count": self._failure_count,
            "row_count": self._row_count,
        }

    def close(self) -> None:
        """Close the reader and writer connections, releasing WAL handles."""
        with self._read_lock:
            if self._reader is not None:
                try:
                    self._reader.close()
                except sqlite3.Error:
                    logger.warning("capture_reader_close_failed", exc_info=True)
                self._reader = None
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                except sqlite3.Error:
                    logger.warning("capture_writer_close_failed", exc_info=True)
                self._conn = None
