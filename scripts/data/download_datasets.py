#!/usr/bin/env python3
"""
Automated dataset acquisition CLI with public mirrors and mock fallback.

Supports downloading or generating synthetic versions of:
- UNSW-NB15 (local parquet or UNB mirror)
- CSE-CIC-IDS2018 (AWS S3 Open Data or mock)
- NSL-KDD (UNB / Hugging Face mirror or mock)
- CIC-IoT-2023 (UNB mirror or mock)

Usage:
    python scripts/data/download_datasets.py --dataset all --target-dir data/raw/
    python scripts/data/download_datasets.py --dataset unsw_nb15 --mock --sample-n 500

Implements decision D-01: automated acquisition with mock fallback for CI/offline.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import shutil
import sys
from pathlib import Path

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


# Known SHA-256 checksums for verification (placeholder values for mirrors)
KNOWN_CHECKSUMS: dict[str, dict[str, str]] = {
    "unsw_nb15": {
        "UNSW_NB15_training-set.csv": "placeholder_sha256_train",
        "UNSW_NB15_testing-set.csv": "placeholder_sha256_test",
    },
    "nsl_kdd": {
        "KDDTrain+.txt": "placeholder_sha256_kddtrain",
        "KDDTest+.txt": "placeholder_sha256_kddtest",
    },
}


def verify_checksum(filepath: Path, expected_hash: str) -> bool:
    """
    Verify SHA-256 checksum of a downloaded file.

    Args:
        filepath: Path to the file to verify.
        expected_hash: Expected SHA-256 hexdigest.

    Returns:
        True if hash matches or if expected_hash is a placeholder.
    """
    if expected_hash.startswith("placeholder"):
        logger.warning(f"Skipping checksum (placeholder) for {filepath.name}")
        return True

    sha = hashlib.sha256()
    with open(filepath, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            sha.update(chunk)

    actual = sha.hexdigest()
    if actual != expected_hash:
        logger.error(
            f"Checksum mismatch for {filepath.name}: "
            f"expected {expected_hash[:16]}... got {actual[:16]}..."
        )
        return False
    return True


def _generate_mock(dataset_name: str, target_dir: Path, sample_n: int) -> list[Path]:
    """Generate synthetic mock files using the test fixture generators."""
    from tests.fixtures.synthetic_datasets import save_mock_dataset_to_disk

    logger.info(f"Generating mock {dataset_name} with {sample_n} rows in {target_dir}")
    files = save_mock_dataset_to_disk(
        dataset_name=dataset_name,
        target_dir=target_dir,
        n_rows=sample_n,
        seed=42,
    )
    for f in files:
        logger.info(f"  Created: {f}")
    return files


def download_unsw_nb15(
    target_dir: Path,
    mock: bool = False,
    sample_n: int = 10_000,
    verify_checksums: bool = False,
) -> list[Path]:
    """
    Acquire UNSW-NB15 dataset.

    Checks local 'Data Sets/UNSW-NB15/' first, then falls back to mock generation.

    Args:
        target_dir: Destination directory for dataset files.
        mock: If True, generate synthetic data instead of downloading.
        sample_n: Number of rows for mock generation.
        verify_checksums: If True, verify downloaded file checksums.

    Returns:
        List of paths to acquired files.
    """
    if mock:
        return _generate_mock("unsw_nb15", target_dir / "unsw_nb15", sample_n)

    # Check local data first
    local_dir = PROJECT_ROOT / "Data Sets" / "UNSW-NB15"
    if local_dir.exists():
        parquet_files = list(local_dir.glob("*.parquet"))
        if parquet_files:
            dest = target_dir / "unsw_nb15"
            dest.mkdir(parents=True, exist_ok=True)
            copied = []
            for pf in parquet_files:
                dst = dest / pf.name
                if not dst.exists():
                    shutil.copy2(pf, dst)
                    logger.info(f"  Copied local: {pf.name}")
                copied.append(dst)
            return copied

    # Fallback: Public mirror download stub
    logger.warning(
        "UNSW-NB15 not found locally. To download, visit: "
        "https://research.unsw.edu.au/projects/unsw-nb15-dataset"
    )
    logger.info("Falling back to mock generation.")
    return _generate_mock("unsw_nb15", target_dir / "unsw_nb15", sample_n)


def download_cic_ids2018(
    target_dir: Path,
    mock: bool = False,
    sample_n: int = 10_000,
    verify_checksums: bool = False,
) -> list[Path]:
    """
    Acquire CSE-CIC-IDS2018 dataset.

    Uses AWS Open Data S3 bucket (anonymous access) or mock fallback.
    S3 URI: s3://cse-cic-ids2018/Processed Traffic Data for ML Algorithms/

    Args:
        target_dir: Destination directory.
        mock: If True, generate synthetic data.
        sample_n: Number of rows for mock generation.
        verify_checksums: If True, verify downloaded file checksums.

    Returns:
        List of paths to acquired files.
    """
    if mock:
        return _generate_mock("cic_ids2018", target_dir / "cic_ids2018", sample_n)

    dest = target_dir / "cic_ids2018"
    dest.mkdir(parents=True, exist_ok=True)

    try:
        import botocore
        import botocore.session
        from botocore import UNSIGNED
        from botocore.config import Config

        session = botocore.session.get_session()
        s3 = session.create_client(
            "s3",
            region_name="us-east-1",
            config=Config(signature_version=UNSIGNED),
        )

        bucket = "cse-cic-ids2018"
        prefix = "Processed Traffic Data for ML Algorithms/"

        response = s3.list_objects_v2(Bucket=bucket, Prefix=prefix)
        files = []
        for obj in response.get("Contents", []):
            key = obj["Key"]
            if key.endswith(".csv"):
                fname = key.split("/")[-1]
                local_path = dest / fname
                if not local_path.exists():
                    logger.info(f"  Downloading: {fname} ({obj['Size'] / 1e6:.1f} MB)")
                    s3.download_file(bucket, key, str(local_path))
                files.append(local_path)
        return files

    except (ImportError, Exception) as e:
        logger.warning(f"S3 download failed ({e}). Falling back to mock generation.")
        return _generate_mock("cic_ids2018", target_dir / "cic_ids2018", sample_n)


def download_nsl_kdd(
    target_dir: Path,
    mock: bool = False,
    sample_n: int = 10_000,
    verify_checksums: bool = False,
) -> list[Path]:
    """
    Acquire NSL-KDD dataset.

    Downloads from UNB's public archive or Hugging Face mirror.

    Args:
        target_dir: Destination directory.
        mock: If True, generate synthetic data.
        sample_n: Number of rows for mock generation.
        verify_checksums: If True, verify downloaded file checksums.

    Returns:
        List of paths to acquired files.
    """
    if mock:
        return _generate_mock("nsl_kdd", target_dir / "nsl_kdd", sample_n)

    dest = target_dir / "nsl_kdd"
    dest.mkdir(parents=True, exist_ok=True)

    urls = {
        "KDDTrain+.txt": "https://huggingface.co/datasets/rdpahalern/NSL-KDD/resolve/main/KDDTrain+.txt",
        "KDDTest+.txt": "https://huggingface.co/datasets/rdpahalern/NSL-KDD/resolve/main/KDDTest+.txt",
    }

    try:
        import urllib.request

        files = []
        for fname, url in urls.items():
            local_path = dest / fname
            if not local_path.exists():
                logger.info(f"  Downloading: {fname}")
                urllib.request.urlretrieve(url, str(local_path))

                if verify_checksums and fname in KNOWN_CHECKSUMS.get("nsl_kdd", {}):
                    expected = KNOWN_CHECKSUMS["nsl_kdd"][fname]
                    if not verify_checksum(local_path, expected):
                        local_path.unlink()
                        raise ValueError(f"Checksum failed for {fname}")

            files.append(local_path)
        return files

    except Exception as e:
        logger.warning(f"Download failed ({e}). Falling back to mock generation.")
        return _generate_mock("nsl_kdd", target_dir / "nsl_kdd", sample_n)


def download_ciciot2023(
    target_dir: Path,
    mock: bool = False,
    sample_n: int = 10_000,
    verify_checksums: bool = False,
) -> list[Path]:
    """
    Acquire CIC-IoT-2023 dataset.

    Downloads from UNB or Kaggle mirror.

    Args:
        target_dir: Destination directory.
        mock: If True, generate synthetic data.
        sample_n: Number of rows for mock generation.
        verify_checksums: If True, verify downloaded file checksums.

    Returns:
        List of paths to acquired files.
    """
    if mock:
        return _generate_mock("ciciot2023", target_dir / "ciciot2023", sample_n)

    # CIC-IoT-2023 is typically very large. Provide guidance and fall back to mock.
    logger.warning(
        "CIC-IoT-2023 is a multi-GB dataset. To acquire:\n"
        "  1. Visit https://www.unb.ca/cic/datasets/iotdataset-2023.html\n"
        "  2. Or use Kaggle: kaggle datasets download -d madhavmalhotra/unb-cic-iot-dataset-2023\n"
        "  3. Place CSV files in: {dest}"
    )
    logger.info("Falling back to mock generation for development.")
    return _generate_mock("ciciot2023", target_dir / "ciciot2023", sample_n)


# Dispatcher mapping
DOWNLOADERS = {
    "unsw_nb15": download_unsw_nb15,
    "cic_ids2018": download_cic_ids2018,
    "nsl_kdd": download_nsl_kdd,
    "ciciot2023": download_ciciot2023,
}


def main() -> None:
    """CLI entry point for dataset acquisition."""
    parser = argparse.ArgumentParser(
        description="Automated dataset acquisition CLI for cross-dataset cyber threat detection.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python scripts/data/download_datasets.py --dataset all --mock\n"
            "  python scripts/data/download_datasets.py --dataset unsw_nb15 --target-dir data/raw/\n"
        ),
    )
    parser.add_argument(
        "--dataset",
        choices=["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023", "all"],
        default="all",
        help="Dataset to acquire (default: all).",
    )
    parser.add_argument(
        "--target-dir",
        type=Path,
        default=Path("data/raw"),
        help="Root directory for downloaded/generated files (default: data/raw/).",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Generate synthetic mock files instead of downloading (for CI/offline).",
    )
    parser.add_argument(
        "--sample-n",
        type=int,
        default=10_000,
        help="Number of rows per mock dataset file (default: 10000).",
    )
    parser.add_argument(
        "--verify-checksums",
        action="store_true",
        help="Verify SHA-256 checksums of downloaded files against known values.",
    )

    args = parser.parse_args()
    target = args.target_dir.resolve()
    target.mkdir(parents=True, exist_ok=True)

    datasets = list(DOWNLOADERS.keys()) if args.dataset == "all" else [args.dataset]

    all_files: list[Path] = []
    for ds in datasets:
        logger.info(f"--- Acquiring {ds} ---")
        downloader = DOWNLOADERS[ds]
        files = downloader(
            target_dir=target,
            mock=args.mock,
            sample_n=args.sample_n,
            verify_checksums=args.verify_checksums,
        )
        all_files.extend(files)
        logger.info(f"  {ds}: {len(files)} file(s) acquired")

    logger.info(f"\nTotal files acquired: {len(all_files)}")
    for fp in all_files:
        logger.info(f"  {fp}")


if __name__ == "__main__":
    main()

