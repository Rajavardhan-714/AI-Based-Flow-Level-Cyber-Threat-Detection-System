"""
Quality & Privacy Checks for Synthetic Data.

Includes Distance to Closest Record (DCR) check to measure near-copy leakage.
"""

import logging
from pathlib import Path
import json

import pandas as pd
import numpy as np
from sklearn.metrics import pairwise_distances

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def compute_dcr(real_data: np.ndarray, synth_data: np.ndarray, threshold: float = 1e-5) -> dict:
    """
    Compute Distance to Closest Record (DCR).
    Finds the distance from each synthetic record to its nearest neighbor in the real dataset.
    """
    # Sample to avoid memory explosion if datasets are huge
    n_real = min(len(real_data), 10000)
    n_synth = min(len(synth_data), 5000)
    
    idx_real = np.random.choice(len(real_data), n_real, replace=False)
    idx_synth = np.random.choice(len(synth_data), n_synth, replace=False)
    
    real_sample = real_data[idx_real]
    synth_sample = synth_data[idx_synth]
    
    logger.info(f"Computing pairwise distances between {n_synth} synthetic and {n_real} real records...")
    distances = pairwise_distances(synth_sample, real_sample, metric='euclidean', n_jobs=-1)
    
    # Min distance for each synthetic record
    min_dists = distances.min(axis=1)
    
    # Near copies (exact matches or very close)
    near_copies = np.sum(min_dists < threshold)
    near_copy_rate = near_copies / len(min_dists)
    
    return {
        "mean_dcr": float(np.mean(min_dists)),
        "median_dcr": float(np.median(min_dists)),
        "near_copies_found": int(near_copies),
        "near_copy_rate": float(near_copy_rate)
    }

def main():
    processed_dir = Path("data/processed")
    synth_dir = Path("data/synthetic")
    eval_dir = Path("evaluation_results")
    eval_dir.mkdir(exist_ok=True)
    
    logger.info("Loading data for DCR privacy checks...")
    try:
        real_train = pd.read_parquet(processed_dir / "std_train.parquet")
    except Exception as e:
        logger.error(f"Failed to load real data: {e}")
        return
        
    exclude = {"Label", "is_attack", "MetricGroup"}
    feature_cols = [c for c in real_train.columns if c not in exclude]
    
    results = {}
    
    for filename in ["ctgan_augmented.parquet", "tvae_augmented.parquet"]:
        filepath = synth_dir / filename
        if not filepath.exists():
            continue
            
        logger.info(f"Checking DCR for {filename}...")
        synth_df = pd.read_parquet(filepath)
        
        # Compare synthetic attacks to real attacks of the same class
        classes = synth_df["Label"].unique()
        for cls in classes:
            if cls == "Benign":
                continue
                
            real_subset = real_train[real_train["Label"] == cls][feature_cols].values
            synth_subset = synth_df[synth_df["Label"] == cls][feature_cols].values
            
            if len(real_subset) == 0 or len(synth_subset) == 0:
                continue
                
            metrics = compute_dcr(real_subset, synth_subset)
            results[f"{filename} - {cls}"] = metrics
            
            logger.info(f"  {cls}: Near copy rate = {metrics['near_copy_rate']:.4f} (Found {metrics['near_copies_found']})")
            
    with open(eval_dir / "privacy_checks.json", "w") as f:
        json.dump(results, f, indent=4)
    logger.info("Saved privacy checks to evaluation_results/privacy_checks.json")

if __name__ == "__main__":
    main()
