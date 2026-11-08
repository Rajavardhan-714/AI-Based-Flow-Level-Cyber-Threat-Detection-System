# Milestone v1.2 Requirements — Evasion Hardening & Production Pipeline

**Status:** COMPLETE — Milestone v1.2 Fully Achieved  
**Milestone:** v1.2  
**Core Value:** Accurate, low-latency, and explainable detection of rare network intrusion attack vectors through calibrated risk fusion, quality-gated synthetic data augmentation, domain-invariant unsupervised representation learning, and evasion-hardened streaming telemetry inference.

---

## Requirements

### Pillar 1: Adversarial Evasion Hardening (ADV-01)

- [x] **ADV-01**: Implement adversarial data generation simulating centroid-directed evasion perturbations ($\alpha \in [0.0, 0.5]$) and integrate adversarial training / robust feature regularization into the classifier pipeline.
- [x] **ADV-02**: Validate evasion robustness using `src/evaluation/evasion_test.py`: ensure fused model $F_1 \ge 0.85$ at perturbation intensity $\alpha = 0.2$ on test data.
- [x] **ADV-03**: Bound clean-data performance degradation: clean-data ($\alpha = 0.0$) test $F_1$ drop must not exceed $0.02$ compared to the unperturbed baseline ($F_1 \ge 0.9735$).
- [x] **ADV-04**: Maintain codebase integrity: do not modify `FeatureAligner` or v1.1 transfer learning code except where strictly required for adversarial hardening inference.

### Pillar 2: Real-Time Streaming Flow Inference (STREAM-01)

- [x] **STREAM-01**: Implement streaming flow reader supporting PCAP replay as the primary source with configurable packet replay rates and streaming buffer windows.
- [x] **STREAM-02**: Implement streaming flow log ingestion parser supporting Zeek (`conn.log`) and Suricata (`eve.json`) flow event formats.
- [x] **STREAM-03**: Implement end-to-end streaming inference pipeline feeding flow records into the pre-trained hybrid fusion detector without model retraining.
- [x] **STREAM-04**: Execute automated latency benchmark: measure and log $p_{95}$ per-flow inference latency strictly under $50\text{ ms}$ on PCAP replay streams.

### Pillar 3: Production Packaging & SIEM Integration (PKG-01)

- [x] **PKG-01**: Provide a production-grade `Dockerfile` and `docker-compose.yml` encapsulating the detection engine, runtime dependencies, and configuration.
- [x] **PKG-02**: Implement FastAPI service providing `GET /health` (system and model status), `POST /predict` (batch and single-flow scoring), and `WebSocket /stream` (live alert streaming).
- [x] **PKG-03**: Implement dual-format alert serializer emitting threat notifications formatted as both standard JSON and Common Event Format (CEF) strings conforming to SIEM ingestion specs.
- [x] **PKG-04**: Implement automated integration tests verifying `docker compose up`, endpoint responses, and CEF/JSON schema validity.

---

## Traceability

| Requirement | Phase | Plans | Status |
|---|:---:|:---:|:---:|
| **ADV-01** | Phase 10 | 10-01, 10-02 | Completed |
| **ADV-02** | Phase 10 | 10-02, 10-03 | Completed |
| **ADV-03** | Phase 10 | 10-03 | Completed |
| **ADV-04** | Phase 10 | 10-01, 10-03 | Completed |
| **STREAM-01** | Phase 11 | 11-01 | Completed |
| **STREAM-02** | Phase 11 | 11-01, 11-02 | Completed |
| **STREAM-03** | Phase 11 | 11-02, 11-03 | Completed |
| **STREAM-04** | Phase 11 | 11-03 | Completed |
| **PKG-01** | Phase 12 | 12-01 | Completed |
| **PKG-02** | Phase 12 | 12-02 | Completed |
| **PKG-03** | Phase 12 | 12-02, 12-03 | Completed |
| **PKG-04** | Phase 12 | 12-03 | Completed |

---

## Out of Scope (v1.2)

- Hardware FPGA/ASIC acceleration
- Deep packet inspection / payload extraction
- Managed cloud auto-scaling Kubernetes operator (local Docker / compose only)

