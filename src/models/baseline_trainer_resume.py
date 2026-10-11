"""
Resume script to finish the baseline training pipeline.
Runs only:
Feature Set A:
- (ii-f) XGBoost 15-class CAPPED
- (iii) Isolation Forest
- Near Duplicate Check
Feature Set B:
- All models
"""

import json
import warnings
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier
import logging

warnings.filterwarnings("ignore", category=UserWarning)
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

RARE_CLASSES = [
    "Infiltration", "Web Attack - Sql Injection",
    "Heartbleed", "Web Attack - XSS", "Bot",
]
CM_FOCUS_CLASSES = [
    "Bot", "Infiltration", "Web Attack - Brute Force", "Web Attack - XSS",
]
SUSPICIOUS_THRESHOLD = 0.999
WEIGHT_CAP = 100.0   # max ratio vs benign weight for capped variant


# ─────────────────────────── feature helpers ────────────────────────────────

def compute_cross_dataset_features(df: pd.DataFrame) -> pd.DataFrame:
    def map_proto(p):
        s = str(p).lower()
        if s in ("6", "tcp"):  return "tcp"
        if s in ("17", "udp"): return "udp"
        if s in ("1", "icmp"): return "icmp"
        return "other"
    out = pd.DataFrame(index=df.index)
    out["duration_s"]      = df["Flow Duration"] / 1e6
    out["fwd_pkts"]        = df["Total Fwd Packets"]
    out["bwd_pkts"]        = df["Total Backward Packets"]
    tot                    = out["fwd_pkts"] + out["bwd_pkts"]
    out["packets_per_sec"] = np.where(out["duration_s"] > 0, tot / out["duration_s"], 0)
    out["fwd_pkt_share"]   = np.where(tot > 0, out["fwd_pkts"] / tot, 0.5)
    out["no_reply"]        = (out["bwd_pkts"] == 0).astype(int)
    out["mean_iat_s"]      = np.where(tot > 1, out["duration_s"] / (tot - 1), 0)
    proto   = df["Protocol"].apply(map_proto)
    dummies = pd.get_dummies(proto, prefix="proto", dtype=float)
    for c in ("proto_tcp", "proto_udp", "proto_icmp", "proto_other"):
        out[c] = dummies.get(c, pd.Series(0.0, index=df.index)).values
    return out


def _section(t):  logger.info(f"\n{'═'*72}\n  {t}\n{'═'*72}")
def _sub(t):      logger.info(f"\n{'─'*60}\n  {t}\n{'─'*60}")


# ─────────────────────── Mode A: Binary evaluation ──────────────────────────

def eval_binary(model_name, y_true_bin, y_pred, y_prob) -> dict:
    prec      = precision_score(y_true_bin, y_pred, zero_division=0)
    rec       = recall_score(y_true_bin, y_pred, zero_division=0)
    f1        = f1_score(y_true_bin, y_pred, zero_division=0)
    bin_macro = f1_score(y_true_bin, y_pred, average="macro", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y_true_bin, y_pred, labels=[0, 1]).ravel()
    fpr     = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    pr_auc  = average_precision_score(y_true_bin, y_prob) if y_prob is not None else 0.0
    roc_auc = roc_auc_score(y_true_bin, y_prob)           if y_prob is not None else 0.0

    logger.info(f"\n  ┌─ (A) BINARY DETECTION ────────────────────────────────────────")
    logger.info(f"  │  Precision:       {prec:.4f}")
    logger.info(f"  │  Recall:          {rec:.4f}")
    logger.info(f"  │  F1:              {f1:.4f}")
    logger.info(f"  │  Binary-Macro-F1: {bin_macro:.4f}")
    logger.info(f"  │  PR-AUC:          {pr_auc:.4f}")
    logger.info(f"  │  ROC-AUC:         {roc_auc:.4f}")
    logger.info(f"  │  FPR:             {fpr:.6f}")
    logger.info(f"  │  TP:{tp:>7}  FP:{fp:>7}  FN:{fn:>7}  TN:{tn:>9}")
    logger.info(f"  └───────────────────────────────────────────────────────────────")

    return dict(precision=prec, recall=rec, f1=f1, binary_macro_f1=bin_macro,
                pr_auc=pr_auc, roc_auc=roc_auc, fpr=fpr,
                tp=int(tp), fp=int(fp), fn=int(fn), tn=int(tn))


# ─────────────────────── Mode B: per-class table ────────────────────────────

def eval_perclass_binary(model_name, y_true_bin, y_pred_bin, y_true_labels) -> dict:
    classes = sorted(y_true_labels.unique())
    rows = []
    zero_recall_attack = []

    arr_true = y_true_labels.values
    for c in classes:
        mask    = arr_true == c
        support = int(mask.sum())
        if c == "Benign":
            dr = float((y_pred_bin[mask] == 0).mean()) if support > 0 else 0.0
        else:
            dr = float(y_pred_bin[mask].mean()) if support > 0 else 0.0

        if c != "Benign" and dr == 0.0:
            zero_recall_attack.append(c)

        flag = ""
        if c != "Benign" and dr > SUSPICIOUS_THRESHOLD and support > 5:
            flag = "🚩 SUSPICIOUS (>0.999)"
        elif support < 10:
            flag = "⚠️ FEW SAMPLES"

        rows.append(dict(Class=c, Support=support, DR=dr, Flag=flag))

    df_rows = pd.DataFrame(rows)

    logger.info(f"\n  ┌─ (B) PER-CLASS DETECTION RATE [binary model] ─────────────────")
    logger.info(f"  │  Attack classes with zero detection: {len(zero_recall_attack)}")
    for c in zero_recall_attack:
        logger.info(f"  │    - {c}")
    logger.info(f"  │")
    logger.info(f"  │  {'Class':<32} {'Support':>8}  {'DR':>8}  Flag")
    logger.info(f"  │  {'─'*62}")
    for _, r in df_rows.iterrows():
        logger.info(f"  │  {r['Class']:<32} {r['Support']:>8}  {r['DR']:>8.4f}  {r['Flag']}")

    susp = df_rows[df_rows["Flag"].str.startswith("🚩", na=False)]
    if len(susp):
        logger.info(f"  │\n  │  🚩 SUSPICIOUS:")
        for _, r in susp.iterrows():
            logger.info(f"  │     {r['Class']}: DR={r['DR']:.4f}, n={r['Support']}")
    logger.info(f"  └───────────────────────────────────────────────────────────────")

    return dict(zero_detection_count=len(zero_recall_attack),
                zero_detection_classes=zero_recall_attack,
                per_class=df_rows.to_dict(orient="records"))


def eval_perclass_multiclass(model_name, y_true_labels, y_pred_labels,
                              reports_dir) -> dict:
    classes  = sorted(y_true_labels.unique())
    all_seen = sorted(set(list(y_true_labels.unique()) +
                          list(np.unique(y_pred_labels))))
    cm       = confusion_matrix(y_true_labels, y_pred_labels, labels=all_seen)
    idx      = {c: i for i, c in enumerate(all_seen)}

    rows = []
    zero_recall_attack = []

    for c in classes:
        i        = idx.get(c)
        support  = int(cm[i, :].sum())
        tp_c     = int(cm[i, i])
        fp_c     = int(cm[:, i].sum()) - tp_c

        rec_c  = tp_c / support           if support > 0          else 0.0
        prec_c = tp_c / (tp_c + fp_c)     if (tp_c + fp_c) > 0   else 0.0
        f1_c   = (2 * prec_c * rec_c / (prec_c + rec_c)
                  if (prec_c + rec_c) > 0 else 0.0)

        if c != "Benign" and rec_c == 0.0:
            zero_recall_attack.append(c)

        flag = ""
        if c != "Benign" and rec_c > SUSPICIOUS_THRESHOLD and support > 5:
            flag = "🚩 SUSPICIOUS (>0.999)"
        elif support < 10:
            flag = "⚠️ FEW SAMPLES"

        rows.append(dict(Class=c, Support=support,
                         Prec=prec_c, Rec=rec_c, F1=f1_c, Flag=flag))

    df_rows  = pd.DataFrame(rows)
    macro_f1 = f1_score(y_true_labels, y_pred_labels,
                        labels=classes, average="macro", zero_division=0)

    logger.info(f"\n  ┌─ (B) 15-CLASS EVALUATION [multiclass model] ──────────────────")
    logger.info(f"  │  15-class Macro-F1: {macro_f1:.4f}")
    logger.info(f"  │  Attack classes with zero recall: {len(zero_recall_attack)}")
    for c in zero_recall_attack:
        logger.info(f"  │    - {c}")
    logger.info(f"  │")
    logger.info(f"  │  {'Class':<32} {'Support':>8}  {'Prec':>7}  {'Rec':>7}  {'F1':>7}  Flag")
    logger.info(f"  │  {'─'*78}")
    for _, r in df_rows.iterrows():
        logger.info(f"  │  {r['Class']:<32} {r['Support']:>8}  "
                    f"{r['Prec']:>7.4f}  {r['Rec']:>7.4f}  {r['F1']:>7.4f}  {r['Flag']}")

    susp = df_rows[df_rows["Flag"].str.startswith("🚩", na=False)]
    if len(susp):
        logger.info(f"  │\n  │  🚩 SUSPICIOUS:")
        for _, r in susp.iterrows():
            logger.info(f"  │     {r['Class']}: Rec={r['Rec']:.4f}, n={r['Support']}")
    logger.info(f"  └───────────────────────────────────────────────────────────────")

    safe = "".join(c if c.isalnum() else "_" for c in model_name)[:60]
    cm_path = reports_dir / f"cm_{safe}.json"
    with open(cm_path, "w") as f:
        json.dump({"model": model_name, "classes": all_seen,
                   "matrix": cm.tolist()}, f, indent=2)

    _print_cm_rows(cm, all_seen, model_name)

    return dict(macro_f1_15=macro_f1,
                zero_recall_count=len(zero_recall_attack),
                zero_recall_classes=zero_recall_attack,
                per_class=df_rows.to_dict(orient="records"),
                cm_path=str(cm_path))


def _print_cm_rows(cm, all_seen, model_name):
    idx = {c: i for i, c in enumerate(all_seen)}
    focus = [c for c in CM_FOCUS_CLASSES if c in idx]
    if not focus:
        return
    logger.info(f"\n  ┌─ CM ROWS (focus classes) ──────────────────────────────────────")
    pred_totals = cm.sum(axis=0)
    nonzero_cols = [j for j, t in enumerate(pred_totals) if t > 0]
    col_names = [all_seen[j] for j in nonzero_cols]
    header = f"  │  {'True\\Pred':<32} " + "  ".join(f"{c[:10]:>10}" for c in col_names)
    logger.info(header)
    logger.info(f"  │  {'─'*max(60, len(header)-4)}")
    for c in focus:
        i = idx.get(c)
        if i is None:
            continue
        row_vals = [cm[i, j] for j in nonzero_cols]
        row_str  = "  ".join(f"{v:>10}" for v in row_vals)
        logger.info(f"  │  {c:<32} {row_str}")
    logger.info(f"  └───────────────────────────────────────────────────────────────")


def evaluate_binary_model(model_name, y_true_bin, y_pred_bin,
                           y_prob, y_true_labels, reports_dir):
    _section(model_name)
    res_a = eval_binary(model_name, y_true_bin, y_pred_bin, y_prob)
    res_b = eval_perclass_binary(model_name, y_true_bin, y_pred_bin, y_true_labels)
    return {"model": model_name, "mode": "binary", "binary": res_a, "perclass": res_b}


def evaluate_multiclass_model(model_name, y_true_bin, y_pred_bin,
                               y_prob_bin, y_true_labels, y_pred_labels,
                               reports_dir):
    _section(model_name)
    res_a = eval_binary(model_name, y_true_bin, y_pred_bin, y_prob_bin)
    res_b = eval_perclass_multiclass(model_name, y_true_labels, y_pred_labels,
                                     reports_dir)
    return {"model": model_name, "mode": "multiclass", "binary": res_a, "multiclass": res_b}


def near_duplicate_check(X_train, train_labels, X_val, val_labels, reports_dir):
    _section("NEAR-DUPLICATE CHECK — Rare Classes")
    logger.info("  Rule: val row is a near-copy if NN_dist(val→same-class train)"
                " ≤ median within-train same-class NN dist")
    hdr = (f"  {'Class':<32} {'TrN':>5} {'VaN':>5} "
           f"{'MedWithinTr':>12} {'MedValTr':>10} "
           f"{'NearCopies':>11} {'FracNC':>8}  Status")
    logger.info(hdr)
    logger.info(f"  {'─'*98}")

    report = {}
    tr_arr  = train_labels.values
    val_arr = val_labels.values

    for cls in RARE_CLASSES:
        tr_idx  = np.where(tr_arr  == cls)[0]
        val_idx = np.where(val_arr == cls)[0]
        n_tr, n_val = len(tr_idx), len(val_idx)

        if n_tr == 0 or n_val == 0:
            logger.info(f"  {cls:<32} {n_tr:>5} {n_val:>5}  — skipped (no rows in split)")
            report[cls] = {"skipped": True, "train_n": n_tr, "val_n": n_val}
            continue

        X_tr_cls  = X_train[tr_idx]
        X_val_cls = X_val[val_idx]

        k_w = min(2, n_tr)
        nn_w = NearestNeighbors(n_neighbors=k_w, n_jobs=-1)
        nn_w.fit(X_tr_cls)
        d_w, _ = nn_w.kneighbors(X_tr_cls)
        median_within = float(np.median(d_w[:, k_w - 1]))

        nn_c = NearestNeighbors(n_neighbors=1, n_jobs=-1)
        nn_c.fit(X_tr_cls)
        d_c, _ = nn_c.kneighbors(X_val_cls)
        val_dists = d_c[:, 0]

        median_val = float(np.median(val_dists))
        near_mask  = val_dists <= median_within
        n_near     = int(near_mask.sum())
        frac_nc    = n_near / n_val

        status = "🚩 SUSPICIOUS" if (frac_nc > 0.5 or (n_near > 0 and n_val <= 5)) else "✓ OK"

        logger.info(f"  {cls:<32} {n_tr:>5} {n_val:>5} "
                    f"{median_within:>12.6f} {median_val:>10.6f} "
                    f"{n_near:>11} {frac_nc:>8.3f}  {status}")

        report[cls] = {
            "train_n": n_tr, "val_n": n_val,
            "median_within_train": median_within,
            "median_val_to_train": median_val,
            "near_copies": n_near, "frac_near_copies": frac_nc,
            "status": status,
        }

    with open(reports_dir / "near_dup_check.json", "w") as f:
        json.dump(report, f, indent=2)
    logger.info(f"\n  Saved: reports/near_dup_check.json")


def make_sample_weights(train_labels, le, capped: bool):
    counts   = Counter(train_labels)
    n_cls    = len(le.classes_)
    total    = len(train_labels)
    cw       = {c: total / (n_cls * counts[c]) for c in le.classes_}
    benign_w = cw["Benign"]

    if capped:
        cap = WEIGHT_CAP * benign_w
        cw  = {c: min(w, cap) for c, w in cw.items()}
        logger.info(f"  Capped sample weights at {WEIGHT_CAP}× benign weight "
                    f"({cap:.4f}). Before/after for Infiltration: "
                    f"{total/(n_cls*counts.get('Infiltration',1)):.1f} → "
                    f"{cw.get('Infiltration', 0):.4f}")

    return np.array([cw[c] for c in train_labels])


def make_rf_class_weight(train_labels, le, capped: bool):
    counts   = Counter(train_labels)
    n_cls    = len(le.classes_)
    total    = len(train_labels)
    cw       = {c: total / (n_cls * counts[c]) for c in le.classes_}
    benign_w = cw["Benign"]

    if capped:
        cap = WEIGHT_CAP * benign_w
        cw  = {c: min(w, cap) for c, w in cw.items()}

    le_cw = {le.transform([c])[0]: w for c, w in cw.items()}
    return le_cw


def run_baselines_resume():
    splits_dir  = Path("data/processed/splits")
    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    models_dir  = Path("saved_models")
    models_dir.mkdir(exist_ok=True)

    logger.info("Loading splits for resume...")
    train_df = pd.read_parquet(splits_dir / "train.parquet")
    val_df   = pd.read_parquet(splits_dir / "val.parquet")
    
    y_train_bin  = (train_df["Label"] != "Benign").astype(int).values
    y_val_bin    = (val_df["Label"]   != "Benign").astype(int).values
    val_labels   = val_df["Label"].reset_index(drop=True)
    train_labels = train_df["Label"].reset_index(drop=True)

    le = LabelEncoder()
    le.fit(train_labels)
    y_train_mc  = le.transform(train_labels)
    y_val_mc    = le.transform(val_labels)
    benign_idx  = list(le.classes_).index("Benign")
    n_cls       = len(le.classes_)

    exclude    = {"Label", "is_attack", "MetricGroup", "row_hash"}
    feat_cols  = sorted(c for c in train_df.columns if c not in exclude)
    train_full = train_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
    val_full   = val_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
    scaler_full = StandardScaler()
    X_train_A  = scaler_full.fit_transform(train_full)
    X_val_A    = scaler_full.transform(val_full)

    mapped_tr   = compute_cross_dataset_features(train_df)
    mapped_va   = compute_cross_dataset_features(val_df)
    cross_cols  = mapped_tr.columns.tolist()
    scaler_cross = StandardScaler()
    X_train_B   = scaler_cross.fit_transform(mapped_tr)
    X_val_B     = scaler_cross.transform(mapped_va)

    all_results: dict = {}

    for fset_name, X_tr, X_va in [
        ("Feature Set A (Full 77 D1)",       X_train_A, X_val_A),
        ("Feature Set B (Cross-Dataset 11)",  X_train_B, X_val_B),
    ]:
        logger.info(f"\n\n{'#'*72}\n  {fset_name}\n{'#'*72}")
        fset_results = []

        if "Feature Set B" in fset_name:
            # ── (i-a) Majority Class ─────────────────────────────────────────
            _sub("(i-a) Majority Class — always Benign")
            y0 = np.zeros_like(y_val_bin)
            p0 = np.zeros(len(y_val_bin), dtype=float)
            r  = evaluate_binary_model(f"[{fset_name}] Majority Class",
                                       y_val_bin, y0, p0, val_labels, reports_dir)
            fset_results.append(r)

            # ── (i-b) Depth-2 Decision Tree ──────────────────────────────────
            _sub("(i-b) Depth-2 Decision Tree")
            dt = DecisionTreeClassifier(max_depth=2, random_state=42)
            dt.fit(X_tr, y_train_bin)
            y_pred_dt = dt.predict(X_va)
            y_prob_dt = dt.predict_proba(X_va)[:, 1]
            r = evaluate_binary_model(f"[{fset_name}] Depth-2 Decision Tree",
                                      y_val_bin, y_pred_dt, y_prob_dt, val_labels, reports_dir)
            fset_results.append(r)

            # ── (ii-a) RF Binary ─────────────────────────────────────────────
            _sub("(ii-a) RF Binary (class_weight='balanced', 100 trees)")
            rf_bin = RandomForestClassifier(n_estimators=100, class_weight="balanced",
                                            random_state=42, n_jobs=-1)
            rf_bin.fit(X_tr, y_train_bin)
            y_pred_rfb = rf_bin.predict(X_va)
            y_prob_rfb = rf_bin.predict_proba(X_va)[:, 1]
            r = evaluate_binary_model(f"[{fset_name}] RF Binary (balanced)",
                                      y_val_bin, y_pred_rfb, y_prob_rfb, val_labels, reports_dir)
            fset_results.append(r)

            # ── (ii-b) RF 15-class UNCAPPED ──────────────────────────────────
            _sub("(ii-b) RF 15-class UNCAPPED (balanced, 100 trees)")
            cw_unc = make_rf_class_weight(train_labels, le, capped=False)
            rf_mc_unc = RandomForestClassifier(n_estimators=100, class_weight=cw_unc,
                                               random_state=42, n_jobs=-1)
            rf_mc_unc.fit(X_tr, y_train_mc)
            y_pred_rfmc_u   = rf_mc_unc.predict(X_va)
            y_prob_rfmc_u   = rf_mc_unc.predict_proba(X_va)
            y_lbl_rfmc_u    = le.inverse_transform(y_pred_rfmc_u)
            y_prob_bin_rfu  = 1.0 - y_prob_rfmc_u[:, benign_idx]
            y_pred_bin_rfu  = (y_lbl_rfmc_u != "Benign").astype(int)
            r = evaluate_multiclass_model(
                f"[{fset_name}] RF 15-class UNCAPPED (balanced)",
                y_val_bin, y_pred_bin_rfu, y_prob_bin_rfu,
                val_labels, y_lbl_rfmc_u, reports_dir)
            fset_results.append(r)

            # ── (ii-c) RF 15-class CAPPED ────────────────────────────────────
            _sub(f"(ii-c) RF 15-class CAPPED (cap={WEIGHT_CAP}×benign, 100 trees)")
            cw_cap = make_rf_class_weight(train_labels, le, capped=True)
            rf_mc_cap = RandomForestClassifier(n_estimators=100, class_weight=cw_cap,
                                               random_state=42, n_jobs=-1)
            rf_mc_cap.fit(X_tr, y_train_mc)
            y_pred_rfmc_c   = rf_mc_cap.predict(X_va)
            y_prob_rfmc_c   = rf_mc_cap.predict_proba(X_va)
            y_lbl_rfmc_c    = le.inverse_transform(y_pred_rfmc_c)
            y_prob_bin_rfc  = 1.0 - y_prob_rfmc_c[:, benign_idx]
            y_pred_bin_rfc  = (y_lbl_rfmc_c != "Benign").astype(int)
            r = evaluate_multiclass_model(
                f"[{fset_name}] RF 15-class CAPPED (cap={WEIGHT_CAP}×)",
                y_val_bin, y_pred_bin_rfc, y_prob_bin_rfc,
                val_labels, y_lbl_rfmc_c, reports_dir)
            fset_results.append(r)

            # ── (ii-d) XGBoost Binary ────────────────────────────────────────
            _sub("(ii-d) XGBoost Binary (scale_pos_weight, hist, 100 trees)")
            n_neg = (y_train_bin == 0).sum()
            n_pos = (y_train_bin == 1).sum()
            spw   = n_neg / n_pos if n_pos > 0 else 1.0
            xgb_bin = XGBClassifier(n_estimators=100, max_depth=6, scale_pos_weight=spw,
                                     random_state=42, n_jobs=-1, tree_method="hist",
                                     eval_metric="logloss", verbosity=0)
            xgb_bin.fit(X_tr, y_train_bin)
            y_pred_xb = xgb_bin.predict(X_va)
            y_prob_xb = xgb_bin.predict_proba(X_va)[:, 1]
            r = evaluate_binary_model(f"[{fset_name}] XGBoost Binary (weighted, hist)",
                                      y_val_bin, y_pred_xb, y_prob_xb, val_labels, reports_dir)
            fset_results.append(r)

            # ── (ii-e) XGBoost 15-class UNCAPPED ─────────────────────────────
            _sub("(ii-e) XGBoost 15-class UNCAPPED (sample_weight, hist, 100 trees)")
            sw_unc = make_sample_weights(train_labels, le, capped=False)
            xgb_mc_unc = XGBClassifier(n_estimators=100, max_depth=6,
                                       random_state=42, n_jobs=-1,
                                       tree_method="hist", eval_metric="mlogloss",
                                       verbosity=0, objective="multi:softprob",
                                       num_class=n_cls)
            xgb_mc_unc.fit(X_tr, y_train_mc, sample_weight=sw_unc)
            y_pred_xmu  = xgb_mc_unc.predict(X_va)
            y_prob_xmu  = xgb_mc_unc.predict_proba(X_va)
            y_lbl_xmu   = le.inverse_transform(y_pred_xmu)
            y_prob_xmu_b = 1.0 - y_prob_xmu[:, benign_idx]
            y_pred_xmu_b = (y_lbl_xmu != "Benign").astype(int)
            r = evaluate_multiclass_model(
                f"[{fset_name}] XGBoost 15-class UNCAPPED (hist)",
                y_val_bin, y_pred_xmu_b, y_prob_xmu_b,
                val_labels, y_lbl_xmu, reports_dir)
            fset_results.append(r)

        # We need to run these for BOTH Feature Set A and B:
        # ── (ii-f) XGBoost 15-class CAPPED ───────────────────────────────
        _sub(f"(ii-f) XGBoost 15-class CAPPED (cap={WEIGHT_CAP}×benign, hist, 100 trees)")
        sw_cap = make_sample_weights(train_labels, le, capped=True)
        xgb_mc_cap = XGBClassifier(n_estimators=100, max_depth=6,
                                   random_state=42, n_jobs=-1,
                                   tree_method="hist", eval_metric="mlogloss",
                                   verbosity=0, objective="multi:softprob",
                                   num_class=n_cls)
        xgb_mc_cap.fit(X_tr, y_train_mc, sample_weight=sw_cap)
        y_pred_xmc  = xgb_mc_cap.predict(X_va)
        y_prob_xmc  = xgb_mc_cap.predict_proba(X_va)
        y_lbl_xmc   = le.inverse_transform(y_pred_xmc)
        y_prob_xmc_b = 1.0 - y_prob_xmc[:, benign_idx]
        y_pred_xmc_b = (y_lbl_xmc != "Benign").astype(int)
        r = evaluate_multiclass_model(
            f"[{fset_name}] XGBoost 15-class CAPPED (cap={WEIGHT_CAP}×, hist)",
            y_val_bin, y_pred_xmc_b, y_prob_xmc_b,
            val_labels, y_lbl_xmc, reports_dir)
        fset_results.append(r)

        # ── (iii) Isolation Forest ────────────────────────────────────────
        _sub("(iii) Isolation Forest — benign-only anomaly model")
        X_benign  = X_tr[y_train_bin == 0]
        iso       = IsolationForest(n_estimators=100, contamination=0.01,
                                    random_state=42, n_jobs=-1)
        iso.fit(X_benign)
        y_pred_iso = (iso.predict(X_va) == -1).astype(int)
        y_raw_iso  = -iso.decision_function(X_va)
        y_prob_iso = (y_raw_iso - y_raw_iso.min()) / (y_raw_iso.max() - y_raw_iso.min() + 1e-10)
        r = evaluate_binary_model(f"[{fset_name}] Isolation Forest (benign-only)",
                                  y_val_bin, y_pred_iso, y_prob_iso, val_labels, reports_dir)
        fset_results.append(r)

        all_results[fset_name] = fset_results

    # ── Near-dup check (Feature Set A scaled space) ───────────────────────
    near_duplicate_check(X_train_A, train_labels, X_val_A, val_labels, reports_dir)

if __name__ == "__main__":
    run_baselines_resume()
