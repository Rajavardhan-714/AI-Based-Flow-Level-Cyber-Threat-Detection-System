"""
Check Feature Dependencies on Real Data and Synthetic Samples
==============================================================
Evaluates:
1. Subflow Fwd Bytes == Fwd Packets Length Total
2. Subflow Bwd Packets == Total Backward Packets
3. Packet Length Variance == Packet Length Std ** 2
4. Avg Fwd Segment Size == Fwd Packet Length Mean
5. Down/Up Ratio == Total Backward Packets / Total Fwd Packets
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from pathlib import Path

TRAIN_PATH = Path("data/processed/splits/train.parquet")
SYNTH_DIR = Path("data/synthetic")

print("=" * 80)
print("FEATURE DEPENDENCY & RECONSTRUCTION INTEGRITY CHECK")
print("=" * 80)

def check_dependencies(df, name):
    n = len(df)
    
    # 1. Subflow Fwd Bytes vs Fwd Packets Length Total
    v1 = (df["Subflow Fwd Bytes"] != df["Fwd Packets Length Total"]).sum()
    
    # 2. Subflow Bwd Packets vs Total Backward Packets
    v2 = (df["Subflow Bwd Packets"] != df["Total Backward Packets"]).sum()
    
    # 3. Packet Length Variance vs Packet Length Std^2
    # Check within absolute and relative tolerance for float rounding
    var = df["Packet Length Variance"].values
    std_sq = (df["Packet Length Std"] ** 2).values
    close3 = np.isclose(var, std_sq, rtol=1e-3, atol=1e-2)
    v3 = (~close3).sum()
    
    # 4. Avg Fwd Segment Size vs Fwd Packet Length Mean
    close4 = np.isclose(df["Avg Fwd Segment Size"].values, df["Fwd Packet Length Mean"].values, rtol=1e-3, atol=1e-2)
    v4 = (~close4).sum()
    
    # 5. Down/Up Ratio vs Total Backward Packets / Total Fwd Packets
    # In CICFlowMeter, Down/Up Ratio is typically integer or rounded ratio
    fwd = df["Total Fwd Packets"].values
    bwd = df["Total Backward Packets"].values
    ratio_raw = np.where(fwd > 0, bwd / fwd, 0)
    dur = df["Down/Up Ratio"].values
    # Check both exact/close float and integer floor/round
    close5 = (np.isclose(dur, ratio_raw, rtol=1e-2, atol=0.1) | 
              np.isclose(dur, np.floor(ratio_raw), atol=0.1) |
              np.isclose(dur, np.round(ratio_raw), atol=0.1))
    v5 = (~close5).sum()
    
    return {
        "dataset": name,
        "n_rows": n,
        "v1_subflow_fwd_bytes": v1 / n,
        "v2_subflow_bwd_pkts": v2 / n,
        "v3_var_vs_std2": v3 / n,
        "v4_avg_fwd_seg": v4 / n,
        "v5_down_up_ratio": v5 / n,
    }

results = []

# Real Data
print("Evaluating real train data...")
train_df = pd.read_parquet(TRAIN_PATH)
r_real = check_dependencies(train_df, "Real Train (CIC-IDS2017)")
results.append(r_real)

# Synthetic Datasets
classes = ["Bot", "Web Attack - XSS", "Web Attack - Brute Force"]
generators = ["SMOTE", "CTGAN", "TVAE", "GaussianCopula"]

for gen in generators:
    for cls in classes:
        safe_cls = cls.replace(" ", "_").replace("-", "_")
        p = SYNTH_DIR / f"synth_raw_{gen}_{safe_cls}.parquet"
        if p.exists():
            df_s = pd.read_parquet(p)
            r = check_dependencies(df_s, f"{gen} / {cls}")
            results.append(r)
        else:
            print(f"Missing: {p}")

print("\n" + "=" * 105)
print(f"{'Dataset / Generator':<38} {'N Rows':>8} {'SubflowFwdB%':>12} {'SubflowBwdP%':>12} {'Var!=Std^2%':>12} {'AvgFwdSeg%':>12} {'DownUp%':>10}")
print("-" * 105)
for r in results:
    print(f"{r['dataset']:<38} {r['n_rows']:>8} {r['v1_subflow_fwd_bytes']:>11.2%} {r['v2_subflow_bwd_pkts']:>11.2%} {r['v3_var_vs_std2']:>11.2%} {r['v4_avg_fwd_seg']:>11.2%} {r['v5_down_up_ratio']:>9.2%}")
print("=" * 105)
