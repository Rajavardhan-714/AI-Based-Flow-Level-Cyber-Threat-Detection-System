"""
Augmentation Ablation (validation only — test split / D2 untouched).

Conditions (C0–C4 + TSTR):
  C0  real only, no class weights          [RF + XGB]
  C1  real + balanced weights              [RF + XGB]
  C2  real + SMOTE (no class weights)      [RF + XGB]
  C3  real + CTGAN (no class weights)      [RF + XGB]
  C4  real + TVAE  (no class weights)      [RF + XGB]
  TSTR  synthetic rows only for targets + real benign [RF + XGB]

Tiny classes (Infiltration, Sql Injection, Heartbleed):
  SMOTE only with k_neighbors=min(5, n-1); CTGAN/TVAE skipped.

Subsampling: benign train capped at 200k; all attack rows kept.
             C0 and C1 run under the SAME subsample.
5 seeds, report mean ± std.
Saved per-condition checkpoints in reports/aug_checkpoints/.
"""

import json
import warnings
import os
import time
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, roc_auc_score
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.utils.class_weight import compute_class_weight
from xgboost import XGBClassifier
from imblearn.over_sampling import SMOTE
from ctgan import CTGAN, TVAE

warnings.filterwarnings("ignore")

# ─── config ──────────────────────────────────────────────────────────────────
SPLITS_DIR   = Path("data/processed/splits")
REPORTS_DIR  = Path("reports")
CKPT_DIR     = REPORTS_DIR / "aug_checkpoints"
MODELS_DIR   = Path("saved_models")
MAX_SYNTH    = 3000           # target per class (fill up to this size)
BENIGN_SUB   = 200_000        # subsample of benign rows for C0–C4/TSTR
N_SEEDS      = 5
WEIGHT_CAP   = 100.0          # cap7.85 = 100 × benign_weight
SUSPICIOUS_T = 0.999

TARGET_FULL = ["Bot", "Web Attack - XSS", "Web Attack - Brute Force"]
TARGET_TINY = ["Infiltration", "Web Attack - Sql Injection", "Heartbleed"]
ALL_TARGETS = TARGET_FULL + TARGET_TINY

CKPT_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(exist_ok=True)

# ─── helpers ─────────────────────────────────────────────────────────────────

def log(msg):
    print(msg, flush=True)

def ckpt_path(name):
    return CKPT_DIR / f"{name.replace(' ', '_').replace('/', '_')}.json"

def load_ckpt(name):
    p = ckpt_path(name)
    if p.exists():
        with open(p) as f:
            return json.load(f)
    return None

def save_ckpt(name, data):
    with open(ckpt_path(name), "w") as f:
        json.dump(data, f, indent=2)

def metrics_from_cm(y_true, y_pred, classes):
    """Return per-class prec/rec/f1, macro-F1 (all), macro-F1 (no tiny), binary FPR."""
    cm = confusion_matrix(y_true, y_pred, labels=classes)
    per = {}
    f1s_all, f1s_notiny = [], []
    for i, c in enumerate(classes):
        tp = cm[i, i];  fp = cm[:, i].sum() - tp;  fn = cm[i, :].sum() - tp
        p  = tp/(tp+fp) if tp+fp>0 else 0.
        r  = tp/(tp+fn) if tp+fn>0 else 0.
        f  = 2*p*r/(p+r) if p+r>0 else 0.
        per[c] = {"prec": p, "rec": r, "f1": f}
        f1s_all.append(f)
        if c not in TARGET_TINY:
            f1s_notiny.append(f)

    # Merged Web Attack (XSS + Brute Force treated as one class)
    mask_t_m = (y_true == "Web Attack - XSS") | (y_true == "Web Attack - Brute Force")
    mask_p_m = (y_pred == "Web Attack - XSS") | (y_pred == "Web Attack - Brute Force")
    tp_m = (mask_t_m & mask_p_m).sum()
    fp_m = ((~mask_t_m) & mask_p_m).sum()
    fn_m = (mask_t_m & (~mask_p_m)).sum()
    p_m  = tp_m/(tp_m+fp_m) if tp_m+fp_m>0 else 0.
    r_m  = tp_m/(tp_m+fn_m) if tp_m+fn_m>0 else 0.
    f_m  = 2*p_m*r_m/(p_m+r_m) if p_m+r_m>0 else 0.
    per["Merged_Web_Attack"] = {"prec": p_m, "rec": r_m, "f1": f_m}

    # Binary FPR
    y_true_b = (y_true != "Benign").astype(int)
    y_pred_b = (y_pred != "Benign").astype(int)
    tn = ((y_true_b==0)&(y_pred_b==0)).sum()
    fp_bin = ((y_true_b==0)&(y_pred_b==1)).sum()
    fpr = fp_bin/(fp_bin+tn) if fp_bin+tn>0 else 0.

    return per, np.mean(f1s_all), np.mean(f1s_notiny), float(fpr)


def quality_report(real_X, synth_X, generator_name, cls):
    if len(synth_X) == 0:
        return {}
    # KS
    ks = [ks_2samp(real_X[:, j], synth_X[:, j]).statistic for j in range(real_X.shape[1])]
    mean_ks = float(np.mean(ks))
    # Correlation diff
    corr_real  = pd.DataFrame(real_X).corr().fillna(0).values
    corr_synth = pd.DataFrame(synth_X).corr().fillna(0).values
    corr_diff  = float(np.linalg.norm(corr_real - corr_synth) / real_X.shape[1])
    # RF detector AUC
    X_d = np.vstack([real_X, synth_X])
    y_d = np.array([0]*len(real_X) + [1]*len(synth_X))
    rf  = RandomForestClassifier(50, max_depth=5, random_state=42)
    rf.fit(X_d, y_d)
    det_auc = float(roc_auc_score(y_d, rf.predict_proba(X_d)[:,1]))
    # Leakage
    nn_w = NearestNeighbors(n_neighbors=min(2, len(real_X)))
    nn_w.fit(real_X)
    dw, _ = nn_w.kneighbors(real_X)
    med_within = float(np.median(dw[:, -1]))
    nn_s = NearestNeighbors(n_neighbors=1)
    nn_s.fit(real_X)
    ds, _ = nn_s.kneighbors(synth_X)
    ds = ds.flatten()
    exact_cp = int((ds == 0).sum())
    leak_frac = float(((ds > 0) & (ds <= med_within)).sum() / len(synth_X))
    return {
        "generator": generator_name, "class": cls,
        "n_synth": len(synth_X), "mean_ks": mean_ks,
        "corr_diff": corr_diff, "detector_auc": det_auc,
        "med_within_train": med_within, "exact_copies": exact_cp,
        "leakage_frac": leak_frac,
    }


def drop_exact_copies(real_X, synth_X):
    if len(synth_X) == 0:
        return synth_X
    nn = NearestNeighbors(n_neighbors=1)
    nn.fit(real_X)
    d, _ = nn.kneighbors(synth_X)
    return synth_X[d.flatten() > 0]


# ─── main ────────────────────────────────────────────────────────────────────

def main():
    log("Loading splits...")
    train_df = pd.read_parquet(SPLITS_DIR / "train.parquet")
    val_df   = pd.read_parquet(SPLITS_DIR / "val.parquet")

    exclude   = {"Label", "is_attack", "MetricGroup", "row_hash"}
    feat_cols = sorted(c for c in train_df.columns if c not in exclude)

    # Subsample: benign cap at BENIGN_SUB, keep all attacks
    benign_tr  = train_df[train_df["Label"] == "Benign"].sample(
                     n=min(BENIGN_SUB, (train_df["Label"]=="Benign").sum()), random_state=42)
    attack_tr  = train_df[train_df["Label"] != "Benign"]
    train_sub  = pd.concat([benign_tr, attack_tr], ignore_index=True)
    log(f"Subsampled train: {len(train_sub):,} rows  "
        f"(benign={len(benign_tr):,}, attack={len(attack_tr):,})  — NOTE: C0 and C1 run under this same subsample")

    scaler = StandardScaler()
    X_train = scaler.fit_transform(train_sub[feat_cols].replace([np.inf,-np.inf], np.nan).fillna(0))
    X_val   = scaler.transform(val_df[feat_cols].replace([np.inf,-np.inf], np.nan).fillna(0))
    y_train = train_sub["Label"].values
    y_val   = val_df["Label"].values

    classes = sorted(np.unique(y_train))
    le = LabelEncoder().fit(classes)

    # ── Generate synthetic data ───────────────────────────────────────────────
    log("\n" + "="*70)
    log("SYNTHETIC DATA GENERATION")
    log("="*70)

    # Load or generate
    synth_cache_path = CKPT_DIR / "synth_cache.joblib"
    quality_cache_path = CKPT_DIR / "quality_cache.json"
    if synth_cache_path.exists():
        log("Loading cached synthetic data...")
        synth_dict, quality_list = joblib.load(synth_cache_path), json.load(open(quality_cache_path))
    else:
        synth_dict  = {"SMOTE": {}, "CTGAN": {}, "TVAE": {}}
        quality_list = []

        for cls in ALL_TARGETS:
            mask_c = y_train == cls
            X_c    = X_train[mask_c]
            n_real = len(X_c)
            n_gen  = MAX_SYNTH - n_real
            log(f"\n  [{cls}]  real={n_real}  need_gen={max(0, n_gen)}")

            if n_gen <= 0:
                log("    Already at target; no generation needed.")
                continue

            # SMOTE for all targets
            k = min(5, n_real - 1)
            if k > 0:
                log(f"    SMOTE k={k}...")
                X_tmp = np.vstack([X_c, X_train[y_train == "Benign"][:200]])
                y_tmp = np.array([cls]*n_real + ["Benign"]*200)
                sm = SMOTE(sampling_strategy={cls: MAX_SYNTH}, k_neighbors=k, random_state=42)
                X_res, y_res = sm.fit_resample(X_tmp, y_tmp)
                synth_raw = X_res[y_res == cls][n_real:]
                synth_raw = drop_exact_copies(X_c, synth_raw)
                synth_dict["SMOTE"][cls] = synth_raw
                q = quality_report(X_c, synth_raw, "SMOTE", cls)
                quality_list.append(q)
                log(f"      => {len(synth_raw)} rows | KS={q.get('mean_ks',0):.3f} "
                    f"DetAUC={q.get('detector_auc',0):.3f} Leak={q.get('leakage_frac',0):.3f}")
            else:
                log(f"    SMOTE skipped (k={k}, only 1 sample)")

            # CTGAN/TVAE for full targets only
            if cls in TARGET_FULL:
                df_c = train_sub[train_sub["Label"] == cls][feat_cols]
                epochs = 100
                bs = min(500, max(10, len(df_c)))

                log(f"    CTGAN epochs={epochs}...")
                ctgan = CTGAN(epochs=epochs, batch_size=bs, verbose=False)
                ctgan.fit(df_c)
                s_raw = ctgan.sample(n_gen)
                s_sc  = scaler.transform(s_raw.replace([np.inf,-np.inf], np.nan).fillna(0))
                s_sc  = drop_exact_copies(X_c, s_sc)
                synth_dict["CTGAN"][cls] = s_sc
                q = quality_report(X_c, s_sc, "CTGAN", cls)
                quality_list.append(q)
                log(f"      => {len(s_sc)} rows | KS={q.get('mean_ks',0):.3f} "
                    f"DetAUC={q.get('detector_auc',0):.3f} Leak={q.get('leakage_frac',0):.3f}")

                log(f"    TVAE epochs={epochs}...")
                tvae = TVAE(epochs=epochs, batch_size=bs)
                tvae.fit(df_c)
                s_raw = tvae.sample(n_gen)
                s_sc  = scaler.transform(s_raw.replace([np.inf,-np.inf], np.nan).fillna(0))
                s_sc  = drop_exact_copies(X_c, s_sc)
                synth_dict["TVAE"][cls] = s_sc
                q = quality_report(X_c, s_sc, "TVAE", cls)
                quality_list.append(q)
                log(f"      => {len(s_sc)} rows | KS={q.get('mean_ks',0):.3f} "
                    f"DetAUC={q.get('detector_auc',0):.3f} Leak={q.get('leakage_frac',0):.3f}")
            else:
                log(f"    CTGAN/TVAE skipped for tiny class (case study only via SMOTE)")

        joblib.dump(synth_dict, synth_cache_path)
        with open(quality_cache_path, "w") as f:
            json.dump(quality_list, f, indent=2)
        log("\nSynthetic data cached.")

    # ── Print quality table ───────────────────────────────────────────────────
    log("\n" + "="*70)
    log("QUALITY CHECKS (Synthetic Data)")
    log("="*70)
    log(f"{'Generator':<8} {'Class':<30} {'N_synth':>7} {'MeanKS':>7} {'CorrDiff':>9} "
        f"{'DetAUC':>7} {'Leak':>7}")
    log("-"*75)
    for q in quality_list:
        log(f"{q['generator']:<8} {q['class']:<30} {q['n_synth']:>7} "
            f"{q['mean_ks']:>7.4f} {q['corr_diff']:>9.4f} "
            f"{q['detector_auc']:>7.4f} {q['leakage_frac']:>7.4f}")
    log("")

    # ── Ablation loop ─────────────────────────────────────────────────────────
    log("="*70)
    log("ABLATION  (5 seeds × 6 conditions × 2 models = 60 runs)")
    log(f"NOTE: C0 and C1 use the same subsampled dataset ({BENIGN_SUB:,} benign rows)")
    log("="*70)

    conditions = ["C0_Real_NoWeight", "C1_Real_Balanced",
                  "C2_SMOTE", "C3_CTGAN", "C4_TVAE", "TSTR"]
    models_to_run = ["RF", "XGB"]

    # Accumulate [seed][cond][model] -> metrics
    all_per_class = {}  # (cond, model) -> {cls: {"prec":[], "rec":[], "f1":[]}}
    all_global    = {}  # (cond, model) -> {"mf1_all":[], "mf1_notiny":[], "fpr":[]}

    for cond in conditions:
        for m in models_to_run:
            key = (cond, m)
            all_per_class[key] = {c: {"prec":[], "rec":[], "f1":[]}
                                  for c in ALL_TARGETS + ["Merged_Web_Attack"]}
            all_global[key]    = {"mf1_all":[], "mf1_notiny":[], "fpr":[]}

    for seed in range(N_SEEDS):
        log(f"\n--- SEED {seed} ---")
        rng = np.random.default_rng(seed)

        for cond in conditions:
            log(f"  Condition: {cond}")

            # Build augmented dataset for this condition
            X_cond = X_train.copy()
            y_cond = y_train.copy()

            def augment(gen_name, include_tiny_smote=False):
                nonlocal X_cond, y_cond
                gen_dict = synth_dict.get(gen_name, {})
                for cls in TARGET_FULL:
                    if cls in gen_dict:
                        X_cond = np.vstack([X_cond, gen_dict[cls]])
                        y_cond = np.concatenate([y_cond, [cls]*len(gen_dict[cls])])
                if include_tiny_smote:
                    sm_dict = synth_dict.get("SMOTE", {})
                    for cls in TARGET_TINY:
                        if cls in sm_dict:
                            X_cond = np.vstack([X_cond, sm_dict[cls]])
                            y_cond = np.concatenate([y_cond, [cls]*len(sm_dict[cls])])

            if cond == "C0_Real_NoWeight":
                pass  # no augmentation, no weights
            elif cond == "C1_Real_Balanced":
                pass  # no augmentation, weights applied at model-fit time
            elif cond == "C2_SMOTE":
                # SMOTE for all (SMOTE handles tiny classes too)
                sm = synth_dict.get("SMOTE", {})
                for cls in ALL_TARGETS:
                    if cls in sm:
                        X_cond = np.vstack([X_cond, sm[cls]])
                        y_cond = np.concatenate([y_cond, [cls]*len(sm[cls])])
            elif cond == "C3_CTGAN":
                augment("CTGAN", include_tiny_smote=True)
            elif cond == "C4_TVAE":
                augment("TVAE", include_tiny_smote=True)
            elif cond == "TSTR":
                # Synthetic only for targets + real benign
                mask_b = y_train == "Benign"
                X_cond = X_train[mask_b]
                y_cond = y_train[mask_b]
                for cls in TARGET_FULL:
                    for gen in ["CTGAN", "TVAE"]:  # prefer CTGAN; fall back to SMOTE
                        if cls in synth_dict.get(gen, {}):
                            s = synth_dict[gen][cls]
                            X_cond = np.vstack([X_cond, s])
                            y_cond = np.concatenate([y_cond, [cls]*len(s)])
                            break
                sm = synth_dict.get("SMOTE", {})
                for cls in TARGET_TINY:
                    if cls in sm:
                        X_cond = np.vstack([X_cond, sm[cls]])
                        y_cond = np.concatenate([y_cond, [cls]*len(sm[cls])])

            cond_classes = sorted(np.unique(y_cond))
            le_cond = LabelEncoder().fit(cond_classes)

            for m in models_to_run:
                key = (cond, m)
                ck_name = f"seed{seed}_{cond}_{m}"
                cached = load_ckpt(ck_name)
                if cached is not None:
                    log(f"    {m}: loaded from checkpoint")
                    per, mf1_all, mf1_notiny, fpr = (
                        cached["per"], cached["mf1_all"],
                        cached["mf1_notiny"], cached["fpr"])
                else:
                    use_weights = (cond == "C1_Real_Balanced")

                    if m == "RF":
                        cw_param = "balanced" if use_weights else None
                        clf = RandomForestClassifier(
                            n_estimators=100, random_state=seed,
                            class_weight=cw_param, n_jobs=-1)
                        clf.fit(X_cond, y_cond)
                        preds = clf.predict(X_val)
                    else:  # XGB
                        y_enc = le_cond.transform(y_cond)
                        sw = None
                        if use_weights:
                            cw = compute_class_weight("balanced",
                                                      classes=cond_classes, y=y_cond)
                            cw_dict = dict(zip(cond_classes, cw))
                            sw = np.array([cw_dict[c] for c in y_cond])
                        # For val, only predict classes seen in cond_classes;
                        # remap val labels not in cond_classes -> Benign proxy
                        n_cls_c = len(cond_classes)
                        clf = XGBClassifier(
                            tree_method="hist", n_estimators=100,
                            random_state=seed, verbosity=0,
                            objective="multi:softprob",
                            num_class=n_cls_c)
                        clf.fit(X_enc := X_cond, y_enc, sample_weight=sw)
                        enc_preds = clf.predict(X_val)
                        preds = le_cond.inverse_transform(enc_preds)

                    # Remap val labels for classes absent from cond training set
                    # (e.g. TSTR may not have seen all 15 classes → predict those as Benign equiv)
                    per, mf1_all, mf1_notiny, fpr = metrics_from_cm(y_val, preds, classes)
                    save_ckpt(ck_name, {
                        "per": per, "mf1_all": mf1_all,
                        "mf1_notiny": mf1_notiny, "fpr": fpr
                    })
                    log(f"    {m}: macro-F1={mf1_all:.4f}  fpr={fpr:.5f}")

                for cls in ALL_TARGETS + ["Merged_Web_Attack"]:
                    all_per_class[key][cls]["prec"].append(per.get(cls, {}).get("prec", 0.))
                    all_per_class[key][cls]["rec"].append(per.get(cls, {}).get("rec", 0.))
                    all_per_class[key][cls]["f1"].append(per.get(cls, {}).get("f1", 0.))
                all_global[key]["mf1_all"].append(mf1_all)
                all_global[key]["mf1_notiny"].append(mf1_notiny)
                all_global[key]["fpr"].append(fpr)

    # ── Print raw tables ──────────────────────────────────────────────────────
    out_path = REPORTS_DIR / "augmentation_ablation.txt"
    lines = []
    def prnt(msg=""):
        print(msg, flush=True)
        lines.append(msg)

    prnt("="*100)
    prnt("AUGMENTATION ABLATION — RAW TABLES  (Val only; test split / D2 untouched)")
    prnt(f"Subsampled benign train: {BENIGN_SUB:,} rows. C0 and C1 ran under same subsample.")
    prnt("="*100)

    prnt("\n--- QUALITY CHECKS ---")
    prnt(f"{'Generator':<8} {'Class':<30} {'N_synth':>7} {'MeanKS':>7} {'CorrDiff':>9} "
         f"{'DetAUC':>7} {'Leak':>7}")
    prnt("-"*75)
    for q in quality_list:
        prnt(f"{q['generator']:<8} {q['class']:<30} {q['n_synth']:>7} "
             f"{q['mean_ks']:>7.4f} {q['corr_diff']:>9.4f} "
             f"{q['detector_auc']:>7.4f} {q['leakage_frac']:>7.4f}")

    for cond in conditions:
        for m in models_to_run:
            key = (cond, m)
            prnt(f"\n{'─'*100}")
            prnt(f"[{m}] {cond}")
            prnt(f"{'─'*100}")
            prnt(f"{'Class':<30} | {'Precision':^17} | {'Recall':^17} | {'F1':^17}")
            prnt(f"{'─'*30}-+-{'─'*17}-+-{'─'*17}-+-{'─'*17}")
            for cls in ALL_TARGETS + ["Merged_Web_Attack"]:
                p_list = all_per_class[key][cls]["prec"]
                r_list = all_per_class[key][cls]["rec"]
                f_list = all_per_class[key][cls]["f1"]
                pm, ps = np.mean(p_list), np.std(p_list)
                rm, rs = np.mean(r_list), np.std(r_list)
                fm, fs = np.mean(f_list), np.std(f_list)
                prnt(f"{cls:<30} | {pm:.4f} ± {ps:.4f}   | {rm:.4f} ± {rs:.4f}   | {fm:.4f} ± {fs:.4f}")
            g = all_global[key]
            mf_all_m, mf_all_s    = np.mean(g["mf1_all"]),    np.std(g["mf1_all"])
            mf_not_m, mf_not_s    = np.mean(g["mf1_notiny"]), np.std(g["mf1_notiny"])
            fpr_m,    fpr_s       = np.mean(g["fpr"]),        np.std(g["fpr"])
            prnt(f"{'─'*30}-+-{'─'*17}-+-{'─'*17}-+-{'─'*17}")
            prnt(f"{'Macro-F1 (All 15 classes)':<30} | {mf_all_m:.4f} ± {mf_all_s:.4f}   |")
            prnt(f"{'Macro-F1 (Excl. 3 tiny)':<30} | {mf_not_m:.4f} ± {mf_not_s:.4f}   |")
            prnt(f"{'Binary FPR':<30} | {fpr_m:.5f} ± {fpr_s:.5f}  |")

    prnt(f"\n{'='*100}")
    prnt("NOTE on XSS/Brute Force confusion:")
    prnt("  'Merged_Web_Attack' row above collapses XSS+Brute Force into one class.")
    prnt("  If Merged recall > individual recalls, the model confuses the two")
    prnt("  but correctly detects the overall 'Web Attack' threat.")
    prnt(f"{'='*100}")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    log(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()
