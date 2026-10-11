"""
Check Feature Dependencies on Real Data and Synthetic Samples
==============================================================
Evaluates:
1. Subflow Fwd Bytes == Fwd Packets Length Total (exact equality, rtol=0, atol=0)
2. Subflow Bwd Packets == Total Backward Packets (exact equality, rtol=0, atol=0)
3. Packet Length Variance == Packet Length Std ** 2 (rtol=1e-3, atol=1e-2)
4. Avg Fwd Segment Size == Fwd Packet Length Mean (rtol=1e-3, atol=1e-2)
5. Down/Up Ratio == Total Backward Packets / Total Fwd Packets (rtol=1e-2, atol=0.1, integer floor/round)
Also counts constant columns within class.
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from pathlib import Path

TRAIN_PATH = Path("data/processed/splits/train.parquet")
SYNTH_DIR = Path("data/synthetic")
EXCLUDE_COLS = {"Label", "is_attack", "MetricGroup", "row_hash"}

train_df = pd.read_parquet(TRAIN_PATH)
feat_cols = sorted(c for c in train_df.columns if c not in EXCLUDE_COLS)

def count_constants(df):
    return sum(df[c].nunique(dropna=False) <= 1 for c in feat_cols)

def check_dependencies(df, name, n_const):
    n = len(df)
    
    # 1. Subflow Fwd Bytes vs Fwd Packets Length Total (exact)
    v1 = (df["Subflow Fwd Bytes"].values != df["Fwd Packets Length Total"].values).sum()
    
    # 2. Subflow Bwd Packets vs Total Backward Packets (exact)
    v2 = (df["Subflow Bwd Packets"].values != df["Total Backward Packets"].values).sum()
    
    # 3. Packet Length Variance vs Packet Length Std^2 (rtol=1e-3, atol=1e-2)
    var = df["Packet Length Variance"].values
    std_sq = (df["Packet Length Std"] ** 2).values
    close3 = np.isclose(var, std_sq, rtol=1e-3, atol=1e-2)
    v3 = (~close3).sum()
    
    # 4. Avg Fwd Segment Size vs Fwd Packet Length Mean (rtol=1e-3, atol=1e-2)
    close4 = np.isclose(df["Avg Fwd Segment Size"].values, df["Fwd Packet Length Mean"].values, rtol=1e-3, atol=1e-2)
    v4 = (~close4).sum()
    
    # 5. Down/Up Ratio vs Total Backward Packets / Total Fwd Packets (rtol=1e-2, atol=0.1, floor/round)
    fwd = df["Total Fwd Packets"].values
    bwd = df["Total Backward Packets"].values
    ratio_raw = np.where(fwd > 0, bwd / fwd, 0)
    dur = df["Down/Up Ratio"].values
    close5 = (np.isclose(dur, ratio_raw, rtol=1e-2, atol=0.1) | 
              np.isclose(dur, np.floor(ratio_raw), atol=0.1) |
              np.isclose(dur, np.round(ratio_raw), atol=0.1))
    v5 = (~close5).sum()
    
    return {
        "dataset": name,
        "n_rows": n,
        "n_const": n_const,
        "v1_rate": v1 / n,
        "v2_rate": v2 / n,
        "v3_rate": v3 / n,
        "v4_rate": v4 / n,
        "v5_rate": v5 / n,
    }

results = []

# Real Data
r_real_all = check_dependencies(train_df, "Real Train (All Classes)", count_constants(train_df))
results.append(r_real_all)

classes = ["Bot", "Web Attack - XSS", "Web Attack - Brute Force"]
for cls in classes:
    sub = train_df[train_df["Label"] == cls]
    r_real_cls = check_dependencies(sub, f"Real Train ({cls})", count_constants(sub))
    results.append(r_real_cls)

generators = [
    ("SMOTE", "SMOTE"),
    ("CTGAN", "CTGAN"),
    ("TVAE", "TVAE"),
    ("GaussianCopula", "GaussianCopula (Parametric / Joint CDF)")
]

for gen_id, gen_label in generators:
    for cls in classes:
        safe_cls = cls.replace(" ", "_").replace("-", "_")
        p = SYNTH_DIR / f"synth_raw_{gen_id}_{safe_cls}.parquet"
        if p.exists():
            df_s = pd.read_parquet(p)
            n_c = count_constants(df_s)
            r = check_dependencies(df_s, f"{gen_label} / {cls}", n_c)
            results.append(r)

out_df = pd.DataFrame(results)
print(out_df.to_string(index=False))
out_df.to_json("reports/aug_checkpoints/dependency_violation_results.json", orient="records", indent=2)
