"""
Synthetic mock dataset generators for zero-network testing and CI execution.

Generates schema-compliant miniature DataFrames matching raw dataset column lists,
data types, and attack label distributions for:
- UNSW-NB15
- CSE-CIC-IDS2018
- NSL-KDD
- CIC-IoT-2023 (CICIOT2023)
"""

from pathlib import Path
import numpy as np
import pandas as pd


def generate_mock_unsw_nb15(n_rows: int = 100, seed: int = 42) -> pd.DataFrame:
    """
    Generate synthetic mock UNSW-NB15 dataset DataFrame.

    Produces all 36 columns matching the UNSW-NB15 parquet schema with realistic
    ranges, appropriate dtypes, and representation of both Normal and attack categories.

    Args:
        n_rows: Number of rows to generate (default 100).
        seed: Random seed for deterministic generation.

    Returns:
        pd.DataFrame: Schema-compliant UNSW-NB15 synthetic DataFrame.
    """
    rng = np.random.default_rng(seed)

    attack_categories = [
        "Normal",
        "Generic",
        "Exploits",
        "Fuzzers",
        "DoS",
        "Reconnaissance",
        "Analysis",
        "Backdoor",
        "Shellcode",
        "Worms",
    ]
    # Ensure all categories appear if n_rows >= 10
    if n_rows >= len(attack_categories):
        cats_base = list(attack_categories)
        cats_extra = list(rng.choice(attack_categories, size=n_rows - len(attack_categories)))
        attack_cats = np.array(cats_base + cats_extra)
        rng.shuffle(attack_cats)
    else:
        attack_cats = rng.choice(attack_categories, size=n_rows)

    labels = np.array([0 if cat == "Normal" else 1 for cat in attack_cats], dtype=np.int8)

    protocols = ["tcp", "udp", "icmp", "arp", "ospf"]
    services = ["-", "http", "ftp", "smtp", "dns", "ssh", "ssl"]
    states = ["FIN", "INT", "CON", "REQ", "RST"]

    data = {
        "dur": rng.uniform(0.00001, 10.0, size=n_rows).astype(np.float32),
        "proto": rng.choice(protocols, size=n_rows),
        "service": rng.choice(services, size=n_rows),
        "state": rng.choice(states, size=n_rows),
        "spkts": rng.integers(1, 1000, size=n_rows, dtype=np.int32),
        "dpkts": rng.integers(0, 1000, size=n_rows, dtype=np.int32),
        "sbytes": rng.integers(40, 500000, size=n_rows, dtype=np.int32),
        "dbytes": rng.integers(0, 500000, size=n_rows, dtype=np.int32),
        "rate": rng.uniform(0.1, 50000.0, size=n_rows).astype(np.float32),
        "sload": rng.uniform(10.0, 1e8, size=n_rows).astype(np.float32),
        "dload": rng.uniform(0.0, 1e8, size=n_rows).astype(np.float32),
        "sloss": rng.integers(0, 50, size=n_rows, dtype=np.int32),
        "dloss": rng.integers(0, 50, size=n_rows, dtype=np.int32),
        "sinpkt": rng.uniform(0.0, 1000.0, size=n_rows).astype(np.float32),
        "dinpkt": rng.uniform(0.0, 1000.0, size=n_rows).astype(np.float32),
        "sjit": rng.uniform(0.0, 500.0, size=n_rows).astype(np.float32),
        "djit": rng.uniform(0.0, 500.0, size=n_rows).astype(np.float32),
        "swin": rng.choice([0, 255], size=n_rows).astype(np.int32),
        "stcpb": rng.integers(0, 4294967295, size=n_rows, dtype=np.int64),
        "dtcpb": rng.integers(0, 4294967295, size=n_rows, dtype=np.int64),
        "dwin": rng.choice([0, 255], size=n_rows).astype(np.int32),
        "tcprtt": rng.uniform(0.0, 5.0, size=n_rows).astype(np.float32),
        "synack": rng.uniform(0.0, 2.5, size=n_rows).astype(np.float32),
        "ackdat": rng.uniform(0.0, 2.5, size=n_rows).astype(np.float32),
        "smean": rng.integers(40, 1500, size=n_rows, dtype=np.int32),
        "dmean": rng.integers(0, 1500, size=n_rows, dtype=np.int32),
        "trans_depth": rng.integers(0, 10, size=n_rows, dtype=np.int32),
        "response_body_len": rng.integers(0, 50000, size=n_rows, dtype=np.int32),
        "ct_src_dport_ltm": rng.integers(1, 50, size=n_rows, dtype=np.int32),
        "ct_dst_sport_ltm": rng.integers(1, 50, size=n_rows, dtype=np.int32),
        "is_ftp_login": rng.choice([0, 1], size=n_rows).astype(np.int32),
        "ct_ftp_cmd": rng.integers(0, 5, size=n_rows, dtype=np.int32),
        "ct_flw_http_mthd": rng.integers(0, 5, size=n_rows, dtype=np.int32),
        "is_sm_ips_ports": rng.choice([0, 1], size=n_rows).astype(np.int32),
        "attack_cat": attack_cats,
        "label": labels,
    }

    df = pd.DataFrame(data)
    df["proto"] = df["proto"].astype("category")
    df["service"] = df["service"].astype("category")
    df["state"] = df["state"].astype("category")
    df["attack_cat"] = df["attack_cat"].astype("category")
    return df
