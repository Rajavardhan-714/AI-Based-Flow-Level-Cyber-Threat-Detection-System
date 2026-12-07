"""
Unit tests for the durable scored-flow capture store (Phase 14 — CAP-01, CAP-02, D-12).

No FastAPI imports: every test drives CaptureStore, the record builder, and the
source classifier directly against an isolated tmp_path database.
"""

from __future__ import annotations

import ipaddress
import logging
import sqlite3
import threading

import pytest

from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.service.capture.records import build_capture_records
from src.streaming.pipeline import StreamPrediction

T1 = "2026-12-06T00:00:00.000000Z"
T2 = "2026-12-06T00:00:01.000000Z"


def _canonical_features() -> list[float]:
    """Return a full 77-value feature vector in canonical order."""
    return [float(index) for index in range(77)]


def _build_rows(
    flow_id: str,
    captured_at: str,
    *,
    baseline: str = "live",
    source: str | None = None,
    declared: str | None = None,
    features: list[float] | None = None,
    src_ip: str = "10.0.0.1",
    dst_ip: str = "10.0.0.2",
    xgb_prob: float = 0.1,
    ueba_risk: float = 0.2,
    fused_risk: float = 0.3,
    model_id: str = "m1-test",
) -> list:
    """Build capture rows for one synthetic scored flow."""
    record = {
        "flow_id": flow_id,
        "src_ip": src_ip,
        "dst_ip": dst_ip,
        "src_port": 1234,
        "dst_port": 80,
        "protocol": 6,
    }
    if source is not None:
        record["source"] = source
    prediction = StreamPrediction(
        flow_id=flow_id,
        src_ip=src_ip,
        dst_ip=dst_ip,
        src_port=1234,
        dst_port=80,
        protocol=6,
        timestamp=1.0,
        duration=1.0,
        xgb_prob=xgb_prob,
        ueba_risk=ueba_risk,
        fused_risk=fused_risk,
        is_threat=False,
        latency_ms=0.5,
    )
    matrix = [features if features is not None else _canonical_features()]
    return build_capture_records(
        records=[record],
        predictions=[prediction],
        features=matrix,
        baseline=baseline,
        model_id=model_id,
        captured_at=captured_at,
        declared_sources=[declared] if declared is not None else None,
    )


def _record(flow_id: str, captured_at: str, **kwargs) -> object:
    """Build exactly one capture record for a synthetic scored flow."""
    return _build_rows(flow_id, captured_at, **kwargs)[0]


def _seed_label(db_path, flow_id: str) -> None:
    """Insert one operator label directly; temporary seam until the Phase 15 label API."""
    connection = sqlite3.connect(str(db_path))
    try:
        connection.execute(
            "INSERT INTO labels (flow_id, label_binary, label_multiclass, label_raw, "
            "labeled_at, label_source, operator_note) VALUES (?,?,?,?,?,?,?)",
            (flow_id, 1, "attack", "1", T1, "operator", None),
        )
        connection.commit()
    finally:
        connection.close()


def test_rescore_upserts_without_duplicate_row(capture_store):
    """Verify a re-score is a last-write upsert that preserves first_captured_at."""
    capture_store.record_batch([_record("rescore-001", T1, xgb_prob=0.1, fused_risk=0.2)])
    before = capture_store.get_flow("rescore-001")

    capture_store.record_batch(
        [_record("rescore-001", T2, xgb_prob=0.9, fused_risk=0.8, model_id="m1-second")]
    )
    after = capture_store.get_flow("rescore-001")

    assert capture_store.count() == 1
    assert after["captured_at"] != before["captured_at"]
    assert after["captured_at"] == T2
    assert after["first_captured_at"] == before["first_captured_at"]
    assert after["xgb_prob"] == pytest.approx(0.9, abs=1e-6)
    assert after["fused_risk"] == pytest.approx(0.8, abs=1e-6)
    assert after["model_id"] == "m1-second"


def test_capture_exposes_77_canonical_features_in_order(capture_store):
    """Verify get_flow returns all 77 features keyed in canonical order."""
    values = [float(index) / 10.0 for index in range(77)]
    capture_store.record_batch([_record("features-001", T1, features=values)])

    row = capture_store.get_flow("features-001")

    assert list(row["features"]) == list(CIC_IDS2017_ORDERED_FEATURES)
    assert list(row["features"].values()) == pytest.approx(values, abs=1e-6)
    assert row["feature_count"] == 77
    assert row["feature_schema_hash"] == capture_store.feature_schema_hash


def test_label_survives_rescore(capture_store):
    """Verify a re-score never clears an existing operator label (D-12)."""
    capture_store.record_batch([_record("labeled-001", T1)])
    _seed_label(capture_store.config.db_path, "labeled-001")

    capture_store.record_batch([_record("labeled-001", T2, fused_risk=0.9)])

    connection = sqlite3.connect(str(capture_store.config.db_path))
    try:
        label = connection.execute(
            "SELECT label_source FROM labels WHERE flow_id = ?", ("labeled-001",)
        ).fetchone()
    finally:
        connection.close()

    assert capture_store.count() == 1
    assert label is not None
    assert label[0] == "operator"


def test_fixture_flow_id_auto_downgraded(capture_store):
    """Verify a known fixture flow-id prefix is stored as demo, not live."""
    capture_store.record_batch([_record("flow-sample-01", T1)])

    row = capture_store.get_flow("flow-sample-01")

    assert row["source"] == "demo"
    assert row["source_rank"] == 2
    assert row["source_reason"] == "auto:fixture_flow_id"
    assert row["is_training_eligible"] is False


@pytest.mark.parametrize(
    "network", ["192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24"]
)
@pytest.mark.parametrize("position", ["src", "dst"])
def test_testnet_ips_auto_downgraded(capture_store, network, position):
    """Verify RFC 5737 addresses downgrade a flow in either endpoint position."""
    address = str(ipaddress.ip_network(network)[5])
    src_ip = address if position == "src" else "10.0.0.1"
    dst_ip = address if position == "dst" else "10.0.0.2"
    flow_id = f"rfc5737-{network.replace('.', '-').replace('/', '-')}-{position}"

    capture_store.record_batch([_record(flow_id, T1, src_ip=src_ip, dst_ip=dst_ip)])

    row = capture_store.get_flow(flow_id)

    assert row["source"] == "demo"
    assert row["source_rank"] == 2
    assert row["source_reason"] == "auto:rfc5737"
    assert row["is_training_eligible"] is False


def test_unknown_source_value_fails_closed(capture_store):
    """Verify an unrecognized non-empty source declaration becomes demo."""
    capture_store.record_batch([_record("unknown-source", T1, source="demoo")])

    row = capture_store.get_flow("unknown-source")

    assert row["source"] == "demo"
    assert row["source_rank"] == 2
    assert row["source_reason"] == "invalid_declared:demoo"
    assert row["is_training_eligible"] is False


def test_declared_live_cannot_beat_demo_baseline(capture_store):
    """Verify a live declaration cannot promote a flow above a demo server baseline."""
    rows = _build_rows("baseline-demo-flow", T1, baseline="demo", source="live")

    capture_store.record_batch(rows)
    row = capture_store.get_flow("baseline-demo-flow")

    assert rows[0].source == "demo"
    assert row["source"] == "demo"
    assert row["source_reason"] == "server_baseline"
    assert row["is_training_eligible"] is False


def test_default_eligible_query_excludes_demo_and_replay(capture_store):
    """Verify only live rows are training-eligible and source tallies are exact."""
    capture_store.record_batch(
        [
            _record("live-flow", T1),
            _record("declared-replay", T1, source="replay"),
            _record("declared-demo", T1, source="demo"),
        ]
    )

    eligible = capture_store.query_training_eligible()

    assert [row["flow_id"] for row in eligible] == ["live-flow"]
    assert capture_store.count_by_source() == {"live": 1, "replay": 1, "demo": 1}


def test_eligible_query_orders_by_captured_at_then_flow_id(capture_store):
    """Verify equal-timestamp eligible rows come back in stable flow_id order."""
    older = _record("older-row", "2026-12-05T00:00:00.000000Z")
    b_row = _record("b-row", T1)
    a_row = _record("a-row", T1)

    capture_store.record_batch([b_row, older, a_row])

    assert [row["flow_id"] for row in capture_store.query_training_eligible()] == [
        "older-row",
        "a-row",
        "b-row",
    ]


def test_last_write_at_advances_after_write(capture_store):
    """Verify last_write_at tracks the newest commit and ignores empty batches."""
    assert capture_store.health_snapshot()["last_write_at"] is None

    capture_store.record_batch([_record("last-write", T1)])

    assert capture_store.health_snapshot()["last_write_at"] == T1

    capture_store.record_batch([])

    assert capture_store.health_snapshot()["last_write_at"] == T1
    assert capture_store.count() == 1


def test_empty_batch_writes_nothing(capture_store):
    """Verify an empty batch is a safe no-op."""
    assert capture_store.record_batch([]) == 0
    assert capture_store.count() == 0
    assert capture_store.get_flow("anything") is None
    assert capture_store.health_snapshot()["last_write_at"] is None


def test_row_with_wrong_feature_count_is_dropped(capture_store, caplog):
    """Verify a non-77-value feature row is dropped while the batch continues."""
    record_bad = {"flow_id": "bad-features"}
    record_good = {"flow_id": "good-features"}
    prediction_bad = StreamPrediction(
        "bad-features", "10.0.0.1", "10.0.0.2", 1234, 80, 6, 1.0, 1.0, 0.1, 0.2, 0.3, False, 0.5
    )
    prediction_good = StreamPrediction(
        "good-features", "10.0.0.1", "10.0.0.2", 1234, 80, 6, 1.0, 1.0, 0.1, 0.2, 0.3, False, 0.5
    )

    with caplog.at_level(logging.WARNING):
        rows = build_capture_records(
            records=[record_bad, record_good],
            predictions=[prediction_bad, prediction_good],
            features=[[0.0] * 76, _canonical_features()],
            baseline="live",
            model_id="m1-test",
            captured_at=T1,
        )

    capture_store.record_batch(rows)

    assert len(rows) == 1
    assert capture_store.count() == 1
    assert capture_store.get_flow("bad-features") is None
    assert capture_store.get_flow("good-features") is not None
    assert any("capture_feature_vector_dropped" in message for message in caplog.messages)


def test_flow_id_and_ip_truncation(capture_store):
    """Verify identifiers are length-capped and no raw extra field is stored."""
    long_id = "x" * 300
    long_ip = "10." + "9" * 100
    record = {
        "flow_id": long_id,
        "src_ip": long_ip,
        "dst_ip": long_ip,
        "src_port": 1234,
        "dst_port": 80,
        "protocol": 6,
        "payload": "raw-payload-must-not-persist",
    }
    prediction = StreamPrediction(
        long_id, long_ip, long_ip, 1234, 80, 6, 1.0, 1.0, 0.1, 0.2, 0.3, False, 0.5
    )
    rows = build_capture_records(
        records=[record],
        predictions=[prediction],
        features=[_canonical_features()],
        baseline="live",
        model_id="m1-test",
        captured_at=T1,
    )

    capture_store.record_batch(rows)
    row = capture_store.get_flow(long_id[:256])

    assert row is not None
    assert row["flow_id"] == long_id[:256]
    assert len(row["src_ip"]) == 64
    assert len(row["dst_ip"]) == 64
    assert "payload" not in row


def test_concurrent_record_batch_keeps_single_row(capture_store):
    """Verify concurrent writers neither raise nor duplicate or lose rows."""
    errors: list[BaseException] = []

    def worker(captured_at: str, unique_id: str) -> None:
        try:
            capture_store.record_batch(
                [
                    _record("race-shared", captured_at),
                    _record(unique_id, captured_at),
                ]
            )
        except BaseException as exc:  # noqa: BLE001 - captured for assertion
            errors.append(exc)

    threads = [
        threading.Thread(target=worker, args=(T1, "race-a")),
        threading.Thread(target=worker, args=(T2, "race-b")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert capture_store.count() == 3
    assert capture_store.get_flow("race-shared") is not None
    assert capture_store.get_flow("race-a") is not None
    assert capture_store.get_flow("race-b") is not None
