"""
Unit Tests for CaptureStore Operator Labeling Invariants (Phase 15 — LBL-01..LBL-03)

No FastAPI imports: each test builds a CaptureStore directly against ``tmp_path``
and asserts observable store and SQLite state.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.data.loaders.base import STANDARD_META_CATEGORIES
from src.service.capture.config import CaptureConfig
from src.service.capture.labels import CANONICAL_LABEL_CATEGORIES
from src.service.capture.records import CaptureRecord, FEATURE_NAMES, feature_schema_hash
from src.service.capture.store import CaptureStore

SCHEMA_HASH = feature_schema_hash(FEATURE_NAMES)


def _stamp(moment: datetime) -> str:
    """Format a UTC instant identically to CaptureStore timestamps."""
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _record(flow_id: str, captured_at: str, *, source: str = "live") -> CaptureRecord:
    """Build one unlabeled capture row with a canonical 77-value vector."""
    rank_map = {"live": 0, "replay": 1, "demo": 2}
    reason_map = {"live": "server_baseline", "replay": "replay_header", "demo": "demo_header"}
    return CaptureRecord(
        flow_id=flow_id,
        first_captured_at=captured_at,
        captured_at=captured_at,
        source=source,
        source_rank=rank_map[source],
        source_reason=reason_map[source],
        is_training_eligible=(source == "live"),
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
    enabled: bool = True,
    max_rows: int = 100,
    max_age_days: int = 36500,
    prune_interval: int = 1000,
    clock=None,
) -> CaptureStore:
    """Build a CaptureStore against tmp_path with explicit configuration."""
    config = CaptureConfig(
        enabled=enabled,
        db_path=tmp_path / "capture.db",
        max_rows=max_rows,
        max_age_days=max_age_days,
        prune_interval=prune_interval,
    )
    return CaptureStore(config, "m1-test", clock=clock)


def _label_row_count(db_path: Path, flow_id: str) -> int:
    """Return total rows in labels for one flow_id."""
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM labels WHERE flow_id = ?", (flow_id,)
        ).fetchone()
    finally:
        conn.close()
    return int(row[0]) if row is not None else 0


def test_apply_labels_mixed_known_unknown_creates_no_phantom_rows(tmp_path):
    """Mixed known/unknown flow_ids label only known flows and create zero phantom rows."""
    store = _make_store(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        store.record_batch([_record("known-1", _stamp(now)), _record("known-2", _stamp(now))])
        assert store.count() == 2

        result = store.apply_labels(
            ["known-1", "missing-a", "known-2", "missing-b"],
            label_binary=1,
            label_multiclass="Botnet",
            label_raw="C2 beacon",
            operator_note="Verified C2",
        )

        assert result["applied"] == ["known-1", "known-2"]
        assert result["unknown"] == ["missing-a", "missing-b"]
        assert result["labeled_at"] is not None and result["labeled_at"].endswith("Z")

        assert store.count() == 2
        assert store.get_flow("missing-a") is None
        assert store.get_flow("missing-b") is None
        assert store.get_label("missing-a") is None
        assert store.get_label("missing-b") is None
        assert store.get_label("known-1")["label_multiclass"] == "Botnet"
        assert store.get_label("known-2")["label_source"] == "operator"
    finally:
        store.close()


def test_apply_labels_dedupes_preserving_order(tmp_path):
    """Duplicate flow_ids in one call are deduplicated in first-seen order."""
    store = _make_store(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        store.record_batch([_record("flow-b", _stamp(now)), _record("flow-a", _stamp(now))])

        result = store.apply_labels(
            ["flow-b", "flow-a", "flow-b", "missing-x", "flow-a", "missing-x"],
            label_binary=1,
            label_multiclass="Recon_Probe",
        )

        assert result["applied"] == ["flow-b", "flow-a"]
        assert result["unknown"] == ["missing-x"]
        assert _label_row_count(store.config.db_path, "flow-b") == 1
        assert _label_row_count(store.config.db_path, "flow-a") == 1
        assert store.get_label("flow-b")["label_raw"] == "Recon_Probe"
    finally:
        store.close()


def test_relabel_replaces_in_place_and_advances_clock(tmp_path):
    """Relabeling updates the single row in-place and advances labeled_at via injected clock."""
    current = datetime(2026, 12, 8, 12, 0, 0, tzinfo=timezone.utc)

    def fake_clock() -> datetime:
        return current

    store = _make_store(tmp_path, clock=fake_clock)
    try:
        store.record_batch([_record("flow-relabel", _stamp(current))])

        first = store.apply_labels(
            ["flow-relabel"],
            label_binary=1,
            label_multiclass="DoS_DDoS",
            label_raw="SYN flood",
            operator_note="Initial triage",
        )
        assert first["applied"] == ["flow-relabel"]
        first_row = store.get_label("flow-relabel")
        assert first_row is not None
        assert first_row["label_binary"] == 1
        assert first_row["label_multiclass"] == "DoS_DDoS"
        assert first_row["label_raw"] == "SYN flood"
        assert first_row["operator_note"] == "Initial triage"
        assert first_row["label_source"] == "operator"

        current = current + timedelta(seconds=5)
        second = store.apply_labels(
            ["flow-relabel"],
            label_binary=0,
            label_multiclass="Benign",
            label_raw=None,
            operator_note="False positive after PCAP review",
        )
        assert second["applied"] == ["flow-relabel"]
        assert second["labeled_at"] > first["labeled_at"]
        assert _label_row_count(store.config.db_path, "flow-relabel") == 1

        second_row = store.get_label("flow-relabel")
        assert second_row is not None
        assert second_row["label_binary"] == 0
        assert second_row["label_multiclass"] == "Benign"
        assert second_row["label_raw"] == "Benign"
        assert second_row["operator_note"] == "False positive after PCAP review"
        assert second_row["label_source"] == "operator"
        assert second_row["labeled_at"] == second["labeled_at"]
    finally:
        store.close()


def test_apply_labels_empty_or_disabled_is_noop(tmp_path):
    """Empty flow_ids or disabled store returns no-op without writing or creating a DB."""
    enabled_dir = tmp_path / "enabled"
    enabled_dir.mkdir(parents=True, exist_ok=True)
    enabled_store = _make_store(enabled_dir)
    try:
        empty_res = enabled_store.apply_labels(
            [], label_binary=0, label_multiclass="Benign"
        )
        assert empty_res == {"applied": [], "unknown": [], "labeled_at": None}
    finally:
        enabled_store.close()

    disabled_dir = tmp_path / "disabled"
    disabled_dir.mkdir(parents=True, exist_ok=True)
    disabled_store = _make_store(disabled_dir, enabled=False)
    try:
        res = disabled_store.apply_labels(
            ["flow-1"], label_binary=1, label_multiclass="Web_Attack"
        )
        assert res == {"applied": [], "unknown": ["flow-1"], "labeled_at": None}
        assert disabled_store.get_label("flow-1") is None
        assert not (disabled_dir / "capture.db").exists()
    finally:
        disabled_store.close()


def test_prune_cascades_label_deletion(tmp_path):
    """Age-pruning a labeled flow cascades deletion to its labels row."""
    store = _make_store(tmp_path, max_age_days=30)
    try:
        now = datetime.now(timezone.utc)
        store.record_batch(
            [
                _record("old-flow", _stamp(now - timedelta(days=45))),
                _record("fresh-flow", _stamp(now)),
            ]
        )
        store.apply_labels(
            ["old-flow", "fresh-flow"],
            label_binary=1,
            label_multiclass="Exploit_Infiltration",
        )
        assert store.get_label("old-flow") is not None
        assert store.get_label("fresh-flow") is not None

        deleted = store.prune_now()
        assert deleted == 1
        assert store.get_flow("old-flow") is None
        assert store.get_label("old-flow") is None
        assert _label_row_count(store.config.db_path, "old-flow") == 0
        assert store.get_label("fresh-flow") is not None
    finally:
        store.close()


def test_canonical_categories_match_loader_source_of_truth():
    """CANONICAL_LABEL_CATEGORIES must match STANDARD_META_CATEGORIES in values and order."""
    assert list(CANONICAL_LABEL_CATEGORIES) == STANDARD_META_CATEGORIES


def test_label_status_exact_counts_with_demo_replay_exclusion(tmp_path):
    """label_status() counts all flows/labels but excludes demo/replay from eligible_labeled and per_category."""
    store = _make_store(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        stamp = _stamp(now)
        store.record_batch(
            [
                _record("live-1", stamp, source="live"),
                _record("live-2", stamp, source="live"),
                _record("live-3", stamp, source="live"),
                _record("live-4", stamp, source="live"),
                _record("demo-1", stamp, source="demo"),
                _record("demo-2", stamp, source="demo"),
                _record("replay-1", stamp, source="replay"),
            ]
        )
        store.apply_labels(["live-1", "demo-1"], label_binary=1, label_multiclass="Botnet")
        store.apply_labels(["live-2", "replay-1"], label_binary=0, label_multiclass="Benign")

        stats = store.label_status()
        assert stats["captured"] == 7
        assert stats["labeled"] == 4
        assert stats["unlabeled"] == 3
        assert stats["eligible"] == 4
        assert stats["eligible_labeled"] == 2
        assert stats["excluded"] == {"demo": 2, "replay": 1}
        assert stats["per_category"]["Botnet"] == 1
        assert stats["per_category"]["Benign"] == 1
        assert sum(stats["per_category"].values()) == 2
    finally:
        store.close()


def test_label_status_per_category_has_all_eight_keys_and_updates_on_relabel(tmp_path):
    """per_category always has all 8 canonical keys and moves counts on relabeling."""
    store = _make_store(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        store.record_batch([_record("live-a", _stamp(now)), _record("live-b", _stamp(now))])

        empty_stats = store.label_status()
        assert set(empty_stats["per_category"].keys()) == set(CANONICAL_LABEL_CATEGORIES)
        assert len(empty_stats["per_category"]) == 8
        assert all(v == 0 for v in empty_stats["per_category"].values())

        store.apply_labels(["live-a"], label_binary=1, label_multiclass="DoS_DDoS")
        store.apply_labels(["live-b"], label_binary=1, label_multiclass="Web_Attack")
        mid_stats = store.label_status()
        assert mid_stats["per_category"]["DoS_DDoS"] == 1
        assert mid_stats["per_category"]["Web_Attack"] == 1
        assert mid_stats["eligible_labeled"] == 2

        store.apply_labels(["live-a"], label_binary=0, label_multiclass="Benign")
        after_stats = store.label_status()
        assert after_stats["per_category"]["DoS_DDoS"] == 0
        assert after_stats["per_category"]["Web_Attack"] == 1
        assert after_stats["per_category"]["Benign"] == 1
        assert after_stats["eligible_labeled"] == 2
        assert after_stats["labeled"] == 2
    finally:
        store.close()


def test_label_status_updates_after_prune_cascade(tmp_path):
    """label_status() reflects deletions from age-pruning and ON DELETE CASCADE."""
    store = _make_store(tmp_path, max_age_days=30)
    try:
        now = datetime.now(timezone.utc)
        store.record_batch(
            [
                _record("old-live", _stamp(now - timedelta(days=45)), source="live"),
                _record("old-demo", _stamp(now - timedelta(days=45)), source="demo"),
                _record("fresh-live", _stamp(now), source="live"),
                _record("fresh-unlabeled", _stamp(now), source="live"),
            ]
        )
        store.apply_labels(
            ["old-live", "old-demo", "fresh-live"],
            label_binary=1,
            label_multiclass="Brute_Force",
        )

        before = store.label_status()
        assert before["captured"] == 4
        assert before["labeled"] == 3
        assert before["unlabeled"] == 1
        assert before["eligible"] == 3
        assert before["eligible_labeled"] == 2
        assert before["per_category"]["Brute_Force"] == 2
        assert before["excluded"] == {"demo": 1, "replay": 0}

        deleted = store.prune_now()
        assert deleted == 2

        after = store.label_status()
        assert after["captured"] == 2
        assert after["labeled"] == 1
        assert after["unlabeled"] == 1
        assert after["eligible"] == 2
        assert after["eligible_labeled"] == 1
        assert after["per_category"]["Brute_Force"] == 1
        assert after["excluded"] == {"demo": 0, "replay": 0}
    finally:
        store.close()
