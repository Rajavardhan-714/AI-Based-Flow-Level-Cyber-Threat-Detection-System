"""
Deterministic fixture generator for frontend/src/dev/fixtures/sample_flows.json.

Stdlib-only (json, random, hashlib, time, sys, os, pathlib).
No third-party imports; no src.* imports.

Produces 20 FlowInputRecord-shaped JSON objects:
  - 15 benign  (protocol 6/TCP or 17/UDP, low feature values)
  -  5 adversarial (high feature values mimicking flood/scan patterns)

All IPs are from TEST-NET-2 (198.51.100.0/24) per RFC 5737.
Base timestamp: 1700000000.0 (epoch-fixed for determinism).
Seed: 42 (change triggers check:fixture failure by design).

Output path defaults to frontend/src/dev/fixtures/sample_flows.json
(relative to the repository root, not to this script's location).
Pass a different path as the first CLI argument to override.

Usage:
    python scripts/generate_sample_flows.py
    python scripts/generate_sample_flows.py path/to/output.json
"""

import hashlib
import json
import os
import pathlib
import random
import sys

# ---------------------------------------------------------------------------
# Canonical 77 CIC-IDS2017 feature names (from src/features/feature_aligner.py)
# ---------------------------------------------------------------------------
CIC_IDS2017_ORDERED_FEATURES: list[str] = [
    "Destination Port",
    "Flow Duration",
    "Total Fwd Packets",
    "Total Backward Packets",
    "Fwd Packets Length Total",
    "Bwd Packets Length Total",
    "Fwd Packet Length Max",
    "Fwd Packet Length Min",
    "Fwd Packet Length Mean",
    "Fwd Packet Length Std",
    "Bwd Packet Length Max",
    "Bwd Packet Length Min",
    "Bwd Packet Length Mean",
    "Bwd Packet Length Std",
    "Flow Bytes/s",
    "Flow Packets/s",
    "Flow IAT Mean",
    "Flow IAT Std",
    "Flow IAT Max",
    "Flow IAT Min",
    "Fwd IAT Total",
    "Fwd IAT Mean",
    "Fwd IAT Std",
    "Fwd IAT Max",
    "Fwd IAT Min",
    "Bwd IAT Total",
    "Bwd IAT Mean",
    "Bwd IAT Std",
    "Bwd IAT Max",
    "Bwd IAT Min",
    "Fwd PSH Flags",
    "Bwd PSH Flags",
    "Fwd URG Flags",
    "Bwd URG Flags",
    "Fwd Header Length",
    "Bwd Header Length",
    "Fwd Packets/s",
    "Bwd Packets/s",
    "Min Packet Length",
    "Max Packet Length",
    "Packet Length Mean",
    "Packet Length Std",
    "Packet Length Variance",
    "FIN Flag Count",
    "SYN Flag Count",
    "RST Flag Count",
    "PSH Flag Count",
    "ACK Flag Count",
    "URG Flag Count",
    "CWE Flag Count",
    "ECE Flag Count",
    "Down/Up Ratio",
    "Average Packet Size",
    "Avg Fwd Segment Size",
    "Avg Bwd Segment Size",
    "Fwd Avg Bytes/Bulk",
    "Fwd Avg Packets/Bulk",
    "Fwd Avg Bulk Rate",
    "Bwd Avg Bytes/Bulk",
    "Bwd Avg Packets/Bulk",
    "Bwd Avg Bulk Rate",
    "Subflow Fwd Packets",
    "Subflow Fwd Bytes",
    "Subflow Bwd Packets",
    "Subflow Bwd Bytes",
    "Init_Win_bytes_forward",
    "Init_Win_bytes_backward",
    "act_data_pkt_fwd",
    "min_seg_size_forward",
    "Active Mean",
    "Active Std",
    "Active Max",
    "Active Min",
    "Idle Mean",
    "Idle Std",
    "Idle Max",
    "Idle Min",
]

assert len(CIC_IDS2017_ORDERED_FEATURES) == 77, (
    f"Feature count mismatch: expected 77, got {len(CIC_IDS2017_ORDERED_FEATURES)}"
)

# ---------------------------------------------------------------------------
# Deterministic RNG — seed 42 is authoritative; changing it fails check:fixture
# ---------------------------------------------------------------------------
_rng = random.Random(42)

BASE_TIMESTAMP = 1700000000.0  # 2023-11-14T22:13:20Z — fixed epoch anchor
TEST_NET_PREFIX = "198.51.100."  # RFC 5737 TEST-NET-2


def _test_net_ip(last_octet: int) -> str:
    assert 0 <= last_octet <= 255
    return f"{TEST_NET_PREFIX}{last_octet}"


def _benign_features() -> dict[str, float]:
    """Low-activity feature values typical of normal background traffic."""
    return {
        name: round(_rng.uniform(0.0, 50.0), 6)
        for name in CIC_IDS2017_ORDERED_FEATURES
    }


def _adversarial_features() -> dict[str, float]:
    """High-activity feature values mimicking flood / horizontal scan patterns."""
    return {
        name: round(_rng.uniform(500.0, 5000.0), 6)
        for name in CIC_IDS2017_ORDERED_FEATURES
    }


def _make_flow(
    index: int,
    *,
    src_last: int,
    dst_last: int,
    protocol: int,
    is_adversarial: bool,
) -> dict:
    """Build one FlowInputRecord-shaped dict (matches src/service/schemas.py)."""
    # Deterministic flow_id from index so the fixture is byte-identical on re-run.
    flow_id_seed = f"sample-flow-{index:04d}-seed42"
    flow_id = hashlib.sha256(flow_id_seed.encode()).hexdigest()[:32]

    features = _adversarial_features() if is_adversarial else _benign_features()

    return {
        "flow_id": flow_id,
        "src_ip": _test_net_ip(src_last),
        "dst_ip": _test_net_ip(dst_last),
        "src_port": _rng.randint(1024, 65535),
        "dst_port": 443 if protocol == 6 else 53,
        "protocol": protocol,
        "timestamp": round(BASE_TIMESTAMP + index * 2.5, 3),
        "duration": round(_rng.uniform(0.001, 2.0), 6),
        "features": features,
    }


def generate_flows() -> list[dict]:
    """Generate the full 20-flow fixture list deterministically."""
    flows: list[dict] = []

    # 15 benign flows — TCP (protocol 6) and UDP (protocol 17) mix
    for i in range(15):
        protocol = 6 if i % 3 != 2 else 17  # 10 TCP, 5 UDP
        flows.append(
            _make_flow(
                i,
                src_last=10 + i,
                dst_last=200,
                protocol=protocol,
                is_adversarial=False,
            )
        )

    # 5 adversarial flows — all TCP, single attacker source
    for i in range(5):
        flows.append(
            _make_flow(
                15 + i,
                src_last=99,
                dst_last=200 + i,
                protocol=6,
                is_adversarial=True,
            )
        )

    return flows


def _validate_flows(flows: list[dict]) -> None:
    """Minimal structural validation — catches field name or count regressions."""
    assert len(flows) == 20, f"Expected 20 flows, got {len(flows)}"
    required_top = {"flow_id", "src_ip", "dst_ip", "src_port", "dst_port",
                    "protocol", "timestamp", "duration", "features"}
    for idx, flow in enumerate(flows):
        missing = required_top - set(flow.keys())
        assert not missing, f"Flow {idx} missing fields: {missing}"
        feature_keys = set(flow["features"].keys())
        assert feature_keys == set(CIC_IDS2017_ORDERED_FEATURES), (
            f"Flow {idx}: feature key mismatch\n"
            f"  extra:   {feature_keys - set(CIC_IDS2017_ORDERED_FEATURES)}\n"
            f"  missing: {set(CIC_IDS2017_ORDERED_FEATURES) - feature_keys}"
        )
        for k, v in flow["features"].items():
            assert isinstance(v, float), (
                f"Flow {idx} feature '{k}' is not float: {type(v)}"
            )
        assert isinstance(flow["src_ip"], str) and flow["src_ip"].startswith(TEST_NET_PREFIX), (
            f"Flow {idx} src_ip not in TEST-NET-2: {flow['src_ip']}"
        )
        assert isinstance(flow["dst_ip"], str) and flow["dst_ip"].startswith(TEST_NET_PREFIX), (
            f"Flow {idx} dst_ip not in TEST-NET-2: {flow['dst_ip']}"
        )


def main() -> None:
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    if len(sys.argv) > 1:
        output_path = pathlib.Path(sys.argv[1])
    else:
        output_path = repo_root / "frontend" / "src" / "dev" / "fixtures" / "sample_flows.json"

    flows = generate_flows()
    _validate_flows(flows)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="\n", encoding="utf-8") as fh:
        json.dump(flows, fh, indent=2)
        fh.write("\n")  # trailing newline

    print(f"[generate_sample_flows] Wrote {len(flows)} flows to {output_path}")


if __name__ == "__main__":
    main()

