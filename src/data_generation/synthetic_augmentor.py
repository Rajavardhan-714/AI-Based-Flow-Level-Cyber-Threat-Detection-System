"""
Synthetic Data Augmentation — CTGAN, TVAE, and SMOTE.

Trains on minority classes from the training split and generates synthetic samples.
Focuses on the 'Rare' group and mid-sized classes (Web Attack - XSS, Bot, PortScan).
"""

import logging
from pathlib import Path
import warnings
warnings.filterwarnings("ignore")

import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from imblearn.over_sampling import SMOTE  # noqa: E402
from sdv.single_table import CTGANSynthesizer, TVAESynthesizer  # noqa: E402
from sdv.metadata import SingleTableMetadata  # noqa: E402
from src.data_generation.rare_class_handler import (  # noqa: E402
    MIN_GENERATIVE_SAMPLES,
    augment_rare_dataframe,
    should_use_generative_model,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

CONFIGS_PATH = Path("configs/data_config.yaml")


def load_config() -> dict:
    with open(CONFIGS_PATH, "r") as f:
        return yaml.safe_load(f)


def run_smote(df: pd.DataFrame, target_classes: list[str]) -> pd.DataFrame:
    """Run SMOTE on the given dataset, augmenting specific classes."""
    # Only keep benign and target classes for SMOTE to avoid balancing everything
    subset = df[df["MetricGroup"].isin(["Benign"] + target_classes)].copy()
    
    exclude_cols = {"Label", "is_attack", "MetricGroup"}
    feature_cols = [c for c in df.columns if c not in exclude_cols]
    
    X = subset[feature_cols].values
    y = subset["MetricGroup"].values
    
    # We want to oversample the minority classes to a reasonable number (e.g. 5000)
    # But SMOTE usually targets the majority class size. We'll specify a dict.
    strategy = {}
    for cls in target_classes:
        count = (y == cls).sum()
        if count < 6:
            logger.warning(f"Class {cls} has too few samples ({count}) for SMOTE (k=5). Skipping.")
            continue
        strategy[cls] = max(5000, count * 2) # At least 5000 or double
        
    if not strategy:
        return subset
        
    smote = SMOTE(sampling_strategy=strategy, random_state=42, k_neighbors=min(5, min([(y==c).sum() for c in strategy])-1))
    
    X_res, y_res = smote.fit_resample(X, y)
    
    res_df = pd.DataFrame(X_res, columns=feature_cols)
    res_df["MetricGroup"] = y_res
    res_df["is_attack"] = (res_df["MetricGroup"] != "Benign").astype(int)
    res_df["Label"] = res_df["MetricGroup"] # Proxy
    
    return res_df


def train_generate_sdv(df: pd.DataFrame, cls_name: str, synthesizer_cls, n_samples: int = 2000) -> pd.DataFrame:
    subset = df[df["MetricGroup"] == cls_name]
    if len(subset) < 10:
        logger.warning(f"Class {cls_name} has only {len(subset)} rows. {synthesizer_cls.__name__} will likely fail or memorize.")
        
    metadata = SingleTableMetadata()
    metadata.detect_from_dataframe(subset)
    
    synth = synthesizer_cls(metadata, epochs=50) # Low epochs for speed in pipeline
    synth.fit(subset)
    
    synthetic_data = synth.sample(n_samples)
    return synthetic_data


def main():
    config = load_config()
    processed_dir = Path(config["global"]["processed_dir"])
    synth_dir = Path("data/synthetic")
    synth_dir.mkdir(parents=True, exist_ok=True)
    
    train_path = processed_dir / "std_train.parquet"
    if not train_path.exists():
        logger.error(f"Training data not found at {train_path}")
        return
        
    df = pd.read_parquet(train_path)
    
    mid_classes = config.get("mid_sized_classes", [])
    target_groups = ["Rare"] + mid_classes
    
    # ─── 1. SMOTE ───
    logger.info("Running SMOTE on target classes...")
    try:
        smote_df = run_smote(df, target_groups)
        smote_df.to_parquet(synth_dir / "smote_augmented.parquet", index=False)
        logger.info(f"Saved SMOTE augmented data to {synth_dir / 'smote_augmented.parquet'}")
    except Exception as e:
        logger.error(f"SMOTE failed: {e}")
        
    # ─── 2. CTGAN & TVAE ───
    ctgan_dfs = []
    tvae_dfs = []
    interpolated_dfs = []
    
    for cls in target_groups:
        count = int((df["MetricGroup"] == cls).sum())
        if count == 0:
            continue

        if not should_use_generative_model(count):
            logger.info(
                f"Class {cls} (n={count} < {MIN_GENERATIVE_SAMPLES}) bypasses CTGAN/TVAE; "
                "using bounded convex interpolation."
            )
            rare_df = augment_rare_dataframe(
                df,
                class_col="MetricGroup",
                target_class=cls,
                n_samples=200,
            )
            if not rare_df.empty:
                interpolated_dfs.append(rare_df)
            continue
            
        logger.info(f"Training CTGAN on class {cls} (n={count})...")
        try:
            ctgan_data = train_generate_sdv(df, cls, CTGANSynthesizer, n_samples=2000)
            ctgan_dfs.append(ctgan_data)
        except Exception as e:
            logger.error(f"CTGAN failed on {cls}: {e}")
            if cls == "Rare":
                logger.error("The Rare class is too small for CTGAN to learn reliably. Synthetic data will not help here.")
                
        logger.info(f"Training TVAE on class {cls} (n={count})...")
        try:
            tvae_data = train_generate_sdv(df, cls, TVAESynthesizer, n_samples=2000)
            tvae_dfs.append(tvae_data)
        except Exception as e:
            logger.error(f"TVAE failed on {cls}: {e}")
            
    if ctgan_dfs:
        pd.concat(ctgan_dfs).to_parquet(synth_dir / "ctgan_augmented.parquet", index=False)
        logger.info(f"Saved CTGAN augmented data to {synth_dir / 'ctgan_augmented.parquet'}")
        
    if tvae_dfs:
        pd.concat(tvae_dfs).to_parquet(synth_dir / "tvae_augmented.parquet", index=False)
        logger.info(f"Saved TVAE augmented data to {synth_dir / 'tvae_augmented.parquet'}")

    if interpolated_dfs:
        pd.concat(interpolated_dfs, ignore_index=True).to_parquet(
            synth_dir / "rare_interpolated.parquet", index=False
        )
        logger.info(
            f"Saved rare-class interpolations to {synth_dir / 'rare_interpolated.parquet'}"
        )
        

if __name__ == "__main__":
    main()
