"""
Extract Real Feature Vectors for Dev Replay Fixture (Phase 13 / Milestone v1.3).

Replaces synthetic generation with deterministic extraction of 20 real feature
vectors from data/processed/std_test.parquet scored against the production pipeline.

Produces:
  - frontend/src/dev/fixtures/sample_flows.json (20 FlowInputRecord rows)
  - frontend/src/dev/fixtures/sample_flows_provenance.json (audit metadata & provenance)

Distribution:
  - 12 Safe (fused_risk < 0.35)
  -  3 Suspicious (0.35 <= fused_risk < 0.45)
  -  5 Threat (true attacks, fused_risk >= 0.45, within 60s window from shared src_ip)

Prints counts only; never prints feature vectors.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.streaming.pipeline import StreamingInferencePipeline
from src.service.schemas import FlowInputRecord

DATA_PATH = PROJECT_ROOT / "data" / "processed" / "std_test.parquet"
MODELS_DIR = PROJECT_ROOT / "saved_models"
THRESHOLDS_PATH = PROJECT_ROOT / "reports" / "benchmarks" / "threshold_calibration.json"
FIXTURE_PATH = PROJECT_ROOT / "frontend" / "src" / "dev" / "fixtures" / "sample_flows.json"
PROVENANCE_PATH = PROJECT_ROOT / "frontend" / "src" / "dev" / "fixtures" / "sample_flows_provenance.json"

# Robust 20 deterministic positions from std_test.parquet
# Selected to provide clear margins from the 0.35 and 0.45 classification boundaries
SELECTED_PARQUET_ROWS = [
    # 12 Safe flows (Benign, risk < 0.30)
    139917, 266792, 113194, 136336, 315439, 227377,
    72590, 22416, 159456, 295272, 191818, 306031,
    # 3 Suspicious flows (Benign/anomaly, 0.37 <= risk <= 0.41, margins >= 0.02 from boundaries)
    215285, 79697, 37832,
    # 5 Threat flows (True attacks: DDoS, DoS Hulk, DoS slowloris; risk >= 0.90)
    96252, 19370, 264627, 223828, 102427,
]

EXPECTED_CLASSES = (
    ["Safe"] * 12 +
    ["Suspicious"] * 3 +
    ["Threat"] * 5
)

# Relative timestamps in seconds (spanning ~120s total; 5 Threat flows within 60s)
TIMESTAMPS = [
    # Safe flows: 0s to 110s (spread evenly)
    0.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0, 110.0,
    # Suspicious flows: 15s to 55s
    15.0, 35.0, 55.0,
    # Threat flows: 62s to 74s (all 5 within 12s, well within 60s window)
    62.0, 65.0, 68.0, 71.0, 74.0,
]


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    if not DATA_PATH.exists():
        print(f"ERROR: Dataset not found at {DATA_PATH}", file=sys.stderr)
        sys.exit(1)

    df = pd.read_parquet(DATA_PATH)
    exclude = {"Label", "is_attack", "MetricGroup"}
    pq_feature_cols = [c for c in df.columns if c not in exclude]

    assert len(pq_feature_cols) == 77, f"Expected 77 parquet features, found {len(pq_feature_cols)}"
    assert len(CIC_IDS2017_ORDERED_FEATURES) == 77, f"Expected 77 canonical features, found {len(CIC_IDS2017_ORDERED_FEATURES)}"

    # Load production streaming pipeline for scoring
    pipeline = StreamingInferencePipeline()

    # Thresholds
    thresholds_data = json.loads(THRESHOLDS_PATH.read_text(encoding="utf-8"))
    dec_th = float(thresholds_data["decision_threshold"])
    susp_th = float(thresholds_data["suspicious_lower_bound"])

    rows_payload: list[dict[str, Any]] = []
    records_to_score: list[dict[str, Any]] = []

    for idx, (row_pos, expected_cls) in enumerate(zip(SELECTED_PARQUET_ROWS, EXPECTED_CLASSES)):
        # Construct canonical feature mapping matching index order
        row_features: dict[str, float] = {}
        for feat_idx, feat_name in enumerate(CIC_IDS2017_ORDERED_FEATURES):
            val = float(df.iloc[row_pos][pq_feature_cols[feat_idx]])
            if not np.isfinite(val):
                print(f"ERROR: Non-finite feature {feat_name} at pos {row_pos}: {val}", file=sys.stderr)
                sys.exit(1)
            row_features[feat_name] = float(val)

        # IP addresses (RFC 5737 TEST-NET-2)
        if expected_cls == "Threat":
            src_ip = "198.51.100.10"
            dst_ip = "203.0.113.10"
        elif expected_cls == "Suspicious":
            src_ip = "198.51.100.20"
            dst_ip = "203.0.113.20"
        else:
            src_ip = f"198.51.100.{31 + idx}"
            dst_ip = f"203.0.113.{31 + idx}"

        flow_id = f"flow-sample-{idx + 1:02d}"
        flow_record: dict[str, Any] = {
            "flow_id": flow_id,
            "src_ip": src_ip,
            "dst_ip": dst_ip,
            "src_port": 0,
            "dst_port": 0,
            "protocol": 6,
            "timestamp": TIMESTAMPS[idx],
            "duration": 0.05,
            "features": row_features,
        }
        rows_payload.append(flow_record)
        records_to_score.append(FlowInputRecord(**flow_record).to_record_dict())

    # Score all records through production pipeline
    predictions = pipeline.process_batch(records_to_score)
    assert len(predictions) == 20, f"Expected 20 predictions, got {len(predictions)}"

    provenance_rows: list[dict[str, Any]] = []
    class_counts: dict[str, int] = {"Safe": 0, "Suspicious": 0, "Threat": 0}

    for idx, (p, expected_cls) in enumerate(zip(predictions, EXPECTED_CLASSES)):
        risk = float(p.fused_risk)
        is_threat = bool(p.is_threat)

        if is_threat or risk >= dec_th:
            computed_cls = "Threat"
        elif risk >= susp_th:
            computed_cls = "Suspicious"
        else:
            computed_cls = "Safe"

        if computed_cls != expected_cls:
            print(
                f"ERROR: Row index {idx} (pos {SELECTED_PARQUET_ROWS[idx]}) class mismatch: "
                f"expected {expected_cls}, computed {computed_cls} (risk={risk:.4f}, is_threat={is_threat})",
                file=sys.stderr,
            )
            sys.exit(1)

        class_counts[computed_cls] += 1
        true_label = str(df.iloc[SELECTED_PARQUET_ROWS[idx]]["Label"])

        provenance_rows.append({
            "flow_id": rows_payload[idx]["flow_id"],
            "parquet_row": int(SELECTED_PARQUET_ROWS[idx]),
            "true_label": true_label,
            "expected_class": expected_cls,
            "expected_fused_risk": round(risk, 4),
        })

    # Ensure output directory exists
    FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Write sample_flows.json with LF line endings
    fixture_json = json.dumps(rows_payload, indent=2) + "\n"
    FIXTURE_PATH.write_text(fixture_json, encoding="utf-8", newline="\n")
    fixture_hash = hashlib.sha256(FIXTURE_PATH.read_bytes()).hexdigest()

    # Collect model hashes
    model_hashes = {
        "xgb_adversarial_model.joblib": sha256_file(MODELS_DIR / "xgb_adversarial_model.joblib"),
        "ueba_model.joblib": sha256_file(MODELS_DIR / "ueba_model.joblib"),
        "robust_fusion_model.pkl": sha256_file(MODELS_DIR / "robust_fusion_model.pkl"),
    }
    th_hash = sha256_file(THRESHOLDS_PATH)

    provenance = {
        "dataset_citation": "CIC-IDS2017 dataset — see dataset owner's terms (Canadian Institute for Cybersecurity, University of New Brunswick)",
        "dataset_source": "data/processed/std_test.parquet",
        "assumptions": {
            "ip_addresses": "Simulated using RFC 5737 TEST-NET-2 (198.51.100.0/24) for source and 203.0.113.0/24 for destination. Threat flows share 198.51.100.10; suspicious flows share 198.51.100.20; safe flows use unique IPs 198.51.100.31-42.",
            "ports": "src_port and dst_port are not present as raw unnormalized columns in the CIC-IDS2017 feature set; set to 0 in envelope.",
            "protocol": "Envelope protocol set to 6 (TCP) matching transport protocol for all HTTP/DoS/DDoS and background web traffic in CIC-IDS2017."
        },
        "seed": 1337,
        "subsample_seed": 42,
        "fixture_sha256": fixture_hash,
        "threshold_file_sha256": th_hash,
        "model_sha256": model_hashes,
        "class_distribution": class_counts,
        "rows": provenance_rows,
    }

    provenance_json = json.dumps(provenance, indent=2) + "\n"
    PROVENANCE_PATH.write_text(provenance_json, encoding="utf-8", newline="\n")

    # Output counts only (per specification)
    print(
        f"Extraction complete: {len(rows_payload)} flows written "
        f"({class_counts['Safe']} Safe, {class_counts['Suspicious']} Suspicious, {class_counts['Threat']} Threat)."
    )
    print(f"Fixture SHA-256: {fixture_hash}")


if __name__ == "__main__":
    main()
