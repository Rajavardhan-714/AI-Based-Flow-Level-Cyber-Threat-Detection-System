"""
Backward-compatible re-export of the synthetic dataset generators.

The implementation lives in :mod:`src.data.synthetic` so production entry
points (dataset loaders, dashboard, service) never import the test tree.
This module is retained so existing tests and scripts keep working unchanged.
"""

from __future__ import annotations

from src.data.synthetic import (
    SCHEMA_DIR,
    generate_mock_cic_ids2018,
    generate_mock_ciciot2023,
    generate_mock_dataset,
    generate_mock_nsl_kdd,
    generate_mock_unsw_nb15,
    save_mock_dataset_to_disk,
)

__all__ = [
    "SCHEMA_DIR",
    "generate_mock_cic_ids2018",
    "generate_mock_ciciot2023",
    "generate_mock_dataset",
    "generate_mock_nsl_kdd",
    "generate_mock_unsw_nb15",
    "save_mock_dataset_to_disk",
]
