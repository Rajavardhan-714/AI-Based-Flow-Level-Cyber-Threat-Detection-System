import pandas as pd
import numpy as np
from pathlib import Path
import hashlib
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def log_dataset_stats(df: pd.DataFrame, name: str, filepath: str):
    """Logs dataset name, file hash, row count, and class counts."""
    # Hash in chunks using SHA-256
    sha256_hash = hashlib.sha256()
    with open(filepath, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
            
    logger.info(f"Dataset: {name} (File: {Path(filepath).name})")
    logger.info(f"File SHA-256: {sha256_hash.hexdigest()}")
    logger.info(f"Row Count: {len(df)}")
    
    label_col = 'Label' if 'Label' in df.columns else 'label' if 'label' in df.columns else None
    if label_col:
        logger.info(f"Class Counts:\n{df[label_col].value_counts()}")
    else:
        logger.info("No label column found.")

def map_protocol(p):
    if p == 6 or str(p).lower() == 'tcp':
        return 'tcp'
    elif p == 17 or str(p).lower() == 'udp':
        return 'udp'
    elif p == 1 or str(p).lower() == 'icmp':
        return 'icmp'
    return 'other'

def load_cic_ids2017(data_dir: Path) -> pd.DataFrame:
    """Loads and cleans D1 (CIC-IDS2017)."""
    dfs = []
    for filepath in data_dir.glob("*no-metadata.parquet"):
        df = pd.read_parquet(filepath)
        log_dataset_stats(df, "CIC-IDS2017", str(filepath))
        dfs.append(df)
        
    d1 = pd.concat(dfs, ignore_index=True)
    
    # Clean labels
    d1['Label'] = d1['Label'].replace({
        'Web Attack \ufffd Brute Force': 'Web Attack - Brute Force',
        'Web Attack \ufffd XSS': 'Web Attack - XSS',
        'Web Attack \ufffd Sql Injection': 'Web Attack - Sql Injection'
    })
    
    rare_classes = ['Heartbleed', 'Sql Injection', 'Infiltration', 'Web Attack - Sql Injection']
    d1['MetricGroup'] = d1['Label'].apply(lambda x: 'Rare' if x in rare_classes else x)
    d1['is_attack'] = (d1['Label'] != 'Benign').astype(int)
    
    # Filter negative duration
    neg_duration = (d1['Flow Duration'] < 0).sum()
    if neg_duration > 0:
        logger.warning(f"Dropping {neg_duration} rows with negative Flow Duration in D1.")
        d1 = d1[d1['Flow Duration'] >= 0].copy()
    
    # 2. Check for identical feature vectors with different labels
    exclude_cols = {'Label', 'is_attack', 'MetricGroup'}
    feature_cols = [c for c in d1.columns if c not in exclude_cols]
    
    feature_dupes = d1[d1.duplicated(subset=feature_cols, keep=False)]
    conflict_idx = feature_dupes.groupby(feature_cols).filter(lambda x: x['Label'].nunique() > 1).index
    
    if len(conflict_idx) > 0:
        logger.warning(f"Dropping {len(conflict_idx)} rows due to label conflicts.")
        d1 = d1.drop(index=conflict_idx)
        
    # Deduplicate completely identical rows
    d1 = d1.drop_duplicates().reset_index(drop=True)
    
    # Compute generic features
    d1['proto_mapped'] = d1['Protocol'].apply(map_protocol)
    d1['duration_s'] = d1['Flow Duration'] / 1e6
    d1['fwd_pkts'] = d1['Total Fwd Packets']
    d1['bwd_pkts'] = d1['Total Backward Packets']
    
    total_pkts = d1['fwd_pkts'] + d1['bwd_pkts']
    d1['packets_per_sec'] = np.where(d1['duration_s'] > 0, total_pkts / d1['duration_s'], 0)
    d1['fwd_pkt_share'] = d1['fwd_pkts'] / total_pkts
    d1['no_reply'] = (d1['bwd_pkts'] == 0).astype(int)
    d1['mean_iat_s'] = np.where(total_pkts > 1, d1['duration_s'] / (total_pkts - 1), 0)
    
    return d1

def load_unsw_nb15(data_dir: Path) -> pd.DataFrame:
    """Loads D2 (UNSW-NB15) for external testing."""
    dfs = []
    for filepath in data_dir.glob("*.parquet"):
        df = pd.read_parquet(filepath)
        log_dataset_stats(df, "UNSW-NB15", str(filepath))
        dfs.append(df)
        
    d2 = pd.concat(dfs, ignore_index=True)
    d2['is_attack'] = d2['label']
    
    # Compute generic features mapped from D2
    d2['proto_mapped'] = d2['proto'].apply(map_protocol)
    d2['duration_s'] = d2['dur']
    d2['fwd_pkts'] = d2['spkts']
    d2['bwd_pkts'] = d2['dpkts']
    
    total_pkts = d2['fwd_pkts'] + d2['bwd_pkts']
    d2['packets_per_sec'] = np.where(d2['duration_s'] > 0, total_pkts / d2['duration_s'], 0)
    d2['fwd_pkt_share'] = d2['fwd_pkts'] / total_pkts
    d2['no_reply'] = (d2['bwd_pkts'] == 0).astype(int)
    d2['mean_iat_s'] = np.where(total_pkts > 1, d2['duration_s'] / (total_pkts - 1), 0)
    
    return d2
