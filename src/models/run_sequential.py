"""
Sequential orchestrator — runs EXACTLY in this order and stops where asked:

  STEP 1: Freeze environment → requirements_frozen.txt, log versions
  STEP 2: Reproduction check — RF binary and XGB binary with expected counts
  STEP 3: Full baseline cleanup (weight tables, near-dup, all XGB variants, IForest sweep)
  STEP 4: Augmentation config summary printed (no run yet)
  STEP 5: Seed 0 only — synthetic generation + quality checks + timing
          (script prints PAUSE marker and exits — wait for user approval)

Checkpoints per step saved to reports/orch_checkpoints/.
Run with: uv run python src/models/run_sequential.py
"""

import os
os.environ["LOKY_MAX_CPU_COUNT"] = "4"
import json
import sys
import time
import warnings
from collections import Counter
from pathlib import Path

# Ensure stdout/stderr handle UTF-8 cleanly on Windows
try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    average_precision_score, confusion_matrix,
    f1_score, precision_score, recall_score, roc_auc_score, roc_curve
)
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

warnings.filterwarnings("ignore")

# -- paths ---------------------------------------------------------------------
SPLITS_DIR   = Path("data/processed/splits")
REPORTS_DIR  = Path("reports")
CKPT_DIR     = REPORTS_DIR / "orch_checkpoints"
MODELS_DIR   = Path("saved_models")
EVAL_DIR     = Path("evaluation_results")

for d in [REPORTS_DIR, CKPT_DIR, MODELS_DIR, EVAL_DIR]:
    d.mkdir(parents=True, exist_ok=True)

LOG_FILE = REPORTS_DIR / "sequential_run.log"
_log_fh  = open(LOG_FILE, "a", encoding="utf-8", buffering=1)

def log(msg=""):
    try:
        print(msg, flush=True)
    except Exception:
        try:
            print(msg.encode("ascii", errors="replace").decode("ascii"), flush=True)
        except Exception:
            pass
    _log_fh.write(str(msg) + "\n")

def section(title):
    bar = "=" * 72
    log(f"\n{bar}\n  {title}\n{bar}")

def ckpt(name, data):
    with open(CKPT_DIR / f"{name}.json", "w") as f:
        json.dump(data, f, indent=2, default=str)

def load_ckpt(name):
    p = CKPT_DIR / f"{name}.json"
    return json.load(open(p)) if p.exists() else None

# ─────────────────────────────────────────────────────────────────────────────
# STEP 1 — Freeze environment
# ─────────────────────────────────────────────────────────────────────────────
section("STEP 1 — Environment versions and freeze")

import subprocess  # noqa: E402
import importlib  # noqa: E402

def pkg_version(name):
    try:
        return importlib.import_module(name).__version__
    except Exception:
        return "N/A"

key_pkgs = {
    "Python":       sys.version.split()[0],
    "numpy":        pkg_version("numpy"),
    "pandas":       pkg_version("pandas"),
    "scikit-learn": pkg_version("sklearn"),
    "xgboost":      pkg_version("xgboost"),
    "imbalanced-learn": pkg_version("imblearn"),
    "sdv":          pkg_version("sdv"),
    "ctgan":        pkg_version("ctgan"),
    "torch":        pkg_version("torch"),
    "scipy":        pkg_version("scipy"),
    "joblib":       pkg_version("joblib"),
}

log("Key package versions:")
for k, v in key_pkgs.items():
    log(f"  {k:<22} {v}")

# Freeze to file
result = subprocess.run(
    ["uv", "pip", "freeze"],
    capture_output=True, text=True, cwd="."
)
frozen_path = Path("requirements_frozen.txt")
frozen_path.write_text(result.stdout, encoding="utf-8")
log(f"\nFrozen requirements written to: {frozen_path}")
log(f"Total packages frozen: {len([ln for ln in result.stdout.splitlines() if ln.strip()])}")
ckpt("step1_versions", key_pkgs)

# ─────────────────────────────────────────────────────────────────────────────
# STEP 2 — Reproduction check
# ─────────────────────────────────────────────────────────────────────────────
section("STEP 2 — Reproduction check (RF binary & XGB binary, Feature Set A)")

EXPECTED = {
    "RF_binary":  {"TP": 50223, "FP": 109,  "FN": 211,  "TN": 284135},
    "XGB_binary": {"TP": 50406, "FP": 248,  "FN": 28,   "TN": 283996},
}

log("Loading splits...")
train_df = pd.read_parquet(SPLITS_DIR / "train.parquet")
val_df   = pd.read_parquet(SPLITS_DIR / "val.parquet")
log(f"Train: {len(train_df):,}  Val: {len(val_df):,}")

exclude   = {"Label", "is_attack", "MetricGroup", "row_hash"}
feat_cols = sorted(c for c in train_df.columns if c not in exclude)

train_X_raw = train_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
val_X_raw   = val_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)

scaler = StandardScaler()
X_train = scaler.fit_transform(train_X_raw)
X_val   = scaler.transform(val_X_raw)

y_train_bin = (train_df["Label"] != "Benign").astype(int).values
y_val_bin   = (val_df["Label"] != "Benign").astype(int).values
val_labels  = val_df["Label"].reset_index(drop=True)
train_labels = train_df["Label"].reset_index(drop=True)

# Persist scaler and feature list for later use
joblib.dump(scaler,    MODELS_DIR / "scaler_full_d1.joblib")
joblib.dump(feat_cols, MODELS_DIR / "full_feature_cols.joblib")

cached_repro = load_ckpt("step2_repro")
if cached_repro is not None:
    log("\n[Loaded Step 2 reproduction results from checkpoint]")
    repro_report = cached_repro
    repro_pass = all(v.get("match", False) for v in repro_report.values())
    for m_name, d in repro_report.items():
        log(f"{m_name} — Expected: {d['expected']}")
        log(f"{m_name} — Got:      {d['got']}")
        log(f"{m_name} — {'✓ MATCH' if d['match'] else '✗ MISMATCH'}")
        if not d['match']:
            diff = {k: d['got'][k] - d['expected'][k] for k in d['expected']}
            log(f"{m_name} — Diff:     {diff}")
else:
    repro_pass = True
    repro_report = {}

    # RF Binary
    log("\nTraining RF Binary (balanced, 100 trees, random_state=42)...")
    n_neg, n_pos = (y_train_bin == 0).sum(), (y_train_bin == 1).sum()
    rf_bin = RandomForestClassifier(
        n_estimators=100, class_weight="balanced", random_state=42, n_jobs=-1
    )
    rf_bin.fit(X_train, y_train_bin)
    y_pred_rfb = rf_bin.predict(X_val)
    tn, fp, fn, tp = confusion_matrix(y_val_bin, y_pred_rfb, labels=[0, 1]).ravel()
    got_rf = {"TP": int(tp), "FP": int(fp), "FN": int(fn), "TN": int(tn)}
    exp_rf = EXPECTED["RF_binary"]
    match_rf = (got_rf == exp_rf)
    repro_pass = repro_pass and match_rf
    repro_report["RF_binary"] = {"expected": exp_rf, "got": got_rf, "match": match_rf}

    log(f"RF Binary — Expected: {exp_rf}")
    log(f"RF Binary — Got:      {got_rf}")
    log(f"RF Binary — {'✓ MATCH' if match_rf else '✗ MISMATCH'}")
    if not match_rf:
        diff = {k: got_rf[k] - exp_rf[k] for k in exp_rf}
        log(f"RF Binary — Diff:     {diff}")

    # XGB Binary
    log("\nTraining XGB Binary (scale_pos_weight, hist, 100 trees, random_state=42)...")
    spw = n_neg / n_pos
    xgb_bin = XGBClassifier(
        n_estimators=100, max_depth=6, scale_pos_weight=spw,
        random_state=42, n_jobs=-1, tree_method="hist",
        eval_metric="logloss", verbosity=0
    )
    xgb_bin.fit(X_train, y_train_bin)
    y_pred_xb = xgb_bin.predict(X_val)
    tn, fp, fn, tp = confusion_matrix(y_val_bin, y_pred_xb, labels=[0, 1]).ravel()
    got_xgb = {"TP": int(tp), "FP": int(fp), "FN": int(fn), "TN": int(tn)}
    exp_xgb = EXPECTED["XGB_binary"]
    match_xgb = (got_xgb == exp_xgb)
    repro_pass = repro_pass and match_xgb
    repro_report["XGB_binary"] = {"expected": exp_xgb, "got": got_xgb, "match": match_xgb}

    log(f"\nXGB Binary — Expected: {exp_xgb}")
    log(f"XGB Binary — Got:      {got_xgb}")
    log(f"XGB Binary — {'✓ MATCH' if match_xgb else '✗ MISMATCH'}")
    if not match_xgb:
        diff = {k: got_xgb[k] - exp_xgb[k] for k in exp_xgb}
        log(f"XGB Binary — Diff:     {diff}")

    ckpt("step2_repro", repro_report)

if not repro_pass:
    log("\n⚠️  REPRODUCTION MISMATCH — likely a package version change (scikit-learn or xgboost).")
    log("     All baselines will be re-run in this environment so every reported number")
    log("     comes from a single, consistent environment.")
    log("     Continuing with full baseline re-run...")
else:
    log("\n✓ Reproduction check passed — proceeding.")

# ─────────────────────────────────────────────────────────────────────────────
# STEP 3 — Full baseline cleanup
# ─────────────────────────────────────────────────────────────────────────────
section("STEP 3 — Full baseline cleanup (weight tables, all models, IForest ROC sweep)")

SUSPICIOUS_T = 0.999
WEIGHT_CAP   = 100.0   # cap7.85: 100× benign weight
WEIGHT_CAP_ABS = 100.0 # cap100:  absolute upper bound

# ── Label encoder ──────────────────────────────────────────────────────────
le = LabelEncoder().fit(train_labels)
y_train_mc = le.transform(train_labels)
y_val_mc   = le.transform(val_labels)
benign_idx = list(le.classes_).index("Benign")
n_cls      = len(le.classes_)

# ── Weight helpers ──────────────────────────────────────────────────────────
def raw_weights(labels):
    counts = Counter(labels)
    total  = len(labels)
    n      = len(le.classes_)
    return {c: total / (n * counts[c]) for c in le.classes_}

def sample_weight_arr(labels, cap=None, cap_abs=None):
    cw = raw_weights(labels)
    if cap is not None:
        bw = cw["Benign"]
        cw = {c: min(w, cap * bw) for c, w in cw.items()}
    if cap_abs is not None:
        cw = {c: min(w, cap_abs) for c, w in cw.items()}
    return np.array([cw[c] for c in labels])

def rf_class_weight(labels, cap=None, cap_abs=None):
    cw = raw_weights(labels)
    if cap is not None:
        bw = cw["Benign"]
        cw = {c: min(w, cap * bw) for c, w in cw.items()}
    if cap_abs is not None:
        cw = {c: min(w, cap_abs) for c, w in cw.items()}
    return {le.transform([c])[0]: w for c, w in cw.items()}

# ── Print weight tables ──────────────────────────────────────────────────────
cw_raw  = raw_weights(train_labels)
bw      = cw_raw["Benign"]
cw_785  = {c: min(w, WEIGHT_CAP * bw) for c, w in cw_raw.items()}
cw_100  = {c: min(w, WEIGHT_CAP_ABS) for c, w in cw_raw.items()}

log(f"\n{'═'*72}")
log("  PER-CLASS WEIGHT TABLE")
log(f"  Benign balanced weight = {bw:.4f}")
log(f"  cap7.85  = min(w, {WEIGHT_CAP:.0f}×{bw:.4f}) = {WEIGHT_CAP*bw:.4f}")
log(f"  cap100   = min(w, {WEIGHT_CAP_ABS:.0f})")
log(f"  {'Class':<32} {'Uncapped':>10} {'Cap7.85':>10} {'Cap100':>10}")
log(f"  {'─'*62}")
for c in sorted(le.classes_):
    log(f"  {c:<32} {cw_raw[c]:>10.4f} {cw_785[c]:>10.4f} {cw_100[c]:>10.4f}")
log("═"*72)

# ── Feature Set B ────────────────────────────────────────────────────────────
def cross_features(df):
    def proto(p):
        s = str(p).lower()
        return "tcp" if s in ("6","tcp") else "udp" if s in ("17","udp") else "icmp" if s in ("1","icmp") else "other"
    out = pd.DataFrame(index=df.index)
    out["duration_s"]      = df["Flow Duration"] / 1e6
    out["fwd_pkts"]        = df["Total Fwd Packets"]
    out["bwd_pkts"]        = df["Total Backward Packets"]
    tot = out["fwd_pkts"] + out["bwd_pkts"]
    out["packets_per_sec"] = np.where(out["duration_s"] > 0, tot / out["duration_s"], 0)
    out["fwd_pkt_share"]   = np.where(tot > 0, out["fwd_pkts"] / tot, 0.5)
    out["no_reply"]        = (out["bwd_pkts"] == 0).astype(int)
    out["mean_iat_s"]      = np.where(tot > 1, out["duration_s"] / (tot - 1), 0)
    proto_s = df["Protocol"].apply(proto)
    dum = pd.get_dummies(proto_s, prefix="proto", dtype=float)
    for c in ("proto_tcp","proto_udp","proto_icmp","proto_other"):
        out[c] = dum.get(c, pd.Series(0., index=df.index)).values
    return out

scaler_B = StandardScaler()
X_train_B = scaler_B.fit_transform(cross_features(train_df).replace([np.inf,-np.inf], np.nan).fillna(0))
X_val_B   = scaler_B.transform(cross_features(val_df).replace([np.inf,-np.inf], np.nan).fillna(0))
joblib.dump(scaler_B, MODELS_DIR / "scaler_cross_dataset.joblib")

# ── Evaluation helpers ──────────────────────────────────────────────────────
RARE_CLASSES = ["Infiltration", "Web Attack - Sql Injection", "Heartbleed", "Web Attack - XSS", "Bot"]

def eval_binary_block(name, y_pred, y_prob):
    prec = precision_score(y_val_bin, y_pred, zero_division=0)
    rec  = recall_score(y_val_bin, y_pred, zero_division=0)
    f1   = f1_score(y_val_bin, y_pred, zero_division=0)
    bm   = f1_score(y_val_bin, y_pred, average="macro", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y_val_bin, y_pred, labels=[0,1]).ravel()
    fpr   = fp / (fp + tn) if (fp + tn) > 0 else 0.
    prauc = average_precision_score(y_val_bin, y_prob)
    rocauc= roc_auc_score(y_val_bin, y_prob)
    log("\n  ┌─ (A) BINARY DETECTION ─────────────────────────────────────────")
    log(f"  │  Precision:       {prec:.4f}")
    log(f"  │  Recall:          {rec:.4f}")
    log(f"  │  F1:              {f1:.4f}")
    log(f"  │  Binary-Macro-F1: {bm:.4f}")
    log(f"  │  PR-AUC:          {prauc:.4f}")
    log(f"  │  ROC-AUC:         {rocauc:.4f}")
    log(f"  │  FPR:             {fpr:.6f}")
    log(f"  │  TP:{tp:>7}  FP:{fp:>7}  FN:{fn:>7}  TN:{tn:>9}")
    log("  └───────────────────────────────────────────────────────────────")
    return dict(precision=prec,recall=rec,f1=f1,binary_macro_f1=bm,
                pr_auc=prauc,roc_auc=rocauc,fpr=fpr,tp=int(tp),fp=int(fp),fn=int(fn),tn=int(tn))

def eval_perclass_binary(y_pred_bin):
    rows=[]
    for c in sorted(val_labels.unique()):
        mask = (val_labels == c).values
        sup  = int(mask.sum())
        if c == "Benign":
            dr = float((y_pred_bin[mask] == 0).mean()) if sup > 0 else 0.
        else:
            dr = float(y_pred_bin[mask].mean()) if sup > 0 else 0.
        flag = ""
        if c != "Benign" and dr > SUSPICIOUS_T and sup > 5:
            flag = "🚩 SUSPICIOUS"
        elif sup < 10:
            flag = "⚠️ FEW SAMPLES"
        rows.append({"Class": c, "Support": sup, "DR": dr, "Flag": flag})
    log("\n  ┌─ (B) PER-CLASS DETECTION RATE [binary model] ──────────────────")
    log(f"  │  {'Class':<32} {'Support':>8}  {'DR':>8}  Flag")
    log(f"  │  {'─'*60}")
    for r in rows:
        log(f"  │  {r['Class']:<32} {r['Support']:>8}  {r['DR']:>8.4f}  {r['Flag']}")
    log("  └───────────────────────────────────────────────────────────────")

def eval_multiclass_block(name, y_pred_lbl, y_prob_bin, reports_dir):
    classes = sorted(val_labels.unique())
    cm = confusion_matrix(val_labels, y_pred_lbl, labels=classes)
    rows=[]
    f1s=[]
    zero_rec=[]
    for i, c in enumerate(classes):
        tp_c  = cm[i, i]
        fp_c  = cm[:, i].sum() - tp_c
        sup   = int(cm[i, :].sum())
        prec  = tp_c/(tp_c+fp_c) if tp_c+fp_c>0 else 0.
        rec   = tp_c/sup if sup>0 else 0.
        f1_c  = 2*prec*rec/(prec+rec) if prec+rec>0 else 0.
        f1s.append(f1_c)
        if c != "Benign" and rec == 0.:
            zero_rec.append(c)
        flag=""
        if c != "Benign" and rec > SUSPICIOUS_T and sup > 5:
            flag="🚩 SUSPICIOUS"
        elif sup < 10:
            flag="⚠️ FEW SAMPLES"
        rows.append({"Class":c,"Support":sup,"Prec":prec,"Rec":rec,"F1":f1_c,"Flag":flag})
    macro_f1 = np.mean(f1s)
    # binary
    y_pred_bin2 = (np.array(y_pred_lbl) != "Benign").astype(int)
    res_a = eval_binary_block(name, y_pred_bin2, y_prob_bin)
    log("\n  ┌─ (B) 15-CLASS EVALUATION ──────────────────────────────────────")
    log(f"  │  15-class Macro-F1: {macro_f1:.4f}")
    log(f"  │  Attack classes with zero recall: {len(zero_rec)}")
    log(f"  │  {'Class':<32} {'Support':>8}  {'Prec':>7}  {'Rec':>7}  {'F1':>7}  Flag")
    log(f"  │  {'─'*76}")
    for r in rows:
        log(f"  │  {r['Class']:<32} {r['Support']:>8}  {r['Prec']:>7.4f}  {r['Rec']:>7.4f}  {r['F1']:>7.4f}  {r['Flag']}")
    log("  └───────────────────────────────────────────────────────────────")
    safe = "".join(c if c.isalnum() else "_" for c in name)[:60]
    with open(reports_dir / f"cm_{safe}.json","w") as f:
        json.dump({"model":name,"classes":classes,"matrix":cm.tolist()},f,indent=2)
    return dict(macro_f1_15=macro_f1, zero_recall_count=len(zero_rec), **res_a)

def near_dup_check(X_tr, X_va):
    section("NEAR-DUPLICATE CHECK — Rare Classes")
    log("  Rule: flag if frac_nc > 0.8 AND MedValTr < MedWithinTr (expected ~0.5 under no leakage)")
    log(f"  {'Class':<32} {'TrN':>5} {'VaN':>5} {'MedWithin':>10} {'MedValTr':>10} {'NearCopies':>10} {'Frac':>7}  Status")
    log(f"  {'─'*95}")
    tr_arr  = train_labels.values
    val_arr = val_labels.values
    report={}
    for cls in RARE_CLASSES:
        tri = np.where(tr_arr == cls)[0]
        vai = np.where(val_arr == cls)[0]
        n_tr, n_val = len(tri), len(vai)
        if n_tr == 0 or n_val == 0:
            log(f"  {cls:<32} {n_tr:>5} {n_val:>5}  — skipped")
            continue
        Xtr_c = X_tr[tri]
        Xva_c = X_va[vai]
        k_w   = min(2, n_tr)
        nnw   = NearestNeighbors(n_neighbors=k_w, n_jobs=-1).fit(Xtr_c)
        dw,_  = nnw.kneighbors(Xtr_c)
        med_w = float(np.median(dw[:, k_w-1]))
        nnc   = NearestNeighbors(n_neighbors=1, n_jobs=-1).fit(Xtr_c)
        dc,_  = nnc.kneighbors(Xva_c)
        dvals = dc[:,0]
        med_v = float(np.median(dvals))
        n_nc  = int((dvals <= med_w).sum())
        frac  = n_nc / n_val
        # New flag rule
        if frac > 0.8 and med_v < med_w:
            status = "🚩 SUSPICIOUS"
        else:
            status = "no evidence"
        if n_val <= 5:
            status += " [n_val≤5]"
        log(f"  {cls:<32} {n_tr:>5} {n_val:>5} {med_w:>10.6f} {med_v:>10.6f} {n_nc:>10} {frac:>7.3f}  {status}")
        report[cls] = {"TrN":n_tr,"VaN":n_val,"MedWithinTr":med_w,"MedValTr":med_v,"NearCopies":n_nc,"FracNC":frac,"status":status}
    with open(REPORTS_DIR/"near_dup_check.json","w") as f:
        json.dump(report,f,indent=2)
    log("  Saved: reports/near_dup_check.json")

def iforest_sweep(X_tr_benign, X_va, name):
    iso = IsolationForest(n_estimators=100, contamination=0.01, random_state=42, n_jobs=-1)
    iso.fit(X_tr_benign)
    y_pred_iso = (iso.predict(X_va) == -1).astype(int)
    y_raw = -iso.decision_function(X_va)
    y_prob = (y_raw - y_raw.min()) / (y_raw.max() - y_raw.min() + 1e-10)
    res = eval_binary_block(name, y_pred_iso, y_prob)
    eval_perclass_binary(y_pred_iso)
    fpr_arr, tpr_arr, _ = roc_curve(y_val_bin, y_prob)
    roc_auc = roc_auc_score(y_val_bin, y_prob)
    def rec_at(tfpr):
        idx = np.where(fpr_arr <= tfpr)[0]
        return float(tpr_arr[idx[-1]]) if len(idx) > 0 else 0.
    log("  IForest threshold sweep:")
    log(f"  │  ROC-AUC:            {roc_auc:.4f}")
    log(f"  │  Recall @ 0.1% FPR: {rec_at(0.001):.4f}")
    log(f"  │  Recall @ 5.0% FPR: {rec_at(0.050):.4f}")
    return {**res, "iso_roc_auc": roc_auc, "rec_01pct": rec_at(0.001), "rec_5pct": rec_at(0.050)}

cached_s3 = load_ckpt("step3_done")
if cached_s3 is not None and (EVAL_DIR / "baseline_val_results.json").exists():
    log("\n[Loaded Step 3 baseline results from checkpoint and baseline_val_results.json]")
else:
    def run_step_3():
        all_results = {}

        for fset_name, X_tr, X_va in [
            ("Feature Set A (Full 77 D1)",      X_train, X_val),
            ("Feature Set B (Cross-Dataset 11)", X_train_B, X_val_B),
        ]:
            log(f"\n\n{'#'*72}\n  {fset_name}\n{'#'*72}")
            fset_res = []

            # (i-a) Majority
            log("\n── (i-a) Majority Class ──")
            y0 = np.zeros_like(y_val_bin)
            r  = eval_binary_block("Majority", y0, np.zeros(len(y_val_bin)))
            eval_perclass_binary(y0)
            fset_res.append({"model":"Majority","binary":r})

            # (i-b) Depth-2 Tree
            log("\n── (i-b) Depth-2 Decision Tree ──")
            dt = DecisionTreeClassifier(max_depth=2, random_state=42)
            dt.fit(X_tr, y_train_bin)
            yd = dt.predict(X_va)
            pd_p = dt.predict_proba(X_va)[:, 1]
            r  = eval_binary_block("DTree", yd, pd_p)
            eval_perclass_binary(yd)
            fset_res.append({"model":"Depth2Tree","binary":r})

            # (ii-a) RF Binary
            log("\n── (ii-a) RF Binary (balanced) ──")
            rfb = RandomForestClassifier(n_estimators=100, class_weight="balanced", random_state=42, n_jobs=-1)
            rfb.fit(X_tr, y_train_bin)
            yr = rfb.predict(X_va)
            prr = rfb.predict_proba(X_va)[:, 1]
            r  = eval_binary_block("RF Binary", yr, prr)
            eval_perclass_binary(yr)
            fset_res.append({"model":"RF_binary","binary":r})

            # (ii-e) XGB Binary
            log("\n── (ii-e) XGB Binary (scale_pos_weight) ──")
            spw = (y_train_bin == 0).sum() / (y_train_bin == 1).sum()
            xgb_b = XGBClassifier(n_estimators=100, max_depth=6, scale_pos_weight=spw, random_state=42,
                                   n_jobs=-1, tree_method="hist", eval_metric="logloss", verbosity=0)
            xgb_b.fit(X_tr, y_train_bin)
            yxb = xgb_b.predict(X_va)
            pxb = xgb_b.predict_proba(X_va)[:, 1]
            r   = eval_binary_block("XGB Binary", yxb, pxb)
            eval_perclass_binary(yxb)
            fset_res.append({"model":"XGB_binary","binary":r})

            if "Feature Set B" in fset_name:
                log("\n[INFO] Skipping 15-class multiclass tables on Feature Set B as instructed.")
            else:
                # (ii-b) RF 15-class UNCAPPED
                log("\n── (ii-b) RF 15-class UNCAPPED ──")
                rf_unc = RandomForestClassifier(n_estimators=100, class_weight=rf_class_weight(train_labels),
                                                random_state=42, n_jobs=-1)
                rf_unc.fit(X_tr, y_train_mc)
                yru  = rf_unc.predict(X_va)
                ylru = le.inverse_transform(yru)
                pru  = 1. - rf_unc.predict_proba(X_va)[:,benign_idx]
                r = eval_multiclass_block(f"[{fset_name}] RF 15-class UNCAPPED", ylru, pru, REPORTS_DIR)
                fset_res.append({"model":"RF_mc_uncapped","results":r})

                # (ii-c) RF 15-class cap7.85
                log("\n── (ii-c) RF 15-class cap7.85 ──")
                rf_c785 = RandomForestClassifier(n_estimators=100, class_weight=rf_class_weight(train_labels, cap=WEIGHT_CAP),
                                                 random_state=42, n_jobs=-1)
                rf_c785.fit(X_tr, y_train_mc)
                yrc  = rf_c785.predict(X_va)
                ylrc = le.inverse_transform(yrc)
                prc  = 1. - rf_c785.predict_proba(X_va)[:,benign_idx]
                r = eval_multiclass_block(f"[{fset_name}] RF 15-class cap7.85", ylrc, prc, REPORTS_DIR)
                fset_res.append({"model":"RF_mc_cap785","results":r})

                # (ii-d) RF 15-class cap100
                log("\n── (ii-d) RF 15-class cap100 ──")
                rf_c100 = RandomForestClassifier(n_estimators=100, class_weight=rf_class_weight(train_labels, cap_abs=WEIGHT_CAP_ABS),
                                                 random_state=42, n_jobs=-1)
                rf_c100.fit(X_tr, y_train_mc)
                yr100  = rf_c100.predict(X_va)
                ylr100 = le.inverse_transform(yr100)
                pr100  = 1. - rf_c100.predict_proba(X_va)[:,benign_idx]
                r = eval_multiclass_block(f"[{fset_name}] RF 15-class cap100", ylr100, pr100, REPORTS_DIR)
                fset_res.append({"model":"RF_mc_cap100","results":r})

                # (ii-f) XGB 15-class UNCAPPED
                log("\n── (ii-f) XGB 15-class UNCAPPED ──")
                sw_unc = sample_weight_arr(train_labels)
                xmc_unc = XGBClassifier(n_estimators=100, max_depth=6, random_state=42, n_jobs=-1,
                                         tree_method="hist", eval_metric="mlogloss", verbosity=0,
                                         objective="multi:softprob", num_class=n_cls)
                xmc_unc.fit(X_tr, y_train_mc, sample_weight=sw_unc)
                yxu = le.inverse_transform(xmc_unc.predict(X_va))
                pxu = 1. - xmc_unc.predict_proba(X_va)[:,benign_idx]
                r = eval_multiclass_block(f"[{fset_name}] XGB 15-class UNCAPPED", yxu, pxu, REPORTS_DIR)
                fset_res.append({"model":"XGB_mc_uncapped","results":r})

                # (ii-g) XGB 15-class cap7.85
                log("\n── (ii-g) XGB 15-class cap7.85 ──")
                sw_785 = sample_weight_arr(train_labels, cap=WEIGHT_CAP)
                xmc_785 = XGBClassifier(n_estimators=100, max_depth=6, random_state=42, n_jobs=-1,
                                          tree_method="hist", eval_metric="mlogloss", verbosity=0,
                                          objective="multi:softprob", num_class=n_cls)
                xmc_785.fit(X_tr, y_train_mc, sample_weight=sw_785)
                yx785 = le.inverse_transform(xmc_785.predict(X_va))
                px785 = 1. - xmc_785.predict_proba(X_va)[:,benign_idx]
                r = eval_multiclass_block(f"[{fset_name}] XGB 15-class cap7.85", yx785, px785, REPORTS_DIR)
                fset_res.append({"model":"XGB_mc_cap785","results":r})

                # (ii-h) XGB 15-class cap100
                log("\n── (ii-h) XGB 15-class cap100 ──")
                sw_100 = sample_weight_arr(train_labels, cap_abs=WEIGHT_CAP_ABS)
                xmc_100 = XGBClassifier(n_estimators=100, max_depth=6, random_state=42, n_jobs=-1,
                                          tree_method="hist", eval_metric="mlogloss", verbosity=0,
                                          objective="multi:softprob", num_class=n_cls)
                xmc_100.fit(X_tr, y_train_mc, sample_weight=sw_100)
                yx100 = le.inverse_transform(xmc_100.predict(X_va))
                px100 = 1. - xmc_100.predict_proba(X_va)[:,benign_idx]
                r = eval_multiclass_block(f"[{fset_name}] XGB 15-class cap100", yx100, px100, REPORTS_DIR)
                fset_res.append({"model":"XGB_mc_cap100","results":r})

            # (iii) Isolation Forest
            log("\n── (iii) Isolation Forest ──")
            X_benign_tr = X_tr[y_train_bin == 0]
            r = iforest_sweep(X_benign_tr, X_va, f"[{fset_name}] IForest")
            fset_res.append({"model":"IForest","binary":r})

            all_results[fset_name] = fset_res

        # Near-dup check (Feature Set A only)
        near_dup_check(X_train, X_val)

        with open(EVAL_DIR / "baseline_val_results.json","w") as f:
            json.dump(all_results, f, indent=2, default=str)
        log("\nSaved: evaluation_results/baseline_val_results.json")
        ckpt("step3_done", {"status":"complete"})

    run_step_3()

# ─────────────────────────────────────────────────────────────────────────────
# STEP 4 — Augmentation config summary (print only, no run yet)
# ─────────────────────────────────────────────────────────────────────────────
section("STEP 4 — AUGMENTATION CONFIG SUMMARY (not running yet)")

AUG_CONFIG = {
    "benign_subsample":    200_000,
    "target_size_per_class": 3_000,
    "seed_list":           [0, 1, 2, 3, 4],
    "ctgan_tvae_epochs":   100,
    "ctgan_tvae_batch_size": "min(500, n_real)",
    "smote_k_neighbors":   "min(5, n_real - 1)",
    "target_classes": {
        "Bot":                    ["SMOTE", "CTGAN", "TVAE"],
        "Web Attack - XSS":       ["SMOTE", "CTGAN", "TVAE"],
        "Web Attack - Brute Force":["SMOTE", "CTGAN", "TVAE"],
        "Infiltration":           ["SMOTE only (n_real=26, k=min(5,25)=5)"],
        "Web Attack - Sql Injection": ["SMOTE only (n_real=15, k=min(5,14)=5)"],
        "Heartbleed":             ["SMOTE only (n_real=8,  k=min(5,7)=5)"],
    },
    "conditions": ["C0_Real_NoWeight", "C1_Real_Balanced", "C2_SMOTE",
                   "C3_CTGAN", "C4_TVAE", "TSTR"],
    "models":     ["RF 15-class", "XGB 15-class"],
    "checkpoints": "reports/aug_checkpoints/ (per seed × condition × model)",
}

log("\nAugmentation will run AFTER seed-0 approval. Config:")
log(json.dumps(AUG_CONFIG, indent=2))

# ─────────────────────────────────────────────────────────────────────────────
# STEP 5 — Seed 0 only: generate synthetic data + quality checks + timing
# ─────────────────────────────────────────────────────────────────────────────
section("STEP 5 — Seed 0: Synthetic generation + quality checks")

from scipy.stats import ks_2samp  # noqa: E402
from imblearn.over_sampling import SMOTE  # noqa: E402
from ctgan import CTGAN, TVAE  # noqa: E402

AUG_CKPT = REPORTS_DIR / "aug_checkpoints"
AUG_CKPT.mkdir(exist_ok=True)

TARGET_FULL = ["Bot", "Web Attack - XSS", "Web Attack - Brute Force"]
TARGET_TINY = ["Infiltration", "Web Attack - Sql Injection", "Heartbleed"]
ALL_TARGETS = TARGET_FULL + TARGET_TINY
MAX_SYNTH   = 3_000
BENIGN_SUB  = 200_000

# Build subsampled train
benign_idx_mask = train_labels == "Benign"
benign_rows = train_df[benign_idx_mask].sample(
    n=min(BENIGN_SUB, benign_idx_mask.sum()), random_state=42)
attack_rows = train_df[~benign_idx_mask]
train_sub = pd.concat([benign_rows, attack_rows], ignore_index=True)
log(f"Subsampled train: {len(train_sub):,} rows "
    f"(benign={len(benign_rows):,}, attack={len(attack_rows):,})")

sub_feat = train_sub[feat_cols].replace([np.inf,-np.inf], np.nan).fillna(0)
scaler_sub = StandardScaler()
X_sub = scaler_sub.fit_transform(sub_feat)
y_sub = train_sub["Label"].values

def quality_checks(real_X, synth_X, gen, cls):
    if len(synth_X) == 0:
        return {}
    ks = np.mean([ks_2samp(real_X[:,j], synth_X[:,j]).statistic
                  for j in range(real_X.shape[1])])
    cr = pd.DataFrame(real_X).corr().fillna(0).values
    cs = pd.DataFrame(synth_X).corr().fillna(0).values
    cd = float(np.linalg.norm(cr-cs) / real_X.shape[1])
    Xd = np.vstack([real_X, synth_X])
    yd = np.array([0]*len(real_X) + [1]*len(synth_X))
    rf  = RandomForestClassifier(50, max_depth=5, random_state=42)
    rf.fit(Xd, yd)
    dauc= float(roc_auc_score(yd, rf.predict_proba(Xd)[:,1]))
    nn  = NearestNeighbors(n_neighbors=min(2, len(real_X))).fit(real_X)
    dw,_ = nn.kneighbors(real_X)
    mw  = float(np.median(dw[:,-1]))
    ns  = NearestNeighbors(n_neighbors=1).fit(real_X)
    ds,_ = ns.kneighbors(synth_X)
    ds  = ds.flatten()
    ex  = int((ds==0).sum())
    lk  = float(((ds>0)&(ds<=mw)).sum()/len(synth_X))
    return {"generator":gen,"class":cls,"n_synth":len(synth_X),
            "mean_ks":float(ks),"corr_diff":cd,"detector_auc":dauc,
            "med_within_train":mw,"exact_copies":ex,"leakage_frac":lk}

def drop_exact(real_X, synth_X):
    if len(synth_X) == 0:
        return synth_X
    nn = NearestNeighbors(n_neighbors=1).fit(real_X)
    d,_ = nn.kneighbors(synth_X)
    return synth_X[d.flatten()>0]

quality_rows = []
synth_data   = {"SMOTE":{}, "CTGAN":{}, "TVAE":{}}

for cls in ALL_TARGETS:
    mask_c = y_sub == cls
    X_c    = X_sub[mask_c]
    n_real = len(X_c)
    n_gen  = MAX_SYNTH - n_real
    log(f"\n  [{cls}]  real={n_real}  to_generate={max(0,n_gen)}")
    if n_gen <= 0:
        log("    Already at target.")
        continue

    k = min(5, n_real - 1)
    if k > 0:
        t0 = time.time()
        X_tmp = np.vstack([X_c, X_sub[y_sub=="Benign"][:200]])
        y_tmp = np.array([cls]*n_real + ["Benign"]*200)
        sm  = SMOTE(sampling_strategy={cls: MAX_SYNTH}, k_neighbors=k, random_state=0)
        Xr, yr = sm.fit_resample(X_tmp, y_tmp)
        s_sm = drop_exact(X_c, Xr[yr==cls][n_real:])
        synth_data["SMOTE"][cls] = s_sm
        q = quality_checks(X_c, s_sm, "SMOTE", cls)
        quality_rows.append(q)
        log(f"    SMOTE ({time.time()-t0:.1f}s): n={len(s_sm)}  KS={q['mean_ks']:.4f}  "
            f"CorrDiff={q['corr_diff']:.4f}  DetAUC={q['detector_auc']:.4f}  "
            f"Leak={q['leakage_frac']:.4f}  ExactCopies={q['exact_copies']}")
    else:
        log(f"    SMOTE skipped (k={k})")

    if cls in TARGET_FULL:
        df_c = train_sub[train_sub["Label"]==cls][feat_cols]
        bs   = min(500, max(10, (len(df_c) // 10) * 10))

        t0 = time.time()
        ctgan = CTGAN(epochs=100, batch_size=bs, verbose=False)
        ctgan.fit(df_c)
        raw_ct = ctgan.sample(n_gen)
        s_ct   = scaler_sub.transform(raw_ct.replace([np.inf,-np.inf],np.nan).fillna(0))
        s_ct   = drop_exact(X_c, s_ct)
        synth_data["CTGAN"][cls] = s_ct
        q = quality_checks(X_c, s_ct, "CTGAN", cls)
        quality_rows.append(q)
        log(f"    CTGAN ({time.time()-t0:.1f}s): n={len(s_ct)}  KS={q['mean_ks']:.4f}  "
            f"CorrDiff={q['corr_diff']:.4f}  DetAUC={q['detector_auc']:.4f}  "
            f"Leak={q['leakage_frac']:.4f}  ExactCopies={q['exact_copies']}")

        t0 = time.time()
        tvae = TVAE(epochs=100, batch_size=bs)
        tvae.fit(df_c)
        raw_tv = tvae.sample(n_gen)
        s_tv   = scaler_sub.transform(raw_tv.replace([np.inf,-np.inf],np.nan).fillna(0))
        s_tv   = drop_exact(X_c, s_tv)
        synth_data["TVAE"][cls] = s_tv
        q = quality_checks(X_c, s_tv, "TVAE", cls)
        quality_rows.append(q)
        log(f"    TVAE  ({time.time()-t0:.1f}s): n={len(s_tv)}  KS={q['mean_ks']:.4f}  "
            f"CorrDiff={q['corr_diff']:.4f}  DetAUC={q['detector_auc']:.4f}  "
            f"Leak={q['leakage_frac']:.4f}  ExactCopies={q['exact_copies']}")
    else:
        log("    CTGAN/TVAE skipped — tiny class (SMOTE-only case study)")

# Save synthetic cache
joblib.dump(synth_data, AUG_CKPT / "synth_seed0_cache.joblib")
with open(AUG_CKPT / "quality_seed0.json","w") as f:
    json.dump(quality_rows, f, indent=2)

# Print quality summary table
section("QUALITY CHECK SUMMARY — Seed 0 Synthetic Data")
log(f"{'Generator':<8} {'Class':<30} {'N':>5} {'MeanKS':>7} {'CorrDiff':>9} "
    f"{'DetAUC':>7} {'Leak':>7} {'Exact':>6}")
log("─"*80)
for q in quality_rows:
    log(f"{q['generator']:<8} {q['class']:<30} {q['n_synth']:>5} "
        f"{q['mean_ks']:>7.4f} {q['corr_diff']:>9.4f} "
        f"{q['detector_auc']:>7.4f} {q['leakage_frac']:>7.4f} {q['exact_copies']:>6}")

log("\n" + "="*72)
log("  PAUSE — Seed 0 synthetic quality checks complete.")
log("  Paste the table above and wait for approval before running seeds 1-4.")
log("="*72)

ckpt("step5_seed0_quality", quality_rows)
_log_fh.close()
