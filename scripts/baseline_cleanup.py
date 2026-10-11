import os
import json
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from xgboost import XGBClassifier
from sklearn.metrics import confusion_matrix, precision_recall_curve, roc_auc_score, auc
from sklearn.utils.class_weight import compute_class_weight
import joblib

def print_weight_tables(train_labels):
    print("WEIGHT TABLES (Feature Set A)")
    print("-" * 60)
    classes = np.unique(train_labels)
    w_bal = compute_class_weight('balanced', classes=classes, y=train_labels)
    
    benign_idx = list(classes).index('Benign')
    benign_weight = w_bal[benign_idx]
    
    cap785 = np.minimum(w_bal, 100 * benign_weight)
    cap100 = np.minimum(w_bal, 100.0)
    
    print(f"{'Class':<30} | {'Uncapped':<10} | {'Cap7.85':<10} | {'Cap100':<10}")
    print("-" * 60)
    for i, c in enumerate(classes):
        print(f"{c:<30} | {w_bal[i]:<10.4f} | {cap785[i]:<10.4f} | {cap100[i]:<10.4f}")
    print("\n")

def print_near_dup():
    with open('reports/near_dup_check.json', 'r') as f:
        data = json.load(f)
    print("NEAR-DUPLICATE CHECK (New Rule)")
    print("-" * 80)
    print(f"{'Class':<30} {'TrN':>5} {'VaN':>5} {'MedWithinTr':>12} {'MedValTr':>12} {'NearCopies':>10} {'FracNC':>8}  Status")
    print("-" * 80)
    for c, row in data.items():
        if row['VaN'] == 0: continue
        frac = row['FracNC']
        med_win = row['MedWithinTr']
        med_val = row['MedValTr']
        status = "✓ OK"
        if frac > 0.8 and med_val < med_win:
            status = "🚩 SUSPICIOUS"
        print(f"{c:<30} {row['TrN']:5d} {row['VaN']:5d} {med_win:12.6f} {med_val:12.6f} {row['NearCopies']:10d} {frac:8.3f}  {status}")
    print("\n")

def eval_multiclass(model_name, y_true, y_pred, classes):
    print(f"[{model_name}] 15-CLASS EVALUATION")
    print("-" * 80)
    cm = confusion_matrix(y_true, y_pred, labels=classes)
    
    # Per class metrics from CM
    precisions, recalls, f1s = [], [], []
    for i, c in enumerate(classes):
        tp = cm[i, i]
        fp = cm[:, i].sum() - tp
        fn = cm[i, :].sum() - tp
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        precisions.append(prec)
        recalls.append(rec)
        f1s.append(f1)
        
    macro_f1 = np.mean(f1s)
    print(f"Macro-F1: {macro_f1:.4f}")
    print(f"{'Class':<30} {'Support':>7} {'Prec':>7} {'Rec':>7} {'F1':>7}")
    print("-" * 80)
    for i, c in enumerate(classes):
        support = cm[i, :].sum()
        print(f"{c:<30} {support:7d} {precisions[i]:7.4f} {recalls[i]:7.4f} {f1s[i]:7.4f}")
    print("\n")

def eval_binary(model_name, y_true, y_pred, classes):
    print(f"[{model_name}] BINARY EVALUATION & PER-CLASS DR")
    print("-" * 60)
    y_true_bin = (y_true != 'Benign').astype(int)
    y_pred_bin = (y_pred != 'Benign').astype(int)
    
    tp = np.sum((y_true_bin == 1) & (y_pred_bin == 1))
    fp = np.sum((y_true_bin == 0) & (y_pred_bin == 1))
    fn = np.sum((y_true_bin == 1) & (y_pred_bin == 0))
    tn = np.sum((y_true_bin == 0) & (y_pred_bin == 0))
    
    print(f"TP: {tp}  FP: {fp}  FN: {fn}  TN: {tn}")
    print("-" * 60)
    print(f"{'Class':<30} {'Support':>7} {'DR':>7}")
    cm = confusion_matrix(y_true, y_pred, labels=classes)
    for i, c in enumerate(classes):
        support = cm[i, :].sum()
        if c == 'Benign':
            dr = tn / (tn + fp) if (tn + fp) > 0 else 0
        else:
            dr = cm[i, :].sum() - cm[i, classes.index('Benign')]
            dr = dr / support if support > 0 else 0.0
        print(f"{c:<30} {support:7d} {dr:7.4f}")
    print("\n")

def eval_iforest(model_name, y_true, score_samples):
    # For Isolation forest, lower score is more anomalous. 
    # y_prob for attack = -score_samples
    y_prob = -score_samples
    y_true_bin = (y_true != 'Benign').astype(int)
    
    fpr, tpr, thresholds = roc_curve(y_true_bin, y_prob)
    roc_auc = roc_auc_score(y_true_bin, y_prob)
    
    # Recall at 0.1% and 5% FPR
    idx_01 = np.where(fpr <= 0.001)[0][-1] if len(np.where(fpr <= 0.001)[0]) > 0 else 0
    idx_5 = np.where(fpr <= 0.05)[0][-1] if len(np.where(fpr <= 0.05)[0]) > 0 else 0
    
    print(f"[{model_name}] ISOLATION FOREST")
    print("-" * 60)
    print(f"ROC-AUC:            {roc_auc:.4f}")
    print(f"Recall at 0.1% FPR: {tpr[idx_01]:.4f}")
    print(f"Recall at 5.0% FPR: {tpr[idx_5]:.4f}")
    print("\n")

def main():
    print("Loading data...")
    train_full = pd.read_parquet('data/processed/train_D1_77.parquet')
    val_full = pd.read_parquet('data/processed/val_D1_77.parquet')
    train_labels = train_full['Label'].values
    val_labels = val_full['Label'].values
    train_full = train_full.drop(columns=['Label'])
    val_full = val_full.drop(columns=['Label'])
    
    train_B = pd.read_parquet('data/processed/train_cross_11.parquet')
    val_B = pd.read_parquet('data/processed/val_cross_11.parquet')
    train_B = train_B.drop(columns=['Label'])
    val_B = val_B.drop(columns=['Label'])
    
    scaler_full = joblib.load('saved_models/scaler_full_d1.joblib')
    X_train_A = scaler_full.transform(train_full)
    X_val_A = scaler_full.transform(val_full)
    
    scaler_cross = joblib.load('saved_models/scaler_cross_dataset.joblib')
    X_train_B = scaler_cross.transform(train_B)
    X_val_B = scaler_cross.transform(val_B)
    
    classes = list(np.unique(train_labels))
    
    print_near_dup()
    print_weight_tables(train_labels)
    
    # 1. XGBoost 15-class runs (Feature Set A)
    w_bal = compute_class_weight('balanced', classes=np.unique(train_labels), y=train_labels)
    benign_idx = list(np.unique(train_labels)).index('Benign')
    benign_weight = w_bal[benign_idx]
    
    w_dict_uncapped = dict(zip(np.unique(train_labels), w_bal))
    w_dict_cap785 = dict(zip(np.unique(train_labels), np.minimum(w_bal, 100 * benign_weight)))
    w_dict_cap100 = dict(zip(np.unique(train_labels), np.minimum(w_bal, 100.0)))
    
    # Target encoding for XGBoost
    from sklearn.preprocessing import LabelEncoder
    le = LabelEncoder()
    le.fit(classes)
    y_train_enc = le.transform(train_labels)
    
    sample_weights_uncapped = np.array([w_dict_uncapped[c] for c in train_labels])
    sample_weights_cap785 = np.array([w_dict_cap785[c] for c in train_labels])
    sample_weights_cap100 = np.array([w_dict_cap100[c] for c in train_labels])
    
    print("Training XGB 15-class UNCAPPED...")
    xgb_uncapped = XGBClassifier(tree_method='hist', random_state=42, n_estimators=100)
    xgb_uncapped.fit(X_train_A, y_train_enc, sample_weight=sample_weights_uncapped)
    y_pred_enc = xgb_uncapped.predict(X_val_A)
    eval_multiclass("XGB 15-class UNCAPPED", val_labels, le.inverse_transform(y_pred_enc), classes)
    
    print("Training XGB 15-class CAPPED (7.85)...")
    xgb_cap785 = XGBClassifier(tree_method='hist', random_state=42, n_estimators=100)
    xgb_cap785.fit(X_train_A, y_train_enc, sample_weight=sample_weights_cap785)
    y_pred_enc = xgb_cap785.predict(X_val_A)
    eval_multiclass("XGB 15-class CAPPED (7.85)", val_labels, le.inverse_transform(y_pred_enc), classes)
    
    print("Training XGB 15-class CAPPED (100.0)...")
    xgb_cap100 = XGBClassifier(tree_method='hist', random_state=42, n_estimators=100)
    xgb_cap100.fit(X_train_A, y_train_enc, sample_weight=sample_weights_cap100)
    y_pred_enc = xgb_cap100.predict(X_val_A)
    eval_multiclass("XGB 15-class CAPPED (100.0)", val_labels, le.inverse_transform(y_pred_enc), classes)
    
    # 2. RF Binary and XGB Binary on Feature Set B
    print("Training RF Binary (Feature Set B)...")
    y_train_bin = (train_labels != 'Benign').astype(int)
    rf_bin = RandomForestClassifier(n_estimators=100, random_state=42, class_weight='balanced', n_jobs=-1)
    rf_bin.fit(X_train_B, y_train_bin)
    y_pred_bin = rf_bin.predict(X_val_B)
    y_pred_labels = np.where(y_pred_bin == 1, 'Attack', 'Benign')
    
    # for eval_binary, we need to map back to original labels for the confusion matrix but 'Attack' is not in classes, wait,
    # y_pred will just be 'Attack' or 'Benign', but y_true has 15 classes.
    # The confusion matrix will have the 15 classes.
    # let's just use the function, but y_pred_labels is 'Attack'/'Benign'. The function logic checks cm[i, classes.index('Benign')]
    # So if it didn't predict Benign, it predicted Attack. That works.
    eval_binary("RF Binary Feature Set B", val_labels, y_pred_labels, classes)
    
    print("Training XGB Binary (Feature Set B)...")
    w_bin = compute_class_weight('balanced', classes=[0,1], y=y_train_bin)
    sample_weights_bin = np.where(y_train_bin == 1, w_bin[1], w_bin[0])
    xgb_bin = XGBClassifier(tree_method='hist', random_state=42, n_estimators=100)
    xgb_bin.fit(X_train_B, y_train_bin, sample_weight=sample_weights_bin)
    y_pred_bin = xgb_bin.predict(X_val_B)
    y_pred_labels = np.where(y_pred_bin == 1, 'Attack', 'Benign')
    eval_binary("XGB Binary Feature Set B", val_labels, y_pred_labels, classes)
    
    # 3. Isolation Forest
    from sklearn.metrics import roc_curve
    print("Training Isolation Forest (Feature Set A)...")
    iforest = IsolationForest(contamination=0.01, random_state=42, n_jobs=-1)
    iforest.fit(X_train_A[train_labels == 'Benign'])
    score_A = iforest.decision_function(X_val_A)
    eval_iforest("IForest Feature Set A", val_labels, score_A)
    
    print("Training Isolation Forest (Feature Set B)...")
    iforest_B = IsolationForest(contamination=0.01, random_state=42, n_jobs=-1)
    iforest_B.fit(X_train_B[train_labels == 'Benign'])
    score_B = iforest_B.decision_function(X_val_B)
    eval_iforest("IForest Feature Set B", val_labels, score_B)

if __name__ == "__main__":
    from sklearn.metrics import roc_curve
    main()
