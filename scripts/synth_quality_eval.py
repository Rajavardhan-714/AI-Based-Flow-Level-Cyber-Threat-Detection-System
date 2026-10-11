"""
Synthetic Data Quality Evaluation — Fresh From-Scratch Pipeline (v2)
=====================================================================
Fixes vs v1:
  - SMOTE runs in GLOBAL SCALED SPACE; synthetic rows are inverse-transformed
    back to raw feature space before any quality check. All KS and detector
    metrics are computed in raw space (scale-invariant). NN leakage uses
    global-scaled space.
  - Per-generator-per-class checkpointing: skips generation if the raw
    parquet already exists on disk (restart-safe).
  - Detached-safe: all results accumulated in JSON on disk after each class.

Detector protocol:
  Split synth into disjoint halves A and B (seed 42).
  Train on [real_train_raw, synth_A_raw].
  Test  on [real_val_raw,   synth_B_raw].    <- Gate AUC (≤ 0.95)
  Also: 5-fold CV AUC on [real_train_raw, synth_A_raw].
  Top-10 feature importances from held-out model.

Post-processing (applied to raw space; reported before AND after):
  (a) Round integer-valued columns (integer in real class train data).
  (b) Clip to per-class real-train min/max.
  (c) Snap columns with ≤20 distinct real values to nearest observed value.
  Report: n_int_cols, n_snap_cols, cells_rounded, cells_clipped,
          cells_snapped, frac_cells_changed.

SMOTE protocol:
  1. Scale real class train rows + 200 Benign rows with GLOBAL scaler.
  2. Run SMOTE in scaled space (k_neighbors=min(5,n_real-1)).
  3. Inverse-transform newly generated scaled rows → raw feature space.
  4. All quality checks operate in raw space from here on.

Tiny classes (Infiltration, SQL Injection, Heartbleed):
  SMOTE case study only. No PASS/FAIL gate. No GAN.

Outputs:
  data/synthetic/synth_raw_<GEN>_<CLS>.parquet   — raw (unscaled) arrays
  data/synthetic/global_scaler.joblib
  reports/aug_checkpoints/synth_quality_fresh.json

Usage (detached):
  Start-Process -NoNewWindow .venv\\Scripts\\python.exe `
    -ArgumentList "scripts/synth_quality_eval.py" `
    -RedirectStandardOutput reports/aug_checkpoints/synth_quality_log.txt `
    -RedirectStandardError  reports/aug_checkpoints/synth_quality_err.txt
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
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, skew
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler
from imblearn.over_sampling import SMOTE
from ctgan import CTGAN, TVAE
from sdv.single_table import GaussianCopulaSynthesizer
from sdv.metadata import SingleTableMetadata

warnings.filterwarnings("ignore")

# ── Paths ──────────────────────────────────────────────────────────────────
TRAIN_PATH = Path("data/processed/splits/train.parquet")
VAL_PATH   = Path("data/processed/splits/val.parquet")
SYNTH_DIR  = Path("data/synthetic")
CKPT_DIR   = Path("reports/aug_checkpoints")
JSON_OUT   = CKPT_DIR / "synth_quality_fresh.json"
SYNTH_DIR.mkdir(parents=True, exist_ok=True)
CKPT_DIR.mkdir(parents=True, exist_ok=True)

# ── Constants ──────────────────────────────────────────────────────────────
EXCLUDE_COLS   = {"Label", "is_attack", "MetricGroup", "row_hash"}
TARGET_FULL    = ["Bot", "Web Attack - XSS", "Web Attack - Brute Force"]
TARGET_TINY    = ["Infiltration", "Web Attack - Sql Injection", "Heartbleed"]
MAX_SYNTH      = 3000
CTGAN_BS       = 50      # multiple of pac=10
CTGAN_EPOCHS   = 300
TVAE_BS        = 50
TVAE_EPOCHS    = 300
GC_SKEW_THRESH = 1.5
SNAP_THRESHOLD = 20
GATE_AUC       = 0.95

# ── Load data ──────────────────────────────────────────────────────────────
print("=" * 72)
print("Loading train / val splits (raw, unscaled)...")
train_df = pd.read_parquet(TRAIN_PATH)
val_df   = pd.read_parquet(VAL_PATH)
feat_cols = sorted(c for c in train_df.columns if c not in EXCLUDE_COLS)
print(f"Feature columns : {len(feat_cols)}")
print(f"Train rows      : {len(train_df):,}  |  Val rows: {len(val_df):,}")

train_raw = train_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
val_raw   = val_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
y_train   = train_df["Label"].values
y_val     = val_df["Label"].values

# Global scaler — fit on ALL train rows
global_scaler = StandardScaler()
global_scaler.fit(train_raw)
X_train_sc = global_scaler.transform(train_raw)  # used for NN leakage + SMOTE
X_val_sc   = global_scaler.transform(val_raw)
joblib.dump(global_scaler, SYNTH_DIR / "global_scaler.joblib")
print("Global scaler saved to data/synthetic/global_scaler.joblib")


# ── Post-processing ────────────────────────────────────────────────────────
def postprocess(synth_raw_arr: np.ndarray,
                real_raw_df: pd.DataFrame) -> tuple:
    """
    Apply post-proc steps a/b/c in RAW feature space.
    Returns (processed_ndarray, change_report_dict).
    """
    df   = pd.DataFrame(synth_raw_arr, columns=feat_cols)
    orig = df.values.copy()
    cols_rounded, cols_clipped, cols_snapped = [], [], []

    for j, col in enumerate(feat_cols):
        real_vals = real_raw_df[col].dropna().values.astype(float)
        if len(real_vals) == 0:
            continue
        col_min, col_max = real_vals.min(), real_vals.max()

        # (a) Round if real column is integer-valued
        if np.all(real_vals == np.round(real_vals)):
            df[col] = df[col].round()
            cols_rounded.append(col)

        # (b) Clip to per-class real train min/max
        before_clip = df[col].values.copy()
        df[col] = df[col].clip(lower=col_min, upper=col_max)
        if not np.array_equal(before_clip, df[col].values):
            cols_clipped.append(col)

        # (c) Snap to nearest real value if ≤ SNAP_THRESHOLD distinct values
        distinct = np.sort(np.unique(real_vals))
        if len(distinct) <= SNAP_THRESHOLD:
            arr   = df[col].values
            idx   = np.searchsorted(distinct, arr)
            idx   = np.clip(idx, 0, len(distinct) - 1)
            idx_l = np.clip(idx - 1, 0, len(distinct) - 1)
            d_r   = np.abs(arr - distinct[idx])
            d_l   = np.abs(arr - distinct[idx_l])
            best  = np.where(d_l < d_r, idx_l, idx)
            df[col] = distinct[best]
            cols_snapped.append(col)

    processed = df.values
    changed   = (processed != orig)

    def _count(cols):
        if not cols:
            return 0
        return int(changed[:, [feat_cols.index(c) for c in cols]].sum())

    report = {
        "n_int_cols":         len(cols_rounded),
        "n_snap_cols":        len(cols_snapped),
        "cells_rounded":      _count(cols_rounded),
        "cells_clipped":      _count(cols_clipped),
        "cells_snapped":      _count(cols_snapped),
        "total_cells":        int(orig.size),
        "frac_cells_changed": float(changed.sum()) / orig.size,
        "cols_rounded":       cols_rounded,
        "cols_clipped":       cols_clipped,
        "cols_snapped":       cols_snapped,
    }
    return processed, report


# ── Quality evaluation ─────────────────────────────────────────────────────
def eval_quality(real_tr_raw, real_va_raw, synth_raw,
                 real_tr_sc,  real_va_sc,  synth_sc,
                 gen_name, cls_name) -> dict:
    """
    All KS and detector metrics in RAW space.
    NN leakage in global-SCALED space.
    Detector: disjoint synth halves A / B.
    """
    n, p = synth_raw.shape

    # KS (raw)
    ks_per_col = [(feat_cols[j],
                   float(ks_2samp(real_tr_raw[:, j], synth_raw[:, j]).statistic))
                  for j in range(p)]
    mean_ks = float(np.mean([v for _, v in ks_per_col]))
    worst10  = sorted(ks_per_col, key=lambda x: x[1], reverse=True)[:10]

    # Correlation diff (raw)
    cr        = pd.DataFrame(real_tr_raw).corr().fillna(0).values
    cs        = pd.DataFrame(synth_raw).corr().fillna(0).values
    corr_diff = float(np.linalg.norm(cr - cs) / p)

    # Disjoint halves
    rng  = np.random.default_rng(42)
    perm = rng.permutation(n)
    half = n // 2
    idx_a, idx_b = perm[:half], perm[half:]

    X_tr_det = np.vstack([real_tr_raw, synth_raw[idx_a]])
    y_tr_det = np.array([0] * len(real_tr_raw) + [1] * len(idx_a))
    X_ho_det = np.vstack([real_va_raw, synth_raw[idx_b]])
    y_ho_det = np.array([0] * len(real_va_raw) + [1] * len(idx_b))

    # 5-fold CV AUC on training portion
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    oof = np.zeros(len(y_tr_det))
    for tr_i, va_i in skf.split(X_tr_det, y_tr_det):
        clf = RandomForestClassifier(n_estimators=100, max_depth=6,
                                     random_state=42, n_jobs=-1)
        clf.fit(X_tr_det[tr_i], y_tr_det[tr_i])
        oof[va_i] = clf.predict_proba(X_tr_det[va_i])[:, 1]
    cv_auc = float(roc_auc_score(y_tr_det, oof))

    # Held-out AUC (gate metric)
    clf_full = RandomForestClassifier(n_estimators=100, max_depth=6,
                                      random_state=42, n_jobs=-1)
    clf_full.fit(X_tr_det, y_tr_det)
    ho_preds = clf_full.predict_proba(X_ho_det)[:, 1]
    ho_auc   = float(roc_auc_score(y_ho_det, ho_preds))

    # Top-10 feature importances
    top10_idx = np.argsort(clf_full.feature_importances_)[::-1][:10]
    top10_fi  = [(feat_cols[i], float(clf_full.feature_importances_[i]))
                 for i in top10_idx]

    # NN leakage in SCALED space
    nn_tr = NearestNeighbors(n_neighbors=min(2, len(real_tr_sc))).fit(real_tr_sc)
    dw, _ = nn_tr.kneighbors(real_tr_sc)
    mw    = float(np.median(dw[:, -1]))
    ds, _ = NearestNeighbors(n_neighbors=1).fit(real_tr_sc).kneighbors(synth_sc)
    ds    = ds.flatten()
    ex    = int((ds == 0).sum())
    leak  = float(((ds > 0) & (ds <= mw)).sum() / n)

    return {
        "generator": gen_name, "class": cls_name, "n_synth": n,
        "mean_ks": mean_ks, "worst_10_ks": worst10, "corr_diff": corr_diff,
        "cv_det_auc": cv_auc, "heldout_det_auc": ho_auc,
        "top10_feat_importance": top10_fi,
        "med_within_tr_sc": mw, "exact_copies_sc": ex, "leakage_frac_sc": leak,
    }


def drop_exact_raw(real_raw, synth_raw):
    if len(synth_raw) == 0:
        return synth_raw
    nn = NearestNeighbors(n_neighbors=1).fit(real_raw)
    d, _ = nn.kneighbors(synth_raw)
    return synth_raw[d.flatten() > 0]


# ── Checkpointed save / load ───────────────────────────────────────────────
def synth_parquet_path(gen_name, cls_name) -> Path:
    safe = f"{gen_name}_{cls_name}".replace(" ", "_").replace("-", "_")
    return SYNTH_DIR / f"synth_raw_{safe}.parquet"


def load_checkpoint(gen_name, cls_name):
    """Return cached raw ndarray if parquet exists, else None."""
    p = synth_parquet_path(gen_name, cls_name)
    if p.exists():
        print(f"  [CHECKPOINT] Loading cached synth from {p}")
        return pd.read_parquet(p).values
    return None


def save_checkpoint(gen_name, cls_name, synth_raw_arr):
    p = synth_parquet_path(gen_name, cls_name)
    pd.DataFrame(synth_raw_arr, columns=feat_cols).to_parquet(p, index=False)
    print(f"  Saved checkpoint: {p}")


# Running results list — loaded from JSON if it exists (restart-safe)
def _serial(obj):
    if isinstance(obj, np.integer):  return int(obj)
    if isinstance(obj, np.floating): return float(obj)
    if isinstance(obj, np.ndarray):  return obj.tolist()
    raise TypeError(type(obj))

if JSON_OUT.exists():
    with open(JSON_OUT) as f:
        all_results = json.load(f)
    print(f"Loaded {len(all_results)} existing results from {JSON_OUT}")
else:
    all_results = []


def save_results():
    with open(JSON_OUT, "w") as f:
        json.dump(all_results, f, indent=2, default=_serial)


def already_evaluated(gen_name, cls_name, stage):
    return any(
        r.get("gen") == gen_name and r.get("cls") == cls_name
        and r.get("stage") == stage
        for r in all_results
    )


def run_and_evaluate(gen_name, cls_name, synth_raw_arr):
    """Evaluate before and after post-proc. Append to all_results."""
    mask_tr = y_train == cls_name
    mask_va = y_val   == cls_name
    real_tr_raw = train_raw[mask_tr].values
    real_va_raw = val_raw[mask_va].values
    real_tr_sc  = X_train_sc[mask_tr]
    real_va_sc  = X_val_sc[mask_va]

    synth_clean = drop_exact_raw(real_tr_raw, synth_raw_arr)
    if len(synth_clean) < 20:
        print(f"  WARNING: only {len(synth_clean)} rows after dedup — skipping.")
        return

    synth_sc = global_scaler.transform(
        pd.DataFrame(synth_clean, columns=feat_cols)
        .replace([np.inf, -np.inf], np.nan).fillna(0))

    # ── BEFORE post-proc ──
    if not already_evaluated(gen_name, cls_name, "before_postproc"):
        print(f"  Evaluating BEFORE post-proc (n={len(synth_clean)})...")
        q_b = eval_quality(real_tr_raw, real_va_raw, synth_clean,
                           real_tr_sc, real_va_sc, synth_sc,
                           gen_name, cls_name)
        q_b["stage"] = "before_postproc"
        gb = "PASS" if q_b["heldout_det_auc"] <= GATE_AUC else "FAIL"
        print(f"  BEFORE  KS={q_b['mean_ks']:.4f}  CV={q_b['cv_det_auc']:.4f}  "
              f"HO={q_b['heldout_det_auc']:.4f}  Leak={q_b['leakage_frac_sc']:.4f}  [{gb}]")
        all_results.append({"gen": gen_name, "cls": cls_name, **q_b})
        save_results()

    # ── Post-processing ──
    real_tr_df  = pd.DataFrame(real_tr_raw, columns=feat_cols)
    synth_pp, pp_report = postprocess(synth_clean, real_tr_df)
    synth_pp    = drop_exact_raw(real_tr_raw, synth_pp)
    synth_pp_sc = global_scaler.transform(
        pd.DataFrame(synth_pp, columns=feat_cols)
        .replace([np.inf, -np.inf], np.nan).fillna(0))

    # ── AFTER post-proc ──
    if not already_evaluated(gen_name, cls_name, "after_postproc"):
        print(f"  Evaluating AFTER  post-proc (n={len(synth_pp)})...")
        q_a = eval_quality(real_tr_raw, real_va_raw, synth_pp,
                           real_tr_sc, real_va_sc, synth_pp_sc,
                           gen_name, cls_name)
        q_a["stage"] = "after_postproc"
        q_a["postproc_report"] = pp_report
        ga = "PASS" if q_a["heldout_det_auc"] <= GATE_AUC else "FAIL"
        print(f"  AFTER   KS={q_a['mean_ks']:.4f}  CV={q_a['cv_det_auc']:.4f}  "
              f"HO={q_a['heldout_det_auc']:.4f}  Leak={q_a['leakage_frac_sc']:.4f}  [{ga}]")
        print(f"          cells_changed={pp_report['frac_cells_changed']:.2%}  "
              f"int_cols={pp_report['n_int_cols']}  snap_cols={pp_report['n_snap_cols']}")
        print(f"  Top-10 feat importances (held-out detector, AFTER post-proc):")
        for feat, imp in q_a["top10_feat_importance"]:
            print(f"    {feat:<42}: {imp:.4f}")
        all_results.append({"gen": gen_name, "cls": cls_name, **q_a})
        save_results()


# ══════════════════════════════════════════════════════════════════════════
# 1. SMOTE — runs in GLOBAL SCALED SPACE, inverse-transforms to raw
# ══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 72)
print("1. SMOTE  (scaled-space interpolation → inverse-transform → raw)")
print("=" * 72)

for cls in TARGET_FULL + TARGET_TINY:
    mask_tr = y_train == cls
    n_real  = int(mask_tr.sum())
    n_target = MAX_SYNTH
    k       = min(5, n_real - 1)
    is_tiny = cls in TARGET_TINY
    print(f"\n[SMOTE / {cls}]  real={n_real}  target={n_target}  "
          f"k_neighbors={k}  {'[TINY]' if is_tiny else ''}")

    if k <= 0:
        print("  Too few samples for SMOTE. Skipping.")
        continue

    cached = load_checkpoint("SMOTE", cls)
    if cached is None:
        # SMOTE in global scaled space
        real_tr_sc_c  = X_train_sc[mask_tr]
        benign_sc     = X_train_sc[y_train == "Benign"][:200]
        X_tmp_sc = np.vstack([real_tr_sc_c, benign_sc])
        y_tmp    = np.array([cls] * n_real + ["Benign"] * len(benign_sc))

        t0 = time.time()
        sm = SMOTE(sampling_strategy={cls: n_target}, k_neighbors=k, random_state=42)
        X_res_sc, y_res = sm.fit_resample(X_tmp_sc, y_tmp)
        # New (synthetic) rows only, in scaled space
        smote_sc = X_res_sc[y_res == cls][n_real:]
        # Inverse-transform to raw space
        smote_raw = global_scaler.inverse_transform(
            pd.DataFrame(smote_sc, columns=feat_cols))
        smote_raw_arr = np.asarray(smote_raw)
        print(f"  Generated {len(smote_raw_arr)} rows in {time.time()-t0:.1f}s "
              f"(scaled→raw via global_scaler.inverse_transform)")
        save_checkpoint("SMOTE", cls, smote_raw_arr)
        cached = smote_raw_arr
    else:
        smote_raw_arr = cached

    if is_tiny:
        real_tr_raw_c = train_raw[mask_tr].values
        synth_clean   = drop_exact_raw(real_tr_raw_c, smote_raw_arr)
        real_va_raw_c = val_raw[y_val == cls].values
        ks_vals = [ks_2samp(real_tr_raw_c[:, j], synth_clean[:, j]).statistic
                   for j in range(len(feat_cols))]
        print(f"  [TINY case study]  n_synth={len(synth_clean)}  "
              f"real_val_n={len(real_va_raw_c)}  mean_ks={np.mean(ks_vals):.4f}  "
              f"[no gate — val n too small]")
        if not any(r.get("gen") == "SMOTE" and r.get("cls") == cls
                   and r.get("tiny_case_study") for r in all_results):
            all_results.append({
                "gen": "SMOTE", "cls": cls, "tiny_case_study": True,
                "n_synth": len(synth_clean), "real_train_n": n_real,
                "real_val_n": len(real_va_raw_c),
                "mean_ks": float(np.mean(ks_vals)),
            })
            save_results()
    else:
        if not (already_evaluated("SMOTE", cls, "before_postproc") and
                already_evaluated("SMOTE", cls, "after_postproc")):
            run_and_evaluate("SMOTE", cls, smote_raw_arr)
        else:
            print("  [CHECKPOINT] Already evaluated. Skipping.")


# ══════════════════════════════════════════════════════════════════════════
# 2. CTGAN — TARGET_FULL
# ══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 72)
print("2. CTGAN  (trained on raw class data)")
print("=" * 72)

for cls in TARGET_FULL:
    mask_tr = y_train == cls
    n_real  = int(mask_tr.sum())
    n_gen   = MAX_SYNTH - n_real
    if n_gen <= 0:
        print(f"\n[CTGAN / {cls}]  already at target. Skipping.")
        continue

    print(f"\n[CTGAN / {cls}]  real={n_real}  n_gen={n_gen}")
    cached = load_checkpoint("CTGAN", cls)
    if cached is None:
        df_c = train_raw[mask_tr].reset_index(drop=True)
        const_cols  = [c for c in feat_cols if df_c[c].nunique() <= 1]
        active_cols = [c for c in feat_cols if c not in const_cols]
        steps_epoch = max(1, n_real // CTGAN_BS)
        total_steps = steps_epoch * CTGAN_EPOCHS
        print(f"  batch_size={CTGAN_BS}  epochs={CTGAN_EPOCHS}  "
              f"steps/epoch={steps_epoch}  total_steps={total_steps}  "
              f"const_dropped={len(const_cols)}")

        t0 = time.time()
        ctgan = CTGAN(epochs=CTGAN_EPOCHS, batch_size=CTGAN_BS, verbose=False)
        ctgan.fit(df_c[active_cols])
        raw_ct = ctgan.sample(n_gen)
        for c in const_cols:
            raw_ct[c] = df_c[c].iloc[0]
        raw_ct_arr = raw_ct[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0).values
        print(f"  Fit + sample done in {time.time()-t0:.1f}s")
        save_checkpoint("CTGAN", cls, raw_ct_arr)
        cached = raw_ct_arr

    if not (already_evaluated("CTGAN", cls, "before_postproc") and
            already_evaluated("CTGAN", cls, "after_postproc")):
        run_and_evaluate("CTGAN", cls, cached)
    else:
        print("  [CHECKPOINT] Already evaluated. Skipping.")


# ══════════════════════════════════════════════════════════════════════════
# 3. TVAE — TARGET_FULL
# ══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 72)
print("3. TVAE  (trained on raw class data)")
print("=" * 72)

for cls in TARGET_FULL:
    mask_tr = y_train == cls
    n_real  = int(mask_tr.sum())
    n_gen   = MAX_SYNTH - n_real
    if n_gen <= 0:
        print(f"\n[TVAE / {cls}]  already at target. Skipping.")
        continue

    print(f"\n[TVAE / {cls}]  real={n_real}  n_gen={n_gen}")
    cached = load_checkpoint("TVAE", cls)
    if cached is None:
        df_c = train_raw[mask_tr].reset_index(drop=True)
        const_cols  = [c for c in feat_cols if df_c[c].nunique() <= 1]
        active_cols = [c for c in feat_cols if c not in const_cols]
        steps_epoch = max(1, n_real // TVAE_BS)
        total_steps = steps_epoch * TVAE_EPOCHS
        print(f"  batch_size={TVAE_BS}  epochs={TVAE_EPOCHS}  "
              f"steps/epoch={steps_epoch}  total_steps={total_steps}  "
              f"const_dropped={len(const_cols)}")

        t0 = time.time()
        tvae = TVAE(epochs=TVAE_EPOCHS, batch_size=TVAE_BS)
        tvae.fit(df_c[active_cols])
        raw_tv = tvae.sample(n_gen)
        for c in const_cols:
            raw_tv[c] = df_c[c].iloc[0]
        raw_tv_arr = raw_tv[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0).values
        print(f"  Fit + sample done in {time.time()-t0:.1f}s")
        save_checkpoint("TVAE", cls, raw_tv_arr)
        cached = raw_tv_arr

    if not (already_evaluated("TVAE", cls, "before_postproc") and
            already_evaluated("TVAE", cls, "after_postproc")):
        run_and_evaluate("TVAE", cls, cached)
    else:
        print("  [CHECKPOINT] Already evaluated. Skipping.")


# ══════════════════════════════════════════════════════════════════════════
# 4. GaussianCopula — TARGET_FULL
# ══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 72)
print("4. GaussianCopula  (trained on raw class data with log1p)")
print("=" * 72)

for cls in TARGET_FULL:
    mask_tr = y_train == cls
    n_real  = int(mask_tr.sum())
    n_gen   = MAX_SYNTH - n_real
    if n_gen <= 0:
        print(f"\n[GaussianCopula / {cls}]  already at target. Skipping.")
        continue

    print(f"\n[GaussianCopula / {cls}]  real={n_real}  n_gen={n_gen}")
    cached = load_checkpoint("GaussianCopula", cls)
    if cached is None:
        df_c = train_raw[mask_tr].reset_index(drop=True)
        const_cols  = [c for c in feat_cols if df_c[c].nunique() <= 1]
        active_cols = [c for c in feat_cols if c not in const_cols]
        log_cols    = [c for c in active_cols
                       if df_c[c].min() >= 0 and skew(df_c[c]) > GC_SKEW_THRESH]
        print(f"  const_dropped={len(const_cols)}  log1p_cols={len(log_cols)}")

        df_trans = df_c[active_cols].copy()
        for c in log_cols:
            df_trans[c] = np.log1p(df_trans[c])

        meta = SingleTableMetadata()
        meta.detect_from_dataframe(df_trans)

        t0 = time.time()
        copula = GaussianCopulaSynthesizer(meta)
        copula.fit(df_trans)
        raw_cop = copula.sample(num_rows=n_gen)
        for c in log_cols:
            raw_cop[c] = np.expm1(np.clip(raw_cop[c], 0, 50))
        for c in const_cols:
            raw_cop[c] = df_c[c].iloc[0]
        for c in feat_cols:
            if c not in raw_cop.columns:
                raw_cop[c] = 0.0
        raw_cop_arr = raw_cop[feat_cols].replace(
            [np.inf, -np.inf], np.nan).fillna(0).values
        print(f"  Fit + sample done in {time.time()-t0:.1f}s")
        save_checkpoint("GaussianCopula", cls, raw_cop_arr)
        cached = raw_cop_arr

    if not (already_evaluated("GaussianCopula", cls, "before_postproc") and
            already_evaluated("GaussianCopula", cls, "after_postproc")):
        run_and_evaluate("GaussianCopula", cls, cached)
    else:
        print("  [CHECKPOINT] Already evaluated. Skipping.")


# ══════════════════════════════════════════════════════════════════════════
# 5. Print summary tables
# ══════════════════════════════════════════════════════════════════════════
W = 112

def sep(title=""):
    print(("=" * W) if not title else f"\n{'=' * W}\n{title}\n{'=' * W}")

sep("SUMMARY TABLE — BEFORE POST-PROCESSING  (gate: held-out AUC ≤ 0.95)")
print(f"{'Generator':<18} {'Class':<30} {'N':>5} {'MeanKS':>7} "
      f"{'CorrDiff':>9} {'CV_AUC':>8} {'HO_AUC':>8} {'Gate':>6} {'Leak':>7}")
print("-" * W)
for r in all_results:
    if r.get("tiny_case_study"):
        print(f"{'SMOTE':<18} {r['cls']:<30} {r['n_synth']:>5} "
              f"{r['mean_ks']:>7.4f} {'—':>9} {'—':>8} {'—':>8} {'—':>6} {'—':>7}  [tiny]")
        continue
    if r.get("stage") != "before_postproc":
        continue
    g = "PASS" if r["heldout_det_auc"] <= GATE_AUC else "FAIL"
    print(f"{r['generator']:<18} {r['class']:<30} {r['n_synth']:>5} "
          f"{r['mean_ks']:>7.4f} {r['corr_diff']:>9.4f} "
          f"{r['cv_det_auc']:>8.4f} {r['heldout_det_auc']:>8.4f} {g:>6} "
          f"{r['leakage_frac_sc']:>7.4f}")

sep("SUMMARY TABLE — AFTER POST-PROCESSING")
print(f"{'Generator':<18} {'Class':<30} {'N':>5} {'MeanKS':>7} "
      f"{'CorrDiff':>9} {'CV_AUC':>8} {'HO_AUC':>8} {'Gate':>6} "
      f"{'Cells%':>7} {'IntCols':>7} {'SnapCols':>8}")
print("-" * W)
for r in all_results:
    if r.get("tiny_case_study") or r.get("stage") != "after_postproc":
        continue
    pp = r.get("postproc_report", {})
    g  = "PASS" if r["heldout_det_auc"] <= GATE_AUC else "FAIL"
    print(f"{r['generator']:<18} {r['class']:<30} {r['n_synth']:>5} "
          f"{r['mean_ks']:>7.4f} {r['corr_diff']:>9.4f} "
          f"{r['cv_det_auc']:>8.4f} {r['heldout_det_auc']:>8.4f} {g:>6} "
          f"{pp.get('frac_cells_changed', 0):>6.2%} "
          f"{pp.get('n_int_cols', 0):>7} {pp.get('n_snap_cols', 0):>8}")

sep("TOP-10 FEATURE IMPORTANCES — Held-out Detector (AFTER post-proc)")
for r in all_results:
    if r.get("tiny_case_study") or r.get("stage") != "after_postproc":
        continue
    g = "PASS" if r["heldout_det_auc"] <= GATE_AUC else "FAIL"
    print(f"\n  {r['generator']} / {r['class']}"
          f"  HO_AUC={r['heldout_det_auc']:.4f} [{g}]")
    for feat, imp in r.get("top10_feat_importance", []):
        print(f"    {feat:<44}: {imp:.4f}")

sep("GATE SUMMARY")
before = [r for r in all_results if r.get("stage") == "before_postproc"]
after  = [r for r in all_results if r.get("stage") == "after_postproc"]
pb = [r for r in before if r["heldout_det_auc"] <= GATE_AUC]
fb = [r for r in before if r["heldout_det_auc"] >  GATE_AUC]
pa = [r for r in after  if r["heldout_det_auc"] <= GATE_AUC]
fa = [r for r in after  if r["heldout_det_auc"] >  GATE_AUC]
print(f"BEFORE post-proc: {len(pb)} PASS  {len(fb)} FAIL")
print(f"AFTER  post-proc: {len(pa)} PASS  {len(fa)} FAIL")
if pa:
    print("\nPASSED (after post-proc) — eligible for 5-seed ablation:")
    for r in pa:
        print(f"  {r['generator']} / {r['class']}  HO_AUC={r['heldout_det_auc']:.4f}")
if fa:
    print("\nFAILED (after post-proc) — seed-0 only:")
    for r in fa:
        print(f"  {r['generator']} / {r['class']}  HO_AUC={r['heldout_det_auc']:.4f}")
print("\nTiny-class case studies (no gate):")
for r in all_results:
    if r.get("tiny_case_study"):
        print(f"  SMOTE / {r['cls']}  "
              f"real_train={r['real_train_n']}  real_val={r['real_val_n']}  "
              f"n_synth={r['n_synth']}  mean_ks={r['mean_ks']:.4f}")

print(f"\nAll results saved to: {JSON_OUT}")
print("Done.")
