"""
Dataset loaders for cross-dataset intrusion detection benchmarks.
"""

from pathlib import Path
from typing import Any

from src.data.loaders.base import (
    BaseDatasetLoader,
    STANDARD_META_CATEGORIES,
    STANDARD_METADATA_COLUMNS,
    STANDARD_PROTOCOLS,
)
from src.data.loaders.unsw_nb15 import UNSWNB15Loader
from src.data.loaders.cic_ids2018 import CICIDS2018Loader
from src.data.loaders.nsl_kdd import NSLKDDLoader
from src.data.loaders.ciciot2023 import CICIOT2023Loader

LOADER_REGISTRY: dict[str, type[BaseDatasetLoader]] = {
    "unsw_nb15": UNSWNB15Loader,
    "cic_ids2018": CICIDS2018Loader,
    "cse_cic_ids2018": CICIDS2018Loader,
    "nsl_kdd": NSLKDDLoader,
    "ciciot2023": CICIOT2023Loader,
    "cic_iot_2023": CICIOT2023Loader,
}


def get_loader(
    dataset_name: str,
    data_dir: str | Path = "Data Sets",
    config_path: str | Path | None = None,
    mock_fallback: bool = True,
) -> BaseDatasetLoader:
    """
    Factory function to retrieve initialized dataset loader by identifier.

    Args:
        dataset_name: Dataset identifier (e.g., 'unsw_nb15', 'cic_ids2018', etc.).
        data_dir: Directory containing raw data.
        config_path: Optional custom config path (uses default if None).
        mock_fallback: Whether to fall back to synthetic data if files missing.

    Returns:
        Instance of BaseDatasetLoader subclass.
    """
    normalized = dataset_name.lower().replace("-", "_")
    if normalized not in LOADER_REGISTRY:
        raise ValueError(
            f"Unknown dataset '{dataset_name}'. Available: {list(LOADER_REGISTRY.keys())}"
        )

    cls = LOADER_REGISTRY[normalized]
    kwargs: dict[str, Any] = {"data_dir": data_dir, "mock_fallback": mock_fallback}
    if config_path is not None:
        kwargs["config_path"] = config_path

    return cls(**kwargs)


__all__ = [
    "BaseDatasetLoader",
    "UNSWNB15Loader",
    "CICIDS2018Loader",
    "NSLKDDLoader",
    "CICIOT2023Loader",
    "LOADER_REGISTRY",
    "get_loader",
    "STANDARD_META_CATEGORIES",
    "STANDARD_METADATA_COLUMNS",
    "STANDARD_PROTOCOLS",
]
