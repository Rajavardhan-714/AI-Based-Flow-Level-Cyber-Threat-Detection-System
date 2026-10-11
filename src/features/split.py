"""
Data Splitting — Stratified split and Generalization splits.

Creates:
1. Standard Train/Val/Test (Random Stratified)
2. LOOCV (Leave-One-Attack-Type-Out) split
"""

import logging
from pathlib import Path

import pandas as pd
import yaml
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

CONFIGS_PATH = Path("configs/data_config.yaml")


def load_config() -> dict:
    with open(CONFIGS_PATH, "r") as f:
        return yaml.safe_load(f)


def normalize_features(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame | None,
    test_df: pd.DataFrame,
    feature_cols: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame | None, pd.DataFrame, StandardScaler]:
    scaler = StandardScaler()
    
    train_df = train_df.copy()
    test_df = test_df.copy()
    
    scaler.fit(train_df[feature_cols])
    
    train_df[feature_cols] = scaler.transform(train_df[feature_cols])
    test_df[feature_cols] = scaler.transform(test_df[feature_cols])
    
    if val_df is not None:
        val_df = val_df.copy()
        val_df[feature_cols] = scaler.transform(val_df[feature_cols])
        
    return train_df, val_df, test_df, scaler


def main():
    config = load_config()
    processed_dir = Path(config["global"]["processed_dir"])
    seed = config["global"]["random_seed"]
    
    df_path = processed_dir / "cic_ids_cleaned.parquet"
    if not df_path.exists():
        logger.error(f"Cleaned data not found at {df_path}")
        return
        
    logger.info("Loading cleaned data...")
    df = pd.read_parquet(df_path)
    
    # Check Benign exists
    benign_count = (df["Label"] == "Benign").sum()
    assert benign_count > 0, "Benign training set is empty!"
    
    # ─── 1. Standard Stratified Split ───
    logger.info("Generating Standard Stratified Split...")
    
    train_ratio = config["split"]["train_ratio"]
    val_ratio = config["split"]["val_ratio"]
    test_ratio = config["split"]["test_ratio"]
    
    train_val_df, test_df = train_test_split(
        df, test_size=test_ratio, stratify=df["MetricGroup"], random_state=seed
    )
    
    val_fraction = val_ratio / (train_ratio + val_ratio)
    train_df, val_df = train_test_split(
        train_val_df, test_size=val_fraction, stratify=train_val_df["MetricGroup"], random_state=seed
    )
    
    exclude_cols = {"Label", "is_attack", "MetricGroup"}
    feature_cols = [c for c in df.columns if c not in exclude_cols]
    
    # Ensure all features are numeric
    for col in feature_cols:
        if not pd.api.types.is_numeric_dtype(train_df[col]):
            logger.warning(f"Feature {col} is non-numeric. Attempting to convert.")
            train_df[col] = pd.to_numeric(train_df[col], errors='coerce').fillna(0)
            val_df[col] = pd.to_numeric(val_df[col], errors='coerce').fillna(0)
            test_df[col] = pd.to_numeric(test_df[col], errors='coerce').fillna(0)
            
    train_df, val_df, test_df, scaler = normalize_features(train_df, val_df, test_df, feature_cols)
    
    train_df.to_parquet(processed_dir / "std_train.parquet", index=False)
    val_df.to_parquet(processed_dir / "std_val.parquet", index=False)
    test_df.to_parquet(processed_dir / "std_test.parquet", index=False)
    logger.info("Saved standard splits.")
    
    # ─── 2. Leave-One-Attack-Out Split (e.g. Bot) ───
    logger.info("Generating LOOCV Split (Left out: Bot)...")
    loocv_attack = "Bot"
    
    if loocv_attack in df["Label"].unique():
        # Train on Benign + everything except 'Bot'
        loocv_train = df[df["Label"] != loocv_attack].copy()
        
        # Test solely on 'Bot' and 'Benign' (to evaluate FPR as well)
        # We take a sample of Benign for the test set to balance
        benign_sample = df[df["Label"] == "Benign"].sample(n=5000, random_state=seed)
        bot_sample = df[df["Label"] == loocv_attack]
        loocv_test = pd.concat([benign_sample, bot_sample])
        
        # Remove the benign test samples from the training set
        loocv_train = loocv_train.drop(benign_sample.index)
        
        for col in feature_cols:
            if not pd.api.types.is_numeric_dtype(loocv_train[col]):
                loocv_train[col] = pd.to_numeric(loocv_train[col], errors='coerce').fillna(0)
                loocv_test[col] = pd.to_numeric(loocv_test[col], errors='coerce').fillna(0)
                
        loocv_train, _, loocv_test, _ = normalize_features(loocv_train, None, loocv_test, feature_cols)
        
        loocv_train.to_parquet(processed_dir / "loocv_train.parquet", index=False)
        loocv_test.to_parquet(processed_dir / "loocv_test.parquet", index=False)
        logger.info("Saved LOOCV splits.")
    else:
        logger.warning(f"Could not find '{loocv_attack}' in dataset for LOOCV.")
        
    # ─── 3. Stub for UNSW-NB15 ───
    logger.info("Note: UNSW-NB15 generalization test is stubbed pending dataset availability.")


if __name__ == "__main__":
    main()
