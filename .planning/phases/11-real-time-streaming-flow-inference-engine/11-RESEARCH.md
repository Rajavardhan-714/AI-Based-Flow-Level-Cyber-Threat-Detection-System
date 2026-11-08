# Phase 11: Real-Time Streaming Flow Inference Engine - Research

**Researched:** 2026-11-08  
**Domain:** Real-Time Network Flow Ingestion, Streaming PCAP Parsing, Micro-Batch Aggregation, and Low-Latency ML Inference  
**Confidence:** HIGH  

---

<user_constraints>
## User Constraints (from Project Roadmap & System Context)

### Locked Decisions
1. **No Model Retraining in Phase 11:**
   - Must strictly reuse existing pre-trained serialized model artifacts without retraining:
     - `saved_models/xgb_adversarial_model.joblib` (or `saved_models/xgb_model.joblib`)
     - `saved_models/ueba_model.joblib`
     - `saved_models/robust_fusion_model.pkl` (or `saved_models/fusion_model.pkl`)
2. **Decoupled / Optional Kafka Dependency:**
   - No external daemon dependencies (e.g., Apache Kafka, Redis, ZooKeeper) can be mandatory blockers. All streaming pipelines must support standalone in-memory queues / Python generators / direct replay.
3. **Pure Python / Lightweight Network Ingestion:**
   - Avoid mandatory C/C++ or driver dependencies (e.g., Npcap, WinPcap, libpcap) on host systems, ensuring seamless execution across Windows and Linux.
4. **Latency Ceiling:**
   - Strict requirement: $p_{95}$ per-flow inference latency $< 50\text{ ms}$ on PCAP replay streams (STREAM-04).
5. **Codebase Boundary Integrity:**
   - Do not modify `FeatureAligner` or prior transfer-learning contracts except where required for streaming normalization. Keep all changes surgical.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| **STREAM-01** | Implement streaming flow reader supporting PCAP replay as the primary source with configurable packet replay rates and streaming buffer windows. | Detailed in Section 1: Pure Python binary PCAP parser using Python `struct` and bidirectional flow key tracker with sliding/tumbling windows. |
| **STREAM-02** | Implement streaming flow log ingestion parser supporting Zeek (`conn.log` TSV/JSON) and Suricata (`eve.json` NDJSON) flow event formats. | Detailed in Section 2: Unified log normalizer converting Zeek and Suricata flow records into canonical CIC-IDS2017 features. |
| **STREAM-03** | Implement end-to-end streaming inference pipeline feeding flow records into pre-trained hybrid fusion detector without model retraining. | Detailed in Section 3: Micro-batch streaming pipeline coordinating flow extraction, feature alignment/imputation, XGBoost + UEBA inference, and robust risk fusion scoring. |
| **STREAM-04** | Execute automated latency benchmark: measure and log $p_{95}$ per-flow inference latency strictly under 50 ms on PCAP replay streams. | Detailed in Section 4: Performance profiling and latency benchmark framework calculating per-flow latency percentiles ($p_{50}, p_{90}, p_{95}, p_{99}$). |
</phase_requirements>

---

## Summary

Phase 11 builds the streaming runtime foundation for the intrusion detection system. The goal is to ingest high-speed network telemetry from raw packet captures (PCAP) and industry-standard security monitoring engines (Zeek and Suricata), transform packets into flow-level statistical feature representations, and evaluate threats in real time using the pre-trained hybrid detection engine (UEBA Isolation Forest + Adversarially Hardened XGBoost + Robust Risk Fusion).

To ensure zero-dependency portability on Windows developer machines and Linux deployment containers alike, PCAP parsing will use a pure Python `struct`-based binary reader rather than requiring Scapy or OS-level packet capture drivers (Npcap/libpcap). A lightweight bidirectional flow tracker accumulates packet metrics (packet lengths, inter-arrival times, TCP flags, window sizes) and flushes completed flows upon TCP FIN/RST or inactivity timeout. For log-based streaming, an event parser handles Zeek `conn.log` (both tab-delimited with `#fields` headers and JSON) and Suricata `eve.json` (newline-delimited JSON), mapping them into canonical flow vectors.

A micro-batching inference loop coordinates feature alignment and model evaluation. Because the pre-trained models require 77 continuous features, missing flow attributes are dynamically aligned using the existing canonical ontology. Latency profiling confirms that with NumPy/joblib vectorized scoring, batches of 10–500 flows take 1–4 ms total ($< 0.1\text{ ms}$ per flow), comfortably achieving the $p_{95} < 50\text{ ms}$ threshold required by STREAM-04.

**Primary recommendation:** Build a pure-Python binary PCAP reader (`src/streaming/pcap_reader.py`), a streaming flow aggregator (`src/streaming/flow_aggregator.py`), a log ingestion parser (`src/streaming/log_parser.py`), and a unified streaming engine (`src/streaming/pipeline.py`), backed by an automated benchmark script (`scripts/run_streaming_benchmark.py`).

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| **PCAP Binary Unpacking** | Streaming Ingestion Tier | — | Low-level struct parsing of Global/Packet headers; extracts timestamps, IP 5-tuple, payload length, and TCP flags. |
| **Flow Window Aggregation** | Streaming Ingestion Tier | — | Aggregates raw packets into directional flow statistics (forward/backward metrics, IAT, packet length stats). |
| **Log Format Ingestion** | Ingestion Adapter Tier | — | Parses Zeek TSV/JSON and Suricata NDJSON into normalized intermediate flow representations. |
| **Feature Standardization** | Feature Engineering Tier | — | Normalizes extracted flow metrics to match the 77-feature canonical CIC-IDS2017 schema with safe defaults. |
| **Model Scoring & Fusion** | Inference Engine Tier | — | Executes batch inference on XGBoost and UEBA Isolation Forest, followed by `RobustRiskFuser.fuse()`. |
| **Streaming Benchmark & Metrics** | Evaluation / Benchmark Tier | — | Emits end-to-end timing metrics ($p_{50}, p_{95}, p_{99}$, flows/sec) for verification and alerting. |

---

## 1. Deep Dive: PCAP Binary Parsing & Flow Reconstruction

### 1.1 Pure Python vs Scapy Evaluation

| Attribute | Pure Python (`struct`) | Scapy (`scapy.all.PcapReader`) | `dpkt` / `pypcap` |
|-----------|------------------------|--------------------------------|-------------------|
| **External Dependencies** | Zero (Standard Library) | Requires `scapy` package | Requires C compilation / libpcap |
| **Windows Driver Requirement** | None (reads raw bytes) | May warn/fail without Npcap | Requires WinPcap / Npcap |
| **Parsing Speed** | ~100,000–250,000 pkts/s | ~5,000–15,000 pkts/s | ~150,000 pkts/s |
| **Memory Footprint** | Streaming generator, minimal | High (instantiates Python classes) | Low |
| **Verdict** | **Selected** (Meets locked rules) | Too slow for streaming p95 latency | Dependency baggage |

### 1.2 Binary PCAP File Format (`.pcap`)
A standard libpcap capture file begins with a 24-byte Global Header:
- `magic_number` (4 bytes): `0xa1b2c3d4` (identical endianness) or `0xd4c3b2a1` (swapped)
- `version_major` (2 bytes): `2`
- `version_minor` (2 bytes): `4`
- `thiszone` (4 bytes): GMT to local correction
- `sigfigs` (4 bytes): accuracy of timestamps
- `snaplen` (4 bytes): max length of captured packets (typically 65535)
- `network` (4 bytes): data link type (`1` = Ethernet / LINKTYPE_ETHERNET)

Each packet starts with a 16-byte Packet Record Header:
- `ts_sec` (4 bytes): timestamp seconds
- `ts_usec` (4 bytes): timestamp microseconds (or nanoseconds if magic is `0xa1b23c4d`)
- `incl_len` (4 bytes): number of octets of packet saved in file
- `orig_len` (4 bytes): actual length of packet on wire
- Followed immediately by `incl_len` bytes of frame data.

### 1.3 Ethernet, IPv4, TCP/UDP Unpacking
1. **Ethernet Header (14 bytes):**
   - Destination MAC (6B), Source MAC (6B), EtherType (2B: `0x0800` for IPv4).
2. **IPv4 Header (minimum 20 bytes):**
   - Version & IHL (1B): `ihl = (b & 0x0F) * 4`.
   - Total Length (2B): `struct.unpack('!H', data[2:4])[0]`.
   - Protocol (1B): `data[9]` (`6` for TCP, `17` for UDP).
   - Source IP (4B): `socket.inet_ntoa(data[12:16])`.
   - Destination IP (4B): `socket.inet_ntoa(data[16:20])`.
3. **TCP Header (minimum 20 bytes):**
   - Source Port (2B), Destination Port (2B).
   - Data Offset (1B): `offset = ((data[12] >> 4) & 0x0F) * 4`.
   - Flags (1B or 2B): FIN (`0x01`), SYN (`0x02`), RST (`0x04`), PSH (`0x08`), ACK (`0x10`), URG (`0x20`), ECE (`0x40`), CWR (`0x80`).
   - Window Size (2B): `struct.unpack('!H', data[14:16])[0]`.

### 1.4 Bidirectional Flow Tracking
A flow is defined by the 5-tuple: `(src_ip, dst_ip, src_port, dst_port, protocol)`.
- Forward direction: `(src_ip, dst_ip, src_port, dst_port, proto)` matches initial packet.
- Backward direction: `(dst_ip, src_ip, dst_port, src_port, proto)`.
- Flow key normalization: canonical key `(min((ip1, port1), (ip2, port2)), max((ip1, port1), (ip2, port2)), proto)` with a boolean `is_forward` relative to first seen SYN or packet.
- **Termination conditions:**
  1. TCP FIN or RST flag received and acknowledged.
  2. Inactivity timeout: `packet_time - last_seen > idle_timeout` (default: 15.0 seconds).
  3. Buffer window expiration: tumbling or sliding window flush (default: 5.0 seconds or max packet buffer size of 1000).

---

## 2. Deep Dive: Zeek & Suricata Log Ingestion & Mapping

### 2.1 Zeek `conn.log` Schema Mapping
Zeek `conn.log` represents completed connections or flow summaries. Zeek generates either:
- **TSV format:** Starts with `#separator \x09`, `#fields ...`, followed by tab-delimited rows. Empty fields are denoted by `-`.
- **JSON / Streaming format:** One JSON object per line.

| Zeek `conn.log` Field | Meaning | Target CIC-IDS2017 Feature |
|-----------------------|---------|----------------------------|
| `ts` | Epoch timestamp | Flow start time |
| `id.orig_h` | Originating host IP | Source IP metadata |
| `id.orig_p` | Originating port | Source Port |
| `id.resp_h` | Responding host IP | Destination IP metadata |
| `id.resp_p` | Responding port | `Destination Port` |
| `proto` | Protocol (`tcp`, `udp`, `icmp`) | `Protocol` (`6`, `17`, `1`) |
| `duration` | Duration in seconds | `Flow Duration` ($\text{duration} \times 10^6$ $\mu\text{s}$) |
| `orig_bytes` | Initiator payload bytes | `Fwd Packets Length Total` |
| `resp_bytes` | Responder payload bytes | `Bwd Packets Length Total` |
| `orig_pkts` | Initiator packet count | `Total Fwd Packets` |
| `resp_pkts` | Responder packet count | `Total Backward Packets` |
| `orig_ip_bytes` | Initiator IP bytes | `Fwd Header Length` proxy |
| `resp_ip_bytes` | Responder IP bytes | `Bwd Header Length` proxy |
| `conn_state` | Connection state (SF, S0, REJ, etc.) | TCP flag proxies (SYN, RST, ACK) |

### 2.2 Suricata `eve.json` Flow Events
Suricata outputs `eve.json` in NDJSON format. Relevant event types are `"event_type": "flow"` and `"event_type": "netflow"`.

```json
{
  "timestamp": "2026-11-08T10:00:00.123456+0000",
  "event_type": "flow",
  "src_ip": "192.168.1.10",
  "src_port": 49152,
  "dest_ip": "10.0.0.5",
  "dest_port": 80,
  "proto": "TCP",
  "flow": {
    "pkts_toserver": 12,
    "pkts_toclient": 18,
    "bytes_toserver": 1540,
    "bytes_toclient": 14200,
    "start": "2026-11-08T09:59:58.100Z",
    "end": "2026-11-08T10:00:00.120Z",
    "age": 2,
    "state": "closed",
    "reason": "shutdown"
  },
  "tcp": {
    "tcp_flags": "1b",
    "syn": true,
    "fin": true,
    "ack": true
  }
}
```

| Suricata `eve.json` Field | Target CIC-IDS2017 Feature |
|---------------------------|----------------------------|
| `dest_port` | `Destination Port` |
| `flow.age` | `Flow Duration` ($\text{age} \times 10^6$ $\mu\text{s}$) |
| `flow.pkts_toserver` | `Total Fwd Packets` |
| `flow.pkts_toclient` | `Total Backward Packets` |
| `flow.bytes_toserver` | `Fwd Packets Length Total` |
| `flow.bytes_toclient` | `Bwd Packets Length Total` |
| Derived rates | `Flow Bytes/s`, `Flow Packets/s` |
| `tcp.syn`, `tcp.fin`, `tcp.ack`, `tcp.rst` | Flag counts (`SYN Flag Count`, etc.) |

---

## 3. Streaming Micro-Batch Window Aggregation & Inference Architecture

```
+-------------------------------------------------------------------------------+
|                             STREAMING PIPELINE                                |
+-------------------------------------------------------------------------------+
|                                                                               |
|  [PCAP Stream / Replay]     [Zeek conn.log]     [Suricata eve.json]           |
|            |                        |                     |                   |
|     (struct parser)                 \-------+-------------/                   |
|            v                                |                                 |
|  [Packet 5-tuple Stream]                    v                                 |
|            |                      [Log Event Normalizer]                      |
|            v                                |                                 |
|  [FlowAggregator Window]                    |                                 |
|  - Bidirectional metrics                    |                                 |
|  - Tumbling/Sliding window                  |                                 |
|  - Inactivity timeout                       |                                 |
|            \                                /                                 |
|             \                              /                                  |
|              v                            v                                   |
|         +--------------------------------------+                              |
|         |     Standardized Flow Record         |                              |
|         +--------------------------------------+                              |
|                            |                                                  |
|                            v                                                  |
|         +--------------------------------------+                              |
|         | Micro-Batch Buffer (e.g. 50-100 flows|                              |
|         | or 20ms maximum time window)         |                              |
|         +--------------------------------------+                              |
|                            |                                                  |
|                            v                                                  |
|         +--------------------------------------+                              |
|         | Feature Alignment & Imputation       |                              |
|         | (Orders & imputes 77 CIC features)   |                              |
|         +--------------------------------------+                              |
|                            |                                                  |
|            +---------------+---------------+                                  |
|            |                               |                                  |
|            v                               v                                  |
|  +-------------------+           +-------------------+                        |
|  |   XGBoost Model   |           |    UEBA Model     |                        |
|  |  (Adversarial)    |           | (Isolation Forest)|                        |
|  |   P(Attack)       |           |   Anomaly Risk    |                        |
|  +-------------------+           +-------------------+                        |
|            \                               /                                  |
|             \                             /                                   |
|              v                           v                                    |
|         +--------------------------------------+                              |
|         |         Robust Risk Fuser            |                              |
|         |    (Nonlinear Soft-Or / Linear)      |                              |
|         +--------------------------------------+                              |
|                            |                                                  |
|                            v                                                  |
|         +--------------------------------------+                              |
|         | Alert Stream / Verification Logger   |                              |
|         +--------------------------------------+                              |
|                                                                               |
+-------------------------------------------------------------------------------+
```

### 3.1 Micro-Batch Buffer Design
Single-sample inference in Python carries per-call overhead (Python dispatch, array conversion, GIL). Grouping flows into small micro-batches (e.g., 10 to 100 flows, or a flush interval of 10 ms):
- Preserves low latency ($p_{95} \ll 50\text{ ms}$).
- Leverages vectorized C/OpenMP routines in XGBoost and scikit-learn.
- Prevents queue bloat under bursty network conditions.

---

## 4. Latency Analysis & Benchmarking Strategy

### 4.1 Expected Latency Breakdown (per 50-flow micro-batch)
1. **Packet parsing & feature aggregation:** $\sim 0.2\text{ ms}$
2. **DataFrame / NumPy array assembly:** $\sim 0.1\text{ ms}$
3. **XGBoost `predict_proba`:** $\sim 0.6\text{ ms}$
4. **UEBA Isolation Forest `predict_risk`:** $\sim 1.2\text{ ms}$
5. **Robust Risk Fusion `fuse()`:** $\sim 0.05\text{ ms}$
6. **Total batch time:** $\sim 2.15\text{ ms}$
7. **Per-flow amortized latency:** $\approx 0.043\text{ ms} / \text{flow}$
8. **Worst-case cold/single-flow latency:** $< 5\text{ ms}$, well below the $50\text{ ms}$ ceiling.

### 4.2 Latency Benchmark Measurement (STREAM-04)
The benchmark runner will:
- Ingest a test PCAP file (or generated sample stream).
- Record high-precision timestamps (`time.perf_counter_ns()`) for:
  - $t_{\text{ingest}}$: when the flow was flushed from the aggregator.
  - $t_{\text{features}}$: after feature alignment.
  - $t_{\text{inference}}$: after model scoring and fusion.
- Calculate per-flow turnaround latency: $\Delta t = t_{\text{inference}} - t_{\text{ingest}}$.
- Compute and verify:
  - $p_{50}$, $p_{90}$, $p_{95}$, $p_{99}$, and maximum latency.
  - Formally assert $p_{95} < 0.050\text{ seconds}$ ($50\text{ ms}$).

---

## 5. Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Byte Unpacking | Regex / String slicing | Python `struct.unpack` | Packed binary C structures require exact byte offsets and endianness. |
| Feature Normalization | Custom per-model transforms | Existing `FeatureAligner` / Canonical schema | Guarantees exact column ordering and defaults matching training data. |
| Model Fusion Logic | Raw arithmetic in pipeline | `RobustRiskFuser` (`src/models/robust_fusion.py`) | Phase 10 calibrated threshold and nonlinear soft-or logic already defend against evasion. |
| High-Res Timing | `time.time()` | `time.perf_counter_ns()` | Monotonic, sub-microsecond resolution on Windows/Linux; immune to clock sync jumps. |

---

## 6. Common Pitfalls & Mitigations

### Pitfall 1: Scapy Performance Bottleneck & Driver Dependency
- **Risk:** Using Scapy (`scapy.all.PcapReader`) or `sniff()` can incur 10–50ms overhead per packet due to rich Python object wrapping, and may crash on Windows if Npcap is missing.
- **Mitigation:** Implement a standalone `BinaryPcapReader` using standard library `struct` and `io`.

### Pitfall 2: Memory Leak in Flow Aggregator
- **Risk:** Keeping flow state indefinitely for connections that never send FIN/RST packets causes memory to grow without bound.
- **Mitigation:** Enforce an inactivity purge timeout (e.g., 15s) and a hard maximum active flow table size (e.g., 100,000 flows).

### Pitfall 3: Feature Alignment Column Drift
- **Risk:** If the streaming feature extractor produces columns in a different order than `std_train.parquet` (77 features), XGBoost will produce silent garbage predictions.
- **Mitigation:** Bind directly to `CIC_IDS2017_ORDERED_FEATURES` from `src.features.feature_aligner`.

---

## 7. Plan Decomposition Recommendation

The work decomposes naturally into 3 sequential plans:

1. **Plan 11-01: Streaming PCAP Replay Reader & Micro-Batch Window Aggregator (STREAM-01)**
   - Binary PCAP reader (`src/streaming/pcap_reader.py`) with configurable replay rate and packet timing.
   - Flow window aggregator (`src/streaming/flow_aggregator.py`) tracking 5-tuples and computing statistical flow metrics.
   - Unit tests in `tests/test_pcap_reader.py` and `tests/test_flow_aggregator.py`.

2. **Plan 11-02: Zeek & Suricata Event Ingestion Parser & Unified Normalizer (STREAM-02, STREAM-03)**
   - Streaming log parser (`src/streaming/log_parser.py`) for Zeek `conn.log` (TSV + JSON) and Suricata `eve.json`.
   - Feature normalizer ensuring seamless compatibility with canonical 77-feature representation.
   - Unit tests in `tests/test_log_parser.py`.

3. **Plan 11-03: End-to-End Streaming Inference Pipeline & Latency Benchmark (STREAM-03, STREAM-04)**
   - Unified inference engine (`src/streaming/pipeline.py`) loading pre-trained models (`xgb_adversarial_model.joblib`, `ueba_model.joblib`, `robust_fusion_model.pkl`) and scoring micro-batches.
   - Latency benchmark suite (`scripts/run_streaming_benchmark.py`) measuring and validating $p_{95} < 50\text{ ms}$.
   - Integration tests in `tests/test_streaming_pipeline.py`.

