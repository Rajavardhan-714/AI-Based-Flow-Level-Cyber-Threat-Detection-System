"""
Unit Tests for CaptureStore Canonical CSV Export (Phase 16 — EXP-01..EXP-04)
"""

from __future__ import annotations

import csv
import io
import sqlite3
from datetime import datetime, timezone

from src.data.loaders.base import STANDARD_METADATA_COLUMNS
from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.service.capture.config import CaptureConfig
from src.service.capture.export import (
    EXPORT_CSV_COLUMNS,
    EXPORT_SOURCE_DATASET,
    map_protocol_standard,
    sanitize_csv_cell,
)
from src.service.capture.records import CaptureRecord, FEATURE_NAMES, feature_schema_hash
from src.service.capture.store import CaptureStore


def _stamp(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _record(
    flow_id: str,
    captured_at: str,
    *,
    source: str = "live",
    protocol: int = 6,
    features: tuple[float, ...] | None = None,
) -> CaptureRecord:
    rank = {"live": 0, "replay": 1, "demo": 2}[source]
    return CaptureRecord(
        flow_id=flow_id,
        first_captured_at=captured_at,
        captured_at=captured_at,
        source=source,
        source_rank=rank,
        source_reason="server_baseline",
        is_training_eligible=(source == "live"),
        model_id="m1-test",
        src_ip="10.0.0.1",
        dst_ip="10.0.0.2",
        src_port=12345,
        dst_port=443,
        protocol=protocol,
        flow_timestamp=1700000000.0,
        duration=1.25,
        xgb_prob=0.88,
        ueba_risk=0.72,
        fused_risk=0.91,
        is_threat=True,
        latency_ms=0.5,
        features=features if features is not None else (0.0,) * 77,
        feature_schema_hash=feature_schema_hash(FEATURE_NAMES),
    )


def _make_store(tmp_path) -> CaptureStore:
    cfg = CaptureConfig(
        enabled=True,
        db_path=tmp_path / "capture.db",
        source_baseline="live",
        max_rows=500000,
        max_age_days=30,
        prune_interval=500,
        busy_timeout_s=2.0,
        model_id_override="m1-test",
    )
    return CaptureStore(cfg, "m1-test")


def test_export_columns_match_loader_and_feature_order():
    """EXPORT_CSV_COLUMNS has 95 columns: 5 metadata + 13 provenance + 77 features in canonical order."""
    assert len(EXPORT_CSV_COLUMNS) == 95
    assert list(EXPORT_CSV_COLUMNS[:5]) == STANDARD_METADATA_COLUMNS
    assert list(EXPORT_CSV_COLUMNS[5:18]) == [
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
    ]
    assert list(EXPORT_CSV_COLUMNS[18:]) == list(CIC_IDS2017_ORDERED_FEATURES)


def test_protocol_standard_mapping():
    """IANA protocol integers map to canonical STANDARD_PROTOCOLS strings."""
    assert map_protocol_standard(6) == "TCP"
    assert map_protocol_standard(17) == "UDP"
    assert map_protocol_standard(1) == "ICMP"
    assert map_protocol_standard(47) == "OTHER"
    assert map_protocol_standard(0) == "OTHER"


def test_sanitize_csv_cell_neutralizes_formulas_and_preserves_normal_strings():
    """Formula-triggering prefixes are neutralized with leading apostrophe; safe strings stay unchanged."""
    assert sanitize_csv_cell(None) == ""
    assert sanitize_csv_cell("") == ""
    assert sanitize_csv_cell("DDoS attack-HOIC") == "DDoS attack-HOIC"
    assert sanitize_csv_cell("=HYPERLINK(\"http://evil\",\"click\")").startswith("'=")
    assert sanitize_csv_cell("+cmd|'/C calc'!A0").startswith("'+")
    assert sanitize_csv_cell("-1+1").startswith("'-")
    assert sanitize_csv_cell("@SUM(A1:A2)").startswith("'@")
    assert sanitize_csv_cell("\t=1+1").startswith("'\t")
    assert sanitize_csv_cell("  =1+1").startswith("'  =")


def test_iter_export_csv_chunks_filters_demo_replay_unlabeled_and_non_operator(tmp_path):
    """Export includes only live flows with label_source='operator'."""
    store = _make_store(tmp_path)
    try:
        now = _stamp(datetime.now(timezone.utc))
        store.record_batch(
            [
                _record("live-op", now, source="live", protocol=6),
                _record("live-unlabeled", now, source="live", protocol=17),
                _record("live-model", now, source="live", protocol=6),
                _record("demo-op", now, source="demo", protocol=6),
                _record("replay-op", now, source="replay", protocol=17),
            ]
        )
        store.apply_labels(["live-op", "demo-op", "replay-op"], label_binary=1, label_multiclass="DoS_DDoS")

        # Seed a non-operator ('model') label directly to verify SQL label_source filter.
        with sqlite3.connect(str(store.config.db_path)) as conn:
            conn.execute(
                """
                INSERT INTO labels (flow_id, label_binary, label_multiclass, label_raw, labeled_at, label_source, operator_note)
                VALUES (?, ?, ?, ?, ?, 'model', NULL)
                """,
                ("live-model", 1, "Botnet", "Botnet", now),
            )
            conn.commit()

        assert store.count_exportable_flows() == 1
        csv_text = "".join(store.iter_export_csv_chunks(batch_size=2))
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        assert len(rows) == 1
        assert rows[0]["flow_id"] == "live-op"
        assert rows[0]["label_source"] == "operator"
        assert rows[0]["source_dataset"] == EXPORT_SOURCE_DATASET
        assert rows[0]["protocol_standard"] == "TCP"
    finally:
        store.close()


def test_iter_export_csv_chunks_is_lazy_and_respects_batch_size(tmp_path):
    """Generator yields header first and batches rows by batch_size without full buffering."""
    store = _make_store(tmp_path)
    try:
        now = _stamp(datetime.now(timezone.utc))
        batch = [_record(f"live-{i:02d}", now, source="live") for i in range(5)]
        store.record_batch(batch)
        store.apply_labels([f"live-{i:02d}" for i in range(5)], label_binary=0, label_multiclass="Benign")

        gen = store.iter_export_csv_chunks(batch_size=2)
        chunks = []
        first = next(gen)
        assert first.strip() == ",".join(EXPORT_CSV_COLUMNS)
        chunks.append(first)
        for chunk in gen:
            chunks.append(chunk)

        # 1 header chunk + 3 row chunks (2 + 2 + 1)
        assert len(chunks) == 4
        parsed = list(csv.DictReader(io.StringIO("".join(chunks))))
        assert [r["flow_id"] for r in parsed] == [f"live-{i:02d}" for i in range(5)]
    finally:
        store.close()


def test_export_excludes_rows_written_under_a_different_feature_schema(tmp_path):
    """Rows with a stale feature_schema_hash must never be emitted positionally."""
    store = _make_store(tmp_path)
    try:
        now = _stamp(datetime.now(timezone.utc))
        stale = _record("stale-schema", now)
        stale.feature_schema_hash = "000000000000"
        store.record_batch([_record("current-schema", now), stale])
        store.apply_labels(
            ["current-schema", "stale-schema"],
            label_binary=1,
            label_multiclass="Botnet",
        )

        assert store.count_exportable_flows() == 1
        csv_text = "".join(store.iter_export_csv_chunks(batch_size=10))
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        assert [r["flow_id"] for r in rows] == ["current-schema"]
    finally:
        store.close()
