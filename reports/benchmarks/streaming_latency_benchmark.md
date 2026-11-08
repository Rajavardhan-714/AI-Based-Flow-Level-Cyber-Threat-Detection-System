# Real-Time Streaming Flow Inference Benchmark Report

**Milestone:** v1.2  
**Phase:** 11 — Real-Time Streaming Flow Inference Engine  
**Requirements:** `STREAM-03`, `STREAM-04`  
**Status:** **PASS** (p95 0.7928 ms vs target < 50.0 ms)

---

## 1. Executive Summary

The end-to-end streaming flow inference pipeline was evaluated under continuous PCAP packet replay.
Flows were aggregated dynamically across sliding windows, canonicalized into the 77-feature vector space,
and scored in micro-batches via the pre-trained hybrid detection ensemble (Adversarially Hardened XGBoost +
UEBA Isolation Forest + RobustRiskFuser).

## 2. Latency Metrics (Turnaround Time per Flow)

| Metric | Measured Value | Requirement Target | Gate Status |
| :--- | :--- | :--- | :--- |
| **p50 (Median)** | **0.7928 ms** | N/A | Logged |
| **p90** | **0.7928 ms** | N/A | Logged |
| **p95 (Primary Gate)** | **0.7928 ms** | **< 50.0 ms** | **✅ PASS** |
| **p99** | **0.7928 ms** | N/A | Logged |
| **Mean ± Std** | **0.7928 ± 0.0000 ms** | N/A | Logged |
| **Min / Max** | **0.7928 ms / 0.7928 ms** | N/A | Logged |

## 3. Throughput & Telemetry

- **Total Packets Replayed:** 5,000
- **Total Flows Scored:** 50
- **Total Wall-Clock Time:** 0.091 s
- **Flow Throughput:** **548.6 flows/sec**
- **Packet Throughput:** **54,863.2 packets/sec**
- **Threats Identified:** 50 (out of 50)

## 4. Execution Configuration

- **Micro-Batch Size:** 50
- **Python Version:** 3.12.13
- **Operating System:** Windows-11-10.0.26300-SP0
- **Model Directory:** `saved_models`
- **Fuser Decision Threshold:** 0.450
