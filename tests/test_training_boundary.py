"""
Training-Boundary Proof & Automated Gate Suite (Phase 18 — TRN-01..TRN-03)
"""

from __future__ import annotations

from importlib import import_module

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.metrics import accuracy_score

from src.data.captured_export import (
    TrainingBoundaryError,
    load_captured_export_csv,
    validate_training_export,
)
from src.data.loaders.base import STANDARD_METADATA_COLUMNS
from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.models.supervised_model import SupervisedModel
from src.service.app import create_app

service_app = import_module("src.service.app")


@pytest.fixture(scope="session")
def real_pipeline():
    from src.streaming.pipeline import StreamingInferencePipeline

    return StreamingInferencePipeline()


@pytest.fixture
def app_client(real_pipeline, tmp_path, monkeypatch):
    monkeypatch.setattr(
        service_app, "StreamingInferencePipeline", lambda **_: real_pipeline
    )
    monkeypatch.setenv("CAPTURE_DB_PATH", str(tmp_path / "capture.db"))
    monkeypatch.setenv("CAPTURE_PRUNE_INTERVAL", "1")
    with TestClient(create_app()) as client:
        yield client


def _flow(flow_id: str, dst_port: int = 80, pkt_len: float = 10.0) -> dict:
    return {
        "flow_id": flow_id,
        "src_ip": "192.168.1.50",
        "dst_ip": "10.0.0.20",
        "src_port": 51000,
        "dst_port": dst_port,
        "protocol": 6,
        "duration": 1.2,
        "features": {
            "Destination Port": float(dst_port),
            "Flow Duration": 1200000.0,
            "Total Fwd Packets": pkt_len,
            "Total Backward Packets": pkt_len / 2.0,
        },
    }


def _export_valid_df(app_client, tmp_path) -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    benign_flows = [_flow(f"benign-{i}", dst_port=443, pkt_len=4.0 + i) for i in range(6)]
    attack_flows = [_flow(f"attack-{i}", dst_port=80, pkt_len=40.0 + i) for i in range(6)]
    demo_flows = [_flow("demo-1"), _flow("demo-2")]
    replay_flows = [_flow("pcap-1")]

    assert app_client.post("/predict", json={"flows": benign_flows + attack_flows}).status_code == 200
    assert app_client.post("/predict?source=demo", json={"flows": demo_flows}).status_code == 200
    assert app_client.post("/predict?source=replay", json={"flows": replay_flows}).status_code == 200

    assert (
        app_client.post(
            "/capture/labels",
            json={
                "flow_ids": [f"benign-{i}" for i in range(6)],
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
                "flow_ids": [f"attack-{i}" for i in range(6)] + ["demo-1", "pcap-1"],
                "label_binary": 1,
                "label_multiclass": "DoS_DDoS",
            },
        ).status_code
        == 200
    )

    resp = app_client.get("/capture/export.csv")
    assert resp.status_code == 200
    csv_path = tmp_path / "exported_training.csv"
    csv_path.write_text(resp.text, encoding="utf-8")
    return load_captured_export_csv(csv_path)


def test_trn01_export_loads_through_loader_contract_without_reshaping(app_client, tmp_path):
    """TRN-01: Generated export loads with 5 metadata columns + 77 canonical features."""
    df, X, y = _export_valid_df(app_client, tmp_path)
    assert len(df) == 12
    assert all(col in df.columns for col in STANDARD_METADATA_COLUMNS)
    assert list(X.columns) == CIC_IDS2017_ORDERED_FEATURES
    assert X.shape == (12, 77)
    assert set(y.tolist()) == {0, 1}
    assert not any(fid.startswith(("demo-", "pcap-")) for fid in df["flow_id"])


def test_trn02_end_to_end_smoke_train_predict_produces_finite_metrics(app_client, tmp_path):
    """TRN-02: End-to-end load -> SupervisedModel.fit() -> predict_proba() yields finite metrics."""
    _, X, y = _export_valid_df(app_client, tmp_path)
    model = SupervisedModel(n_estimators=10, max_depth=3, learning_rate=0.1, random_state=42)
    model.fit(X, y)
    probs = model.predict_risk(X)

    assert probs.shape == (len(X),)
    assert np.all(np.isfinite(probs))
    assert np.all((probs >= 0.0) & (probs <= 1.0))

    preds = (probs >= 0.5).astype(int)
    acc = float(accuracy_score(y, preds))
    assert np.isfinite(acc)
    assert 0.0 <= acc <= 1.0


def test_trn03_boundary_gates_catch_all_six_violations(app_client, tmp_path):
    """TRN-03: Every boundary gate has a passing baseline and a dedicated failing case."""
    valid_df, _, _ = _export_valid_df(app_client, tmp_path)
    validate_training_export(valid_df)  # Passing baseline

    # 1. Demo/replay row leakage
    with_demo = valid_df.copy()
    with_demo["source"] = "live"
    with_demo.loc[0, "source"] = "demo"
    with pytest.raises(TrainingBoundaryError, match="Demo or replay"):
        validate_training_export(with_demo)

    # 2. Unlabeled row
    unlabeled = valid_df.copy()
    unlabeled.loc[0, "label_multiclass"] = None
    with pytest.raises(TrainingBoundaryError, match="Unlabeled"):
        validate_training_export(unlabeled)

    # 3. Predicted-label leakage (label_source != operator)
    predicted = valid_df.copy()
    predicted.loc[0, "label_source"] = "model"
    with pytest.raises(TrainingBoundaryError, match="predicted-label leakage"):
        validate_training_export(predicted)

    # 4. Invalid label domain & binary mismatch
    bad_domain = valid_df.copy()
    bad_domain.loc[0, "label_multiclass"] = "NotACategory"
    with pytest.raises(TrainingBoundaryError, match="Invalid label_multiclass"):
        validate_training_export(bad_domain)

    bad_binary = valid_df.copy()
    bad_binary.loc[bad_binary["label_multiclass"] == "Benign", "label_binary"] = 1
    with pytest.raises(TrainingBoundaryError, match="label_binary does not match"):
        validate_training_export(bad_binary)

    # 5. Duplicate flow_id
    dup_flow = pd.concat([valid_df, valid_df.iloc[[0]]], ignore_index=True)
    with pytest.raises(TrainingBoundaryError, match="Duplicate"):
        validate_training_export(dup_flow)

    # 6. Feature-order drift
    cols = list(valid_df.columns)
    cols[-1], cols[-2] = cols[-2], cols[-1]
    drifted = valid_df[cols]
    with pytest.raises(TrainingBoundaryError, match="drift"):
        validate_training_export(drifted)
