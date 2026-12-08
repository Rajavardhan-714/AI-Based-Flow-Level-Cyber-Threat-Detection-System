"""
Retention tests for the durable scored-flow capture store (Phase 14 — CAP-04,
D-05, D-06, D-07, D-08, D-11).

No FastAPI imports: each test builds a CaptureStore directly against ``tmp_path``
with small bounds, then asserts only observable store state. Label rows are seeded
through a short-lived sqlite3 connection because the operator label API ships in
Phase 15.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.service.capture.config import CaptureConfig
from src.service.capture.records import CaptureRecord, FEATURE_NAMES, feature_schema_hash
from src.service.capture.store import CaptureStore

SCHEMA_HASH = feature_schema_hash(FEATURE_NAMES)


def _utc_now() -> datetime:
    """Return the current UTC instant used to derive test timestamps."""
    return datetime.now(timezone.utc)


def _stamp(moment: datetime) -> str:
    """Format an instant exactly like the stored captured_at column."""
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _record(flow_id: str, captured_at: str) -> CaptureRecord:
    """Build one live, unlabeled capture row with a canonical 77-value vector."""
    return CaptureRecord(
        flow_id=flow_id,
        first_captured_at=captured_at,
        captured_at=captured_at,
        source="live",
        source_rank=0,
        source_reason="server_baseline",
        is_training_eligible=True,
        model_id="m1-test",
        src_ip="10.0.0.1",
        dst_ip="10.0.0.2",
        src_port=1234,
        dst_port=80,
        protocol=6,
        flow_timestamp=0.0,
        duration=0.0,
        xgb_prob=0.1,
        ueba_risk=0.2,
        fused_risk=0.3,
        is_threat=False,
        latency_ms=0.5,
        features=(0.0,) * 77,
        feature_schema_hash=SCHEMA_HASH,
    )


def _make_store(
    tmp_path: Path,
    *,
    max_rows: int = 100,
    max_age_days: int = 36500,
    prune_interval: int = 1000,
) -> CaptureStore:
    """Build a store with explicit small bounds and no accidental auto-prune."""
    config = CaptureConfig(
        enabled=True,
        db_path=tmp_path / "capture.db",
        max_rows=max_rows,
        max_age_days=max_age_days,
        prune_interval=prune_interval,
    )
    return CaptureStore(config, "m1-test")


def _seed_label(db_path: Path, flow_id: str) -> None:
    """Insert one operator label directly; temporary seam until the Phase 15 label API."""
    connection = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "INSERT INTO labels (flow_id, label_binary, label_multiclass, label_raw, "
            "labeled_at, label_source, operator_note) VALUES (?,?,?,?,?,?,?)",
            (flow_id, 1, "attack", "1", _stamp(_utc_now()), "operator", None),
        )
        connection.commit()
    finally:
        connection.close()


def _label_count(db_path: Path, flow_id: str) -> int:
    """Return the number of label rows for one flow (cascade assertions only)."""
    connection = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        row = connection.execute(
            "SELECT COUNT(*) FROM labels WHERE flow_id = ?", (flow_id,)
        ).fetchone()
    finally:
        connection.close()
    return int(row[0]) if row is not None else 0


def test_row_cap_prunes_unlabeled_before_labeled(tmp_path):
    """Verify the oldest unlabeled rows die before older labeled rows survive."""
    store = _make_store(tmp_path, max_rows=10)
    try:
        now = _utc_now()
        # Labeled rows are the OLDEST rows, so only unlabeled-first ordering
        # can keep them alive under the row cap.
        labeled = [f"labeled-{index}" for index in range(3)]
        for offset, flow_id in enumerate(labeled[:-1]):
            store.record_batch([_record(flow_id, _stamp(now - timedelta(minutes=20 - offset)))])
        unlabeled = [f"unlabeled-{index:02d}" for index in range(12)]
        for index, flow_id in enumerate(unlabeled):
            store.record_batch([_record(flow_id, _stamp(now - timedelta(minutes=12 - index)))])
        store.record_batch([_record(labeled[-1], _stamp(now - timedelta(minutes=21)))])
        for flow_id in labeled:
            _seed_label(store.config.db_path, flow_id)

        assert store.count() == 15
        deleted = store.prune_now()

        assert deleted == 5
        assert store.count() == 10
        assert all(store.get_flow(flow_id) is not None for flow_id in labeled)
        assert all(store.get_flow(flow_id) is None for flow_id in unlabeled[:5])
        assert all(store.get_flow(flow_id) is not None for flow_id in unlabeled[5:])
    finally:
        store.close()


def test_age_limit_prunes_old_rows(tmp_path):
    """Verify a row older than the configured age bound is deleted."""
    store = _make_store(tmp_path, max_age_days=30)
    try:
        now = _utc_now()
        store.record_batch(
            [
                _record("old-row", _stamp(now - timedelta(days=40))),
                _record("fresh-row", _stamp(now)),
            ]
        )

        assert store.prune_now() == 1

        assert store.count() == 1
        assert store.get_flow("old-row") is None
        assert store.get_flow("fresh-row") is not None
    finally:
        store.close()


def test_age_limit_applies_to_labeled_rows(tmp_path):
    """Verify age expiry removes a labeled row and cascades its label row."""
    store = _make_store(tmp_path, max_age_days=30)
    try:
        now = _utc_now()
        store.record_batch(
            [
                _record("old-labeled", _stamp(now - timedelta(days=40))),
                _record("fresh-row", _stamp(now)),
            ]
        )
        _seed_label(store.config.db_path, "old-labeled")
        assert _label_count(store.config.db_path, "old-labeled") == 1

        assert store.prune_now() == 1

        assert store.get_flow("old-labeled") is None
        assert _label_count(store.config.db_path, "old-labeled") == 0
        assert store.get_flow("fresh-row") is not None
    finally:
        store.close()


def test_prune_failure_does_not_raise_or_lose_insert(tmp_path, monkeypatch):
    """Verify a raising prune never loses the insert or bumps the failure counter."""
    store = _make_store(tmp_path, max_rows=10, prune_interval=1)
    try:
        def _boom() -> int:
            raise RuntimeError("injected-prune-failure")

        monkeypatch.setattr(store, "_prune", _boom)

        store.record_batch_best_effort([_record("durable-row", _stamp(_utc_now()))])

        assert store.get_flow("durable-row") is not None
        assert store.count() == 1
        assert store.health_snapshot()["failure_count"] == 0
    finally:
        store.close()


def test_prune_is_idempotent(tmp_path):
    """Verify a second prune on unchanged data deletes zero rows."""
    store = _make_store(tmp_path, max_rows=10)
    try:
        now = _utc_now()
        for index in range(12):
            store.record_batch(
                [_record(f"row-{index:02d}", _stamp(now - timedelta(minutes=12 - index)))]
            )

        first = store.prune_now()
        count_after_first = store.count()
        second = store.prune_now()

        assert first == 2
        assert second == 0
        assert store.count() == count_after_first == 10
    finally:
        store.close()


def test_prune_refreshes_cached_row_count(tmp_path):
    """Verify prune refreshes health row_count exactly and leaves last_write_at intact."""
    store = _make_store(tmp_path, max_rows=10)
    try:
        now = _utc_now()
        for index in range(12):
            store.record_batch(
                [_record(f"row-{index:02d}", _stamp(now - timedelta(minutes=12 - index)))]
            )
        last_write_before = store.health_snapshot()["last_write_at"]
        assert last_write_before is not None

        assert store.prune_now() == 2

        snapshot = store.health_snapshot()
        assert snapshot["row_count"] == store.count() == 10
        assert snapshot["last_write_at"] == last_write_before
    finally:
        store.close()


def test_health_row_count_is_exact_after_each_write(tmp_path):
    """Verify /health row_count tracks inserts and upserts without waiting for prune."""
    store = _make_store(tmp_path, max_rows=100)
    try:
        now = _utc_now()
        stamp = _stamp(now)
        assert store.health_snapshot()["row_count"] == 0

        store.record_batch([_record("a", stamp), _record("b", stamp)])
        assert store.health_snapshot()["row_count"] == store.count() == 2

        # Re-scoring an existing flow id must not inflate the count.
        store.record_batch([_record("a", stamp)])
        assert store.health_snapshot()["row_count"] == store.count() == 2

        # Mixed batches count only genuinely new ids.
        store.record_batch([_record("b", stamp), _record("c", stamp)])
        assert store.health_snapshot()["row_count"] == store.count() == 3

        store.record_batch([_record("a", stamp), _record("b", stamp), _record("c", stamp)])
        assert store.health_snapshot()["row_count"] == store.count() == 3
    finally:
        store.close()


def test_age_cutoff_comes_from_config(tmp_path):
    """Verify the age cutoff is derived from max_age_days, not a hard-coded 30."""
    store = _make_store(tmp_path, max_age_days=1)
    try:
        store.record_batch(
            [_record("two-days-old", _stamp(_utc_now() - timedelta(days=2)))]
        )

        assert store.prune_now() == 1

        assert store.count() == 0
        assert store.get_flow("two-days-old") is None
    finally:
        store.close()


def test_prune_concurrent_with_writes(tmp_path):
    """Verify a concurrent prune and writes stay correct with bounded overshoot."""
    max_rows = 20
    prune_interval = 5
    store = _make_store(
        tmp_path, max_rows=max_rows, prune_interval=prune_interval
    )
    errors: list[BaseException] = []

    def prune_loop() -> None:
        try:
            for _ in range(6):
                store.prune_now()
        except BaseException as exc:  # noqa: BLE001 - captured for assertion
            errors.append(exc)

    pruner = threading.Thread(target=prune_loop)
    try:
        pruner.start()
        now = _utc_now()
        for index in range(60):
            store.record_batch(
                [_record(f"concurrent-{index:02d}", _stamp(now + timedelta(seconds=index)))]
            )
        pruner.join()

        assert errors == []
        assert store.prune_now() >= 0
        assert store.count() <= max_rows + prune_interval
    finally:
        if pruner.is_alive():
            pruner.join()
        store.close()
