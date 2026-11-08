"""
5-Seed Augmentation Ablation v2
================================
Addresses:
1. Seed controls all three components:
   - Benign subsample (200k rows from 1.32M benign pool)
   - SMOTE / ROS random_state
   - Model random_state (RF and XGB)
2. Merged "Web Attack (XSS + Brute Force)" class: F1 and total rows correct (out of 319).
3. Control C6 = Random Oversampling (ROS) with replacement up to C2 counts, same post-processing, 5 seeds, both models.
4. 12-class macro-F1 (tiny classes excluded) as headline metric.
5. Seed 0 diagnostics for C3 (CTGAN), C4 (TVAE), C5 (GaussianCopula).
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
os.environ["PYTHONIOENCODING"] = "utf-8"

import hashlib
import json
import time
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.metrics import confusion_matrix
from xgboost import XGBClassifier

warnings.filterwarnings("ignore")

TRAIN_PATH = Path("data/processed/splits/train.parquet")
VAL_PATH   = Path("data/processed/splits/val.parquet")
SYNTH_DIR  = Path("data/synthetic")
CKPT_DIR   = Path("reports/aug_checkpoints")
CKPT_DIR.mkdir(parents=True, exist_ok=True)
JSON_OUT   = CKPT_DIR / "ablation_5seed_v2_results.json"

EXCLUDE_COLS = {"Label", "is_attack", "MetricGroup", "row_hash"}
TARGET_FULL  = ["Bot", "Web Attack - XSS", "Web Attack - Brute Force"]
TINY_CLASSES = ["Infiltration", "Web Attack - Sql Injection", "Heartbleed"]
WEB_ATTACK_CLASSES = {"Web Attack - XSS", "Web Attack - Brute Force"}
BENIGN_SUBSAMPLE = 200000
WEIGHT_CAP = 7.85

print("Loading data splits...")
train_df = pd.read_parquet(TRAIN_PATH)
val_df   = pd.read_parquet(VAL_PATH)

feat_cols = sorted(c for c in train_df.columns if c not in EXCLUDE_COLS)
print(f"Features: {len(feat_cols)}")
print(f"Full Train: {len(train_df):,}  |  Val: {len(val_df):,}")

# Precompute global scaler and real train slices for target classes
global_scaler = StandardScaler()
train_raw_mat = train_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0).values
global_scaler.fit(train_raw_mat)

X_va = val_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0).values
y_va = val_df["Label"].values
y_va_bin = (y_va != "Benign").astype(int)

le = LabelEncoder()
le.fit(sorted(train_df["Label"].unique()))
all_classes = list(le.classes_)
y_va_enc = le.transform(y_va)

# Counts to match C2
TARGET_COUNTS = {
    "Bot": 2011,
    "Web Attack - XSS": 2543,
    "Web Attack - Brute Force": 1971
}

def get_paired_benign_subsample(seed):
    benign_sub = train_df[train_df["Label"] == "Benign"].sample(n=BENIGN_SUBSAMPLE, random_state=seed)
    sub_sha = hashlib.sha256(np.sort(benign_sub.index.values).tobytes()).hexdigest()
    print(f"  [Paired Benign Subsample] Seed {seed}: N={len(benign_sub):,}, Sorted-Index SHA256={sub_sha}")
    return benign_sub, sub_sha

def postprocess(synth_raw_arr, real_raw_df):
    df = pd.DataFrame(synth_raw_arr, columns=feat_cols)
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
        
        # 200 benign in scaled space for imblearn compatibility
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
        # Apply post-processing
        synth_pp = postprocess(synth_raw, real_df_c)
        synth_dict[cls] = synth_pp
    return synth_dict

def generate_ros_for_seed(seed):
    synth_dict = {}
    for cls in TARGET_FULL:
        n_target_synth = TARGET_COUNTS[cls]
        real_df_c = train_df[train_df["Label"] == cls][feat_cols]
        # Sample with replacement
        ros_df = real_df_c.sample(n=n_target_synth, replace=True, random_state=seed)
        ros_raw = ros_df.replace([np.inf, -np.inf], np.nan).fillna(0).values
        # Apply same post-processing
        ros_pp = postprocess(ros_raw, real_df_c)
        synth_dict[cls] = ros_pp
    return synth_dict

def load_cached_synth(gen_name):
    synth_dict = {}
    for cls in TARGET_FULL:
        safe = f"{gen_name}_{cls}".replace(" ", "_").replace("-", "_")
        p = SYNTH_DIR / f"synth_raw_{safe}.parquet"
        raw_arr = pd.read_parquet(p).values
        real_df = train_df[train_df["Label"] == cls][feat_cols]
        pp_arr  = postprocess(raw_arr, real_df)
        synth_dict[cls] = pp_arr
    return synth_dict

def get_capped_weights(labels):
    counts = Counter(labels)
    n_cls  = len(all_classes)
    total  = len(labels)
    bw     = total / (n_cls * counts["Benign"])
    cap    = WEIGHT_CAP * bw
    cw_dict = {c: min(total / (n_cls * counts[c]), cap) for c in all_classes}
    rf_cw = {le.transform([c])[0]: cw_dict[c] for c in all_classes}
    xgb_sw = np.array([cw_dict[c] for c in labels])
    return rf_cw, xgb_sw

def evaluate_preds(y_true, y_pred):
    cm = confusion_matrix(y_true, y_pred, labels=all_classes)
    res = {}
    
    # 15-class metrics
    f1_list_all = []
    f1_list_no_tiny = []
    for i, c in enumerate(all_classes):
        tp = cm[i, i]
        fp = cm[:, i].sum() - tp
        fn = cm[i, :].sum() - tp
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec  = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1   = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        res[c] = {"prec": float(prec), "rec": float(rec), "f1": float(f1)}
        f1_list_all.append(f1)
        if c not in TINY_CLASSES:
            f1_list_no_tiny.append(f1)
            
    # Binary FPR on Benign
    y_pred_bin = (y_pred != "Benign").astype(int)
    tn, fp, fn, tp = confusion_matrix(y_va_bin, y_pred_bin, labels=[0, 1]).ravel()
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    
    # Merged Web Attack (XSS + Brute Force)
    is_web_true = np.isin(y_true, list(WEB_ATTACK_CLASSES))
    is_web_pred = np.isin(y_pred, list(WEB_ATTACK_CLASSES))
    tp_web = int(np.logical_and(is_web_true, is_web_pred).sum())
    fp_web = int(np.logical_and(~is_web_true, is_web_pred).sum())
    fn_web = int(np.logical_and(is_web_true, ~is_web_pred).sum())
    prec_web = tp_web / (tp_web + fp_web) if (tp_web + fp_web) > 0 else 0.0
    rec_web  = tp_web / (tp_web + fn_web) if (tp_web + fn_web) > 0 else 0.0
    f1_web   = 2 * prec_web * rec_web / (prec_web + rec_web) if (prec_web + rec_web) > 0 else 0.0
    
    res["web_attack_merged"] = {
        "correct": tp_web,
        "total": 319,
        "prec": float(prec_web),
        "rec": float(rec_web),
        "f1": float(f1_web)
    }
    
    res["macro_f1_12"]  = float(np.mean(f1_list_no_tiny)) # HEADLINE
    res["macro_f1_15"]  = float(np.mean(f1_list_all))
    res["bin_fpr"]      = float(fpr)
    res["bin_tp"]       = int(tp)
    res["bin_fp"]       = int(fp)
    res["bin_fn"]       = int(fn)
    res["bin_tn"]       = int(tn)
    res["confusion_matrix"] = cm.tolist()
    res["labels"]           = list(all_classes)
    return res

# Load results cache if exists
if JSON_OUT.exists():
    with open(JSON_OUT) as f:
        results_store = json.load(f)
else:
    results_store = {}

def save_results():
    with open(JSON_OUT, "w") as f:
        json.dump(results_store, f, indent=2)

SEEDS = [0, 1, 2, 3, 4]
CONDITIONS = [
    "C0_Real_Unweighted",
    "C1_Real_CappedWeights",
    "C2_Real_SMOTE",
    "C6_Real_ROS",
    "C3_CTGAN_Seed0",
    "C4_TVAE_Seed0",
    "C5_Copula_Seed0"
]

print("Starting Ablation Runs...")

for cond in CONDITIONS:
    is_diag = cond in ["C3_CTGAN_Seed0", "C4_TVAE_Seed0", "C5_Copula_Seed0"]
    cond_seeds = [0] if is_diag else SEEDS
    
    if cond not in results_store:
        results_store[cond] = {"RF": {}, "XGB": {}}
        
    for seed in cond_seeds:
        seed_k = str(seed)
        
        # Check if both RF and XGB are cached for this seed
        rf_done = seed_k in results_store[cond]["RF"]
        xgb_done = seed_k in results_store[cond]["XGB"]
        if rf_done and xgb_done:
            print(f"[{cond}] Seed {seed} fully cached.")
            continue
            
        print(f"\n--- Preparing [{cond}] Seed {seed} ---")
        t_prep = time.time()
        
        # 1. Sample benign with seed (paired design)
        benign_sub, sub_sha = get_paired_benign_subsample(seed)
        attack_sub = train_df[train_df["Label"] != "Benign"]
        train_base = pd.concat([benign_sub, attack_sub], ignore_index=True)
        
        X_tr_base = train_base[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0).values
        y_tr_base = train_base["Label"].values
        
        # 2. Add synthetic / oversampled rows
        if cond == "C2_Real_SMOTE":
            synth_smote = generate_smote_for_seed(seed)
            X_list = [X_tr_base]
            y_list = [y_tr_base]
            for c in TARGET_FULL:
                X_list.append(synth_smote[c])
                y_list.append(np.array([c] * len(synth_smote[c])))
            X_train = np.vstack(X_list)
            y_train = np.concatenate(y_list)
        elif cond == "C6_Real_ROS":
            synth_ros = generate_ros_for_seed(seed)
            X_list = [X_tr_base]
            y_list = [y_tr_base]
            for c in TARGET_FULL:
                X_list.append(synth_ros[c])
                y_list.append(np.array([c] * len(synth_ros[c])))
            X_train = np.vstack(X_list)
            y_train = np.concatenate(y_list)
        elif cond == "C3_CTGAN_Seed0":
            synth_ctgan = load_cached_synth("CTGAN")
            X_list = [X_tr_base]
            y_list = [y_tr_base]
            for c in TARGET_FULL:
                X_list.append(synth_ctgan[c])
                y_list.append(np.array([c] * len(synth_ctgan[c])))
            X_train = np.vstack(X_list)
            y_train = np.concatenate(y_list)
        elif cond == "C4_TVAE_Seed0":
            synth_tvae = load_cached_synth("TVAE")
            X_list = [X_tr_base]
            y_list = [y_tr_base]
            for c in TARGET_FULL:
                X_list.append(synth_tvae[c])
                y_list.append(np.array([c] * len(synth_tvae[c])))
            X_train = np.vstack(X_list)
            y_train = np.concatenate(y_list)
        elif cond == "C5_Copula_Seed0":
            synth_cop = load_cached_synth("GaussianCopula")
            X_list = [X_tr_base]
            y_list = [y_tr_base]
            for c in TARGET_FULL:
                X_list.append(synth_cop[c])
                y_list.append(np.array([c] * len(synth_cop[c])))
            X_train = np.vstack(X_list)
            y_train = np.concatenate(y_list)
        else:
            X_train = X_tr_base
            y_train = y_tr_base
            
        print(f"  Data prep completed in {time.time()-t_prep:.1f}s. Train shape: {X_train.shape}")
        
        # Scaling
        scaler = StandardScaler()
        X_tr_sc = scaler.fit_transform(X_train)
        X_va_sc = scaler.transform(X_va)
        y_tr_enc = le.transform(y_train)
        
        # Weights
        if cond == "C1_Real_CappedWeights":
            rf_cw, xgb_sw = get_capped_weights(y_train)
        else:
            rf_cw, xgb_sw = None, None
            
        # Fit Random Forest
        if not rf_done:
            t0 = time.time()
            rf = RandomForestClassifier(n_estimators=100, class_weight=rf_cw, random_state=seed, n_jobs=-1)
            rf.fit(X_tr_sc, y_tr_enc)
            p_enc = rf.predict(X_va_sc)
            p_lbl = le.inverse_transform(p_enc)
            m_rf = evaluate_preds(y_va, p_lbl)
            m_rf["benign_subsample_sha256"] = sub_sha
            results_store[cond]["RF"][seed_k] = m_rf
            save_results()
            print(f"  [RF] Seed {seed} ({time.time()-t0:.1f}s): "
                  f"12-MacroF1={m_rf['macro_f1_12']:.4f}  "
                  f"FPR={m_rf['bin_fpr']:.6f}  "
                  f"WebMerged={m_rf['web_attack_merged']['correct']}/319 (F1={m_rf['web_attack_merged']['f1']:.4f})  "
                  f"Bot_F1={m_rf['Bot']['f1']:.4f}")
                  
        # Fit XGBoost
        if not xgb_done:
            t0 = time.time()
            xgb = XGBClassifier(n_estimators=100, max_depth=6, random_state=seed, n_jobs=-1,
                                tree_method="hist", eval_metric="mlogloss", verbosity=0)
            xgb.fit(X_tr_sc, y_tr_enc, sample_weight=xgb_sw)
            p_enc_x = xgb.predict(X_va_sc)
            p_lbl_x = le.inverse_transform(p_enc_x)
            m_xgb = evaluate_preds(y_va, p_lbl_x)
            m_xgb["benign_subsample_sha256"] = sub_sha
            results_store[cond]["XGB"][seed_k] = m_xgb
            save_results()
            print(f"  [XGB] Seed {seed} ({time.time()-t0:.1f}s): "
                  f"12-MacroF1={m_xgb['macro_f1_12']:.4f}  "
                  f"FPR={m_xgb['bin_fpr']:.6f}  "
                  f"WebMerged={m_xgb['web_attack_merged']['correct']}/319 (F1={m_xgb['web_attack_merged']['f1']:.4f})  "
                  f"Bot_F1={m_xgb['Bot']['f1']:.4f}")

print("\nAll conditions and seeds completed successfully!")
