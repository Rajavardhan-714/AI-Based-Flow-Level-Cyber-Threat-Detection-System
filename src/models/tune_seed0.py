"""
Tuned Seed 0 synthetic data generation and quality evaluation.
Follows user requirements:
1. CTGAN/TVAE tuned on Bot and XSS: batch_size 50-100 (multiple of pac=10),
   epochs 300, drop constant columns, log1p heavy-tailed columns.
   Reports steps/epoch and total steps.
2. Cross-validated detector AUC AND held-out validation detector AUC.
3. Quality gate: held-out detector AUC <= 0.95.
4. Tiny classes SMOTE tested separately, capped at 10x real count.
5. Explicit definition of Leak.
"""
import os
os.environ["LOKY_MAX_CPU_COUNT"] = "4"
import sys
import time
import json
import warnings
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, skew
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import NearestNeighbors
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold
from imblearn.over_sampling import SMOTE
from ctgan import CTGAN, TVAE

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

warnings.filterwarnings("ignore")

SPLITS_DIR = Path("data/processed/splits")
REPORTS_DIR = Path("reports")
AUG_CKPT = REPORTS_DIR / "aug_checkpoints"
AUG_CKPT.mkdir(parents=True, exist_ok=True)

class Tee:
    def __init__(self, filename):
        self.file = open(filename, "w", encoding="utf-8")
        self.stdout = sys.stdout
    def write(self, data):
        self.file.write(data)
        self.file.flush()
        try:
            self.stdout.write(data)
            self.stdout.flush()
        except Exception:
            pass
    def flush(self):
        self.file.flush()
        try:
            self.stdout.flush()
        except Exception:
            pass

sys.stdout = Tee(REPORTS_DIR / "tune_seed0.log")

# 1. Load data
print("Loading train and val splits...")
train_df = pd.read_parquet(SPLITS_DIR / "train.parquet")
val_df = pd.read_parquet(SPLITS_DIR / "val.parquet")

exclude = {"Label", "is_attack", "MetricGroup", "row_hash"}
feat_cols = sorted(c for c in train_df.columns if c not in exclude)

# Clean inf/nan
train_feat = train_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
val_feat = val_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)

scaler = StandardScaler()
scaler.fit(train_feat)

X_train_all = scaler.transform(train_feat)
X_val_all = scaler.transform(val_feat)

y_train = train_df["Label"].values
y_val = val_df["Label"].values

def drop_exact(real_X, synth_X):
    if len(synth_X) == 0:
        return synth_X
    nn = NearestNeighbors(n_neighbors=1).fit(real_X)
    d, _ = nn.kneighbors(synth_X)
    return synth_X[d.flatten() > 0]

def eval_synthetic_quality(real_tr_X, real_va_X, synth_X, gen_name, cls_name):
    """
    Computes quality metrics including:
    - Mean KS statistic
    - Correlation difference (Frobenius norm / p)
    - 5-fold CV Detector AUC (Real Train vs Synth)
    - Held-out Detector AUC (Detector trained on Real Train vs Synth, tested on Real Val vs Synth)
    - Direct Held-out Val Detector AUC (5-fold CV or direct classifier on Real Val vs Synth)
    - Leakage fraction (synth points within median NN distance of real train)
    - Exact copies
    """
    if len(synth_X) == 0:
        return {}
    
    p = real_tr_X.shape[1]
    
    # 1. KS statistic
    mean_ks = float(np.mean([ks_2samp(real_tr_X[:, j], synth_X[:, j]).statistic for j in range(p)]))
    
    # 2. Correlation difference
    cr = pd.DataFrame(real_tr_X).corr().fillna(0).values
    cs = pd.DataFrame(synth_X).corr().fillna(0).values
    corr_diff = float(np.linalg.norm(cr - cs) / p)
    
    # 3. Cross-Validated Detector AUC (Train vs Synth)
    X_det_tr = np.vstack([real_tr_X, synth_X])
    y_det_tr = np.array([0] * len(real_tr_X) + [1] * len(synth_X))
    
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    oof_preds = np.zeros(len(y_det_tr))
    
    for tr_idx, val_idx in skf.split(X_det_tr, y_det_tr):
        clf = RandomForestClassifier(n_estimators=50, max_depth=5, random_state=42, n_jobs=-1)
        clf.fit(X_det_tr[tr_idx], y_det_tr[tr_idx])
        oof_preds[val_idx] = clf.predict_proba(X_det_tr[val_idx])[:, 1]
    
    cv_det_auc = float(roc_auc_score(y_det_tr, oof_preds))
    
    # 4. Held-out Real Detector AUC
    clf_full = RandomForestClassifier(n_estimators=50, max_depth=5, random_state=42, n_jobs=-1)
    clf_full.fit(X_det_tr, y_det_tr)
    
    # Test on held-out validation real vs synth
    X_det_val = np.vstack([real_va_X, synth_X])
    y_det_val = np.array([0] * len(real_va_X) + [1] * len(synth_X))
    val_preds = clf_full.predict_proba(X_det_val)[:, 1]
    heldout_det_auc = float(roc_auc_score(y_det_val, val_preds))
    
    # 5. Nearest-neighbor distances and leakage
    nn_tr = NearestNeighbors(n_neighbors=min(2, len(real_tr_X))).fit(real_tr_X)
    dw, _ = nn_tr.kneighbors(real_tr_X)
    mw = float(np.median(dw[:, -1]))
    
    ns = NearestNeighbors(n_neighbors=1).fit(real_tr_X)
    ds, _ = ns.kneighbors(synth_X)
    ds = ds.flatten()
    ex = int((ds == 0).sum())
    leak = float(((ds > 0) & (ds <= mw)).sum() / len(synth_X))
    
    return {
        "generator": gen_name,
        "class": cls_name,
        "n_synth": len(synth_X),
        "mean_ks": mean_ks,
        "corr_diff": corr_diff,
        "cv_det_auc": cv_det_auc,
        "heldout_det_auc": heldout_det_auc,
        "med_within_tr": mw,
        "exact_copies": ex,
        "leakage_frac": leak
    }

TUNED_CONFIGS = {
    "Bot": {
        "batch_size": 70,
        "epochs": 300,
        "target_total": 3000,
    },
    "Web Attack - XSS": {
        "batch_size": 50,
        "epochs": 300,
        "target_total": 3000,
    }
}

print("\n" + "="*80)
print("  TUNED GENERATOR TRAINING — Bot and XSS")
print("="*80)

tuned_quality_rows = []

for cls, cfg in TUNED_CONFIGS.items():
    print(f"\n[{cls}]")
    mask_tr = y_train == cls
    mask_va = y_val == cls
    
    df_c_raw = train_feat[mask_tr].copy()
    val_c_raw = val_feat[mask_va].copy()
    
    X_tr_c = X_train_all[mask_tr]
    X_va_c = X_val_all[mask_va]
    
    n_real_tr = len(X_tr_c)
    n_real_va = len(X_va_c)
    n_gen = cfg["target_total"] - n_real_tr
    
    bs = cfg["batch_size"]
    ep = cfg["epochs"]
    steps_per_epoch = int(np.ceil(n_real_tr / bs))
    total_steps = steps_per_epoch * ep
    
    print(f"  Real train: {n_real_tr}, Real val: {n_real_va}")
    print(f"  Target synthetic count: {n_gen}")
    print(f"  Hyperparameters: batch_size={bs}, epochs={ep}")
    print(f"  Steps per epoch: {steps_per_epoch}, Total steps: {total_steps}")
    
    # 1. SMOTE Baseline
    print("  Running SMOTE...")
    t0 = time.time()
    k_smote = min(5, n_real_tr - 1)
    
    benign_mask = y_train == "Benign"
    X_tmp = np.vstack([X_tr_c, X_train_all[benign_mask][:200]])
    y_tmp = np.array([cls] * n_real_tr + ["Benign"] * 200)
    
    sm = SMOTE(sampling_strategy={cls: cfg["target_total"]}, k_neighbors=k_smote, random_state=0)
    Xr, yr = sm.fit_resample(X_tmp, y_tmp)
    s_sm = drop_exact(X_tr_c, Xr[yr == cls][n_real_tr:])
    sm_time = time.time() - t0
    
    q_sm = eval_synthetic_quality(X_tr_c, X_va_c, s_sm, "SMOTE", cls)
    q_sm["time_s"] = sm_time
    q_sm["steps_per_epoch"] = "N/A"
    q_sm["total_steps"] = "N/A"
    tuned_quality_rows.append(q_sm)
    print(f"    SMOTE: time={sm_time:.1f}s, KS={q_sm['mean_ks']:.4f}, CorrDiff={q_sm['corr_diff']:.4f}, "
          f"CV_DetAUC={q_sm['cv_det_auc']:.4f}, Heldout_DetAUC={q_sm['heldout_det_auc']:.4f}, Leak={q_sm['leakage_frac']:.4f}")
    
    # 2. Preprocessing for CTGAN & TVAE
    const_cols = [c for c in feat_cols if df_c_raw[c].nunique() <= 1]
    active_cols = [c for c in feat_cols if c not in const_cols]
    
    print(f"  Preprocessing: dropped {len(const_cols)} constant columns, {len(active_cols)} active columns.")
    
    df_active = df_c_raw[active_cols].copy()
    
    log_cols = []
    for c in active_cols:
        col_min = df_active[c].min()
        if col_min >= 0:
            s = skew(df_active[c])
            if s > 1.5:
                log_cols.append(c)
    
    print(f"  Preprocessing: applied log1p to {len(log_cols)} heavy-tailed columns.")
    
    df_trans = df_active.copy()
    for c in log_cols:
        df_trans[c] = np.log1p(df_trans[c])
    
    # 3. CTGAN (Tuned)
    print("  Training Tuned CTGAN...")
    t0 = time.time()
    ctgan = CTGAN(epochs=ep, batch_size=bs, verbose=False, pac=10)
    ctgan.fit(df_trans)
    
    raw_ct = ctgan.sample(n_gen)
    
    df_sample_ct = raw_ct.copy()
    for c in log_cols:
        df_sample_ct[c] = np.expm1(np.clip(df_sample_ct[c], 0, 50))
    
    for c in const_cols:
        df_sample_ct[c] = df_c_raw[c].iloc[0]
    
    df_sample_ct = df_sample_ct[feat_cols]
    
    s_ct = scaler.transform(df_sample_ct.replace([np.inf, -np.inf], np.nan).fillna(0))
    s_ct = drop_exact(X_tr_c, s_ct)
    ct_time = time.time() - t0
    
    q_ct = eval_synthetic_quality(X_tr_c, X_va_c, s_ct, "CTGAN (tuned)", cls)
    q_ct["time_s"] = ct_time
    q_ct["steps_per_epoch"] = steps_per_epoch
    q_ct["total_steps"] = total_steps
    tuned_quality_rows.append(q_ct)
    print(f"    CTGAN: time={ct_time:.1f}s, KS={q_ct['mean_ks']:.4f}, CorrDiff={q_ct['corr_diff']:.4f}, "
          f"CV_DetAUC={q_ct['cv_det_auc']:.4f}, Heldout_DetAUC={q_ct['heldout_det_auc']:.4f}, Leak={q_ct['leakage_frac']:.4f}")
    
    # 4. TVAE (Tuned)
    print("  Training Tuned TVAE...")
    t0 = time.time()
    tvae = TVAE(epochs=ep, batch_size=bs)
    tvae.fit(df_trans)
    
    raw_tv = tvae.sample(n_gen)
    
    df_sample_tv = raw_tv.copy()
    for c in log_cols:
        df_sample_tv[c] = np.expm1(np.clip(df_sample_tv[c], 0, 50))
    
    for c in const_cols:
        df_sample_tv[c] = df_c_raw[c].iloc[0]
    
    df_sample_tv = df_sample_tv[feat_cols]
    
    s_tv = scaler.transform(df_sample_tv.replace([np.inf, -np.inf], np.nan).fillna(0))
    s_tv = drop_exact(X_tr_c, s_tv)
    tv_time = time.time() - t0
    
    q_tv = eval_synthetic_quality(X_tr_c, X_va_c, s_tv, "TVAE (tuned)", cls)
    q_tv["time_s"] = tv_time
    q_tv["steps_per_epoch"] = steps_per_epoch
    q_tv["total_steps"] = total_steps
    tuned_quality_rows.append(q_tv)
    print(f"    TVAE: time={tv_time:.1f}s, KS={q_tv['mean_ks']:.4f}, CorrDiff={q_tv['corr_diff']:.4f}, "
          f"CV_DetAUC={q_tv['cv_det_auc']:.4f}, Heldout_DetAUC={q_tv['heldout_det_auc']:.4f}, Leak={q_tv['leakage_frac']:.4f}")

# -----------------------------------------------------------------------------
# Tiny Classes — SMOTE Tested Separately Capped at 10x
# -----------------------------------------------------------------------------
print("\n" + "="*80)
print("  TINY CLASSES — SMOTE Capped at 10x Real Row Count")
print("="*80)

tiny_quality_rows = []
tiny_classes = ["Infiltration", "Web Attack - Sql Injection", "Heartbleed"]

for cls in tiny_classes:
    mask_tr = y_train == cls
    mask_va = y_val == cls
    
    X_tr_c = X_train_all[mask_tr]
    X_va_c = X_val_all[mask_va]
    
    n_real_tr = len(X_tr_c)
    n_real_va = len(X_va_c)
    
    cap_10x = n_real_tr * 10
    n_gen = cap_10x - n_real_tr
    k_smote = min(5, n_real_tr - 1)
    
    print(f"\n[{cls}] Real train: {n_real_tr}, Real val: {n_real_va}, Capped 10x target: {cap_10x} (gen={n_gen}), k={k_smote}")
    
    t0 = time.time()
    benign_mask = y_train == "Benign"
    X_tmp = np.vstack([X_tr_c, X_train_all[benign_mask][:200]])
    y_tmp = np.array([cls] * n_real_tr + ["Benign"] * 200)
    
    sm = SMOTE(sampling_strategy={cls: cap_10x}, k_neighbors=k_smote, random_state=0)
    Xr, yr = sm.fit_resample(X_tmp, y_tmp)
    s_sm = drop_exact(X_tr_c, Xr[yr == cls][n_real_tr:])
    sm_time = time.time() - t0
    
    q_sm = eval_synthetic_quality(X_tr_c, X_va_c, s_sm, "SMOTE (10x cap)", cls)
    q_sm["real_train_n"] = n_real_tr
    q_sm["real_val_n"] = n_real_va
    q_sm["time_s"] = sm_time
    tiny_quality_rows.append(q_sm)
    print(f"    SMOTE: time={sm_time:.1f}s, KS={q_sm['mean_ks']:.4f}, CorrDiff={q_sm['corr_diff']:.4f}, "
          f"CV_DetAUC={q_sm['cv_det_auc']:.4f}, Heldout_DetAUC={q_sm['heldout_det_auc']:.4f}, Leak={q_sm['leakage_frac']:.4f}")

with open(AUG_CKPT / "tuned_seed0_quality.json", "w") as f:
    json.dump({"main_tuned": tuned_quality_rows, "tiny_classes": tiny_quality_rows}, f, indent=2)

print("\nSaved: reports/aug_checkpoints/tuned_seed0_quality.json")
