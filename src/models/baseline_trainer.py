"""
Baseline Training Pipeline — Validation Only, No Augmentation.

Changes vs previous version:
- 15-class Macro-F1 suppressed for binary-output models (meaningful only for
  true multiclass predictors: RF 15-class and XGB 15-class).
- Mode B Detection Rate for binary models derived directly from binary
  predictions (y_pred==1 per class), NOT from a 15-class CM (which is wrong
  when predictions are only "attack"/"Benign").
- CM rows printed for Bot, Infiltration, Web Attack-Brute Force, XSS.
- Capped vs uncapped class weights compared for RF 15-class and XGB 15-class.
- near_duplicate_check uses: near_copy iff val→train NN dist <= median
  within-train same-class NN dist; reports fraction per class.
- All seeds fixed; numbers must be bit-identical across restarts.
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
WEIGHT_CAP = 100.0   # max ratio vs benign weight → cap7.85 variant
WEIGHT_CAP_ABS = 100.0  # absolute weight cap variant → cap100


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
    """
    Mode B for BINARY-OUTPUT models.
    DR = fraction of each true class detected (predicted as 1).
    No 15-class Macro-F1 (meaningless for binary classifiers).
    """
    classes = sorted(y_true_labels.unique())
    rows = []
    zero_recall_attack = []

    arr_true = y_true_labels.values
    for c in classes:
        mask    = arr_true == c
        support = int(mask.sum())
        if c == "Benign":
            # Fraction of Benign correctly classified as 0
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
    """
    Mode B for TRUE MULTICLASS models.
    Precision, Recall, F1 all derived from the full NxN confusion matrix.
    15-class Macro-F1 reported.
    """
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

    # Save full CM
    safe = "".join(c if c.isalnum() else "_" for c in model_name)[:60]
    cm_path = reports_dir / f"cm_{safe}.json"
    with open(cm_path, "w") as f:
        json.dump({"model": model_name, "classes": all_seen,
                   "matrix": cm.tolist()}, f, indent=2)

    # Print focus rows from CM
    _print_cm_rows(cm, all_seen, model_name)

    return dict(macro_f1_15=macro_f1,
                zero_recall_count=len(zero_recall_attack),
                zero_recall_classes=zero_recall_attack,
                per_class=df_rows.to_dict(orient="records"),
                cm_path=str(cm_path))


def _print_cm_rows(cm, all_seen, model_name):
    """Print confusion matrix rows for focus classes."""
    idx = {c: i for i, c in enumerate(all_seen)}
    focus = [c for c in CM_FOCUS_CLASSES if c in idx]
    if not focus:
        return
    logger.info(f"\n  ┌─ CM ROWS (focus classes) ──────────────────────────────────────")
    # Header: show only non-zero prediction columns for clarity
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


# ─────────────────── evaluate_model wrapper ─────────────────────────────────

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


# ─────────────────── Near-duplicate check ───────────────────────────────────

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

        # Within-train NN: k=2 so second neighbour is the true nearest (not self)
        k_w = min(2, n_tr)
        nn_w = NearestNeighbors(n_neighbors=k_w, n_jobs=-1)
        nn_w.fit(X_tr_cls)
        d_w, _ = nn_w.kneighbors(X_tr_cls)
        # If only 1 train sample, d_w has shape (1,1) with dist=0
        median_within = float(np.median(d_w[:, k_w - 1]))

        # Val → train NN
        nn_c = NearestNeighbors(n_neighbors=1, n_jobs=-1)
        nn_c.fit(X_tr_cls)
        d_c, _ = nn_c.kneighbors(X_val_cls)
        val_dists = d_c[:, 0]

        median_val = float(np.median(val_dists))
        near_mask  = val_dists <= median_within
        n_near     = int(near_mask.sum())
        frac_nc    = n_near / n_val

        # Flag rule: frac_nc > 0.8 AND MedValTr < MedWithinTr (expected ~0.5 under no leakage)
        if frac_nc > 0.8 and median_val < median_within:
            status = "🚩 SUSPICIOUS (frac>0.8 and MedValTr<MedWithinTr)"
        else:
            status = "no evidence"
        # Note tiny classes (n_val<=5): flag added for context only
        if n_val <= 5:
            status += " [n_val<=5, interpret with caution]"

        logger.info(f"  {cls:<32} {n_tr:>5} {n_val:>5} "
                    f"{median_within:>12.6f} {median_val:>10.6f} "
                    f"{n_near:>11} {frac_nc:>8.3f}  {status}")

        report[cls] = {
            "TrN": n_tr, "VaN": n_val,
            "MedWithinTr": median_within,
            "MedValTr": median_val,
            "NearCopies": n_near, "FracNC": frac_nc,
            "status": status,
        }

    with open(reports_dir / "near_dup_check.json", "w") as f:
        json.dump(report, f, indent=2)
    logger.info(f"\n  Saved: reports/near_dup_check.json")


# ─────────────────── compute sample weights ─────────────────────────────────

def make_sample_weights(train_labels, le, capped: bool):
    """
    Per-class sample weight = total / (n_classes * class_count).
    If capped=True, clamp each weight to <= WEIGHT_CAP * benign_weight.
    Returns array of per-sample weights.
    """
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
    """
    class_weight dict for RandomForest.
    Balanced = total / (n_classes * class_count).
    If capped, clamp the inverse-frequency at WEIGHT_CAP × benign weight.
    """
    counts   = Counter(train_labels)
    n_cls    = len(le.classes_)
    total    = len(train_labels)
    cw       = {c: total / (n_cls * counts[c]) for c in le.classes_}
    benign_w = cw["Benign"]

    if capped:
        cap = WEIGHT_CAP * benign_w
        cw  = {c: min(w, cap) for c, w in cw.items()}
        logger.info(f"  RF class_weight cap={WEIGHT_CAP}× benign ({cap:.4f}). "
                    f"Infiltration: {total/(n_cls*counts.get('Infiltration',1)):.1f}→"
                    f"{cw.get('Infiltration', 0):.4f}")

    # RF requires integer-keyed dict when fitting on encoded labels
    le_cw = {le.transform([c])[0]: w for c, w in cw.items()}
    return le_cw


def print_weight_tables(train_labels, le):
    """Print per-class weight tables for uncapped, cap7.85, and cap100 variants."""
    from collections import Counter
    counts  = Counter(train_labels)
    n_cls   = len(le.classes_)
    total   = len(train_labels)
    cw_raw  = {c: total / (n_cls * counts[c]) for c in le.classes_}
    bw      = cw_raw["Benign"]
    cw_785  = {c: min(w, WEIGHT_CAP * bw)   for c, w in cw_raw.items()}
    cw_100  = {c: min(w, WEIGHT_CAP_ABS)    for c, w in cw_raw.items()}

    logger.info("\n" + "═"*80)
    logger.info("  PER-CLASS WEIGHT TABLE")
    logger.info("  Benign weight (balanced) = {:.4f}".format(bw))
    logger.info("  cap7.85  = min(w, {:.1f} × {:.4f}) = {:.4f}".format(
        WEIGHT_CAP, bw, WEIGHT_CAP * bw))
    logger.info("  cap100   = min(w, {:.1f})".format(WEIGHT_CAP_ABS))
    logger.info("  {:<30} {:>12} {:>10} {:>10}".format(
        "Class", "Uncapped", "Cap7.85", "Cap100"))
    logger.info("  " + "-"*62)
    for c in sorted(le.classes_):
        logger.info("  {:<30} {:>12.4f} {:>10.4f} {:>10.4f}".format(
            c, cw_raw[c], cw_785[c], cw_100[c]))
    logger.info("═"*80)


# ─────────────────────────── main pipeline ──────────────────────────────────

def run_baselines():
    splits_dir  = Path("data/processed/splits")
    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    models_dir  = Path("saved_models")
    models_dir.mkdir(exist_ok=True)

    logger.info("Loading splits...")
    train_df = pd.read_parquet(splits_dir / "train.parquet")
    val_df   = pd.read_parquet(splits_dir / "val.parquet")
    logger.info(f"Train: {len(train_df):,} rows  |  Val: {len(val_df):,} rows")
    logger.info("Conflict note: 540 dropped rows = 270 unique feature vectors, "
                "each appearing with 2+ conflicting labels.")

    y_train_bin  = (train_df["Label"] != "Benign").astype(int).values
    y_val_bin    = (val_df["Label"]   != "Benign").astype(int).values
    val_labels   = val_df["Label"].reset_index(drop=True)
    train_labels = train_df["Label"].reset_index(drop=True)

    # LabelEncoder shared across feature sets
    le = LabelEncoder()
    le.fit(train_labels)
    y_train_mc  = le.transform(train_labels)
    y_val_mc    = le.transform(val_labels)
    benign_idx  = list(le.classes_).index("Benign")
    n_cls       = len(le.classes_)

    # Feature Set A
    exclude    = {"Label", "is_attack", "MetricGroup", "row_hash"}
    feat_cols  = sorted(c for c in train_df.columns if c not in exclude)
    train_full = train_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
    val_full   = val_df[feat_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
    scaler_full = StandardScaler()
    X_train_A  = scaler_full.fit_transform(train_full)
    X_val_A    = scaler_full.transform(val_full)
    logger.info(f"Feature Set A: {len(feat_cols)} features | "
                f"scaler fit on {len(train_df):,} train rows only")

    # Feature Set B
    mapped_tr   = compute_cross_dataset_features(train_df)
    mapped_va   = compute_cross_dataset_features(val_df)
    cross_cols  = mapped_tr.columns.tolist()
    scaler_cross = StandardScaler()
    X_train_B   = scaler_cross.fit_transform(mapped_tr)
    X_val_B     = scaler_cross.transform(mapped_va)
    logger.info(f"Feature Set B: {len(cross_cols)} features | "
                f"scaler fit on {len(train_df):,} train rows only")

    joblib.dump(scaler_full,  models_dir / "scaler_full_d1.joblib")
    joblib.dump(scaler_cross, models_dir / "scaler_cross_dataset.joblib")
    joblib.dump(feat_cols,    models_dir / "full_feature_cols.joblib")
    joblib.dump(cross_cols,   models_dir / "cross_feature_cols.joblib")

    all_results: dict = {}

    # Print weight tables once (same labels for both feature sets)
    print_weight_tables(train_labels, le)

    # Precompute benign raw weight for cap7.85 label in loop headers
    from collections import Counter as _Counter
    _counts      = _Counter(train_labels)
    _total       = len(train_labels)
    _n_cls_val   = len(le.classes_)
    cw_raw_benign = _total / (_n_cls_val * _counts["Benign"])

    for fset_name, X_tr, X_va in [
        ("Feature Set A (Full 77 D1)",       X_train_A, X_val_A),
        ("Feature Set B (Cross-Dataset 11)",  X_train_B, X_val_B),
    ]:
        logger.info(f"\n\n{'#'*72}\n  {fset_name}\n{'#'*72}")
        fset_results = []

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
        logger.info(f"  scale_pos_weight = {spw:.4f}")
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

        # ── (ii-f) XGBoost 15-class CAPPED (cap7.85 = 100x benign) ─────────
        _sub(f"(ii-f) XGBoost 15-class cap7.85 (cap={WEIGHT_CAP}×benign={WEIGHT_CAP*cw_raw_benign:.4f}, hist, 100 trees)")
        sw_cap785 = make_sample_weights(train_labels, le, capped=True)
        xgb_mc_cap785 = XGBClassifier(n_estimators=100, max_depth=6,
                                      random_state=42, n_jobs=-1,
                                      tree_method="hist", eval_metric="mlogloss",
                                      verbosity=0, objective="multi:softprob",
                                      num_class=n_cls)
        xgb_mc_cap785.fit(X_tr, y_train_mc, sample_weight=sw_cap785)
        y_pred_xmc785  = xgb_mc_cap785.predict(X_va)
        y_prob_xmc785  = xgb_mc_cap785.predict_proba(X_va)
        y_lbl_xmc785   = le.inverse_transform(y_pred_xmc785)
        y_prob_xmc785_b = 1.0 - y_prob_xmc785[:, benign_idx]
        y_pred_xmc785_b = (y_lbl_xmc785 != "Benign").astype(int)
        r = evaluate_multiclass_model(
            f"[{fset_name}] XGBoost 15-class cap7.85 (cap={WEIGHT_CAP}×, hist)",
            y_val_bin, y_pred_xmc785_b, y_prob_xmc785_b,
            val_labels, y_lbl_xmc785, reports_dir)
        fset_results.append(r)

        # ── (ii-g) XGBoost 15-class CAPPED absolute (cap100 = w<=100) ────────
        _sub(f"(ii-g) XGBoost 15-class cap100 (absolute cap={WEIGHT_CAP_ABS}, hist, 100 trees)")
        from collections import Counter
        counts_tmp = Counter(train_labels)
        total_tmp  = len(train_labels)
        cw_raw_abs = {c: total_tmp / (n_cls * counts_tmp[c]) for c in le.classes_}
        sw_cap100 = np.array([min(cw_raw_abs[c], WEIGHT_CAP_ABS) for c in train_labels])
        xgb_mc_cap100 = XGBClassifier(n_estimators=100, max_depth=6,
                                      random_state=42, n_jobs=-1,
                                      tree_method="hist", eval_metric="mlogloss",
                                      verbosity=0, objective="multi:softprob",
                                      num_class=n_cls)
        xgb_mc_cap100.fit(X_tr, y_train_mc, sample_weight=sw_cap100)
        y_pred_xmc100  = xgb_mc_cap100.predict(X_va)
        y_prob_xmc100  = xgb_mc_cap100.predict_proba(X_va)
        y_lbl_xmc100   = le.inverse_transform(y_pred_xmc100)
        y_prob_xmc100_b = 1.0 - y_prob_xmc100[:, benign_idx]
        y_pred_xmc100_b = (y_lbl_xmc100 != "Benign").astype(int)
        r = evaluate_multiclass_model(
            f"[{fset_name}] XGBoost 15-class cap100 (absolute cap={WEIGHT_CAP_ABS}, hist)",
            y_val_bin, y_pred_xmc100_b, y_prob_xmc100_b,
            val_labels, y_lbl_xmc100, reports_dir)
        fset_results.append(r)

        # ── (iii) Isolation Forest ────────────────────────────────────────
        _sub("(iii) Isolation Forest — benign-only anomaly model")
        from sklearn.metrics import roc_curve
        X_benign  = X_tr[y_train_bin == 0]
        iso       = IsolationForest(n_estimators=100, contamination=0.01,
                                    random_state=42, n_jobs=-1)
        iso.fit(X_benign)
        y_pred_iso = (iso.predict(X_va) == -1).astype(int)
        y_raw_iso  = -iso.decision_function(X_va)
        y_prob_iso = (y_raw_iso - y_raw_iso.min()) / (y_raw_iso.max() - y_raw_iso.min() + 1e-10)
        r = evaluate_binary_model(f"[{fset_name}] Isolation Forest (benign-only)",
                                  y_val_bin, y_pred_iso, y_prob_iso, val_labels, reports_dir)
        # Threshold sweep: recall at 0.1% and 5% FPR + full ROC-AUC
        fpr_arr, tpr_arr, _ = roc_curve(y_val_bin, y_prob_iso)
        roc_auc_iso = roc_auc_score(y_val_bin, y_prob_iso)
        def recall_at_fpr(fpr_arr, tpr_arr, target_fpr):
            idx = np.where(fpr_arr <= target_fpr)[0]
            return float(tpr_arr[idx[-1]]) if len(idx) > 0 else 0.0
        rec_01 = recall_at_fpr(fpr_arr, tpr_arr, 0.001)
        rec_5  = recall_at_fpr(fpr_arr, tpr_arr, 0.050)
        logger.info(f"  IForest threshold sweep (contamination=0.01 fixed point above):")
        logger.info(f"  │  ROC-AUC:              {roc_auc_iso:.4f}")
        logger.info(f"  │  Recall @ 0.1% FPR:   {rec_01:.4f}")
        logger.info(f"  │  Recall @ 5.0%  FPR:  {rec_5:.4f}")
        r["iso_roc_auc"] = roc_auc_iso
        r["iso_rec_at_0p1pct_fpr"] = rec_01
        r["iso_rec_at_5pct_fpr"] = rec_5
        fset_results.append(r)

        all_results[fset_name] = fset_results

    # ── Near-dup check (Feature Set A scaled space) ───────────────────────
    near_duplicate_check(X_train_A, train_labels, X_val_A, val_labels, reports_dir)

    # ── Save results ──────────────────────────────────────────────────────
    eval_dir = Path("evaluation_results")
    eval_dir.mkdir(exist_ok=True)
    with open(eval_dir / "baseline_val_results.json", "w") as f:
        json.dump(all_results, f, indent=2, default=str)
    logger.info(f"\n\nSaved: evaluation_results/baseline_val_results.json")

    # ── Summary: Binary Mode A ────────────────────────────────────────────
    logger.info(f"\n\n{'='*110}")
    logger.info(f"  SUMMARY — Binary Mode (A) | All Models × Both Feature Sets")
    logger.info(f"{'='*110}")
    summary_rows = []
    for fs, results in all_results.items():
        fs_lbl = "A(77)" if "77" in fs else "B(11)"
        for r in results:
            b = r["binary"]
            # 15-class macro only for multiclass models
            mc_f1 = (f"{r['multiclass']['macro_f1_15']:.4f}"
                     if r["mode"] == "multiclass" else "N/A (binary)")
            summary_rows.append({
                "Model":          r["model"].split("] ", 1)[-1],
                "FSet":           fs_lbl,
                "Prec":           f"{b['precision']:.4f}",
                "Rec":            f"{b['recall']:.4f}",
                "F1":             f"{b['f1']:.4f}",
                "Bin-MacroF1":    f"{b['binary_macro_f1']:.4f}",
                "PR-AUC":         f"{b['pr_auc']:.4f}",
                "ROC-AUC":        f"{b['roc_auc']:.4f}",
                "FPR":            f"{b['fpr']:.6f}",
                "15cls-MacroF1":  mc_f1,
            })
    logger.info(f"\n{pd.DataFrame(summary_rows).to_string(index=False)}")

    return all_results


if __name__ == "__main__":
    run_baselines()
