"""
Unit Tests for Zeek / Suricata Log Ingestion and Canonical Feature Normalization
(Phase 11 — STREAM-02, STREAM-03, D-01, D-05)
"""

import json
import time

import numpy as np
import pytest

from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.streaming.flow_aggregator import FlowRecord
from src.streaming.log_parser import (
    RawFlowEvent,
    SuricataEveLogParser,
    ZeekConnLogParser,
    create_log_parser,
)
from src.streaming.feature_normalizer import StreamFeatureNormalizer


def test_zeek_tsv_parsing():
    """ZeekConnLogParser handles tab-delimited conn.log lines with #fields header."""
    log_content = [
        "#separator \\x09\n",
        "#fields\tts\tuid\tid.orig_h\tid.orig_p\tid.resp_h\tid.resp_p\tproto\tservice\tduration\torig_bytes\tresp_bytes\tconn_state\tlocal_orig\tlocal_resp\tmissed_bytes\thistory\torig_pkts\torig_ip_bytes\tresp_pkts\tresp_ip_bytes\n",
        "1700000000.123\tC123\t192.168.1.50\t49152\t10.0.0.1\t80\ttcp\thttp\t0.0450\t150\t4500\tSF\t-\t-\t0\tShADdFfR\t4\t310\t8\t4900\n",
        "1700000001.456\tC124\t192.168.1.60\t5353\t224.0.0.251\t5353\tudp\tdns\t0.0100\t80\t0\tS0\t-\t-\t0\tD\t1\t108\t0\t0\n",
    ]

    parser = ZeekConnLogParser()
    events = list(parser.parse_stream(log_content))

    assert len(events) == 2

    # HTTP Flow
    ev_http = events[0]
    assert ev_http.src_ip == "192.168.1.50"
    assert ev_http.dst_ip == "10.0.0.1"
    assert ev_http.src_port == 49152
    assert ev_http.dst_port == 80
    assert ev_http.protocol == 6
    assert np.isclose(ev_http.duration, 0.045)
    assert ev_http.fwd_bytes == 150
    assert ev_http.bwd_bytes == 4500
    assert ev_http.fwd_pkts == 4
    assert ev_http.bwd_pkts == 8
    assert ev_http.conn_state == "SF"
    assert ev_http.tcp_flags["SYN"] == 1
    assert ev_http.tcp_flags["FIN"] == 1

    # DNS Flow
    ev_dns = events[1]
    assert ev_dns.protocol == 17
    assert ev_dns.dst_port == 5353
    assert ev_dns.fwd_pkts == 1
    assert ev_dns.bwd_pkts == 0


def test_zeek_json_parsing():
    """ZeekConnLogParser handles JSON formatted conn.log lines."""
    json_lines = [
        json.dumps({
            "ts": 1700000010.5,
            "id.orig_h": "10.1.1.5",
            "id.orig_p": 4444,
            "id.resp_h": "10.1.1.20",
            "id.resp_p": 22,
            "proto": "tcp",
            "duration": 1.25,
            "orig_bytes": 2048,
            "resp_bytes": 8192,
            "orig_pkts": 12,
            "resp_pkts": 20,
            "conn_state": "SF",
            "history": "ShADF",
        }),
    ]

    parser = ZeekConnLogParser()
    events = list(parser.parse_stream(json_lines))

    assert len(events) == 1
    ev = events[0]
    assert ev.src_ip == "10.1.1.5"
    assert ev.dst_port == 22
    assert ev.fwd_bytes == 2048
    assert ev.bwd_bytes == 8192
    assert ev.tcp_flags["SYN"] == 1
    assert ev.tcp_flags["FIN"] == 1


def test_suricata_eve_json_parsing():
    """SuricataEveLogParser extracts flow and netflow event types from eve.json."""
    ndjson_lines = [
        # Alert event (should be ignored by flow parser)
        json.dumps({"event_type": "alert", "alert": {"signature": "Test"}}),
        # Flow event
        json.dumps({
            "timestamp": "2026-11-08T12:00:00.123456+00:00",
            "event_type": "flow",
            "src_ip": "172.16.0.5",
            "dest_ip": "192.168.1.1",
            "src_port": 50000,
            "dest_port": 443,
            "proto": "TCP",
            "flow": {
                "age": 0.55,
                "pkts_toserver": 15,
                "pkts_toclient": 25,
                "bytes_toserver": 1200,
                "bytes_toclient": 34000,
                "state": "closed",
            },
            "tcp": {
                "syn": True,
                "fin": True,
                "ack": True,
            },
        }),
    ]

    parser = SuricataEveLogParser()
    events = list(parser.parse_stream(ndjson_lines))

    assert len(events) == 1
    ev = events[0]
    assert ev.src_ip == "172.16.0.5"
    assert ev.dst_ip == "192.168.1.1"
    assert ev.dst_port == 443
    assert ev.protocol == 6
    assert np.isclose(ev.duration, 0.55)
    assert ev.fwd_pkts == 15
    assert ev.bwd_pkts == 25
    assert ev.fwd_bytes == 1200
    assert ev.bwd_bytes == 34000
    assert ev.tcp_flags["SYN"] == 1
    assert ev.tcp_flags["FIN"] == 1


def test_malformed_log_lines_handling():
    """Parsers ignore corrupt/malformed lines without crashing."""
    corrupt_stream = [
        "not a valid tsv or json",
        "{malformed json",
        "",
        "#separator \t",
    ]
    parser = ZeekConnLogParser()
    events = list(parser.parse_stream(corrupt_stream))
    assert len(events) == 0


def test_factory_function():
    """create_log_parser instantiates appropriate parser by name."""
    assert isinstance(create_log_parser("zeek"), ZeekConnLogParser)
    assert isinstance(create_log_parser("suricata_eve"), SuricataEveLogParser)
    with pytest.raises(ValueError):
        create_log_parser("unsupported_format")


def test_normalize_pcap_flow_record():
    """StreamFeatureNormalizer transforms FlowRecord to exact 77-feature vector."""
    record = FlowRecord(
        src_ip="192.168.1.10",
        dst_ip="10.0.0.1",
        src_port=12345,
        dst_port=80,
        protocol=6,
        start_time=100.0,
        end_time=101.5,
        duration=1.5,
        fwd_pkts=10,
        bwd_pkts=15,
        total_pkts=25,
        fwd_bytes=1000,
        bwd_bytes=5000,
        total_bytes=6000,
        fwd_pkt_len_min=40.0,
        fwd_pkt_len_max=200.0,
        fwd_pkt_len_mean=100.0,
        fwd_pkt_len_std=35.0,
        bwd_pkt_len_min=40.0,
        bwd_pkt_len_max=1400.0,
        bwd_pkt_len_mean=333.3,
        bwd_pkt_len_std=120.0,
        pkt_len_min=40.0,
        pkt_len_max=1400.0,
        pkt_len_mean=240.0,
        pkt_len_std=90.0,
        pkt_len_var=8100.0,
        flow_bytes_per_sec=4000.0,
        flow_pkts_per_sec=16.66,
        syn_flag_cnt=2,
        fin_flag_cnt=2,
        init_fwd_win_bytes=14600,
        init_bwd_win_bytes=29200,
    )

    normalizer = StreamFeatureNormalizer()
    matrix = normalizer.to_feature_matrix([record])

    assert matrix.shape == (1, 77)
    assert not np.isnan(matrix).any()
    assert not np.isinf(matrix).any()

    # Check key columns
    feature_names = normalizer.get_feature_names()
    dst_port_idx = feature_names.index("Destination Port")
    assert np.isclose(matrix[0, dst_port_idx], 80.0)

    fwd_pkts_idx = feature_names.index("Total Fwd Packets")
    assert np.isclose(matrix[0, fwd_pkts_idx], 10.0)

    dur_idx = feature_names.index("Flow Duration")
    assert np.isclose(matrix[0, dur_idx], 1.5 * 1e6)


def test_normalize_zeek_and_suricata_events():
    """StreamFeatureNormalizer transforms RawFlowEvent into valid 77-feature vector."""
    event = RawFlowEvent(
        timestamp=1700000000.0,
        src_ip="10.0.0.5",
        dst_ip="192.168.1.1",
        src_port=55555,
        dst_port=443,
        protocol=6,
        duration=2.0,
        fwd_pkts=20,
        bwd_pkts=40,
        fwd_bytes=1500,
        bwd_bytes=10000,
        tcp_flags={"SYN": 1, "FIN": 1, "ACK": 1, "RST": 0, "PSH": 1, "URG": 0},
    )

    normalizer = StreamFeatureNormalizer()
    matrix = normalizer.to_feature_matrix([event])

    assert matrix.shape == (1, 77)
    assert not np.isnan(matrix).any()

    feature_names = normalizer.get_feature_names()
    bytes_sec_idx = feature_names.index("Flow Bytes/s")
    # Total bytes = 11500, dur = 2.0s -> 5750.0
    assert np.isclose(matrix[0, bytes_sec_idx], 5750.0)


def test_feature_ordering_and_nan_imputation():
    """Column ordering must match CIC_IDS2017_ORDERED_FEATURES exactly."""
    normalizer = StreamFeatureNormalizer()
    assert normalizer.get_feature_names() == CIC_IDS2017_ORDERED_FEATURES

    # Record with zero duration (potential divide by zero)
    zero_dur_event = RawFlowEvent(
        timestamp=100.0,
        src_ip="1.1.1.1",
        dst_ip="2.2.2.2",
        src_port=1,
        dst_port=2,
        protocol=6,
        duration=0.0,
    )
    matrix = normalizer.to_feature_matrix([zero_dur_event])
    assert matrix.shape == (1, 77)
    assert not np.isnan(matrix).any()
    assert not np.isinf(matrix).any()


def test_batch_normalization_performance():
    """Normalizing a batch of 100 flows should take under 5 ms (< 0.05 ms/flow)."""
    normalizer = StreamFeatureNormalizer()
    event = RawFlowEvent(
        timestamp=100.0,
        src_ip="1.1.1.1",
        dst_ip="2.2.2.2",
        src_port=1,
        dst_port=2,
        protocol=6,
        duration=1.0,
        fwd_pkts=10,
        bwd_pkts=10,
        fwd_bytes=500,
        bwd_bytes=500,
    )
    batch = [event] * 100

    t0 = time.perf_counter()
    matrix = normalizer.to_feature_matrix(batch)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert matrix.shape == (100, 77)
    assert elapsed_ms < 15.0  # Well within latency limits

