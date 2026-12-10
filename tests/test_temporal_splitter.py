"""
Unit Tests for Time/Flow-Aware Splitting & Leakage Gates (Phase 19 — SPLIT-01, SPLIT-02)
"""

from __future__ import annotations

import pandas as pd
import pytest

from src.data.captured_export import REQUIRED_EXPORT_COLUMNS
from src.data.temporal_splitter import (
    SplitLeakageError,
    split_captured_temporal,
    validate_split_leakage,
)
from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES


def _make_captured_df(n: int = 20) -> pd.DataFrame:
    rows = []
    for i in range(n):
        is_attack = i % 2 == 1
        row = {
            "label_raw": "DoS_DDoS" if is_attack else "Benign",
            "label_binary": 1 if is_attack else 0,
            "label_multiclass": "DoS_DDoS" if is_attack else "Benign",
            "protocol_standard": "TCP",
            "source_dataset": "sentinel_captured_v1",
            "flow_id": f"flow-{i:03d}",
            "captured_at": f"2026-12-08T10:{i:02d}:00.000000Z",
            "labeled_at": f"2026-12-08T11:{i:02d}:00.000000Z",
            "label_source": "operator",
            "src_ip": f"10.0.0.{(i // 2) + 1}",
            "dst_ip": "10.0.1.1",
            "src_port": 50000 + i,
            "dst_port": 443,
            "protocol": 6,
            "xgb_prob": 0.9 if is_attack else 0.1,
            "ueba_risk": 0.8 if is_attack else 0.1,
            "fused_risk": 0.92 if is_attack else 0.1,
            "is_threat": 1 if is_attack else 0,
        }
        for feat in CIC_IDS2017_ORDERED_FEATURES:
            row[feat] = float(i)
        rows.append(row)
    return pd.DataFrame(rows, columns=REQUIRED_EXPORT_COLUMNS)


def test_split01_chronological_split_is_deterministic_and_disjoint():
    """SPLIT-01: Chronological split is deterministic, disjoint, and temporally ordered."""
    df = _make_captured_df(20).sample(frac=1.0, random_state=7).reset_index(drop=True)
    tr1, va1, te1 = split_captured_temporal(df)
    tr2, va2, te2 = split_captured_temporal(df)

    assert list(tr1["flow_id"]) == list(tr2["flow_id"])
    assert list(va1["flow_id"]) == list(va2["flow_id"])
    assert list(te1["flow_id"]) == list(te2["flow_id"])
    assert len(tr1) + len(va1) + len(te1) == 20
    assert pd.to_datetime(tr1["captured_at"]).max() <= pd.to_datetime(va1["captured_at"]).min()
    assert pd.to_datetime(va1["captured_at"]).max() <= pd.to_datetime(te1["captured_at"]).min()


def test_split01_group_aware_split_keeps_src_ip_groups_intact():
    """SPLIT-01: Group-aware split keeps every src_ip in exactly one split."""
    df = _make_captured_df(20)
    tr, va, te = split_captured_temporal(df, group_col="src_ip")

    tr_ips = set(tr["src_ip"])
    va_ips = set(va["src_ip"])
    te_ips = set(te["src_ip"])
    assert not (tr_ips & va_ips)
    assert not (va_ips & te_ips)
    assert not (tr_ips & te_ips)
    assert len(tr) + len(va) + len(te) == 20


def test_split02_leakage_gate_catches_flow_id_overlap():
    df = _make_captured_df(20)
    tr, va, te = split_captured_temporal(df)
    va_leak = pd.concat([va, tr.iloc[[0]]], ignore_index=True)
    with pytest.raises(SplitLeakageError, match="flow_id overlap"):
        validate_split_leakage(tr, va_leak, te)


def test_split02_leakage_gate_catches_group_overlap():
    df = _make_captured_df(20)
    tr, va, te = split_captured_temporal(df, group_col="src_ip")
    va_leak = va.copy()
    va_leak.iloc[0, va_leak.columns.get_loc("src_ip")] = tr.iloc[0]["src_ip"]
    with pytest.raises(SplitLeakageError, match="Group 'src_ip' overlap"):
        validate_split_leakage(tr, va_leak, te, group_col="src_ip", enforce_temporal_order=False)


def test_split02_leakage_gate_catches_temporal_reversal():
    df = _make_captured_df(20)
    tr, va, te = split_captured_temporal(df)
    # Swap train and test so train timestamps are after val/test
    with pytest.raises(SplitLeakageError, match="Temporal leakage"):
        validate_split_leakage(te, va, tr)


def test_split02_leakage_gate_catches_missing_class_in_split():
    df = _make_captured_df(20)
    tr, va, te = split_captured_temporal(df)
    single_class_va = va.copy()
    single_class_va["label_binary"] = 0
    with pytest.raises(SplitLeakageError, match="distinct label_binary classes"):
        validate_split_leakage(tr, single_class_va, te, min_classes_per_split=2)
