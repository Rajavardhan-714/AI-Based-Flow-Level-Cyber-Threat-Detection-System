"""
Integration Tests for Canonical CSV Export Endpoint (Phase 16 — EXP-01..EXP-04)

Uses a session-scoped real pipeline and isolated tmp_path CaptureStore via create_app(),
mirroring tests/test_capture_labels_api.py.
"""

from __future__ import annotations

import csv
import io
import sqlite3
from datetime import datetime, timezone
from importlib import import_module

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.data.loaders.base import STANDARD_METADATA_COLUMNS, STANDARD_PROTOCOLS
from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.service.app import create_app
from src.service.capture.export import EXPORT_CSV_COLUMNS, EXPORT_SOURCE_DATASET
from src.service.capture.records import CaptureRecord, FEATURE_NAMES, feature_schema_hash

service_app = import_module("src.service.app")


@pytest.fixture(scope="session")
def real_pipeline():
    """Load the real model artifacts once for the whole module."""
    from src.streaming.pipeline import StreamingInferencePipeline

    return StreamingInferencePipeline()


@pytest.fixture
def make_client(real_pipeline, tmp_path, monkeypatch):
    """Return a factory that builds a lifespan-managed client from create_app()."""
    monkeypatch.setattr(
        service_app, "StreamingInferencePipeline", lambda **_: real_pipeline
    )
    monkeypatch.setenv("CAPTURE_DB_PATH", str(tmp_path / "capture.db"))
    monkeypatch.setenv("CAPTURE_PRUNE_INTERVAL", "1")

    def _make() -> TestClient:
        return TestClient(create_app())

    return _make


@pytest.fixture
def app_client(make_client):
    """Yield a client with the session pipeline and an isolated capture database."""
    with make_client() as client:
        yield client


def _flow(flow_id: str, protocol: int = 6) -> dict:
    return {
        "flow_id": flow_id,
        "src_ip": "192.168.1.100",
        "dst_ip": "10.0.0.1",
        "src_port": 54321,
        "dst_port": 443,
        "protocol": protocol,
        "duration": 1.5,
        "features": {"Total Fwd Packets": 10.0, "Total Backward Packets": 8.0},
    }


def test_export_streams_csv_with_attachment_header(app_client):
    """EXP-01: GET /capture/export.csv streams text/csv with Content-Disposition attachment."""
    assert (
        app_client.post(
            "/predict", json={"flows": [_flow("exp-1"), _flow("exp-2")]}
        ).status_code
        == 200
    )
    assert (
        app_client.post(
            "/capture/labels",
            json={
                "flow_ids": ["exp-1", "exp-2"],
                "label_binary": 1,
                "label_multiclass": "DoS_DDoS",
            },
        ).status_code
        == 200
    )

    with app_client.stream("GET", "/capture/export.csv") as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/csv")
        disposition = resp.headers.get("content-disposition", "")
        assert "attachment;" in disposition
        assert 'filename="sentinel_captured_v1_' in disposition
        assert disposition.endswith('.csv"')
        body = "".join(resp.iter_text())

    rows = list(csv.DictReader(io.StringIO(body)))
    assert len(rows) == 2
    assert {r["flow_id"] for r in rows} == {"exp-1", "exp-2"}


def test_export_header_and_metadata_contract(app_client):
    """EXP-02: Header carries 5 metadata + 13 provenance + 77 canonical features in exact order."""
    assert app_client.post("/predict", json=_flow("meta-tcp", protocol=6)).status_code == 200
    assert app_client.post("/predict", json=_flow("meta-udp", protocol=17)).status_code == 200
    assert (
        app_client.post(
            "/capture/labels",
            json={
                "flow_ids": ["meta-tcp"],
                "label_binary": 0,
                "label_multiclass": "Benign",
            },
        ).status_code
        == 200
    )
    assert (
        app_client.post(
            "/capture/labels",
            json={
                "flow_ids": ["meta-udp"],
                "label_binary": 1,
                "label_multiclass": "Recon_Probe",
                "label_raw": "PortScan",
            },
        ).status_code
        == 200
    )

    resp = app_client.get("/capture/export.csv")
    assert resp.status_code == 200
    reader = csv.reader(io.StringIO(resp.text))
    header = next(reader)
    assert header == list(EXPORT_CSV_COLUMNS)
    assert len(header) == 95
    assert header[:5] == STANDARD_METADATA_COLUMNS
    assert header[18:] == list(CIC_IDS2017_ORDERED_FEATURES)

    dict_rows = list(csv.DictReader(io.StringIO(resp.text)))
    assert len(dict_rows) == 2
    for row in dict_rows:
        assert row["source_dataset"] == EXPORT_SOURCE_DATASET
        assert row["label_source"] == "operator"
        assert row["protocol_standard"] in STANDARD_PROTOCOLS
        assert row["label_binary"] in {"0", "1"}


def test_export_409_when_no_eligible_labeled_flows(app_client):
    """EXP-03: Empty DB, unlabeled live flows, or labeled demo/replay flows return HTTP 409."""
    empty_resp = app_client.get("/capture/export.csv")
    assert empty_resp.status_code == 409
    assert "No confirmed operator-labeled live flows" in empty_resp.json()["detail"]

    assert app_client.post("/predict", json=_flow("unlabeled-live")).status_code == 200
    assert app_client.post("/predict?source=demo", json=_flow("demo-1")).status_code == 200
    assert app_client.post("/predict?source=replay", json=_flow("pcap-1")).status_code == 200
    assert (
        app_client.post(
            "/capture/labels",
            json={
                "flow_ids": ["demo-1", "pcap-1"],
                "label_binary": 1,
                "label_multiclass": "Botnet",
            },
        ).status_code
        == 200
    )

    gated_resp = app_client.get("/capture/export.csv")
    assert gated_resp.status_code == 409


def test_export_excludes_demo_replay_unlabeled_and_non_operator(app_client):
    """EXP-03: Only live flows with label_source='operator' are exported."""
    assert (
        app_client.post(
            "/predict",
            json={"flows": [_flow("live-ok"), _flow("live-unlabeled"), _flow("live-model")]},
        ).status_code
        == 200
    )
    assert app_client.post("/predict?source=demo", json=_flow("demo-skip")).status_code == 200
    assert app_client.post("/predict?source=replay", json=_flow("pcap-skip")).status_code == 200

    assert (
        app_client.post(
            "/capture/labels",
            json={
                "flow_ids": ["live-ok", "demo-skip", "pcap-skip"],
                "label_binary": 1,
                "label_multiclass": "Web_Attack",
            },
        ).status_code
        == 200
    )

    store = app_client.app.state.capture_store
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    with sqlite3.connect(str(store.config.db_path)) as conn:
        conn.execute(
            """
            INSERT INTO labels (flow_id, label_binary, label_multiclass, label_raw, labeled_at, label_source, operator_note)
            VALUES (?, ?, ?, ?, ?, 'model', NULL)
            """,
            ("live-model", 1, "Botnet", "Botnet", now),
        )
        conn.commit()

    resp = app_client.get("/capture/export.csv")
    assert resp.status_code == 200
    rows = list(csv.DictReader(io.StringIO(resp.text)))
    assert len(rows) == 1
    assert rows[0]["flow_id"] == "live-ok"
    assert rows[0]["label_source"] == "operator"


def test_export_neutralizes_formula_injection_and_preserves_numerics(app_client):
    """EXP-04: Formula payloads are neutralized with ' while numeric columns (including negatives) stay numeric."""
    store = app_client.app.state.capture_store
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    neg_features = (-1.5, 42.25) + (0.0,) * 75
    store.record_batch(
        [
            CaptureRecord(
                flow_id="inj-1",
                first_captured_at=now,
                captured_at=now,
                source="live",
                source_rank=0,
                source_reason="server_baseline",
                is_training_eligible=True,
                model_id="m1-test",
                src_ip="10.0.0.1",
                dst_ip="10.0.0.2",
                src_port=55555,
                dst_port=80,
                protocol=6,
                flow_timestamp=1700000000.0,
                duration=2.0,
                xgb_prob=0.95,
                ueba_risk=0.80,
                fused_risk=0.99,
                is_threat=True,
                latency_ms=0.4,
                features=neg_features,
                feature_schema_hash=feature_schema_hash(FEATURE_NAMES),
            )
        ]
    )
    assert (
        app_client.post(
            "/capture/labels",
            json={
                "flow_ids": ["inj-1"],
                "label_binary": 1,
                "label_multiclass": "Exploit_Infiltration",
                "label_raw": '=HYPERLINK("http://evil.example","click")',
            },
        ).status_code
        == 200
    )

    resp = app_client.get("/capture/export.csv")
    assert resp.status_code == 200
    df = pd.read_csv(io.StringIO(resp.text))
    assert len(df) == 1
    assert df.loc[0, "label_raw"] == '\'=HYPERLINK("http://evil.example","click")'
    assert pd.api.types.is_integer_dtype(df["label_binary"])
    assert pd.api.types.is_integer_dtype(df["src_port"])
    assert pd.api.types.is_integer_dtype(df["is_threat"])
    assert pd.api.types.is_float_dtype(df["xgb_prob"])
    assert pd.api.types.is_float_dtype(df[FEATURE_NAMES[0]])
    assert float(df.loc[0, FEATURE_NAMES[0]]) == pytest.approx(-1.5)
    assert float(df.loc[0, FEATURE_NAMES[1]]) == pytest.approx(42.25)


def test_export_503_when_capture_disabled(make_client, monkeypatch, tmp_path):
    """Disabled capture store returns 503 on GET /capture/export.csv without creating DB."""
    disabled_db = tmp_path / "disabled_capture.db"
    monkeypatch.setenv("CAPTURE_ENABLED", "0")
    monkeypatch.setenv("CAPTURE_DB_PATH", str(disabled_db))

    with make_client() as client:
        resp = client.get("/capture/export.csv")
        assert resp.status_code == 503

    assert not disabled_db.exists()
