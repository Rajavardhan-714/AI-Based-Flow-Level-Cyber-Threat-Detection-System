"""
5-Seed Augmentation Ablation (SMOTE C2, C0 Real-Only, C1 Capped-Weights)
+ Diagnostics (CTGAN C3, TVAE C4, GaussianCopula C5 on Seed 0)
========================================================================

Conditions:
  - C0: Real only, unweighted (RF class_weight=None, XGB sample_weight=None)
  - C1: Real + capped weights (cap7.85: cap = 7.85 * benign_w)
  - C2: Real + SMOTE (unweighted, target classes: Bot, XSS, Brute Force)
  - C3: Real + CTGAN (seed 0 diagnostic)
  - C4: Real + TVAE (seed 0 diagnostic)
  - C5: Real + GaussianCopula (seed 0 diagnostic)

Seeds: 0, 1, 2, 3, 4 for C0, C1, C2. Seed 0 for C3, C4, C5.
Benign subsampled to 200,000 rows (fixed random_state=42 for common base).
Weights for C1 recomputed from the subsampled training set.
Evaluated strictly on full canonical validation set (val.parquet, 334,678 rows).
"""
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

os.environ["LOKY_MAX_CPU_COUNT"] = "4"
os.environ["PYTHONIOENCODING"] = "utf-8"

import json
import time
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.metrics import confusion_matrix, f1_score
from xgboost import XGBClassifier

warnings.filterwarnings("ignore")

# ── Paths ──────────────────────────────────────────────────────────────────
TRAIN_PATH = Path("data/processed/splits/train.parquet")
VAL_PATH   = Path("data/processed/splits/val.parquet")
SYNTH_DIR  = Path("data/synthetic")
CKPT_DIR   = Path("reports/aug_checkpoints")
CKPT_DIR.mkdir(parents=True, exist_ok=True)
JSON_OUT   = CKPT_DIR / "ablation_5seed_results.json"

EXCLUDE_COLS = {"Label", "is_attack", "MetricGroup", "row_hash"}
TARGET_FULL  = ["Bot", "Web Attack - XSS", "Web Attack - Brute Force"]
TINY_CLASSES = ["Infiltration", "Web Attack - Sql Injection", "Heartbleed"]
BENIGN_SUBSAMPLE = 200000
WEIGHT_CAP = 7.85

# ── Load data ──────────────────────────────────────────────────────────────
print("=" * 80)
print("LOADING DATA SPLITS")
print("=" * 80)
train_df = pd.read_parquet(TRAIN_PATH)
val_df   = pd.read_parquet(VAL_PATH)

feat_cols = sorted(c for c in train_df.columns if c not in EXCLUDE_COLS)
print(f"Total features: {len(feat_cols)}")
print(f"Full Train: {len(train_df):,}  |  Val: {len(val_df):,}")

# Subsample Benign to 200,000 for training efficiency
benign_mask = train_df["Label"] == "Benign"
benign_sub  = train_df[benign_mask].sample(n=BENIGN_SUBSAMPLE, random_state=42)
attack_sub  = train_df[~benign_mask]
train_base  = pd.concat([benign_sub, attack_sub], ignore_index=True)
print(f"Subsampled Train: {len(train_base):,} (Benign={BENIGN_SUBSAMPLE:,}, Attack={len(attack_sub):,})")

X_tr_base = train_base[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0).values
y_tr_base = train_base["Label"].values

X_va = val_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0).values
y_va = val_df["Label"].values

# Standard scaling (fit on subsampled train base)
scaler = StandardScaler()
X_tr_base_sc = scaler.fit_transform(X_tr_base)
X_va_sc      = scaler.transform(X_va)

# Label encoding
le = LabelEncoder()
le.fit(sorted(train_df["Label"].unique()))
all_classes = list(le.classes_)
benign_idx  = int(np.where(le.classes_ == "Benign")[0][0])
y_va_enc    = le.transform(y_va)
y_va_bin    = (y_va != "Benign").astype(int)

print(f"Number of classes: {len(all_classes)}")

# ── Helper: Post-processing for synthetic samples ──────────────────────────
def postprocess(synth_raw_arr, real_raw_df):
    df   = pd.DataFrame(synth_raw_arr, columns=feat_cols)
    for col in feat_cols:
        real_vals = real_raw_df[col].dropna().values.astype(float)
        if len(real_vals) == 0:
            continue
        col_min, col_max = real_vals.min(), real_vals.max()
        if np.all(real_vals == np.round(real_vals)):
            df[col] = df[col].round()
        df[col] = df[col].clip(lower=col_min, upper=col_max)
        distinct = np.sort(np.unique(real_vals))
        if len(distinct) <= 20:
            arr   = df[col].values
            idx   = np.searchsorted(distinct, arr)
            idx   = np.clip(idx, 0, len(distinct) - 1)
            idx_l = np.clip(idx - 1, 0, len(distinct) - 1)
            d_r   = np.abs(arr - distinct[idx])
            d_l   = np.abs(arr - distinct[idx_l])
            best  = np.where(d_l < d_r, idx_l, idx)
            df[col] = distinct[best]
    return df.values

# ── Load post-processed synthetic data ─────────────────────────────────────
def load_postproc_synth(gen_name):
    synth_dict = {}
    for cls in TARGET_FULL:
        safe = f"{gen_name}_{cls}".replace(" ", "_").replace("-", "_")
        p = SYNTH_DIR / f"synth_raw_{safe}.parquet"
        if p.exists():
            raw_arr = pd.read_parquet(p).values
            real_df = train_df[train_df["Label"] == cls][feat_cols]
            pp_arr  = postprocess(raw_arr, real_df)
            synth_dict[cls] = pp_arr
            print(f"  Loaded {gen_name} / {cls}: {len(pp_arr):,} rows")
        else:
            print(f"  WARNING: Missing {p}")
    return synth_dict

print("\nLoading synthetic datasets (post-processed)...")
synth_smote = load_postproc_synth("SMOTE")
synth_ctgan = load_postproc_synth("CTGAN")
synth_tvae  = load_postproc_synth("TVAE")
synth_cop   = load_postproc_synth("GaussianCopula")

# ── Helper: Capped weights computation ─────────────────────────────────────
def get_capped_weights(labels):
    counts = Counter(labels)
    n_cls  = len(all_classes)
    total  = len(labels)
    bw     = total / (n_cls * counts["Benign"])
    cap    = WEIGHT_CAP * bw
    cw_dict = {c: min(total / (n_cls * counts[c]), cap) for c in all_classes}
    # For RF: integer class keys
    rf_cw = {le.transform([c])[0]: cw_dict[c] for c in all_classes}
    # For XGB: sample weight vector
    xgb_sw = np.array([cw_dict[c] for c in labels])
    return rf_cw, xgb_sw

# ── Metric evaluator ───────────────────────────────────────────────────────
def evaluate_preds(y_true, y_pred, y_true_enc, y_pred_enc):
    cm = confusion_matrix(y_true, y_pred, labels=all_classes)
    res = {}
    
    # Per-class metrics
    f1_list_all = []
    f1_list_no_tiny = []
    for i, c in enumerate(all_classes):
        tp = cm[i, i]
        fp = cm[:, i].sum() - tp
        fn = cm[i, :].sum() - tp
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec  = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1   = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        res[c] = {"prec": prec, "rec": rec, "f1": f1}
        f1_list_all.append(f1)
        if c not in TINY_CLASSES:
            f1_list_no_tiny.append(f1)
            
    # Binary FPR on Benign
    y_pred_bin = (y_pred != "Benign").astype(int)
    tn, fp, fn, tp = confusion_matrix(y_va_bin, y_pred_bin, labels=[0, 1]).ravel()
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    
    res["macro_f1_all"]     = float(np.mean(f1_list_all))
    res["macro_f1_no_tiny"] = float(np.mean(f1_list_no_tiny))
    res["bin_fpr"]          = float(fpr)
    res["bin_tp"]           = int(tp)
    res["bin_fp"]           = int(fp)
    res["bin_fn"]           = int(fn)
    res["bin_tn"]           = int(tn)
    return res

# ── Results storage ────────────────────────────────────────────────────────
if JSON_OUT.exists():
    with open(JSON_OUT) as f:
        stored_results = json.load(f)
    print(f"Loaded existing results from {JSON_OUT}")
else:
    stored_results = {}

def save_ckpt():
    with open(JSON_OUT, "w") as f:
        json.dump(stored_results, f, indent=2)

# ── Experiment configurations ──────────────────────────────────────────────
SEEDS = [0, 1, 2, 3, 4]
CONDITIONS = ["C0_Real_Unweighted", "C1_Real_CappedWeights", "C2_Real_SMOTE",
              "C3_CTGAN_Seed0", "C4_TVAE_Seed0", "C5_Copula_Seed0"]

print("\n" + "=" * 80)
print("STARTING 5-SEED ABLATION RUN")
print("=" * 80)

for cond in CONDITIONS:
    is_diagnostic = cond in ["C3_CTGAN_Seed0", "C4_TVAE_Seed0", "C5_Copula_Seed0"]
    cond_seeds = [0] if is_diagnostic else SEEDS
    
    # Prepare training set for this condition
    if cond == "C2_Real_SMOTE":
        X_aug_list = [X_tr_base]
        y_aug_list = [y_tr_base]
        for c in TARGET_FULL:
            X_aug_list.append(synth_smote[c])
            y_aug_list.append(np.array([c] * len(synth_smote[c])))
        X_train_c = np.vstack(X_aug_list)
        y_train_c = np.concatenate(y_aug_list)
    elif cond == "C3_CTGAN_Seed0":
        X_aug_list = [X_tr_base]
        y_aug_list = [y_tr_base]
        for c in TARGET_FULL:
            X_aug_list.append(synth_ctgan[c])
            y_aug_list.append(np.array([c] * len(synth_ctgan[c])))
        X_train_c = np.vstack(X_aug_list)
        y_train_c = np.concatenate(y_aug_list)
    elif cond == "C4_TVAE_Seed0":
        X_aug_list = [X_tr_base]
        y_aug_list = [y_tr_base]
        for c in TARGET_FULL:
            X_aug_list.append(synth_tvae[c])
            y_aug_list.append(np.array([c] * len(synth_tvae[c])))
        X_train_c = np.vstack(X_aug_list)
        y_train_c = np.concatenate(y_aug_list)
    elif cond == "C5_Copula_Seed0":
        X_aug_list = [X_tr_base]
        y_aug_list = [y_tr_base]
        for c in TARGET_FULL:
            X_aug_list.append(synth_cop[c])
            y_aug_list.append(np.array([c] * len(synth_cop[c])))
        X_train_c = np.vstack(X_aug_list)
        y_train_c = np.concatenate(y_aug_list)
    else:
        X_train_c = X_tr_base
        y_train_c = y_tr_base

    # Scale training features
    sc = StandardScaler()
    X_tr_scaled = sc.fit_transform(X_train_c)
    X_va_scaled = sc.transform(X_va)
    y_tr_enc    = le.transform(y_train_c)
    
    # Compute weights if C1
    if cond == "C1_Real_CappedWeights":
        rf_cw, xgb_sw = get_capped_weights(y_train_c)
    else:
        rf_cw, xgb_sw = None, None

    if cond not in stored_results:
        stored_results[cond] = {"RF": {}, "XGB": {}}

    for seed in cond_seeds:
        seed_key = str(seed)
        
        # 1. Random Forest
        if seed_key not in stored_results[cond]["RF"]:
            t0 = time.time()
            rf = RandomForestClassifier(n_estimators=100, class_weight=rf_cw,
                                        random_state=seed, n_jobs=-1)
            rf.fit(X_tr_scaled, y_tr_enc)
            p_enc = rf.predict(X_va_scaled)
            p_lbl = le.inverse_transform(p_enc)
            m_rf  = evaluate_preds(y_va, p_lbl, y_va_enc, p_enc)
            stored_results[cond]["RF"][seed_key] = m_rf
            save_ckpt()
            print(f"[{cond}] RF Seed {seed} done in {time.time()-t0:.1f}s | "
                  f"15-MacroF1={m_rf['macro_f1_all']:.4f}  "
                  f"12-MacroF1={m_rf['macro_f1_no_tiny']:.4f}  "
                  f"FPR={m_rf['bin_fpr']:.6f}  "
                  f"Bot_F1={m_rf['Bot']['f1']:.4f}")
        else:
            print(f"[{cond}] RF Seed {seed} cached.")

        # 2. XGBoost
        if seed_key not in stored_results[cond]["XGB"]:
            t0 = time.time()
            xgb = XGBClassifier(n_estimators=100, max_depth=6,
                                random_state=seed, n_jobs=-1,
                                tree_method="hist", eval_metric="mlogloss",
                                verbosity=0)
            xgb.fit(X_tr_scaled, y_tr_enc, sample_weight=xgb_sw)
            p_enc_x = xgb.predict(X_va_scaled)
            p_lbl_x = le.inverse_transform(p_enc_x)
            m_xgb   = evaluate_preds(y_va, p_lbl_x, y_va_enc, p_enc_x)
            stored_results[cond]["XGB"][seed_key] = m_xgb
            save_ckpt()
            print(f"[{cond}] XGB Seed {seed} done in {time.time()-t0:.1f}s | "
                  f"15-MacroF1={m_xgb['macro_f1_all']:.4f}  "
                  f"12-MacroF1={m_xgb['macro_f1_no_tiny']:.4f}  "
                  f"FPR={m_xgb['bin_fpr']:.6f}  "
                  f"Bot_F1={m_xgb['Bot']['f1']:.4f}")
        else:
            print(f"[{cond}] XGB Seed {seed} cached.")

# ── Print Final Summary Tables ─────────────────────────────────────────────
def print_summary_table(model_name):
    print("\n" + "=" * 115)
    print(f"SUMMARY ABLATION TABLE: {model_name} (Validation Set, n={len(y_va):,})")
    print("=" * 115)
    print(f"{'Condition':<22} {'Seeds':<5} {'Bot F1':<16} {'XSS F1':<16} {'BruteForce F1':<16} {'15-MacroF1':<16} {'12-MacroF1':<16} {'Binary FPR':<14}")
    print("-" * 115)
    
    for cond in CONDITIONS:
        res_dict = stored_results[cond][model_name]
        seeds_run = list(res_dict.keys())
        n_s = len(seeds_run)
        
        bot_f1  = [res_dict[s]["Bot"]["f1"] for s in seeds_run]
        xss_f1  = [res_dict[s]["Web Attack - XSS"]["f1"] for s in seeds_run]
        bf_f1   = [res_dict[s]["Web Attack - Brute Force"]["f1"] for s in seeds_run]
        mac_all = [res_dict[s]["macro_f1_all"] for s in seeds_run]
        mac_no  = [res_dict[s]["macro_f1_no_tiny"] for s in seeds_run]
        fpr_val = [res_dict[s]["bin_fpr"] for s in seeds_run]
        
        if n_s > 1:
            str_bot = f"{np.mean(bot_f1):.4f}±{np.std(bot_f1):.4f}"
            str_xss = f"{np.mean(xss_f1):.4f}±{np.std(xss_f1):.4f}"
            str_bf  = f"{np.mean(bf_f1):.4f}±{np.std(bf_f1):.4f}"
            str_all = f"{np.mean(mac_all):.4f}±{np.std(mac_all):.4f}"
            str_no  = f"{np.mean(mac_no):.4f}±{np.std(mac_no):.4f}"
            str_fpr = f"{np.mean(fpr_val):.6f}±{np.std(fpr_val):.6f}"
            s_label = f"5-seed"
        else:
            str_bot = f"{bot_f1[0]:.4f}"
            str_xss = f"{xss_f1[0]:.4f}"
            str_bf  = f"{bf_f1[0]:.4f}"
            str_all = f"{mac_all[0]:.4f}"
            str_no  = f"{mac_no[0]:.4f}"
            str_fpr = f"{fpr_val[0]:.6f}"
            s_label = f"seed 0"
            
        print(f"{cond:<22} {s_label:<5} {str_bot:<16} {str_xss:<16} {str_bf:<16} {str_all:<16} {str_no:<16} {str_fpr:<14}")
    print("=" * 115)

print_summary_table("RF")
print_summary_table("XGB")

print("\nDone. Full results saved to:", JSON_OUT)
