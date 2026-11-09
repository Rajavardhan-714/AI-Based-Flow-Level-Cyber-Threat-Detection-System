"""
Resolve Citations Script
========================
Resolves JSON key paths (condition/model/seed/field) against
reports/aug_checkpoints/ablation_5seed_v2_results.json.
Prints exact values, means, and sample standard deviations (ddof=1).
"""
import json
import numpy as np
from pathlib import Path

JSON_PATH = Path("reports/aug_checkpoints/ablation_5seed_v2_results.json")

with open(JSON_PATH) as f:
    data = json.load(f)

CONDITIONS = [
    "C0_Real_Unweighted",
    "C1_Real_CappedWeights",
    "C2_Real_SMOTE",
    "C6_Real_ROS",
    "C3_CTGAN_Seed0",
    "C4_TVAE_Seed0",
    "C5_Copula_Seed0"
]

METRIC_FIELDS = [
    ("12-Macro-F1", lambda obj: obj["macro_f1_12"], "{cond}/{model}/{seed}/macro_f1_12"),
    ("15-Macro-F1", lambda obj: obj["macro_f1_15"], "{cond}/{model}/{seed}/macro_f1_15"),
    ("Bot F1", lambda obj: obj["Bot"]["f1"], "{cond}/{model}/{seed}/Bot/f1"),
    ("XSS F1", lambda obj: obj["Web Attack - XSS"]["f1"], "{cond}/{model}/{seed}/Web Attack - XSS/f1"),
    ("BF F1", lambda obj: obj["Web Attack - Brute Force"]["f1"], "{cond}/{model}/{seed}/Web Attack - Brute Force/f1"),
    ("Web Attack Merged F1", lambda obj: obj["web_attack_merged"]["f1"], "{cond}/{model}/{seed}/web_attack_merged/f1"),
    ("Web Attack Merged Correct", lambda obj: obj["web_attack_merged"]["correct"], "{cond}/{model}/{seed}/web_attack_merged/correct"),
    ("Binary FPR", lambda obj: obj["bin_fpr"], "{cond}/{model}/{seed}/bin_fpr")
]

print("=== RESOLVING JSON KEY PATHS FROM V2 RESULTS ===")
for cond in CONDITIONS:
    is_diag = "Seed0" in cond
    seeds = [0] if is_diag else [0, 1, 2, 3, 4]
    for model in ["RF", "XGB"]:
        print(f"\n--- Condition: {cond} | Model: {model} ---")
        for label, getter, path_pattern in METRIC_FIELDS:
            vals = []
            paths = []
            for s in seeds:
                s_str = str(s)
                val = getter(data[cond][model][s_str])
                vals.append(val)
                p = path_pattern.format(cond=cond, model=model, seed=s)
                paths.append(f"{p}={val:.6f}" if isinstance(val, float) else f"{p}={val}")
            
            mean_val = np.mean(vals)
            if len(vals) > 1:
                std_val = np.std(vals, ddof=1)
                summary_str = f"{mean_val:.4f} +/- {std_val:.4f} (sample std ddof=1)" if label != "Binary FPR" else f"{mean_val:.6f} +/- {std_val:.6f}"
            else:
                summary_str = f"{mean_val:.4f}" if label != "Binary FPR" else f"{mean_val:.6f}"
            
            print(f"[{label:<22}] Summary: {summary_str}")
            print("  Paths: " + " | ".join(paths))
