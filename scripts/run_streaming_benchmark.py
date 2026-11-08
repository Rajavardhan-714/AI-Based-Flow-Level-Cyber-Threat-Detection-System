"""
Streaming Latency & Throughput Benchmark Runner (Phase 11 — STREAM-04, D-01, D-04)

Replays PCAP packet telemetry through the end-to-end streaming ingestion and inference
engine, measures high-resolution nanosecond turnaround latencies across flows, calculates
latency percentiles (p50, p90, p95, p99), and formally verifies that p95 latency is strictly
under the 50 ms threshold required by STREAM-04.
"""

from __future__ import annotations

import argparse
import json
import logging
import platform
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np

from src.streaming.flow_aggregator import FlowAggregator
from src.streaming.pcap_reader import BinaryPcapReader, create_synthetic_pcap
from src.streaming.pipeline import StreamingInferencePipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("streaming_benchmark")


def run_benchmark(
    pcap_path: str | Path | None = None,
    num_packets: int = 5000,
    batch_size: int = 50,
    output_json: str | Path = "reports/benchmarks/streaming_latency_benchmark.json",
    output_md: str | Path = "reports/benchmarks/streaming_latency_benchmark.md",
    model_dir: str | Path = "saved_models",
) -> dict[str, Any]:
    """
    Execute streaming inference benchmark against PCAP replay stream.

    Args:
        pcap_path: Path to input PCAP file. If None or not found, a synthetic PCAP is generated.
        num_packets: Number of packets to generate/replay if synthetic.
        batch_size: Micro-batch scoring buffer size.
        output_json: Path to save serialized JSON benchmark metrics.
        output_md: Path to save Markdown summary report.
        model_dir: Path to directory containing pre-trained model artifacts.

    Returns:
        Dictionary containing benchmark metrics, percentiles, and pass/fail gate verdict.
    """
    temp_pcap_file = None
    if pcap_path is None or not Path(pcap_path).exists():
        temp_pcap = tempfile.NamedTemporaryFile(suffix=".pcap", delete=False)
        temp_pcap_path = Path(temp_pcap.name)
        temp_pcap.close()
        logger.info(
            "Generating synthetic PCAP with %d packets for benchmark at %s...",
            num_packets,
            temp_pcap_path,
        )
        create_synthetic_pcap(temp_pcap_path, num_packets=num_packets, num_flows=50)
        pcap_target = temp_pcap_path
        temp_pcap_file = temp_pcap_path
    else:
        pcap_target = Path(pcap_path)

    logger.info("Initializing streaming pipeline with batch_size=%d...", batch_size)
    pipeline = StreamingInferencePipeline(model_dir=model_dir, batch_size=batch_size)
    aggregator = FlowAggregator(idle_timeout=2.0, window_seconds=5.0)
    reader = BinaryPcapReader(pcap_target, rate_multiplier=0.0)

    flow_turnaround_latencies: list[float] = []
    total_packets = 0
    threats_detected = 0

    benchmark_start_wall = time.perf_counter()

    # Replay packets, aggregate flows, and measure turnaround time
    def flow_generator():
        nonlocal total_packets
        for packet in reader.read_packets():
            total_packets += 1
            completed_flows = aggregator.add_packet(packet)
            for completed_flow in completed_flows:
                yield completed_flow

        # Flush remaining flows at EOF
        for remaining_flow in aggregator.flush_all():
            yield remaining_flow

    logger.info("Beginning streaming ingestion and real-time inference...")
    for prediction in pipeline.process_stream(flow_generator()):
        flow_turnaround_latencies.append(prediction.latency_ms)
        if prediction.is_threat:
            threats_detected += 1

    benchmark_elapsed_wall = time.perf_counter() - benchmark_start_wall

    # Clean up temp file if created
    if temp_pcap_file and temp_pcap_file.exists():
        try:
            temp_pcap_file.unlink()
        except Exception:
            pass

    n_flows = len(flow_turnaround_latencies)
    if n_flows == 0:
        raise RuntimeError("Benchmark completed without processing any flows.")

    latencies_arr = np.array(flow_turnaround_latencies, dtype=np.float64)
    p50 = float(np.percentile(latencies_arr, 50))
    p90 = float(np.percentile(latencies_arr, 90))
    p95 = float(np.percentile(latencies_arr, 95))
    p99 = float(np.percentile(latencies_arr, 99))
    mean_lat = float(np.mean(latencies_arr))
    std_lat = float(np.std(latencies_arr))
    max_lat = float(np.max(latencies_arr))
    min_lat = float(np.min(latencies_arr))

    throughput_fps = float(n_flows / max(benchmark_elapsed_wall, 0.0001))
    throughput_pps = float(total_packets / max(benchmark_elapsed_wall, 0.0001))

    # Requirement STREAM-04 / Decision D-04 verification gate: p95 < 50.0 ms
    p95_target_ms = 50.0
    passed_gate = bool(p95 < p95_target_ms)

    results: dict[str, Any] = {
        "benchmark_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "environment": {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "processor": platform.processor(),
        },
        "configuration": {
            "batch_size": batch_size,
            "num_packets": total_packets,
            "num_flows": n_flows,
            "pcap_source": str(pcap_target.name),
            "model_dir": str(model_dir),
            "fusion_threshold": pipeline.fuser.threshold,
        },
        "latency_ms": {
            "p50": round(p50, 4),
            "p90": round(p90, 4),
            "p95": round(p95, 4),
            "p99": round(p99, 4),
            "mean": round(mean_lat, 4),
            "std": round(std_lat, 4),
            "min": round(min_lat, 4),
            "max": round(max_lat, 4),
            "target_p95": p95_target_ms,
            "passed_p95_gate": passed_gate,
        },
        "throughput": {
            "total_wall_time_seconds": round(benchmark_elapsed_wall, 4),
            "flows_per_second": round(throughput_fps, 2),
            "packets_per_second": round(throughput_pps, 2),
            "threats_detected": threats_detected,
        },
        "verdict": "PASS" if passed_gate else "FAIL",
    }

    # Save JSON report
    out_json_path = Path(output_json)
    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    logger.info("Saved JSON benchmark results to %s", out_json_path)

    # Save Markdown report
    out_md_path = Path(output_md)
    out_md_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_content = f"""# Real-Time Streaming Flow Inference Benchmark Report

**Milestone:** v1.2  
**Phase:** 11 — Real-Time Streaming Flow Inference Engine  
**Requirements:** `STREAM-03`, `STREAM-04`  
**Status:** **{results['verdict']}** (p95 {results['latency_ms']['p95']} ms vs target < {p95_target_ms} ms)

---

## 1. Executive Summary

The end-to-end streaming flow inference pipeline was evaluated under continuous PCAP packet replay.
Flows were aggregated dynamically across sliding windows, canonicalized into the 77-feature vector space,
and scored in micro-batches via the pre-trained hybrid detection ensemble (Adversarially Hardened XGBoost +
UEBA Isolation Forest + RobustRiskFuser).

## 2. Latency Metrics (Turnaround Time per Flow)

| Metric | Measured Value | Requirement Target | Gate Status |
| :--- | :--- | :--- | :--- |
| **p50 (Median)** | **{p50:.4f} ms** | N/A | Logged |
| **p90** | **{p90:.4f} ms** | N/A | Logged |
| **p95 (Primary Gate)** | **{p95:.4f} ms** | **< {p95_target_ms:.1f} ms** | **{'✅ PASS' if passed_gate else '❌ FAIL'}** |
| **p99** | **{p99:.4f} ms** | N/A | Logged |
| **Mean ± Std** | **{mean_lat:.4f} ± {std_lat:.4f} ms** | N/A | Logged |
| **Min / Max** | **{min_lat:.4f} ms / {max_lat:.4f} ms** | N/A | Logged |

## 3. Throughput & Telemetry

- **Total Packets Replayed:** {total_packets:,}
- **Total Flows Scored:** {n_flows:,}
- **Total Wall-Clock Time:** {benchmark_elapsed_wall:.3f} s
- **Flow Throughput:** **{throughput_fps:,.1f} flows/sec**
- **Packet Throughput:** **{throughput_pps:,.1f} packets/sec**
- **Threats Identified:** {threats_detected:,} (out of {n_flows:,})

## 4. Execution Configuration

- **Micro-Batch Size:** {batch_size}
- **Python Version:** {platform.python_version()}
- **Operating System:** {platform.platform()}
- **Model Directory:** `{model_dir}`
- **Fuser Decision Threshold:** {pipeline.fuser.threshold:.3f}
"""
    with open(out_md_path, "w", encoding="utf-8") as f:
        f.write(markdown_content)
    logger.info("Saved Markdown benchmark report to %s", out_md_path)

    logger.info(
        "Benchmark complete: p95 = %.4f ms (target < %.1f ms), throughput = %.1f flows/s. Verdict: %s",
        p95,
        p95_target_ms,
        throughput_fps,
        results["verdict"],
    )

    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run streaming flow inference latency benchmark against PCAP replay."
    )
    parser.add_argument(
        "--pcap",
        type=str,
        default=None,
        help="Path to PCAP file (generates synthetic PCAP if omitted).",
    )
    parser.add_argument(
        "--num-packets",
        type=int,
        default=5000,
        help="Number of synthetic packets to generate if PCAP not provided.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Micro-batch scoring buffer size.",
    )
    parser.add_argument(
        "--output-json",
        type=str,
        default="reports/benchmarks/streaming_latency_benchmark.json",
        help="Destination path for JSON benchmark results.",
    )
    parser.add_argument(
        "--output-md",
        type=str,
        default="reports/benchmarks/streaming_latency_benchmark.md",
        help="Destination path for Markdown benchmark report.",
    )
    parser.add_argument(
        "--model-dir",
        type=str,
        default="saved_models",
        help="Directory containing pre-trained models.",
    )

    args = parser.parse_args()
    results = run_benchmark(
        pcap_path=args.pcap,
        num_packets=args.num_packets,
        batch_size=args.batch_size,
        output_json=args.output_json,
        output_md=args.output_md,
        model_dir=args.model_dir,
    )

    if results["verdict"] != "PASS":
        logger.error(
            "Benchmark failed p95 latency gate: %.4f ms >= 50.0 ms",
            results["latency_ms"]["p95"],
        )
        sys.exit(1)
    else:
        logger.info("Benchmark PASSED all latency gates.")
        sys.exit(0)


if __name__ == "__main__":
    main()

