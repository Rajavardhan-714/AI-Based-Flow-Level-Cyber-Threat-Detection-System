# Phase 11 Context: Real-Time Streaming Flow Inference Engine

## Phase Goals
Build a streaming telemetry ingestion and real-time inference pipeline capable of:
1. Replaying raw PCAP captures at configurable rates and buffering packets into flow-level feature records.
2. Ingesting and parsing industry-standard flow event logs from Zeek (`conn.log` TSV/JSON) and Suricata (`eve.json` NDJSON).
3. Feeding streaming flow records into the pre-trained hybrid detector (`saved_models/xgb_adversarial_model.joblib`, `saved_models/ueba_model.joblib`, `saved_models/robust_fusion_model.pkl`) with **zero model retraining**.
4. Demonstrating reproducible per-flow inference performance with $p_{95}$ latency strictly $< 50\text{ ms}$ via an automated benchmark runner.

## Requirements Scope
- **STREAM-01**: Streaming PCAP reader with packet replay rate throttling and flow sliding-window buffering.
- **STREAM-02**: Streaming flow log ingestion parser for Zeek (`conn.log`) and Suricata (`eve.json`).
- **STREAM-03**: End-to-end streaming inference pipeline (feature mapping -> UEBA + XGBoost -> RobustRiskFuser).
- **STREAM-04**: Automated latency benchmark script logging $p_{95} < 50\text{ ms}$ per flow.

## Architectural Constraints & Locked Decisions
1. **Model Reuse**: Strictly reuse pre-trained models from Phase 10 (`xgb_adversarial_model.joblib`, `ueba_model.joblib`, `robust_fusion_model.pkl`). Do NOT retrain models.
2. **Kafka Handling**: Kafka is strictly optional / decoupled. Default execution runs direct Python streaming generators / queues with zero blocking dependencies on external brokers or network daemons.
3. **Flow Extraction**: Use lightweight Python packet parsing (e.g. `scapy` or pure Python packet reader / flow aggregator) to extract the key 5-tuple + bidirectional flow duration and packet count features, aligned with the 5-column contract or standard feature set.
4. **Latency Budget**: $p_{95}$ per-flow inference latency must be $< 50\text{ ms}$ on standard CPU hardware. Micro-batch windowing should be optimized for low overhead.

