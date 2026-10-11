import pandas as pd
import numpy as np
from pathlib import Path
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
import logging
from src.data_generation.load_real_data import load_cic_ids2017, load_unsw_nb15

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def prepare_cross_dataset():
    logger.info("Loading D1 (CIC-IDS2017)...")
    d1 = load_cic_ids2017(Path('Data Sets/CIC-IDS2017'))
    
    logger.info("Loading D2 (UNSW-NB15)...")
    d2 = load_unsw_nb15(Path('Data Sets/UNSW-NB15'))
    
    # Selected mapped features
    mapped_features = ['proto_mapped', 'duration_s', 'fwd_pkts', 'bwd_pkts', 'packets_per_sec', 'fwd_pkt_share', 'no_reply', 'mean_iat_s']
    
    logger.info(f"D1 total rows after filter: {len(d1)}")
    logger.info(f"D2 total rows after filter: {len(d2)}")
    
    # One-hot encode proto_mapped
    d1 = pd.get_dummies(d1, columns=['proto_mapped'], dtype=float)
    d2 = pd.get_dummies(d2, columns=['proto_mapped'], dtype=float)
    
    # Ensure both have same proto_mapped columns
    proto_cols = ['proto_mapped_tcp', 'proto_mapped_udp', 'proto_mapped_icmp', 'proto_mapped_other']
    for col in proto_cols:
        if col not in d1.columns: d1[col] = 0.0
        if col not in d2.columns: d2[col] = 0.0
        
    final_features = ['duration_s', 'fwd_pkts', 'bwd_pkts', 'packets_per_sec', 'fwd_pkt_share', 'no_reply', 'mean_iat_s'] + proto_cols
    
    # Split D1
    train_val_df, test_df = train_test_split(d1, test_size=0.15, stratify=d1['Label'], random_state=42)
    train_df, val_df = train_test_split(train_val_df, test_size=0.15/0.85, stratify=train_val_df['Label'], random_state=42)
    
    logger.info(f"D1 Train Rows: {len(train_df)}")
    logger.info(f"D1 Val Rows: {len(val_df)}")
    logger.info(f"D1 Test Rows: {len(test_df)}")
    
    # Log1p transforms
    log1p_cols = ['packets_per_sec', 'duration_s', 'mean_iat_s', 'fwd_pkts', 'bwd_pkts']
    for df in [train_df, val_df, test_df, d2]:
        for col in log1p_cols:
            df[col] = np.log1p(df[col])
            
    # Scaler
    scaler = StandardScaler()
    train_df[final_features] = scaler.fit_transform(train_df[final_features])
    val_df[final_features] = scaler.transform(val_df[final_features])
    test_df[final_features] = scaler.transform(test_df[final_features])
    d2[final_features] = scaler.transform(d2[final_features])
    
    # Output Table
    counts_df = pd.DataFrame({
        'Train': train_df['Label'].value_counts(),
        'Val': val_df['Label'].value_counts(),
        'Test': test_df['Label'].value_counts()
    }).fillna(0).astype(int)
    
    rare_classes = ['Heartbleed', 'Sql Injection', 'Infiltration', 'Web Attack - Sql Injection']
    rare_train = counts_df.loc[counts_df.index.isin(rare_classes), 'Train'].sum()
    rare_val = counts_df.loc[counts_df.index.isin(rare_classes), 'Val'].sum()
    rare_test = counts_df.loc[counts_df.index.isin(rare_classes), 'Test'].sum()
    counts_df.loc['--- RARE GROUP TOTAL ---'] = [rare_train, rare_val, rare_test]
    
    print("\n--- FINAL PER-CLASS SPLIT TABLE ---")
    print(counts_df.to_markdown())
    
    print("\n--- FINAL MAPPED FEATURE LIST ---")
    print(final_features)
    
    print("\n--- ROW COUNTS AFTER FILTERING ---")
    print(f"D1: {len(d1)}")
    print(f"D2: {len(d2)}")
    
if __name__ == "__main__":
    prepare_cross_dataset()
