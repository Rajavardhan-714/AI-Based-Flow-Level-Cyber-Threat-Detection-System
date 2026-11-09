"""
Comprehensive Feature Dependency Audit Script
==============================================
Evaluates 5 physical dependency rules across real data, ROS, SMOTE, CTGAN, TVAE, and GaussianCopula:
1. Subflow Fwd Bytes == Fwd Packets Length Total (exact equality, rtol=0, atol=0)
2. Subflow Bwd Packets == Total Backward Packets (exact equality, rtol=0, atol=0)
3. Packet Length Variance == Packet Length Std ** 2 (rtol=1e-3, atol=1e-2)
4. Avg Fwd Segment Size == Fwd Packet Length Mean (rtol=1e-3, atol=1e-2)
5. Down/Up Ratio == Total Backward Packets / Total Fwd Packets (rtol=1e-2, atol=0.1, raw, floor, round)

Calculates:
- File path, row count, sha256 hash
- Constant-column count (out of 77 feature columns)
- Per-rule violation rate (%)
- Per-rule fraction of rows where participating columns are nonzero (%)
- TRIVIAL indicator: TRIVIAL when all participating columns are constant OR when >95% of rows are zero on them (<5% nonzero).
"""
import hashlib
import numpy as np
import pandas as pd
from pathlib import Path

TRAIN_PATH = Path("data/processed/splits/train.parquet")
SYNTH_DIR = Path("data/synthetic")
EXCLUDE_COLS = {"Label", "is_attack", "MetricGroup", "row_hash"}

train_df = pd.read_parquet(TRAIN_PATH)
feat_cols = sorted(c for c in train_df.columns if c not in EXCLUDE_COLS)

RULES = {
    "R1_SubflowFwdBytes": ["Subflow Fwd Bytes", "Fwd Packets Length Total"],
    "R2_SubflowBwdPackets": ["Subflow Bwd Packets", "Total Backward Packets"],
    "R3_Var_vs_StdSq": ["Packet Length Variance", "Packet Length Std"],
    "R4_AvgFwdSegSize": ["Avg Fwd Segment Size", "Fwd Packet Length Mean"],
    "R5_DownUpRatio": ["Down/Up Ratio", "Total Backward Packets", "Total Fwd Packets"]
}

TARGET_CLASSES = ["Bot", "Web Attack - XSS", "Web Attack - Brute Force"]
TARGET_COUNTS = {"Bot": 2011, "Web Attack - XSS": 2543, "Web Attack - Brute Force": 1971}

def compute_sha256(arr):
    return hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()[:16]

def file_sha256(p):
    if p.exists():
        h = hashlib.sha256()
        with open(p, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest()[:16]
    return "N/A"

def count_constants(df):
    return sum(df[c].nunique(dropna=False) <= 1 for c in feat_cols)

def postprocess(df_in, real_raw_df):
    df = df_in.copy()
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
    return df

def audit_dataset(df, name, file_path_str, f_sha):
    n = len(df)
    n_const = count_constants(df)
    arr_sha = compute_sha256(df[feat_cols].values)
    
    # Rule 1
    c1 = df["Subflow Fwd Bytes"].values
    c1_pair = df["Fwd Packets Length Total"].values
    v1 = (c1 != c1_pair).sum()
    nz1 = ((c1 != 0) | (c1_pair != 0)).sum() / n
    triv1 = (df["Subflow Fwd Bytes"].nunique() <= 1 and df["Fwd Packets Length Total"].nunique() <= 1) or (nz1 < 0.05)
    
    # Rule 2
    c2 = df["Subflow Bwd Packets"].values
    c2_pair = df["Total Backward Packets"].values
    v2 = (c2 != c2_pair).sum()
    nz2 = ((c2 != 0) | (c2_pair != 0)).sum() / n
    triv2 = (df["Subflow Bwd Packets"].nunique() <= 1 and df["Total Backward Packets"].nunique() <= 1) or (nz2 < 0.05)
    
    # Rule 3
    var = df["Packet Length Variance"].values
    std = df["Packet Length Std"].values
    std_sq = std ** 2
    close3 = np.isclose(var, std_sq, rtol=1e-3, atol=1e-2)
    v3 = (~close3).sum()
    nz3 = ((var != 0) | (std != 0)).sum() / n
    triv3 = (df["Packet Length Variance"].nunique() <= 1 and df["Packet Length Std"].nunique() <= 1) or (nz3 < 0.05)
    
    # Rule 4
    c4 = df["Avg Fwd Segment Size"].values
    c4_pair = df["Fwd Packet Length Mean"].values
    close4 = np.isclose(c4, c4_pair, rtol=1e-3, atol=1e-2)
    v4 = (~close4).sum()
    nz4 = ((c4 != 0) | (c4_pair != 0)).sum() / n
    triv4 = (df["Avg Fwd Segment Size"].nunique() <= 1 and df["Fwd Packet Length Mean"].nunique() <= 1) or (nz4 < 0.05)
    
    # Rule 5
    fwd = df["Total Fwd Packets"].values
    bwd = df["Total Backward Packets"].values
    dur = df["Down/Up Ratio"].values
    ratio_raw = np.where(fwd > 0, bwd / fwd, 0)
    close5 = (np.isclose(dur, ratio_raw, rtol=1e-2, atol=0.1) | 
              np.isclose(dur, np.floor(ratio_raw), atol=0.1) |
              np.isclose(dur, np.round(ratio_raw), atol=0.1))
    v5 = (~close5).sum()
    nz5 = ((dur != 0) | (bwd != 0) | (fwd != 0)).sum() / n
    triv5 = (df["Down/Up Ratio"].nunique() <= 1 and df["Total Backward Packets"].nunique() <= 1 and df["Total Fwd Packets"].nunique() <= 1) or (nz5 < 0.05)
    
    return {
        "Dataset": name,
        "File_Path": file_path_str,
        "N_Rows": n,
        "File_SHA": f_sha,
        "Array_SHA": arr_sha,
        "Const_Cols": n_const,
        "R1_V_Rate": v1 / n, "R1_NZ_Frac": nz1, "R1_Triv": triv1,
        "R2_V_Rate": v2 / n, "R2_NZ_Frac": nz2, "R2_Triv": triv2,
        "R3_V_Rate": v3 / n, "R3_NZ_Frac": nz3, "R3_Triv": triv3,
        "R4_V_Rate": v4 / n, "R4_NZ_Frac": nz4, "R4_Triv": triv4,
        "R5_V_Rate": v5 / n, "R5_NZ_Frac": nz5, "R5_Triv": triv5,
    }

print("Executing Feature Dependency Audit...")
rows = []

# 1. Real Train (All Classes)
f_sha_train = file_sha256(TRAIN_PATH)
rows.append(audit_dataset(train_df, "Real Train (All Classes)", str(TRAIN_PATH), f_sha_train))

# 2. Real Train by Target Class
for cls in TARGET_CLASSES:
    sub = train_df[train_df["Label"] == cls].reset_index(drop=True)
    rows.append(audit_dataset(sub, f"Real Train ({cls})", f"{TRAIN_PATH}[Label=={cls}]", f_sha_train))

# 3. Random Oversampling (ROS) Seed 0
for cls in TARGET_CLASSES:
    real_c = train_df[train_df["Label"] == cls][feat_cols].reset_index(drop=True)
    ros_df = real_c.sample(n=TARGET_COUNTS[cls], replace=True, random_state=0).reset_index(drop=True)
    ros_pp = postprocess(ros_df, real_c)
    rows.append(audit_dataset(ros_pp, f"ROS Seed0 / {cls}", f"Generated: sample(N={TARGET_COUNTS[cls]}, seed=0)", "N/A"))

# 4. Generators (SMOTE, CTGAN, TVAE, GaussianCopula)
generators = [
    ("SMOTE", "SMOTE"),
    ("CTGAN", "CTGAN"),
    ("TVAE", "TVAE"),
    ("GaussianCopula", "GaussianCopula (Param/Joint)")
]

for gen_id, gen_label in generators:
    for cls in TARGET_CLASSES:
        safe_cls = cls.replace(" ", "_").replace("-", "_")
        p = SYNTH_DIR / f"synth_raw_{gen_id}_{safe_cls}.parquet"
        f_sha_gen = file_sha256(p)
        df_raw = pd.read_parquet(p)
        real_c = train_df[train_df["Label"] == cls][feat_cols].reset_index(drop=True)
        df_pp = postprocess(df_raw, real_c)
        rows.append(audit_dataset(df_pp, f"{gen_label} / {cls}", str(p), f_sha_gen))

audit_df = pd.DataFrame(rows)
pd.set_option('display.max_columns', None)
pd.set_option('display.width', 1000)

print("\n" + "=" * 120)
print("COMPREHENSIVE DEPENDENCY AUDIT TABLE")
print("=" * 120)
formatted_rows = []
for _, r in audit_df.iterrows():
    def fmt_r(v, nz, tr):
        t_str = " [TRIVIAL]" if tr else ""
        return f"{v:.2%} (nz:{nz:.1%}){t_str}"
        
    formatted_rows.append({
        "Dataset": r["Dataset"],
        "Rows": r["N_Rows"],
        "File_SHA": r["File_SHA"],
        "Const": f"{r['Const_Cols']}/77",
        "R1: SubflowFwd": fmt_r(r["R1_V_Rate"], r["R1_NZ_Frac"], r["R1_Triv"]),
        "R2: SubflowBwd": fmt_r(r["R2_V_Rate"], r["R2_NZ_Frac"], r["R2_Triv"]),
        "R3: Var vs Std2": fmt_r(r["R3_V_Rate"], r["R3_NZ_Frac"], r["R3_Triv"]),
        "R4: AvgFwdSeg": fmt_r(r["R4_V_Rate"], r["R4_NZ_Frac"], r["R4_Triv"]),
        "R5: DownUpRatio": fmt_r(r["R5_V_Rate"], r["R5_NZ_Frac"], r["R5_Triv"])
    })

f_df = pd.DataFrame(formatted_rows)
print(f_df.to_string(index=False))

# Also dump detailed JSON to reports/
audit_df.to_json("reports/aug_checkpoints/dependency_violation_audit_complete.json", orient="records", indent=2)
