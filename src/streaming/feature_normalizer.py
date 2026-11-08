"""
Canonical 77-Feature Normalizer and Imputation Engine (Phase 11 — STREAM-02, STREAM-03, D-01, D-05)

Translates streaming telemetry records (FlowRecord from PCAP aggregation or RawFlowEvent
from Zeek/Suricata log parsers) into 2D NumPy feature matrices strictly adhering to the
77-feature canonical CIC-IDS2017 schema without modifying existing contracts.
"""

from __future__ import annotations

import logging
from typing import Any, Sequence

import numpy as np

from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.streaming.flow_aggregator import FlowRecord
from src.streaming.log_parser import RawFlowEvent

logger = logging.getLogger(__name__)


class StreamFeatureNormalizer:
    """
    Normalizes diverse network telemetry inputs into the canonical 77-feature vector space.
    """

    def __init__(self) -> None:
        self.feature_names: list[str] = list(CIC_IDS2017_ORDERED_FEATURES)
        self.feature_indices: dict[str, int] = {feat: idx for idx, feat in enumerate(self.feature_names)}
        self.n_features = len(self.feature_names)
        assert self.n_features == 77, f"Expected 77 canonical features, found {self.n_features}."

    def get_feature_names(self) -> list[str]:
        """Return the canonical ordered list of feature column names."""
        return list(self.feature_names)

    def flow_record_to_features(self, record: FlowRecord) -> dict[str, float]:
        """
        Map a detailed FlowRecord into canonical CIC-IDS2017 feature key-value pairs.
        """
        dur_us = record.duration * 1_000_000.0  # CIC-IDS uses microseconds
        dur_s = max(record.duration, 0.000001)

        fwd_pkts = float(record.fwd_pkts)
        bwd_pkts = float(record.bwd_pkts)
        tot_pkts = float(record.total_pkts)

        fwd_bytes = float(record.fwd_bytes)
        bwd_bytes = float(record.bwd_bytes)
        tot_bytes = float(record.total_bytes)

        avg_pkt_size = tot_bytes / max(tot_pkts, 1.0)
        down_up_ratio = bwd_pkts / max(fwd_pkts, 1.0)

        fwd_pkts_sec = fwd_pkts / dur_s
        bwd_pkts_sec = bwd_pkts / dur_s

        d: dict[str, float] = {
            "Destination Port": float(record.dst_port),
            "Flow Duration": dur_us,
            "Total Fwd Packets": fwd_pkts,
            "Total Backward Packets": bwd_pkts,
            "Fwd Packets Length Total": fwd_bytes,
            "Bwd Packets Length Total": bwd_bytes,
            "Fwd Packet Length Max": record.fwd_pkt_len_max,
            "Fwd Packet Length Min": record.fwd_pkt_len_min,
            "Fwd Packet Length Mean": record.fwd_pkt_len_mean,
            "Fwd Packet Length Std": record.fwd_pkt_len_std,
            "Bwd Packet Length Max": record.bwd_pkt_len_max,
            "Bwd Packet Length Min": record.bwd_pkt_len_min,
            "Bwd Packet Length Mean": record.bwd_pkt_len_mean,
            "Bwd Packet Length Std": record.bwd_pkt_len_std,
            "Flow Bytes/s": record.flow_bytes_per_sec,
            "Flow Packets/s": record.flow_pkts_per_sec,
            "Flow IAT Mean": record.flow_iat_mean * 1_000_000.0,
            "Flow IAT Std": record.flow_iat_std * 1_000_000.0,
            "Flow IAT Max": record.flow_iat_max * 1_000_000.0,
            "Flow IAT Min": record.flow_iat_min * 1_000_000.0,
            "Fwd IAT Total": record.fwd_iat_tot * 1_000_000.0,
            "Fwd IAT Mean": record.fwd_iat_mean * 1_000_000.0,
            "Fwd IAT Std": record.fwd_iat_std * 1_000_000.0,
            "Fwd IAT Max": record.fwd_iat_max * 1_000_000.0,
            "Fwd IAT Min": record.fwd_iat_min * 1_000_000.0,
            "Bwd IAT Total": record.bwd_iat_tot * 1_000_000.0,
            "Bwd IAT Mean": record.bwd_iat_mean * 1_000_000.0,
            "Bwd IAT Std": record.bwd_iat_std * 1_000_000.0,
            "Bwd IAT Max": record.bwd_iat_max * 1_000_000.0,
            "Bwd IAT Min": record.bwd_iat_min * 1_000_000.0,
            "Fwd PSH Flags": float(record.psh_flag_cnt),
            "Bwd PSH Flags": 0.0,
            "Fwd URG Flags": float(record.urg_flag_cnt),
            "Bwd URG Flags": 0.0,
            "Fwd Header Length": float(record.fwd_header_len),
            "Bwd Header Length": float(record.bwd_header_len),
            "Fwd Packets/s": fwd_pkts_sec,
            "Bwd Packets/s": bwd_pkts_sec,
            "Min Packet Length": record.pkt_len_min,
            "Max Packet Length": record.pkt_len_max,
            "Packet Length Mean": record.pkt_len_mean,
            "Packet Length Std": record.pkt_len_std,
            "Packet Length Variance": record.pkt_len_var,
            "FIN Flag Count": float(record.fin_flag_cnt),
            "SYN Flag Count": float(record.syn_flag_cnt),
            "RST Flag Count": float(record.rst_flag_cnt),
            "PSH Flag Count": float(record.psh_flag_cnt),
            "ACK Flag Count": float(record.ack_flag_cnt),
            "URG Flag Count": float(record.urg_flag_cnt),
            "CWE Flag Count": 0.0,
            "ECE Flag Count": 0.0,
            "Down/Up Ratio": down_up_ratio,
            "Average Packet Size": avg_pkt_size,
            "Avg Fwd Segment Size": record.fwd_pkt_len_mean,
            "Avg Bwd Segment Size": record.bwd_pkt_len_mean,
            "Fwd Avg Bytes/Bulk": 0.0,
            "Fwd Avg Packets/Bulk": 0.0,
            "Fwd Avg Bulk Rate": 0.0,
            "Bwd Avg Bytes/Bulk": 0.0,
            "Bwd Avg Packets/Bulk": 0.0,
            "Bwd Avg Bulk Rate": 0.0,
            "Subflow Fwd Packets": fwd_pkts,
            "Subflow Fwd Bytes": fwd_bytes,
            "Subflow Bwd Packets": bwd_pkts,
            "Subflow Bwd Bytes": bwd_bytes,
            "Init_Win_bytes_forward": float(record.init_fwd_win_bytes),
            "Init_Win_bytes_backward": float(record.init_bwd_win_bytes),
            "act_data_pkt_fwd": max(0.0, fwd_pkts - 1.0),
            "min_seg_size_forward": 20.0 if record.protocol == 6 else 8.0,
            "Active Mean": 0.0,
            "Active Std": 0.0,
            "Active Max": 0.0,
            "Active Min": 0.0,
            "Idle Mean": 0.0,
            "Idle Std": 0.0,
            "Idle Max": 0.0,
            "Idle Min": 0.0,
        }
        return d

    def raw_event_to_features(self, event: RawFlowEvent) -> dict[str, float]:
        """
        Map a high-level log event (Zeek/Suricata) into canonical feature representation.
        """
        dur_us = event.duration * 1_000_000.0
        dur_s = max(event.duration, 0.000001)

        fwd_pkts = float(event.fwd_pkts)
        bwd_pkts = float(event.bwd_pkts)
        tot_pkts = float(event.total_pkts)

        fwd_bytes = float(event.fwd_bytes)
        bwd_bytes = float(event.bwd_bytes)
        tot_bytes = float(event.total_bytes)

        flow_bytes_sec = tot_bytes / dur_s
        flow_pkts_sec = tot_pkts / dur_s

        fwd_mean_len = fwd_bytes / max(fwd_pkts, 1.0)
        bwd_mean_len = bwd_bytes / max(bwd_pkts, 1.0)
        pkt_mean_len = tot_bytes / max(tot_pkts, 1.0)

        down_up_ratio = bwd_pkts / max(fwd_pkts, 1.0)
        fwd_header_len = fwd_pkts * (20.0 if event.protocol == 6 else 8.0)
        bwd_header_len = bwd_pkts * (20.0 if event.protocol == 6 else 8.0)

        d: dict[str, float] = {
            "Destination Port": float(event.dst_port),
            "Flow Duration": dur_us,
            "Total Fwd Packets": fwd_pkts,
            "Total Backward Packets": bwd_pkts,
            "Fwd Packets Length Total": fwd_bytes,
            "Bwd Packets Length Total": bwd_bytes,
            "Fwd Packet Length Max": fwd_mean_len,
            "Fwd Packet Length Min": fwd_mean_len if fwd_pkts > 0 else 0.0,
            "Fwd Packet Length Mean": fwd_mean_len,
            "Fwd Packet Length Std": 0.0,
            "Bwd Packet Length Max": bwd_mean_len,
            "Bwd Packet Length Min": bwd_mean_len if bwd_pkts > 0 else 0.0,
            "Bwd Packet Length Mean": bwd_mean_len,
            "Bwd Packet Length Std": 0.0,
            "Flow Bytes/s": flow_bytes_sec,
            "Flow Packets/s": flow_pkts_sec,
            "Flow IAT Mean": dur_us / max(tot_pkts - 1.0, 1.0),
            "Flow IAT Std": 0.0,
            "Flow IAT Max": dur_us / max(tot_pkts - 1.0, 1.0),
            "Flow IAT Min": 0.0,
            "Fwd IAT Total": dur_us,
            "Fwd IAT Mean": dur_us / max(fwd_pkts - 1.0, 1.0),
            "Fwd IAT Std": 0.0,
            "Fwd IAT Max": dur_us / max(fwd_pkts - 1.0, 1.0),
            "Fwd IAT Min": 0.0,
            "Bwd IAT Total": dur_us,
            "Bwd IAT Mean": dur_us / max(bwd_pkts - 1.0, 1.0),
            "Bwd IAT Std": 0.0,
            "Bwd IAT Max": dur_us / max(bwd_pkts - 1.0, 1.0),
            "Bwd IAT Min": 0.0,
            "Fwd PSH Flags": float(event.tcp_flags.get("PSH", 0)),
            "Bwd PSH Flags": 0.0,
            "Fwd URG Flags": float(event.tcp_flags.get("URG", 0)),
            "Bwd URG Flags": 0.0,
            "Fwd Header Length": fwd_header_len,
            "Bwd Header Length": bwd_header_len,
            "Fwd Packets/s": fwd_pkts / dur_s,
            "Bwd Packets/s": bwd_pkts / dur_s,
            "Min Packet Length": 0.0,
            "Max Packet Length": max(fwd_mean_len, bwd_mean_len),
            "Packet Length Mean": pkt_mean_len,
            "Packet Length Std": 0.0,
            "Packet Length Variance": 0.0,
            "FIN Flag Count": float(event.tcp_flags.get("FIN", 0)),
            "SYN Flag Count": float(event.tcp_flags.get("SYN", 0)),
            "RST Flag Count": float(event.tcp_flags.get("RST", 0)),
            "PSH Flag Count": float(event.tcp_flags.get("PSH", 0)),
            "ACK Flag Count": float(event.tcp_flags.get("ACK", 0)),
            "URG Flag Count": float(event.tcp_flags.get("URG", 0)),
            "CWE Flag Count": 0.0,
            "ECE Flag Count": 0.0,
            "Down/Up Ratio": down_up_ratio,
            "Average Packet Size": pkt_mean_len,
            "Avg Fwd Segment Size": fwd_mean_len,
            "Avg Bwd Segment Size": bwd_mean_len,
            "Fwd Avg Bytes/Bulk": 0.0,
            "Fwd Avg Packets/Bulk": 0.0,
            "Fwd Avg Bulk Rate": 0.0,
            "Bwd Avg Bytes/Bulk": 0.0,
            "Bwd Avg Packets/Bulk": 0.0,
            "Bwd Avg Bulk Rate": 0.0,
            "Subflow Fwd Packets": fwd_pkts,
            "Subflow Fwd Bytes": fwd_bytes,
            "Subflow Bwd Packets": bwd_pkts,
            "Subflow Bwd Bytes": bwd_bytes,
            "Init_Win_bytes_forward": 14600.0 if event.protocol == 6 else 0.0,
            "Init_Win_bytes_backward": 14600.0 if event.protocol == 6 else 0.0,
            "act_data_pkt_fwd": max(0.0, fwd_pkts - 1.0),
            "min_seg_size_forward": 20.0 if event.protocol == 6 else 8.0,
            "Active Mean": 0.0,
            "Active Std": 0.0,
            "Active Max": 0.0,
            "Active Min": 0.0,
            "Idle Mean": 0.0,
            "Idle Std": 0.0,
            "Idle Max": 0.0,
            "Idle Min": 0.0,
        }
        return d

    def to_feature_matrix(self, records: Sequence[FlowRecord | RawFlowEvent]) -> np.ndarray:
        """
        Convert a batch of flow records or log events into a 2D float32 array (N, 77).
        Guarantees exact feature ordering and zero NaN or infinite values.
        """
        if not records:
            return np.empty((0, self.n_features), dtype=np.float32)

        n_rows = len(records)
        matrix = np.zeros((n_rows, self.n_features), dtype=np.float32)

        for i, rec in enumerate(records):
            if isinstance(rec, FlowRecord):
                feat_dict = self.flow_record_to_features(rec)
            elif isinstance(rec, RawFlowEvent):
                feat_dict = self.raw_event_to_features(rec)
            elif isinstance(rec, dict):
                feat_dict = rec
            else:
                raise TypeError(f"Unsupported record type: {type(rec)}")

            for feat_name, col_idx in self.feature_indices.items():
                matrix[i, col_idx] = float(feat_dict.get(feat_name, 0.0))

        # Sanitize against zero-duration divisions or infinities
        return np.nan_to_num(matrix, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)

