import numpy as np
import pandas as pd
import pytest

from src.data.metadata_dataset_loader import (
    analyze_metadata_dataset,
    detect_metadata_schema,
    load_metadata_dataframe,
)
from src.data_generation.rare_class_handler import (
    MIN_GENERATIVE_SAMPLES,
    augment_rare_dataframe,
    evaluate_rare_class_cv,
    generate_rare_interpolations,
    should_use_generative_model,
)
from src.models.rf_weight_calibration import (
    calibrate_rf_binary_threshold,
    compute_tempered_rf_weights,
    reconcile_rf_weighting_variants,
)
from src.models.temporal_entity_analyzer import (
    FlowEvent,
    analyze_captured_entities,
    analyze_lead_time,
    compute_windowed_sequence_features,
)


def test_rare_class_generative_guard():
    assert should_use_generative_model(49) is False
    assert should_use_generative_model(MIN_GENERATIVE_SAMPLES - 1) is False
    assert should_use_generative_model(MIN_GENERATIVE_SAMPLES) is True


def test_rare_interpolations_stay_within_support_and_avoid_exact_copies():
    rng = np.random.default_rng(7)
    X_rare = rng.normal(loc=5.0, scale=0.8, size=(49, 11))
    synth = generate_rare_interpolations(X_rare, n_samples=120, seed=7)

    assert synth.shape == (120, 11)
    assert np.all(synth >= X_rare.min(axis=0) - 1e-12)
    assert np.all(synth <= X_rare.max(axis=0) + 1e-12)

    # Every synthetic sample must differ from every real sample
    for row in synth:
        min_dist = np.linalg.norm(X_rare - row, axis=1).min()
        assert min_dist > 1e-5


def test_augment_rare_dataframe_schema():
    rng = np.random.default_rng(11)
    df = pd.DataFrame(
        {
            "f1": rng.normal(0, 1, 20),
            "f2": rng.normal(5, 1, 20),
            "Label": ["Infiltration"] * 20,
            "MetricGroup": ["Rare"] * 20,
            "is_attack": [1] * 20,
        }
    )
    out = augment_rare_dataframe(df, n_samples=35, seed=11)
    assert len(out) == 35
    assert list(out.columns) == list(df.columns)
    assert set(out["MetricGroup"]) == {"Rare"}
    assert set(out["is_attack"]) == {1}


def test_evaluate_rare_class_cv_passes_privacy_and_eval_gates():
    rng = np.random.default_rng(21)
    X_benign = rng.normal(loc=0.0, scale=1.0, size=(200, 8))
    X_rare = rng.normal(loc=3.5, scale=0.6, size=(15, 8))

    report = evaluate_rare_class_cv(X_benign, X_rare, class_name="Rare", n_synth_per_fold=60, seed=21)
    assert report.sample_count == 15
    assert report.n_folds == 5
    assert report.passes_privacy_gate is True
    assert report.passes_eval_gate is True
    assert report.cv_f1 > 0.8


def test_tempered_rf_weights_monotonic_between_unweighted_and_balanced():
    labels = ["Benign"] * 900 + ["Attack"] * 100
    w_unweighted = compute_tempered_rf_weights(labels, ["Benign", "Attack"], gamma=0.0, cap_multiplier=None)
    w_tempered = compute_tempered_rf_weights(labels, ["Benign", "Attack"], gamma=0.5, cap_multiplier=None)
    w_balanced = compute_tempered_rf_weights(labels, ["Benign", "Attack"], gamma=1.0, cap_multiplier=None)

    assert w_unweighted["Attack"] == pytest.approx(1.0)
    assert w_unweighted["Attack"] < w_tempered["Attack"] < w_balanced["Attack"]

    w_capped = compute_tempered_rf_weights(labels, ["Benign", "Attack"], gamma=1.0, cap_multiplier=3.0)
    assert w_capped["Attack"] <= 3.0 * w_capped["Benign"] + 1e-9


def test_reconcile_rf_weighting_variants_and_threshold_calibration():
    rng = np.random.default_rng(99)
    X_ben = rng.normal(0.0, 1.0, size=(400, 11))
    X_atk = rng.normal(1.6, 1.0, size=(40, 11))
    X = np.vstack([X_ben, X_atk])
    y = np.concatenate([np.zeros(400, dtype=int), np.ones(40, dtype=int)])

    results = reconcile_rf_weighting_variants(X[:350], y[:350], X[350:], y[350:], n_estimators=20, seed=99)
    assert [r.variant for r in results] == [
        "unweighted",
        "tempered_sqrt",
        "balanced_capped",
        "balanced_uncapped",
    ]
    for r in results:
        assert 0.0 <= r.f1 <= 1.0

    probs = np.linspace(0.0, 1.0, 100)
    y_bin = (probs >= 0.6).astype(int)
    thr, f1 = calibrate_rf_binary_threshold(y_bin, probs, target_fpr=0.05)
    assert 0.55 <= thr <= 0.65
    assert f1 > 0.9


def test_temporal_entity_baseline_window_and_lead_time():
    events = [
        FlowEvent(timestamp=100.0, src_ip="10.0.0.5", dst_ip="10.0.1.10", dst_port=443, risk_score=0.05),
        FlowEvent(timestamp=110.0, src_ip="10.0.0.5", dst_ip="10.0.1.10", dst_port=443, risk_score=0.07),
        FlowEvent(timestamp=120.0, src_ip="10.0.0.5", dst_ip="10.0.1.11", dst_port=22, risk_score=0.40),
        FlowEvent(
            timestamp=150.0,
            src_ip="10.0.0.5",
            dst_ip="10.0.1.12",
            dst_port=22,
            risk_score=0.92,
            is_confirmed_attack=True,
        ),
        # Outside 300s window from t=100: t=500 should evict earlier history
        FlowEvent(timestamp=500.0, src_ip="10.0.0.5", dst_ip="10.0.1.10", dst_port=443, risk_score=0.06),
    ]

    seq = compute_windowed_sequence_features(events, window_seconds=300.0)
    assert len(seq) == 5
    # At t=120, z-score spikes well above 2.0 relative to benign baseline (0.05, 0.07)
    assert seq[2].entity_risk_zscore > 2.0
    assert seq[3].flow_count_in_window == 4
    assert seq[3].unique_dst_ips == 3
    assert seq[3].risk_trend_slope > 0.0
    # At t=500, earlier events >300s ago are evicted
    assert seq[4].flow_count_in_window == 1

    reports = analyze_lead_time(events[:4], seq[:4], early_warning_threshold=0.45)
    rep = reports["10.0.0.5"]
    assert rep.detected_early is True
    assert rep.first_early_warning_ts == pytest.approx(120.0)
    assert rep.peak_or_attack_ts == pytest.approx(150.0)
    assert rep.lead_time_seconds == pytest.approx(30.0)


def test_analyze_captured_entities_from_sqlite_store(tmp_path):
    from src.service.capture.config import CaptureConfig
    from src.service.capture.records import CaptureRecord, feature_schema_hash
    from src.service.capture.store import CaptureStore

    db_path = tmp_path / "capture.db"
    store = CaptureStore(CaptureConfig(db_path=db_path), model_id="test-model")
    schema_hash = feature_schema_hash()
    features = tuple([0.0] * 77)

    records = [
        CaptureRecord(
            flow_id=f"flow-{idx}",
            first_captured_at="2026-12-08T00:00:00+00:00",
            captured_at="2026-12-08T00:00:00+00:00",
            source="live",
            source_rank=0,
            source_reason="server_baseline",
            is_training_eligible=True,
            model_id="test-model",
            src_ip="192.168.1.50",
            dst_ip="10.0.0.10",
            src_port=50000 + idx,
            dst_port=22 if idx >= 2 else 443,
            protocol=6,
            flow_timestamp=ts,
            duration=1.0,
            xgb_prob=risk,
            ueba_risk=risk,
            fused_risk=risk,
            is_threat=bool(threat),
            latency_ms=0.5,
            features=features,
            feature_schema_hash=schema_hash,
        )
        for idx, (ts, risk, threat) in enumerate(
            [(1000.0, 0.05, 0), (1010.0, 0.06, 0), (1020.0, 0.42, 0), (1050.0, 0.90, 1)]
        )
    ]
    store.record_batch(records)
    # Lead time must only count operator-confirmed attacks; `is_threat` alone is
    # the model's own verdict, not ground truth.
    store.apply_labels(["flow-3"], label_binary=1, label_multiclass="Other_Attack")
    store.close()

    seq, reports = analyze_captured_entities(db_path, window_seconds=300.0, early_warning_threshold=0.45)
    assert len(seq) == 4
    assert seq[2].entity_risk_zscore > 2.0
    rep = reports["192.168.1.50"]
    assert rep.detected_early is True
    assert rep.lead_time_seconds == pytest.approx(30.0)


def test_metadata_dataset_loader_supports_unsw_cic_and_netflow(tmp_path):
    # 1. UNSW-NB15 CSV
    unsw_csv = tmp_path / "unsw.csv"
    pd.DataFrame(
        {
            "srcip": ["175.45.176.1", "175.45.176.1", "175.45.176.1", "175.45.176.1"],
            "sport": ["1001", "1002", "0x0016", "-"],
            "dstip": ["149.171.126.10", "149.171.126.10", "149.171.126.11", "149.171.126.12"],
            "dsport": [80, 80, 22, 443],
            "stime": [1421927400, 1421927405, 1421927410, 1421927440],
            "label": [0, 0, 0, 1],
        }
    ).to_csv(unsw_csv, index=False)

    df_unsw, seq_unsw, reps_unsw = analyze_metadata_dataset(
        unsw_csv, risk_scores=[0.05, 0.06, 0.45, 0.92], early_warning_threshold=0.45
    )
    assert detect_metadata_schema(df_unsw.columns) == "unsw_nb15"
    assert list(df_unsw["src_port"]) == [1001, 1002, 22, 0]
    assert seq_unsw[-1].unique_dst_ips == 3
    assert reps_unsw["175.45.176.1"].detected_early is True
    assert reps_unsw["175.45.176.1"].lead_time_seconds == pytest.approx(30.0)

    # 2. CIC-IDS2017 TrafficLabelling CSV (mixed timestamps with/without seconds)
    cic_df = pd.DataFrame(
        {
            " Source IP ": ["192.168.10.5", "192.168.10.5"],
            " Destination IP ": ["192.168.10.50", "192.168.10.51"],
            " Destination Port ": [80, 22],
            " Timestamp ": ["07/07/2017 09:00", "07/07/2017 09:01:15"],
            " Label ": ["BENIGN", "PortScan"],
        }
    )
    loaded_cic = load_metadata_dataframe(cic_df)
    assert list(loaded_cic["is_attack"]) == [0, 1]
    assert loaded_cic["timestamp"].iloc[1] - loaded_cic["timestamp"].iloc[0] == pytest.approx(75.0)

    # 3. NetFlow v2 (millisecond epoch timestamps)
    nf_df = pd.DataFrame(
        {
            "IPV4_SRC_ADDR": ["10.1.1.2"],
            "L4_SRC_PORT": [44123],
            "IPV4_DST_ADDR": ["10.1.1.9"],
            "L4_DST_PORT": [445],
            "FLOW_START_MILLISECONDS": [1700000000000],
            "Label": [1],
        }
    )
    loaded_nf = load_metadata_dataframe(nf_df)
    assert loaded_nf["timestamp"].iloc[0] == pytest.approx(1700000000.0)
    assert loaded_nf["is_attack"].iloc[0] == 1


def test_metadata_loader_rejects_string_nan_timestamp():
    """A stringified missing timestamp must fail like the numeric NaN branch."""
    df = pd.DataFrame(
        {
            "src_ip": ["10.0.0.1"],
            "dst_ip": ["10.0.0.2"],
            "timestamp": ["nan"],
        }
    )
    with pytest.raises(ValueError, match="NaN timestamp"):
        load_metadata_dataframe(df, schema="generic")


def test_temporal_analyzer_ignores_model_verdict_as_confirmation(tmp_path):
    """`is_threat` is the model's own verdict and must not be treated as a confirmed attack."""
    from src.service.capture.config import CaptureConfig
    from src.service.capture.records import CaptureRecord, feature_schema_hash
    from src.service.capture.store import CaptureStore
    from src.models.temporal_entity_analyzer import load_flow_events_from_capture_db

    db_path = tmp_path / "unlabeled.db"
    store = CaptureStore(CaptureConfig(db_path=db_path), model_id="test-model")
    store.record_batch(
        [
            CaptureRecord(
                flow_id="threat-flow",
                first_captured_at="2026-12-08T00:00:00+00:00",
                captured_at="2026-12-08T00:00:00+00:00",
                source="live",
                source_rank=0,
                source_reason="server_baseline",
                is_training_eligible=True,
                model_id="test-model",
                src_ip="192.168.1.50",
                dst_ip="10.0.0.10",
                src_port=50000,
                dst_port=22,
                protocol=6,
                flow_timestamp=1000.0,
                duration=1.0,
                xgb_prob=0.95,
                ueba_risk=0.95,
                fused_risk=0.95,
                is_threat=True,
                latency_ms=0.5,
                features=tuple([0.0] * 77),
                feature_schema_hash=feature_schema_hash(),
            )
        ]
    )
    store.close()

    events = load_flow_events_from_capture_db(db_path)
    assert len(events) == 1
    assert events[0].is_confirmed_attack is False
