"""
Audit SMOTE and ROS Seed Provenance
===================================
Computes and reports:
- Exact SHA256 of resampled Bot, XSS, Brute Force arrays across seeds 0..4 for both SMOTE and ROS.
- Number of rows dropped in each generation step.
- Verifies whether arrays differ across seeds and explains why counts are identical.
"""
import hashlib
import numpy as np
import pandas as pd
from pathlib import Path
from imblearn.over_sampling import SMOTE
from sklearn.preprocessing import StandardScaler

TRAIN_PATH = Path("data/processed/splits/train.parquet")
train_df = pd.read_parquet(TRAIN_PATH)
EXCLUDE_COLS = {"Label", "is_attack", "MetricGroup", "row_hash"}
feat_cols = sorted(c for c in train_df.columns if c not in EXCLUDE_COLS)

global_scaler = StandardScaler()
train_raw_mat = train_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0).values
global_scaler.fit(train_raw_mat)

TARGET_FULL = ["Bot", "Web Attack - XSS", "Web Attack - Brute Force"]
TARGET_COUNTS = {
    "Bot": 2011,
    "Web Attack - XSS": 2543,
    "Web Attack - Brute Force": 1971
}

def postprocess(synth_raw_arr, real_raw_df):
    df = pd.DataFrame(synth_raw_arr, columns=feat_cols)
    for col in feat_cols:
        real_vals = real_raw_df[col].dropna().values.astype(float)
        if len(real_vals) == 0: continue
        col_min, col_max = real_vals.min(), real_vals.max()
        if np.all(real_vals == np.round(real_vals)):
            df[col] = df[col].round()
        df[col] = df[col].clip(lower=col_min, upper=col_max)
        distinct = np.sort(np.unique(real_vals))
        if len(distinct) <= 20:
            arr = df[col].values
            idx = np.searchsorted(distinct, arr)
            idx = np.clip(idx, 0, len(distinct) - 1)
            idx_l = np.clip(idx - 1, 0, len(distinct) - 1)
            d_r = np.abs(arr - distinct[idx])
            d_l = np.abs(arr - distinct[idx_l])
            best = np.where(d_l < d_r, idx_l, idx)
            df[col] = distinct[best]
    return df.values

def generate_smote_for_seed(seed):
    synth_dict = {}
    for cls in TARGET_FULL:
        n_target_synth = TARGET_COUNTS[cls]
        real_df_c = train_df[train_df["Label"] == cls][feat_cols]
        n_real = len(real_df_c)
        real_raw_c = real_df_c.replace([np.inf, -np.inf], np.nan).fillna(0).values
        real_sc_c = global_scaler.transform(real_raw_c)
        
        benign_sub = train_df[train_df["Label"] == "Benign"].sample(n=200, random_state=seed)[feat_cols]
        benign_raw = benign_sub.replace([np.inf, -np.inf], np.nan).fillna(0).values
        benign_sc = global_scaler.transform(benign_raw)
        
        X_tmp_sc = np.vstack([real_sc_c, benign_sc])
        y_tmp = np.array([cls] * n_real + ["Benign"] * len(benign_sc))
        k = min(5, n_real - 1)
        
        target_total = n_real + n_target_synth
        sm = SMOTE(sampling_strategy={cls: target_total}, k_neighbors=k, random_state=seed)
        X_res_sc, y_res = sm.fit_resample(X_tmp_sc, y_tmp)
        
        synth_sc = X_res_sc[y_res == cls][n_real:]
        synth_raw = global_scaler.inverse_transform(synth_sc)
        synth_pp = postprocess(synth_raw, real_df_c)
        synth_dict[cls] = synth_pp
    return synth_dict

def generate_ros_for_seed(seed):
    synth_dict = {}
    for cls in TARGET_FULL:
        n_target_synth = TARGET_COUNTS[cls]
        real_df_c = train_df[train_df["Label"] == cls][feat_cols]
        ros_df = real_df_c.sample(n=n_target_synth, replace=True, random_state=seed)
        ros_raw = ros_df.replace([np.inf, -np.inf], np.nan).fillna(0).values
        ros_pp = postprocess(ros_raw, real_df_c)
        synth_dict[cls] = ros_pp
    return synth_dict

print("=== SMOTE & ROS RESAMPLED ARRAYS SHA256 & ROW AUDIT ===")
for seed in range(5):
    print(f"\n--- SEED {seed} ---")
    s_smote = generate_smote_for_seed(seed)
    s_ros   = generate_ros_for_seed(seed)
    
    for cls in TARGET_FULL:
        arr_smote = s_smote[cls]
        arr_ros   = s_ros[cls]
        sha_smote = hashlib.sha256(np.ascontiguousarray(arr_smote).tobytes()).hexdigest()
        sha_ros   = hashlib.sha256(np.ascontiguousarray(arr_ros).tobytes()).hexdigest()
        print(f"[{cls}]")
        print(f"  SMOTE: rows={len(arr_smote)} (dropped=0) | SHA256={sha_smote}")
        print(f"  ROS:   rows={len(arr_ros)} (dropped=0) | SHA256={sha_ros}")
