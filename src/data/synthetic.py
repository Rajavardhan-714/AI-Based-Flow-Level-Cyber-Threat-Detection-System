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
import yaml

SCHEMA_DIR = Path(__file__).resolve().parent.parent.parent / "configs" / "dataset_schemas"


def _load_schema_columns(schema_name: str) -> list[str]:
    """Helper to retrieve ordered feature column list from schema YAML."""
    path = SCHEMA_DIR / f"{schema_name}.yaml"
    with open(path, "r", encoding="utf-8") as f:
        schema = yaml.safe_load(f)
    return list(schema["features"].keys())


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

    expected_cols = _load_schema_columns("unsw_nb15")
    return df[expected_cols]


def generate_mock_cic_ids2018(
    n_rows: int = 100, seed: int = 42, include_duplicate_headers: bool = False
) -> pd.DataFrame:
    """
    Generate synthetic mock CSE-CIC-IDS2018 dataset DataFrame.

    Produces all 80 columns matching the 2018 CSV schema with abbreviated headers,
    realistic flow distributions, and attack classes.

    Args:
        n_rows: Number of rows to generate.
        seed: Random seed for deterministic generation.
        include_duplicate_headers: Whether to simulate embedded duplicate header rows.

    Returns:
        pd.DataFrame: Schema-compliant CSE-CIC-IDS2018 synthetic DataFrame.
    """
    rng = np.random.default_rng(seed)

    classes = [
        "Benign",
        "FTP-BruteForce",
        "SSH-Bruteforce",
        "DoS attacks-GoldenEye",
        "DoS attacks-Slowloris",
        "DoS attacks-SlowHTTPTest",
        "DoS attacks-Hulk",
        "DDoS attacks-LOIC-HTTP",
        "DDOS attack-LOIC-UDP",
        "DDOS attack-HOIC",
        "Brute Force -Web",
        "Brute Force -XSS",
        "SQL Injection",
        "Infilteration",
        "Bot",
    ]

    if n_rows >= len(classes):
        base_classes = list(classes)
        extra_classes = list(rng.choice(classes, size=n_rows - len(classes)))
        labels = np.array(base_classes + extra_classes)
        rng.shuffle(labels)
    else:
        labels = rng.choice(classes, size=n_rows)

    cols = _load_schema_columns("cic_ids2018")
    data = {}

    for c in cols:
        if c == "Dst Port":
            data[c] = rng.integers(1, 65535, size=n_rows, dtype=np.int32)
        elif c == "Protocol":
            data[c] = rng.choice([6, 17, 1], size=n_rows).astype(np.int32)
        elif c == "Timestamp":
            data[c] = ["14/02/2018 08:31:01"] * n_rows
        elif c == "Label":
            data[c] = labels
        elif "Flag" in c or "Flags" in c:
            data[c] = rng.choice([0, 1], size=n_rows).astype(np.int32)
        elif "Pkts" in c or "Pkts/s" in c:
            data[c] = rng.uniform(1.0, 1000.0, size=n_rows).astype(np.float32)
        elif "Byts" in c or "Byts/s" in c or "Len" in c or "Duration" in c or "IAT" in c:
            data[c] = rng.uniform(10.0, 100000.0, size=n_rows).astype(np.float32)
        else:
            data[c] = rng.uniform(0.0, 100.0, size=n_rows).astype(np.float32)

    df = pd.DataFrame(data)[cols]

    if include_duplicate_headers and n_rows > 5:
        # Inject an embedded duplicate header row mid-frame
        header_row = pd.DataFrame([dict(zip(cols, cols))])
        df = pd.concat([df.iloc[:2], header_row, df.iloc[2:]], ignore_index=True)

    return df


def generate_mock_nsl_kdd(n_rows: int = 100, seed: int = 42) -> pd.DataFrame:
    """
    Generate synthetic mock NSL-KDD dataset DataFrame.

    Produces all 43 standard ordered columns with network connections and attack labels.

    Args:
        n_rows: Number of rows to generate.
        seed: Random seed for deterministic generation.

    Returns:
        pd.DataFrame: Schema-compliant NSL-KDD synthetic DataFrame.
    """
    rng = np.random.default_rng(seed)

    attack_classes = [
        "normal",
        "neptune",
        "warezclient",
        "ipsweep",
        "portsweep",
        "teardrop",
        "nmap",
        "satan",
        "smurf",
        "pod",
        "back",
        "guess_passwd",
        "buffer_overflow",
        "warezmaster",
        "land",
        "imap",
        "rootkit",
        "loadmodule",
        "ftp_write",
        "multihop",
        "phf",
        "spy",
        "worm",
    ]

    if n_rows >= len(attack_classes):
        base_classes = list(attack_classes)
        extra_classes = list(rng.choice(attack_classes, size=n_rows - len(attack_classes)))
        classes = np.array(base_classes + extra_classes)
        rng.shuffle(classes)
    else:
        classes = rng.choice(attack_classes, size=n_rows)

    cols = _load_schema_columns("nsl_kdd")
    data = {}

    protocols = ["tcp", "udp", "icmp"]
    services = ["http", "smtp", "finger", "domain_u", "auth", "telnet", "ftp", "eco_i", "ntp_u", "ecr_i", "other"]
    flags = ["SF", "S0", "REJ", "RSTR", "SH", "RSTO", "S1", "RSTOS0", "S3", "S2", "OTH"]

    for c in cols:
        if c == "duration":
            data[c] = rng.uniform(0.0, 100.0, size=n_rows).astype(np.float32)
        elif c == "protocol_type":
            data[c] = rng.choice(protocols, size=n_rows)
        elif c == "service":
            data[c] = rng.choice(services, size=n_rows)
        elif c == "flag":
            data[c] = rng.choice(flags, size=n_rows)
        elif c == "class":
            data[c] = classes
        elif c == "difficulty_level":
            data[c] = rng.integers(0, 21, size=n_rows, dtype=np.int32)
        elif "rate" in c:
            data[c] = rng.uniform(0.0, 1.0, size=n_rows).astype(np.float32)
        elif c in ("land", "logged_in", "root_shell", "su_attempted", "is_host_login", "is_guest_login"):
            data[c] = rng.choice([0, 1], size=n_rows).astype(np.int32)
        else:
            data[c] = rng.integers(0, 5000, size=n_rows, dtype=np.int32)

    df = pd.DataFrame(data)[cols]
    return df


def generate_mock_ciciot2023(n_rows: int = 100, seed: int = 42) -> pd.DataFrame:
    """
    Generate synthetic mock CIC-IoT-2023 dataset DataFrame.

    Produces all 47 IoT flow and statistical features plus attack labels.

    Args:
        n_rows: Number of rows to generate.
        seed: Random seed for deterministic generation.

    Returns:
        pd.DataFrame: Schema-compliant CIC-IoT-2023 synthetic DataFrame.
    """
    rng = np.random.default_rng(seed)

    iot_labels = [
        "BenignTraffic",
        "DDoS-ACK_Fragmentation",
        "DDoS-HTTP_Flood",
        "DDoS-ICMP_Flood",
        "DDoS-ICMP_Fragmentation",
        "DDoS-PSHACK_Flood",
        "DDoS-RSTFINFlood",
        "DDoS-SlowLoris",
        "DDoS-SYN_Flood",
        "DDoS-SynonymousIP_Flood",
        "DDoS-TCP_Flood",
        "DDoS-UDP_Flood",
        "DDoS-UDP_Fragmentation",
        "DoS-HTTP_Flood",
        "DoS-SYN_Flood",
        "DoS-TCP_Flood",
        "DoS-UDP_Flood",
        "Mirai-greeth_flood",
        "Mirai-greip_flood",
        "Mirai-udpplain",
        "Recon-HostDiscovery",
        "Recon-OSScan",
        "Recon-PingSweep",
        "Recon-PortScan",
        "VulnerabilityScan",
        "DNS_Spoofing",
        "MITM-ArpSpoofing",
        "Backdoor_Malware",
        "BrowserHijacking",
        "CommandInjection",
        "SqlInjection",
        "Uploading_Attack",
        "XSS",
        "DictionaryBruteForce",
    ]

    if n_rows >= len(iot_labels):
        base_labels = list(iot_labels)
        extra_labels = list(rng.choice(iot_labels, size=n_rows - len(iot_labels)))
        labels = np.array(base_labels + extra_labels)
        rng.shuffle(labels)
    else:
        labels = rng.choice(iot_labels, size=n_rows)

    cols = _load_schema_columns("ciciot2023")
    data = {}

    indicator_cols = {
        "HTTP",
        "HTTPS",
        "DNS",
        "Telnet",
        "SMTP",
        "SSH",
        "IRC",
        "TCP",
        "UDP",
        "DHCP",
        "ARP",
        "ICMP",
        "IPv",
        "LLC",
    }
    flag_cols = {
        "fin_flag_number",
        "syn_flag_number",
        "rst_flag_number",
        "psh_flag_number",
        "ack_flag_number",
        "ece_flag_number",
        "cwr_flag_number",
    }

    for c in cols:
        if c == "label":
            data[c] = labels
        elif c in indicator_cols or c in flag_cols:
            data[c] = rng.choice([0.0, 1.0], size=n_rows).astype(np.float32)
        elif c == "Protocol Type":
            data[c] = rng.choice([6.0, 17.0, 1.0, 0.0], size=n_rows).astype(np.float32)
        elif "count" in c or c == "Number":
            data[c] = rng.integers(0, 100, size=n_rows).astype(np.float32)
        elif c in ("flow_duration", "Duration", "Rate", "Srate", "Drate", "IAT"):
            data[c] = rng.uniform(0.001, 100.0, size=n_rows).astype(np.float32)
        else:
            data[c] = rng.uniform(1.0, 1500.0, size=n_rows).astype(np.float32)

    df = pd.DataFrame(data)[cols]
    return df


def generate_mock_dataset(dataset_name: str, n_rows: int = 100, seed: int = 42) -> pd.DataFrame:
    """
    Dispatch mock dataset generation by dataset identifier.

    Args:
        dataset_name: One of 'unsw_nb15', 'cic_ids2018', 'nsl_kdd', 'ciciot2023'.
        n_rows: Number of rows to generate.
        seed: Random seed for deterministic generation.

    Returns:
        pd.DataFrame: Generated schema-conforming DataFrame.

    Raises:
        ValueError: If dataset_name is unknown.
    """
    normalized = dataset_name.lower().replace("-", "_")
    if normalized == "unsw_nb15":
        return generate_mock_unsw_nb15(n_rows=n_rows, seed=seed)
    elif normalized in ("cic_ids2018", "cse_cic_ids2018"):
        return generate_mock_cic_ids2018(n_rows=n_rows, seed=seed)
    elif normalized == "nsl_kdd":
        return generate_mock_nsl_kdd(n_rows=n_rows, seed=seed)
    elif normalized in ("ciciot2023", "cic_iot_2023"):
        return generate_mock_ciciot2023(n_rows=n_rows, seed=seed)
    else:
        raise ValueError(
            f"Unknown dataset name '{dataset_name}'. "
            f"Expected one of: unsw_nb15, cic_ids2018, nsl_kdd, ciciot2023."
        )


def save_mock_dataset_to_disk(
    dataset_name: str, target_dir: str | Path, n_rows: int = 100, seed: int = 42
) -> list[Path]:
    """
    Generate mock dataset and persist to target directory in native format.

    Formats:
    - unsw_nb15: Parquet (`UNSW_NB15_training-set.parquet`, `UNSW_NB15_testing-set.parquet`)
    - cic_ids2018: CSV with headers (`02-14-2018.csv`, `03-02-2018.csv`)
    - nsl_kdd: Headerless comma-delimited text (`KDDTrain+.txt`, `KDDTest+.txt`)
    - ciciot2023: CSV with headers (`part-00000-363d1ba3-8ab5-4903-85af-be62240ea92a-c000.csv`)

    Args:
        dataset_name: Dataset identifier.
        target_dir: Target directory path.
        n_rows: Number of rows per file.
        seed: Random seed.

    Returns:
        list[Path]: Paths to created files.
    """
    target = Path(target_dir)
    target.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []

    normalized = dataset_name.lower().replace("-", "_")

    if normalized == "unsw_nb15":
        train_path = target / "UNSW_NB15_training-set.parquet"
        test_path = target / "UNSW_NB15_testing-set.parquet"
        df_train = generate_mock_unsw_nb15(n_rows=n_rows, seed=seed)
        df_test = generate_mock_unsw_nb15(n_rows=max(10, n_rows // 2), seed=seed + 1)
        df_train.to_parquet(train_path, index=False)
        df_test.to_parquet(test_path, index=False)
        created.extend([train_path, test_path])

    elif normalized in ("cic_ids2018", "cse_cic_ids2018"):
        csv1 = target / "02-14-2018.csv"
        csv2 = target / "03-02-2018.csv"
        df1 = generate_mock_cic_ids2018(n_rows=n_rows, seed=seed)
        df2 = generate_mock_cic_ids2018(n_rows=max(10, n_rows // 2), seed=seed + 1)
        df1.to_csv(csv1, index=False)
        df2.to_csv(csv2, index=False)
        created.extend([csv1, csv2])

    elif normalized == "nsl_kdd":
        train_txt = target / "KDDTrain+.txt"
        test_txt = target / "KDDTest+.txt"
        df_train = generate_mock_nsl_kdd(n_rows=n_rows, seed=seed)
        df_test = generate_mock_nsl_kdd(n_rows=max(10, n_rows // 2), seed=seed + 1)
        # NSL-KDD raw format is headerless comma-separated text
        df_train.to_csv(train_txt, index=False, header=False)
        df_test.to_csv(test_txt, index=False, header=False)
        created.extend([train_txt, test_txt])

    elif normalized in ("ciciot2023", "cic_iot_2023"):
        csv_file = target / "part-00000.csv"
        df = generate_mock_ciciot2023(n_rows=n_rows, seed=seed)
        df.to_csv(csv_file, index=False)
        created.append(csv_file)

    else:
        raise ValueError(f"Unknown dataset name '{dataset_name}'")

    return created

