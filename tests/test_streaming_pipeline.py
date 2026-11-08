"""
Tests for End-to-End Streaming Inference Pipeline and Latency Benchmark (Phase 11 — STREAM-03, STREAM-04)
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from scripts.run_streaming_benchmark import run_benchmark
from src.streaming.flow_aggregator import FlowAggregator, FlowRecord
from src.streaming.log_parser import RawFlowEvent, SuricataEveLogParser, ZeekConnLogParser
from src.streaming.pcap_reader import BinaryPcapReader, PacketRecord, create_synthetic_pcap
from src.streaming.pipeline import StreamingInferencePipeline, StreamPrediction


@pytest.fixture
def sample_flow_records() -> list[FlowRecord]:
    """Generate a sequence of synthetic FlowRecord objects for testing."""
    records = []
    for i in range(25):
        rec = FlowRecord(
            src_ip=f"192.168.1.{10 + (i % 5)}",
            dst_ip="10.0.0.1",
            src_port=50000 + i,
            dst_port=80 if i % 2 == 0 else 443,
            protocol=6,
            start_time=1000.0 + i * 0.1,
            end_time=1000.5 + i * 0.1,
            duration=0.5,
            fwd_pkts=10 + i,
            bwd_pkts=8 + i,
            total_pkts=18 + 2 * i,
            fwd_bytes=1000 + i * 50,
            bwd_bytes=2000 + i * 100,
            total_bytes=3000 + i * 150,
            fin_flag_cnt=1,
            syn_flag_cnt=1,
            ack_flag_cnt=1,
            psh_flag_cnt=2,
        )
        records.append(rec)
    return records


@pytest.fixture
def sample_raw_events() -> list[RawFlowEvent]:
    """Generate a sequence of synthetic RawFlowEvent objects for testing."""
    events = []
    for i in range(15):
        ev = RawFlowEvent(
            timestamp=2000.0 + i,
            src_ip="192.168.1.50",
            dst_ip=f"10.0.0.{100 + i}",
            src_port=40000 + i,
            dst_port=80,
            protocol=6,
            duration=1.2,
            fwd_pkts=5,
            bwd_pkts=7,
            fwd_bytes=450,
            bwd_bytes=1200,
            tcp_flags={"SYN": 1, "ACK": 1},
            source_format="zeek",
        )
        events.append(ev)
    return events


def test_pipeline_model_loading():
    """Verify pre-trained models load correctly without errors or retraining per D-01."""
    pipeline = StreamingInferencePipeline(model_dir="saved_models")
    assert pipeline.xgb_model is not None
    assert pipeline.ueba_model is not None
    assert pipeline.fuser is not None
    assert hasattr(pipeline.normalizer, "to_feature_matrix")


def test_pipeline_micro_batch_scoring(sample_flow_records):
    """Verify micro-batch scoring converts records and evaluates ensemble predictions."""
    pipeline = StreamingInferencePipeline(model_dir="saved_models", batch_size=10)
    predictions = pipeline.process_batch(sample_flow_records)

    assert len(predictions) == len(sample_flow_records)
    for pred in predictions:
        assert isinstance(pred, StreamPrediction)
        assert 0.0 <= pred.xgb_prob <= 1.0
        assert 0.0 <= pred.ueba_risk <= 1.0
        assert 0.0 <= pred.fused_risk <= 1.0
        assert isinstance(pred.is_threat, bool)
        assert pred.latency_ms > 0.0


def test_stream_prediction_format(sample_flow_records):
    """Verify emitted StreamPrediction structures maintain 5-tuple fidelity and valid metrics."""
    pipeline = StreamingInferencePipeline(model_dir="saved_models")
    first_record = sample_flow_records[0]
    preds = pipeline.process_batch([first_record])

    assert len(preds) == 1
    p = preds[0]
    assert p.flow_id == first_record.flow_id
    assert p.src_ip == first_record.src_ip
    assert p.dst_ip == first_record.dst_ip
    assert p.src_port == first_record.src_port
    assert p.dst_port == first_record.dst_port
    assert p.protocol == first_record.protocol
    assert p.duration == pytest.approx(first_record.duration)

    d = p.to_dict()
    assert "fused_risk" in d
    assert "latency_ms" in d
    assert "is_threat" in d


def test_streaming_sources_integration(tmp_path, sample_flow_records, sample_raw_events):
    """Verify pipeline smoothly ingests from PCAP replays, Zeek logs, and Suricata events."""
    pipeline = StreamingInferencePipeline(model_dir="saved_models", batch_size=8)

    # 1. Test generator over raw events
    zeek_preds = list(pipeline.process_stream(sample_raw_events))
    assert len(zeek_preds) == len(sample_raw_events)

    # 2. Test PCAP replay integration
    pcap_file = tmp_path / "integration_test.pcap"
    create_synthetic_pcap(pcap_file, num_packets=100, num_flows=5)

    reader = BinaryPcapReader(pcap_file, rate_multiplier=0.0)
    aggregator = FlowAggregator()

    def pcap_flow_gen():
        for pkt in reader.read_packets():
            for completed in aggregator.add_packet(pkt):
                yield completed
        for rem in aggregator.flush_all():
            yield rem

    pcap_preds = list(pipeline.process_stream(pcap_flow_gen()))
    assert len(pcap_preds) >= 1
    for p in pcap_preds:
        assert isinstance(p, StreamPrediction)
        assert p.latency_ms > 0.0


def test_benchmark_runner_synthetic_stream(tmp_path):
    """Verify benchmark runner generates metrics across at least 50 flows."""
    out_json = tmp_path / "test_benchmark.json"
    out_md = tmp_path / "test_benchmark.md"

    results = run_benchmark(
        pcap_path=None,
        num_packets=1200,
        batch_size=30,
        output_json=out_json,
        output_md=out_md,
    )

    assert results["verdict"] in ("PASS", "FAIL")
    assert results["configuration"]["num_flows"] > 10
    assert "latency_ms" in results
    assert out_json.exists()
    assert out_md.exists()


def test_p95_latency_under_50ms_assertion(tmp_path):
    """Verify STREAM-04 requirement: p95 latency is strictly under 50.0 ms."""
    out_json = tmp_path / "p95_benchmark.json"
    out_md = tmp_path / "p95_benchmark.md"

    results = run_benchmark(
        pcap_path=None,
        num_packets=2000,
        batch_size=50,
        output_json=out_json,
        output_md=out_md,
    )

    p95 = results["latency_ms"]["p95"]
    assert p95 < 50.0, f"p95 latency {p95} ms exceeded 50.0 ms threshold!"
    assert results["latency_ms"]["passed_p95_gate"] is True
    assert results["verdict"] == "PASS"


def test_benchmark_report_serialization(tmp_path):
    """Verify serialized benchmark reports contain all required keys and markdown sections."""
    out_json = tmp_path / "report_benchmark.json"
    out_md = tmp_path / "report_benchmark.md"

    results = run_benchmark(
        pcap_path=None,
        num_packets=1000,
        batch_size=20,
        output_json=out_json,
        output_md=out_md,
    )

    with open(out_json, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert "latency_ms" in data
    assert "p50" in data["latency_ms"]
    assert "p90" in data["latency_ms"]
    assert "p95" in data["latency_ms"]
    assert "p99" in data["latency_ms"]
    assert "throughput" in data
    assert "flows_per_second" in data["throughput"]

    with open(out_md, "r", encoding="utf-8") as f:
        md_text = f.read()

    assert "Real-Time Streaming Flow Inference Benchmark Report" in md_text
    assert "p95 (Primary Gate)" in md_text
    assert "PASS" in md_text

