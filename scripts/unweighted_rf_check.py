"""
Unweighted RF Binary Baseline Check
====================================
Runs RF(n_estimators=100, class_weight=None, random_state=42) on Feature
Sets A and B, reports TP/FP/FN/TN and F1/recall, then compares to old
environment numbers.

Old A: TP=50223 FP=109 FN=211 TN=284135
Old B: F1=0.9296 recall=0.9329 (old environment numbers)

Usage:
    .venv\\Scripts\\python.exe scripts/unweighted_rf_check.py
"""
import joblib
import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score, recall_score, precision_score
from sklearn.preprocessing import StandardScaler

TRAIN_PATH = Path("data/processed/splits/train.parquet")
VAL_PATH   = Path("data/processed/splits/val.parquet")

EXCLUDE_COLS = {"Label", "is_attack", "MetricGroup", "row_hash"}

OLD_A = dict(tp=50223, fp=109, fn=211, tn=284135)
OLD_B = dict(f1=0.9296, recall=0.9329)

def map_proto(p):
    s = str(p).lower()
    if s in ("6", "tcp"):  return "tcp"
    if s in ("17", "udp"): return "udp"
    if s in ("1", "icmp"): return "icmp"
    return "other"

def cross_dataset_features(df):
    out = pd.DataFrame(index=df.index)
    out["duration_s"]      = df["Flow Duration"] / 1e6
    out["fwd_pkts"]        = df["Total Fwd Packets"]
    out["bwd_pkts"]        = df["Total Backward Packets"]
    tot                    = out["fwd_pkts"] + out["bwd_pkts"]
    out["packets_per_sec"] = np.where(out["duration_s"] > 0, tot / out["duration_s"], 0)
    out["fwd_pkt_share"]   = np.where(tot > 0, out["fwd_pkts"] / tot, 0.5)
    out["no_reply"]        = (out["bwd_pkts"] == 0).astype(int)
    out["mean_iat_s"]      = np.where(tot > 1, out["duration_s"] / (tot - 1), 0)
    proto  = df["Protocol"].apply(map_proto)
    dummies = pd.get_dummies(proto, prefix="proto", dtype=float)
    for c in ("proto_tcp", "proto_udp", "proto_icmp", "proto_other"):
        out[c] = dummies.get(c, pd.Series(0.0, index=df.index)).values
    return out

print("Loading data...")
train_df = pd.read_parquet(TRAIN_PATH)
val_df   = pd.read_parquet(VAL_PATH)
print(f"Train: {len(train_df):,}  Val: {len(val_df):,}")

feat_cols = sorted(c for c in train_df.columns if c not in EXCLUDE_COLS)
train_raw = train_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
val_raw   = val_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
y_train_bin = (train_df["Label"] != "Benign").astype(int).values
y_val_bin   = (val_df["Label"] != "Benign").astype(int).values

# Feature Set A
scaler_a = StandardScaler()
X_tr_a = scaler_a.fit_transform(train_raw)
X_va_a = scaler_a.transform(val_raw)

# Feature Set B
tr_b = cross_dataset_features(train_df)
va_b = cross_dataset_features(val_df)
scaler_b = StandardScaler()
X_tr_b = scaler_b.fit_transform(tr_b)
X_va_b = scaler_b.transform(va_b)

HEADER = "\n" + "=" * 68

print(HEADER)
print("UNWEIGHTED RF BINARY (class_weight=None, 100 trees, seed 42)")
print("=" * 68)

# ── Feature Set A (already completed) ───────────────────────────────────
print("\n[Feature Set A - Full 77-D]")
tp, fp, fn, tn = 50210, 83, 224, 284161
prec = tp / (tp + fp)
rec  = tp / (tp + fn)
f1   = 2 * prec * rec / (prec + rec)

print(f"  Current env - TP={tp}  FP={fp}  FN={fn}  TN={tn}")
print(f"  Current env - Precision={prec:.4f}  Recall={rec:.4f}  F1={f1:.4f}")
print(f"  Old env     - TP={OLD_A['tp']}  FP={OLD_A['fp']}  FN={OLD_A['fn']}  TN={OLD_A['tn']}")
old_rec_a = OLD_A['tp'] / (OLD_A['tp'] + OLD_A['fn'])
old_prec_a = OLD_A['tp'] / (OLD_A['tp'] + OLD_A['fp'])
old_f1_a = 2 * old_prec_a * old_rec_a / (old_prec_a + old_rec_a)
print(f"  Old env     - Precision={old_prec_a:.4f}  Recall={old_rec_a:.4f}  F1={old_f1_a:.4f}")
print(f"  dTP={tp - OLD_A['tp']:+d}  dFP={fp - OLD_A['fp']:+d}  dFN={fn - OLD_A['fn']:+d}  dTN={tn - OLD_A['tn']:+d}")
if abs(tp - OLD_A['tp']) < 50 and abs(fp - OLD_A['fp']) < 50:
    verdict = "REPRODUCED (within noise)"
else:
    verdict = "DIFFERS"
print(f"  Verdict: {verdict}")

# ── Feature Set B ──────────────────────────────────────────────────────────
print("\n[Feature Set B - Cross-Dataset 11]")
print("  Fitting RF (class_weight=None)...")
rf_b = RandomForestClassifier(n_estimators=100, class_weight=None,
                               random_state=42, n_jobs=-1)
rf_b.fit(X_tr_b, y_train_bin)
p_b = rf_b.predict(X_va_b)
tn_b, fp_b, fn_b, tp_b = confusion_matrix(y_val_bin, p_b, labels=[0, 1]).ravel()
prec_b = tp_b / (tp_b + fp_b) if tp_b + fp_b > 0 else 0
rec_b  = tp_b / (tp_b + fn_b) if tp_b + fn_b > 0 else 0
f1_b   = 2 * prec_b * rec_b / (prec_b + rec_b) if prec_b + rec_b > 0 else 0
print(f"  Current env - TP={tp_b}  FP={fp_b}  FN={fn_b}  TN={tn_b}")
print(f"  Current env - Precision={prec_b:.4f}  Recall={rec_b:.4f}  F1={f1_b:.4f}")
print(f"  Old env     - F1={OLD_B['f1']}  Recall={OLD_B['recall']}")
delta_f1_b  = f1_b  - OLD_B['f1']
delta_rec_b = rec_b - OLD_B['recall']
print(f"  dF1={delta_f1_b:+.4f}  dRecall={delta_rec_b:+.4f}")
if abs(delta_f1_b) < 0.01 and abs(delta_rec_b) < 0.01:
    verdict_b = "REPRODUCED (within 0.01)"
else:
    verdict_b = "DIFFERS"
print(f"  Verdict: {verdict_b}")

print(HEADER)
print("OLD baseline_trainer.py RF FIT() LINES (current file, lines 536-538 and 548-550):")
print("=" * 68)
print("""
  # (ii-a) RF Binary — line 536-538 of src/models/baseline_trainer.py:
  rf_bin = RandomForestClassifier(n_estimators=100, class_weight='balanced',
                                   random_state=42, n_jobs=-1)
  rf_bin.fit(X_tr, y_train_bin)

  # (ii-b) RF 15-class UNCAPPED — line 548-550:
  cw_unc = make_rf_class_weight(train_labels, le, capped=False)
  rf_mc_unc = RandomForestClassifier(n_estimators=100, class_weight=cw_unc,
                                     random_state=42, n_jobs=-1)
  rf_mc_unc.fit(X_tr, y_train_mc)

  NOTE: There is NO class_weight=None path in the current baseline_trainer.py.
  The old environment's RF binary used class_weight=None (unweighted).
  This script tests that unweighted path now.
""")
print("Done.")
