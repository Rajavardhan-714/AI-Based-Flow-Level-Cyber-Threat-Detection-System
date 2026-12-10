"""
Integration Tests for Operator Triage & Labeling API
(Phase 15 — LBL-01, LBL-02, LBL-03)

Uses a session-scoped real pipeline and isolated tmp_path CaptureStore via create_app(),
mirroring tests/test_capture_api.py.
"""

from __future__ import annotations

import time
from importlib import import_module

import pytest
from fastapi.testclient import TestClient

from src.service.app import create_app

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


def _flow(flow_id: str, src_ip: str = "192.168.1.100", dst_ip: str = "10.0.0.1") -> dict:
    """Build a minimal live-looking flow payload."""
    return {
        "flow_id": flow_id,
        "src_ip": src_ip,
        "dst_ip": dst_ip,
        "src_port": 54321,
        "dst_port": 80,
        "protocol": 6,
        "duration": 1.5,
        "features": {"Total Fwd Packets": 10.0, "Total Backward Packets": 8.0},
    }


def test_lbl01_tracer_post_labels_round_trip(app_client):
    """Verify POST /capture/labels persists operator verdict across contributing flows."""
    seed_resp = app_client.post(
        "/predict",
        json={"flows": [_flow("flow-a"), _flow("flow-b")]},
    )
    assert seed_resp.status_code == 200

    resp = app_client.post(
        "/capture/labels",
        json={
            "flow_ids": ["flow-a", "flow-b"],
            "label_binary": 1,
            "label_multiclass": "DoS_DDoS",
            "label_raw": "SYN flood burst",
            "operator_note": "Confirmed on edge firewall",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["applied"] == 2
    assert body["applied_flow_ids"] == ["flow-a", "flow-b"]
    assert body["unknown_flow_ids"] == []
    assert body["label"]["label_binary"] == 1
    assert body["label"]["label_multiclass"] == "DoS_DDoS"
    assert body["label"]["label_raw"] == "SYN flood burst"
    assert body["label"]["label_source"] == "operator"
    assert body["label"]["labeled_at"].endswith("Z")
    assert body["label"]["operator_note"] == "Confirmed on edge firewall"

    store = app_client.app.state.capture_store
    for fid in ("flow-a", "flow-b"):
        persisted = store.get_label(fid)
        assert persisted is not None
        assert persisted["flow_id"] == fid
        assert persisted["label_binary"] == 1
        assert persisted["label_multiclass"] == "DoS_DDoS"
        assert persisted["label_raw"] == "SYN flood burst"
        assert persisted["label_source"] == "operator"
        assert persisted["labeled_at"] == body["label"]["labeled_at"]
        assert persisted["operator_note"] == "Confirmed on edge firewall"


def test_post_labels_accepts_benign_zero_and_attack_one(app_client):
    """POST /capture/labels accepts Benign/0 and attack categories/1, defaulting label_raw."""
    seed = app_client.post(
        "/predict",
        json={"flows": [_flow("b-1"), _flow("w-1"), _flow("d-1")]},
    )
    assert seed.status_code == 200

    benign_resp = app_client.post(
        "/capture/labels",
        json={
            "flow_ids": ["b-1"],
            "label_binary": 0,
            "label_multiclass": "Benign",
        },
    )
    assert benign_resp.status_code == 200
    assert benign_resp.json()["label"]["label_raw"] == "Benign"
    assert benign_resp.json()["label"]["label_binary"] == 0

    web_resp = app_client.post(
        "/capture/labels",
        json={
            "flow_ids": ["w-1"],
            "label_binary": 1,
            "label_multiclass": "Web_Attack",
        },
    )
    assert web_resp.status_code == 200
    assert web_resp.json()["label"]["label_raw"] == "Web_Attack"

    dos_resp = app_client.post(
        "/capture/labels",
        json={
            "flow_ids": ["d-1"],
            "label_binary": 1,
            "label_multiclass": "DoS_DDoS",
            "label_raw": "UDP flood",
        },
    )
    assert dos_resp.status_code == 200
    assert dos_resp.json()["label"]["label_raw"] == "UDP flood"

    store = app_client.app.state.capture_store
    assert store.get_label("b-1")["label_binary"] == 0
    assert store.get_label("w-1")["label_multiclass"] == "Web_Attack"
    assert store.get_label("d-1")["label_raw"] == "UDP flood"


def test_post_labels_rejects_unknown_category_and_writes_nothing(app_client):
    """Unknown label_multiclass returns 422 and writes zero rows to labels."""
    assert app_client.post("/predict", json=_flow("f-unknown-cat")).status_code == 200

    resp = app_client.post(
        "/capture/labels",
        json={
            "flow_ids": ["f-unknown-cat"],
            "label_binary": 1,
            "label_multiclass": "Ransomware_Unknown",
        },
    )
    assert resp.status_code == 422
    store = app_client.app.state.capture_store
    assert store.get_label("f-unknown-cat") is None
    assert store.label_status()["labeled"] == 0


def test_post_labels_rejects_binary_category_mismatch_and_booleans_and_writes_nothing(
    app_client,
):
    """Mismatched binary/category or boolean label_binary returns 422 with zero writes."""
    assert app_client.post("/predict", json=_flow("f-mismatch")).status_code == 200

    invalid_payloads = [
        {"flow_ids": ["f-mismatch"], "label_binary": 1, "label_multiclass": "Benign"},
        {"flow_ids": ["f-mismatch"], "label_binary": 0, "label_multiclass": "DoS_DDoS"},
        {"flow_ids": ["f-mismatch"], "label_binary": True, "label_multiclass": "DoS_DDoS"},
        {"flow_ids": ["f-mismatch"], "label_binary": False, "label_multiclass": "Benign"},
    ]
    for payload in invalid_payloads:
        resp = app_client.post("/capture/labels", json=payload)
        assert resp.status_code == 422

    store = app_client.app.state.capture_store
    assert store.get_label("f-mismatch") is None
    assert store.label_status()["labeled"] == 0


def test_post_labels_rejects_empty_oversized_or_long_flow_ids(app_client):
    """Empty flow_ids, >1000 flow_ids, empty string id, or >256-char flow_id return 422."""
    bad_batches = [
        [],
        [""],
        ["x" * 257],
        [f"fid-{i}" for i in range(1001)],
    ]
    for flow_ids in bad_batches:
        resp = app_client.post(
            "/capture/labels",
            json={
                "flow_ids": flow_ids,
                "label_binary": 0,
                "label_multiclass": "Benign",
            },
        )
        assert resp.status_code == 422


def test_post_labels_rejects_forged_label_source_and_writes_nothing(app_client):
    """Forged label_source in request body is rejected (extra='forbid' -> 422) with 0 writes."""
    assert app_client.post("/predict", json=_flow("f-forged")).status_code == 200

    resp = app_client.post(
        "/capture/labels",
        json={
            "flow_ids": ["f-forged"],
            "label_binary": 1,
            "label_multiclass": "Botnet",
            "label_source": "model",
        },
    )
    assert resp.status_code == 422
    store = app_client.app.state.capture_store
    assert store.get_label("f-forged") is None
    assert store.label_status()["labeled"] == 0


def test_post_labels_relabel_attack_to_benign_and_operator_note_round_trip(app_client):
    """Relabeling Attack -> Benign updates verdict, labeled_at, and operator_note in-place."""
    assert app_client.post("/predict", json=_flow("f-relabel")).status_code == 200

    first = app_client.post(
        "/capture/labels",
        json={
            "flow_ids": ["f-relabel"],
            "label_binary": 1,
            "label_multiclass": "DoS_DDoS",
            "label_raw": "HTTP flood",
            "operator_note": "Initial alert triage",
        },
    )
    assert first.status_code == 200
    first_at = first.json()["label"]["labeled_at"]

    time.sleep(0.002)
    second = app_client.post(
        "/capture/labels",
        json={
            "flow_ids": ["f-relabel"],
            "label_binary": 0,
            "label_multiclass": "Benign",
            "operator_note": "Confirmed benign load test",
        },
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["label"]["label_binary"] == 0
    assert second_body["label"]["label_multiclass"] == "Benign"
    assert second_body["label"]["label_raw"] == "Benign"
    assert second_body["label"]["label_source"] == "operator"
    assert second_body["label"]["operator_note"] == "Confirmed benign load test"
    assert second_body["label"]["labeled_at"] > first_at

    persisted = app_client.app.state.capture_store.get_label("f-relabel")
    assert persisted is not None
    assert persisted["label_binary"] == 0
    assert persisted["label_multiclass"] == "Benign"
    assert persisted["operator_note"] == "Confirmed benign load test"


def test_post_labels_mixed_known_unknown_200_and_no_phantom_rows(app_client):
    """Mixed known/unknown flow_ids returns 200 and creates zero phantom rows."""
    assert app_client.post("/predict", json=_flow("known-only")).status_code == 200

    resp = app_client.post(
        "/capture/labels",
        json={
            "flow_ids": ["known-only", "ghost-1", "ghost-2"],
            "label_binary": 1,
            "label_multiclass": "Recon_Probe",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["applied"] == 1
    assert body["applied_flow_ids"] == ["known-only"]
    assert body["unknown_flow_ids"] == ["ghost-1", "ghost-2"]

    store = app_client.app.state.capture_store
    assert store.count() == 1
    assert store.get_flow("ghost-1") is None
    assert store.get_label("ghost-1") is None
    assert store.get_label("ghost-2") is None


def test_post_labels_all_unknown_404_and_no_phantom_rows(app_client):
    """All-unknown flow_ids returns 404 with unknown_flow_ids and creates zero rows."""
    assert app_client.post("/predict", json=_flow("existing-1")).status_code == 200

    resp = app_client.post(
        "/capture/labels",
        json={
            "flow_ids": ["missing-1", "missing-2"],
            "label_binary": 1,
            "label_multiclass": "Exploit_Infiltration",
        },
    )
    assert resp.status_code == 404
    detail = resp.json()["detail"]
    assert detail["unknown_flow_ids"] == ["missing-1", "missing-2"]

    store = app_client.app.state.capture_store
    assert store.count() == 1
    assert store.label_status()["labeled"] == 0


def test_get_capture_stats_exact_counts_for_seeded_mix_and_relabel(app_client):
    """GET /capture/stats returns exact counts for 6 live, 2 demo, 1 replay mix and relabels."""
    live_flows = [_flow(f"live-{i}") for i in range(1, 7)]
    demo_flows = [_flow("demo-1"), _flow("demo-2")]
    replay_flow = _flow("pcap-1")

    assert app_client.post("/predict", json={"flows": live_flows}).status_code == 200
    assert (
        app_client.post("/predict?source=demo", json={"flows": demo_flows}).status_code
        == 200
    )
    assert app_client.post("/predict?source=replay", json=replay_flow).status_code == 200

    assert (
        app_client.post(
            "/capture/labels",
            json={
                "flow_ids": ["live-1", "live-2"],
                "label_binary": 1,
                "label_multiclass": "DoS_DDoS",
            },
        ).status_code
        == 200
    )
    assert (
        app_client.post(
            "/capture/labels",
            json={
                "flow_ids": ["live-3", "demo-1"],
                "label_binary": 0,
                "label_multiclass": "Benign",
            },
        ).status_code
        == 200
    )

    stats_resp = app_client.get("/capture/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["captured"] == 9
    assert stats["labeled"] == 4
    assert stats["unlabeled"] == 5
    assert stats["eligible"] == 6
    assert stats["eligible_labeled"] == 2 + 1
    assert stats["excluded"] == {"demo": 2, "replay": 1}
    assert len(stats["per_category"]) == 8
    assert stats["per_category"]["DoS_DDoS"] == 2
    assert stats["per_category"]["Benign"] == 1
    assert sum(stats["per_category"].values()) == 3

    # Relabel one live DoS_DDoS flow -> Benign
    assert (
        app_client.post(
            "/capture/labels",
            json={
                "flow_ids": ["live-1"],
                "label_binary": 0,
                "label_multiclass": "Benign",
            },
        ).status_code
        == 200
    )
    after = app_client.get("/capture/stats").json()
    assert after["eligible_labeled"] == 3
    assert after["per_category"]["DoS_DDoS"] == 1
    assert after["per_category"]["Benign"] == 2


def test_labels_endpoints_503_when_capture_disabled(make_client, monkeypatch, tmp_path):
    """Disabled capture store returns 503 on POST /capture/labels and GET /capture/stats without creating DB."""
    disabled_db = tmp_path / "disabled_capture.db"
    monkeypatch.setenv("CAPTURE_ENABLED", "0")
    monkeypatch.setenv("CAPTURE_DB_PATH", str(disabled_db))

    with make_client() as client:
        post_resp = client.post(
            "/capture/labels",
            json={
                "flow_ids": ["flow-1"],
                "label_binary": 0,
                "label_multiclass": "Benign",
            },
        )
        assert post_resp.status_code == 503

        get_resp = client.get("/capture/stats")
        assert get_resp.status_code == 503

    assert not disabled_db.exists()
