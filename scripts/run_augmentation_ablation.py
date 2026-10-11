import os
import gc
import json
import joblib
import warnings
import numpy as np
import pandas as pd
from tqdm import tqdm
from scipy.stats import ks_2samp
from sklearn.neighbors import NearestNeighbors
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from sklearn.metrics import confusion_matrix, roc_auc_score, precision_recall_curve, auc
from imblearn.over_sampling import SMOTE
from ctgan import CTGAN, TVAE

warnings.filterwarnings('ignore')

TARGET_CLASSES_FULL = ['Bot', 'Web Attack - XSS', 'Web Attack - Brute Force']
TARGET_CLASSES_TINY = ['Infiltration', 'Web Attack - Sql Injection', 'Heartbleed']
ALL_TARGET_CLASSES = TARGET_CLASSES_FULL + TARGET_CLASSES_TINY
MAX_SYNTHETIC_ROWS = 3000
BENIGN_SUBSAMPLE = 200000

# To run in background silently and save output:
# The user wants "Save checkpoints per condition and run as a detached background process. Paste raw tables when done; do not summarize."

def get_binary_metrics(y_true, y_pred, y_prob=None):
    y_true_bin = (y_true != 'Benign').astype(int)
    y_pred_bin = (y_pred != 'Benign').astype(int)
    tp = np.sum((y_true_bin == 1) & (y_pred_bin == 1))
    fp = np.sum((y_true_bin == 0) & (y_pred_bin == 1))
    fn = np.sum((y_true_bin == 1) & (y_pred_bin == 0))
    tn = np.sum((y_true_bin == 0) & (y_pred_bin == 0))
    prec = tp / (tp + fp) if tp + fp > 0 else 0
    rec = tp / (tp + fn) if tp + fn > 0 else 0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec > 0 else 0
    fpr = fp / (fp + tn) if fp + tn > 0 else 0
    return prec, rec, f1, fpr

def compute_metrics(y_true, y_pred, classes):
    cm = confusion_matrix(y_true, y_pred, labels=classes)
    res = {}
    f1s_all = []
    f1s_no_tiny = []
    
    # Per-class logic
    for i, c in enumerate(classes):
        tp = cm[i, i]
        fp = cm[:, i].sum() - tp
        fn = cm[i, :].sum() - tp
        prec = tp / (tp + fp) if tp + fp > 0 else 0.0
        rec = tp / (tp + fn) if tp + fn > 0 else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec > 0 else 0.0
        res[c] = {'prec': prec, 'rec': rec, 'f1': f1}
        f1s_all.append(f1)
        if c not in TARGET_CLASSES_TINY:
            f1s_no_tiny.append(f1)
            
    # Merged Web Attack (XSS + Brute Force)
    # Both are attack classes. We treat them as a single class "Merged_Web_Attack"
    idx_xss = classes.index('Web Attack - XSS')
    idx_bf = classes.index('Web Attack - Brute Force')
    
    mask_true_merged = (y_true == 'Web Attack - XSS') | (y_true == 'Web Attack - Brute Force')
    mask_pred_merged = (y_pred == 'Web Attack - XSS') | (y_pred == 'Web Attack - Brute Force')
    
    tp_merged = np.sum(mask_true_merged & mask_pred_merged)
    fp_merged = np.sum((~mask_true_merged) & mask_pred_merged)
    fn_merged = np.sum(mask_true_merged & (~mask_pred_merged))
    
    prec_merged = tp_merged / (tp_merged + fp_merged) if tp_merged + fp_merged > 0 else 0.0
    rec_merged = tp_merged / (tp_merged + fn_merged) if tp_merged + fn_merged > 0 else 0.0
    f1_merged = 2 * prec_merged * rec_merged / (prec_merged + rec_merged) if prec_merged + rec_merged > 0 else 0.0
    
    res['Merged_Web_Attack'] = {'prec': prec_merged, 'rec': rec_merged, 'f1': f1_merged}
    
    macro_f1_all = np.mean(f1s_all)
    macro_f1_no_tiny = np.mean(f1s_no_tiny)
    
    bin_prec, bin_rec, bin_f1, bin_fpr = get_binary_metrics(y_true, y_pred)
    
    res['global'] = {
        'macro_f1_all': macro_f1_all,
        'macro_f1_no_tiny': macro_f1_no_tiny,
        'bin_fpr': bin_fpr
    }
    return res

def quality_checks(real_data, synth_data):
    if len(synth_data) == 0:
        return {}
    # 1. KS stat
    ks_stats = []
    for col in range(real_data.shape[1]):
        stat, _ = ks_2samp(real_data[:, col], synth_data[:, col])
        ks_stats.append(stat)
    mean_ks = np.mean(ks_stats)
    
    # 2. Cor matrix diff
    df_real = pd.DataFrame(real_data)
    df_synth = pd.DataFrame(synth_data)
    corr_real = df_real.corr().fillna(0).values
    corr_synth = df_synth.corr().fillna(0).values
    corr_diff = np.linalg.norm(corr_real - corr_synth) / (real_data.shape[1])
    
    # 3. RF detector AUC
    X_det = np.vstack([real_data, synth_data])
    y_det = np.array([0]*len(real_data) + [1]*len(synth_data))
    rf = RandomForestClassifier(n_estimators=50, max_depth=5, random_state=42)
    rf.fit(X_det, y_det)
    preds = rf.predict_proba(X_det)[:, 1]
    auc_val = roc_auc_score(y_det, preds)
    
    # 4. Leakage
    nn = NearestNeighbors(n_neighbors=2)
    nn.fit(real_data)
    dist_within, _ = nn.kneighbors(real_data)
    med_within = np.median(dist_within[:, 1])
    
    nn1 = NearestNeighbors(n_neighbors=1)
    nn1.fit(real_data)
    dist_val, _ = nn1.kneighbors(synth_data)
    dist_val = dist_val.flatten()
    
    # exact copies
    exact_copies = np.sum(dist_val == 0)
    leakage_frac = np.sum((dist_val > 0) & (dist_val <= med_within)) / len(synth_data)
    
    return {
        'mean_ks': mean_ks,
        'corr_diff': corr_diff,
        'detector_auc': auc_val,
        'med_within': med_within,
        'exact_copies': exact_copies,
        'leakage_frac': leakage_frac
    }

def drop_exact_copies(real_data, synth_data):
    if len(synth_data) == 0:
        return synth_data
    nn = NearestNeighbors(n_neighbors=1)
    nn.fit(real_data)
    dist, _ = nn.kneighbors(synth_data)
    mask = dist.flatten() > 0
    return synth_data[mask]

def main():
    print("Loading data...")
    train_full = pd.read_parquet('data/processed/train_D1_77.parquet')
    val_full = pd.read_parquet('data/processed/val_D1_77.parquet')
    scaler = joblib.load('saved_models/scaler_full_d1.joblib')
    
    # Subsample benign to 200k
    benign_mask = train_full['Label'] == 'Benign'
    benign_train = train_full[benign_mask].sample(n=BENIGN_SUBSAMPLE, random_state=42)
    attack_train = train_full[~benign_mask]
    train_sub = pd.concat([benign_train, attack_train], ignore_index=True)
    
    X_train_sub = scaler.transform(train_sub.drop(columns=['Label']))
    y_train_sub = train_sub['Label'].values
    
    X_val = scaler.transform(val_full.drop(columns=['Label']))
    y_val = val_full['Label'].values
    
    classes = list(np.unique(y_train_sub))
    
    # We will generate synthetic data per class and cache it
    synth_dict = {'SMOTE': {}, 'CTGAN': {}, 'TVAE': {}}
    quality_dict = {'SMOTE': {}, 'CTGAN': {}, 'TVAE': {}}
    
    os.makedirs('data/synthetic_temp', exist_ok=True)
    
    for c in ALL_TARGET_CLASSES:
        X_c = X_train_sub[y_train_sub == c]
        n_real = len(X_c)
        n_gen = MAX_SYNTHETIC_ROWS - n_real
        if n_gen <= 0:
            continue
            
        print(f"\nGenerating for {c} (Real={n_real}, Target={MAX_SYNTHETIC_ROWS})")
        
        # 1. SMOTE
        print("  Running SMOTE...")
        k = min(5, n_real - 1)
        if k > 0:
            sm = SMOTE(sampling_strategy={c: MAX_SYNTHETIC_ROWS}, k_neighbors=k, random_state=42)
            # Need another class to run SMOTE, use a tiny benign sample
            X_tmp = np.vstack([X_c, X_train_sub[y_train_sub == 'Benign'][:100]])
            y_tmp = np.array([c]*len(X_c) + ['Benign']*100)
            X_res, y_res = sm.fit_resample(X_tmp, y_tmp)
            synth_smote = X_res[y_res == c][n_real:]
            synth_smote = drop_exact_copies(X_c, synth_smote)
            synth_dict['SMOTE'][c] = synth_smote
            quality_dict['SMOTE'][c] = quality_checks(X_c, synth_smote)
            print("    SMOTE Quality:", quality_dict['SMOTE'][c])
        
        # 2. CTGAN / TVAE (Only for non-tiny)
        if c in TARGET_CLASSES_FULL:
            # We train CTGAN/TVAE on the raw unscaled data to respect bounds, then scale it
            df_c = train_sub[train_sub['Label'] == c].drop(columns=['Label'])
            
            print("  Running CTGAN...")
            ctgan = CTGAN(epochs=100, batch_size=min(500, len(df_c)), verbose=False)
            ctgan.fit(df_c)
            synth_ctgan_raw = ctgan.sample(n_gen)
            synth_ctgan = scaler.transform(synth_ctgan_raw)
            synth_ctgan = drop_exact_copies(X_c, synth_ctgan)
            synth_dict['CTGAN'][c] = synth_ctgan
            quality_dict['CTGAN'][c] = quality_checks(X_c, synth_ctgan)
            print("    CTGAN Quality:", quality_dict['CTGAN'][c])
            
            print("  Running TVAE...")
            tvae = TVAE(epochs=100, batch_size=min(500, len(df_c)))
            tvae.fit(df_c)
            synth_tvae_raw = tvae.sample(n_gen)
            synth_tvae = scaler.transform(synth_tvae_raw)
            synth_tvae = drop_exact_copies(X_c, synth_tvae)
            synth_dict['TVAE'][c] = synth_tvae
            quality_dict['TVAE'][c] = quality_checks(X_c, synth_tvae)
            print("    TVAE Quality:", quality_dict['TVAE'][c])
            
    # Evaluation Loop (5 seeds)
    conditions = ['C0_Real_NoWeight', 'C1_Real_Balanced', 'C2_SMOTE', 'C3_CTGAN', 'C4_TVAE', 'TSTR']
    results = {cond: {c: {'prec':[], 'rec':[], 'f1':[]} for c in ALL_TARGET_CLASSES + ['Merged_Web_Attack', 'global']} for cond in conditions}
    
    from sklearn.utils.class_weight import compute_class_weight
    from sklearn.preprocessing import LabelEncoder
    le = LabelEncoder().fit(classes)
    y_val_enc = le.transform(y_val)
    
    for seed in range(5):
        print(f"\n--- SEED {seed} ---")
        
        for model_type in ['RF', 'XGB']:
            for cond in conditions:
                print(f"  Running {model_type} - {cond}...")
                
                # Build dataset for condition
                X_train_cond = X_train_sub.copy()
                y_train_cond = y_train_sub.copy()
                
                if cond == 'C2_SMOTE':
                    for c, syn_data in synth_dict['SMOTE'].items():
                        X_train_cond = np.vstack([X_train_cond, syn_data])
                        y_train_cond = np.concatenate([y_train_cond, [c]*len(syn_data)])
                elif cond == 'C3_CTGAN':
                    for c, syn_data in synth_dict['CTGAN'].items():
                        X_train_cond = np.vstack([X_train_cond, syn_data])
                        y_train_cond = np.concatenate([y_train_cond, [c]*len(syn_data)])
                    # Include SMOTE for tiny classes since CTGAN skipped them
                    for c in TARGET_CLASSES_TINY:
                        if c in synth_dict['SMOTE']:
                            syn_data = synth_dict['SMOTE'][c]
                            X_train_cond = np.vstack([X_train_cond, syn_data])
                            y_train_cond = np.concatenate([y_train_cond, [c]*len(syn_data)])
                elif cond == 'C4_TVAE':
                    for c, syn_data in synth_dict['TVAE'].items():
                        X_train_cond = np.vstack([X_train_cond, syn_data])
                        y_train_cond = np.concatenate([y_train_cond, [c]*len(syn_data)])
                    # Include SMOTE for tiny classes
                    for c in TARGET_CLASSES_TINY:
                        if c in synth_dict['SMOTE']:
                            syn_data = synth_dict['SMOTE'][c]
                            X_train_cond = np.vstack([X_train_cond, syn_data])
                            y_train_cond = np.concatenate([y_train_cond, [c]*len(syn_data)])
                elif cond == 'TSTR':
                    # synthetic rows for target classes + real benign
                    # using SMOTE for tiny, CTGAN for others (as a representative)
                    mask_benign = y_train_sub == 'Benign'
                    X_tstr = X_train_sub[mask_benign]
                    y_tstr = y_train_sub[mask_benign]
                    
                    for c in TARGET_CLASSES_FULL:
                        if c in synth_dict['CTGAN']:
                            syn_data = synth_dict['CTGAN'][c]
                            X_tstr = np.vstack([X_tstr, syn_data])
                            y_tstr = np.concatenate([y_tstr, [c]*len(syn_data)])
                    for c in TARGET_CLASSES_TINY:
                        if c in synth_dict['SMOTE']:
                            syn_data = synth_dict['SMOTE'][c]
                            X_tstr = np.vstack([X_tstr, syn_data])
                            y_tstr = np.concatenate([y_tstr, [c]*len(syn_data)])
                    X_train_cond = X_tstr
                    y_train_cond = y_tstr

                # Fit model
                if model_type == 'RF':
                    cw = 'balanced' if cond == 'C1_Real_Balanced' else None
                    clf = RandomForestClassifier(n_estimators=100, random_state=seed, class_weight=cw, n_jobs=-1)
                    clf.fit(X_train_cond, y_train_cond)
                    preds = clf.predict(X_val)
                else: # XGB
                    y_train_enc_c = le.transform(y_train_cond)
                    cw = None
                    if cond == 'C1_Real_Balanced':
                        w = compute_class_weight('balanced', classes=classes, y=y_train_cond)
                        w_dict = dict(zip(classes, w))
                        cw = np.array([w_dict[x] for x in y_train_cond])
                    
                    clf = XGBClassifier(tree_method='hist', n_estimators=100, random_state=seed)
                    clf.fit(X_train_cond, y_train_enc_c, sample_weight=cw)
                    preds_enc = clf.predict(X_val)
                    preds = le.inverse_transform(preds_enc)
                
                res = compute_metrics(y_val, preds, classes)
                
                # Store results
                key = f"{model_type}_{cond}"
                if key not in results:
                    results[key] = {c: {'prec':[], 'rec':[], 'f1':[]} for c in ALL_TARGET_CLASSES + ['Merged_Web_Attack', 'global']}
                
                for c in ALL_TARGET_CLASSES + ['Merged_Web_Attack']:
                    results[key][c]['prec'].append(res[c]['prec'])
                    results[key][c]['rec'].append(res[c]['rec'])
                    results[key][c]['f1'].append(res[c]['f1'])
                    
                results[key]['global']['prec'].append(res['global']['macro_f1_all']) # using prec as macro_f1_all
                results[key]['global']['rec'].append(res['global']['macro_f1_no_tiny']) # using rec as macro_f1_no_tiny
                results[key]['global']['f1'].append(res['global']['bin_fpr']) # using f1 as bin_fpr

    # Print raw tables
    with open('reports/augmentation_ablation.txt', 'w') as f:
        def prnt(msg):
            print(msg)
            f.write(msg + "\n")
            
        prnt("=================================================================")
        prnt("SYNTHETIC AUGMENTATION ABLATION RESULTS (Val Only)")
        prnt(f"Subsampled Benign Train: {BENIGN_SUBSAMPLE}")
        prnt("=================================================================\n")
        
        prnt("--- QUALITY CHECKS ---")
        prnt(json.dumps(quality_dict, indent=2))
        prnt("\n--- ABLATION RESULTS (Mean ± Std over 5 seeds) ---")
        
        for key, res_dict in results.items():
            # key looks like 'RF_C0_Real_NoWeight' or 'XGB_C3_CTGAN'
            if 'RF' not in key and 'XGB' not in key: continue
            
            prnt(f"\n[{key}]")
            prnt(f"{'Class':<30} | {'Precision':<15} | {'Recall':<15} | {'F1':<15}")
            prnt("-" * 70)
            for c in ALL_TARGET_CLASSES + ['Merged_Web_Attack']:
                p_m, p_s = np.mean(res_dict[c]['prec']), np.std(res_dict[c]['prec'])
                r_m, r_s = np.mean(res_dict[c]['rec']), np.std(res_dict[c]['rec'])
                f_m, f_s = np.mean(res_dict[c]['f1']), np.std(res_dict[c]['f1'])
                prnt(f"{c:<30} | {p_m:.4f}±{p_s:.4f} | {r_m:.4f}±{r_s:.4f} | {f_m:.4f}±{f_s:.4f}")
            
            mf_all_m = np.mean(res_dict['global']['prec'])
            mf_all_s = np.std(res_dict['global']['prec'])
            mf_notiny_m = np.mean(res_dict['global']['rec'])
            mf_notiny_s = np.std(res_dict['global']['rec'])
            fpr_m = np.mean(res_dict['global']['f1'])
            fpr_s = np.std(res_dict['global']['f1'])
            
            prnt("-" * 70)
            prnt(f"Macro-F1 (All 15)  : {mf_all_m:.4f} ± {mf_all_s:.4f}")
            prnt(f"Macro-F1 (No Tiny) : {mf_notiny_m:.4f} ± {mf_notiny_s:.4f}")
            prnt(f"Binary FPR         : {fpr_m:.6f} ± {fpr_s:.6f}")
        
    print("Augmentation ablation complete! Saved to reports/augmentation_ablation.txt")

if __name__ == "__main__":
    main()
