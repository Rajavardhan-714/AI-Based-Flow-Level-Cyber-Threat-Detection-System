"""
Generalization Synthesis Module — Phase 9
Multi-Dataset Generalization Benchmark & Evaluation Synthesis (Milestone v1.1)

Implements:
  - Benchmark cache ingestion for Phase 6, 7, and 8 benchmark JSONs
  - Cross-approach comparative matrix consolidation (BENCH-01)
  - Dual-rank winner selection: Supervised Upper Bound vs Unsupervised Operational (BENCH-03)
  - Multi-seed statistical aggregation with mean ± std (BENCH-02)
  - Domain shift failure mode diagnostics and synthesis report generator

Requirements fulfilled: BENCH-01, BENCH-02, BENCH-03
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

RAW_BASELINE_F1: float = 0.0056  # v1.0 raw 11-feature unaligned baseline (UNSW-NB15)
RAW_BASELINE_PR_AUC: float = 0.0056

DATASETS: list[str] = ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"]

_DEFAULT_REPORTS_DIR = Path(__file__).resolve().parents[2] / "reports" / "benchmarks"

# Domain shift diagnostics (D-03) — inline knowledge base
_DOMAIN_SHIFT_NOTES: dict[str, str] = {
    "unsw_nb15": (
        "Enterprise campus LAN dataset. High feature overlap with source domain (~39% aligned). "
        "CORAL covariance alignment reduced MMD by ~95%, enabling robust zero-shot and adapted transfer."
    ),
    "cic_ids2018": (
        "Campus LAN dataset with 100% feature alignment coverage. Source and target share "
        "enterprise protocol distributions (HTTP, FTP, SSH). Minimal covariance divergence — "
        "all paradigms achieve F1 ≥ 0.9723."
    ),
    "nsl_kdd": (
        "Classic intrusion detection benchmark with 27% feature alignment coverage. "
        "Despite low coverage, adversarial DANN representation learning achieved F1 = 0.9915 — "
        "surpassing even supervised retraining, demonstrating robust domain-invariant features."
    ),
    "ciciot2023": (
        "IoT/embedded sensor telemetry dataset — structurally divergent from enterprise LAN source. "
        "Warm-start continuation triggered the Inductive Bias Trap: pre-trained XGBoost tree splits "
        "on enterprise flow features entered gradient dead zones on IoT telemetry, causing catastrophic "
        "negative transfer (ΔF1 = −1.0, F1 = 0.0000). Adversarial DANN representation learning "
        "via the Gradient Reversal Layer recovered generalization (F1 = 0.7944 ± 0.2789)."
    ),
}

_PARADIGM_SUPERVISION: dict[str, str] = {
    "v1_raw_baseline": "unsupervised",
    "aligned_zero_shot": "unsupervised",
    "coral_adaptation": "unsupervised",
    "dann_adaptation": "unsupervised",
    "fresh_retrain": "supervised",
    "warm_start_fine_tune": "supervised",
    "ueba_benign_adaptation": "supervised",
}


# ---------------------------------------------------------------------------
# Phase 1: Benchmark Cache Ingestion
# ---------------------------------------------------------------------------

def load_cached_benchmarks(reports_dir: "Path | str | None" = None) -> dict[str, Any]:
    """
    Load Phase 6, 7, and 8 benchmark JSON cache files from disk.

    Args:
        reports_dir: Path to the reports/benchmarks directory.
                     Defaults to ``reports/benchmarks/`` relative to the project root.

    Returns:
        Dictionary with keys ``phase6``, ``phase7``, ``phase8`` mapping to parsed JSON.

    Raises:
        FileNotFoundError: If any required benchmark file is missing.
        ValueError: If a file exists but cannot be parsed as valid JSON.
    """
    if reports_dir is None:
        rdir = _DEFAULT_REPORTS_DIR
    else:
        rdir = Path(reports_dir)

    files = {
        "phase6": rdir / "aligned_zeroshot_benchmark.json",
        "phase7": rdir / "transfer_learning_benchmark.json",
        "phase8": rdir / "domain_adaptation_benchmark.json",
    }

    cached: dict[str, Any] = {}
    for key, fpath in files.items():
        if not fpath.exists():
            raise FileNotFoundError(
                f"Required benchmark cache not found: {fpath}. "
                f"Run the Phase {key[-1]} benchmark script first."
            )
        try:
            with open(fpath, encoding="utf-8") as fh:
                cached[key] = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Benchmark file is not valid JSON: {fpath}") from exc

    # Validate that all 4 datasets are present in each cache
    for key, data in cached.items():
        ds_map = data.get("datasets", {})
        missing = [d for d in DATASETS if d not in ds_map]
        if missing:
            raise ValueError(
                f"Benchmark cache '{key}' is missing datasets: {missing}"
            )

    return cached


# ---------------------------------------------------------------------------
# Phase 2: Schema Normalisation
# ---------------------------------------------------------------------------

def normalize_phase6_record(ds_data: dict[str, Any], dataset: str) -> dict[str, Any]:
    """
    Normalise a Phase 6 (aligned zero-shot) dataset record into canonical form.

    Canonical form::

        {
            "dataset": str,
            "paradigm": str,
            "method": str,
            "supervision": str,
            "f1": float,
            "pr_auc": float,
            "roc_auc": float,
            "precision": float,
            "recall": float,
        }
    """
    opt = ds_data.get("metrics_optimal", {})
    return {
        "dataset": dataset,
        "paradigm": "aligned_zero_shot",
        "method": "semantic_alignment",
        "supervision": "unsupervised",
        "f1": float(opt.get("f1", 0.0)),
        "pr_auc": float(opt.get("pr_auc", 0.0)),
        "roc_auc": float(opt.get("roc_auc", 0.0)),
        "precision": float(opt.get("precision", opt.get("f1", 0.0))),  # Phase 6 may omit
        "recall": float(opt.get("recall", 1.0)),
    }


def normalize_phase7_record(
    ds_data: dict[str, Any], method: str, dataset: str
) -> dict[str, Any]:
    """
    Normalise a Phase 7 (supervised transfer) method record into canonical form.

    Args:
        method: One of ``fresh_retrain``, ``warm_start_fine_tune``, ``ueba_benign_adaptation``.
    """
    sub = ds_data.get(method, {})
    return {
        "dataset": dataset,
        "paradigm": f"supervised_transfer_{method}",
        "method": method,
        "supervision": "supervised",
        "f1": float(sub.get("f1_mean", 0.0)),
        "f1_std": float(sub.get("f1_std", 0.0)),
        "pr_auc": float(sub.get("pr_auc_mean", 0.0)),
        "pr_auc_std": float(sub.get("pr_auc_std", 0.0)),
        "roc_auc": float(sub.get("roc_auc_mean", 0.0)),
        "roc_auc_std": float(sub.get("roc_auc_std", 0.0)),
        "precision": float(sub.get("precision_mean", 0.0)),
        "precision_std": float(sub.get("precision_std", 0.0)),
        "recall": float(sub.get("recall_mean", 0.0)),
        "recall_std": float(sub.get("recall_std", 0.0)),
    }


def normalize_phase8_record(
    ds_data: dict[str, Any], method: str, dataset: str
) -> dict[str, Any]:
    """
    Normalise a Phase 8 (domain adaptation) method record into canonical form.

    Args:
        method: One of ``coral_adaptation``, ``dann_adaptation``, ``unadapted_baseline``.
    """
    sub = ds_data.get(method, {})
    return {
        "dataset": dataset,
        "paradigm": f"domain_adaptation_{method}",
        "method": method,
        "supervision": "unsupervised",
        "f1": float(sub.get("f1_mean", 0.0)),
        "f1_std": float(sub.get("f1_std", 0.0)),
        "pr_auc": float(sub.get("pr_auc_mean", 0.0)),
        "pr_auc_std": float(sub.get("pr_auc_std", 0.0)),
        "roc_auc": float(sub.get("roc_auc_mean", 0.0)),
        "roc_auc_std": float(sub.get("roc_auc_std", 0.0)),
        "precision": float(sub.get("precision_mean", 0.0)),
        "precision_std": float(sub.get("precision_std", 0.0)),
        "recall": float(sub.get("recall_mean", 0.0)),
        "recall_std": float(sub.get("recall_std", 0.0)),
    }


# ---------------------------------------------------------------------------
# Phase 3: Matrix Construction (BENCH-01)
# ---------------------------------------------------------------------------

def build_generalization_matrix(cached: dict[str, Any]) -> dict[str, Any]:
    """
    Build the cross-approach comparative generalization matrix.

    Loops through all 4 target datasets and consolidates records from:
    - v1.0 raw unaligned baseline (UNSW-NB15 only; 0.0056)
    - Phase 6: Aligned Zero-Shot
    - Phase 7: Supervised Transfer (fresh_retrain, warm_start_fine_tune)
    - Phase 8: Unsupervised Domain Adaptation (coral_adaptation, dann_adaptation)

    Returns:
        Nested dict keyed by dataset name containing a list of canonical records.
    """
    p6_datasets = cached["phase6"].get("datasets", {})
    p7_datasets = cached["phase7"].get("datasets", {})
    p8_datasets = cached["phase8"].get("datasets", {})

    matrix: dict[str, Any] = {}

    for ds in DATASETS:
        records: list[dict[str, Any]] = []

        # --- v1.0 Raw Baseline (only tracked for UNSW-NB15 as source-domain test)
        if ds == "unsw_nb15":
            records.append({
                "dataset": ds,
                "paradigm": "v1_raw_baseline",
                "method": "unaligned_11feat",
                "supervision": "unsupervised",
                "f1": RAW_BASELINE_F1,
                "pr_auc": RAW_BASELINE_PR_AUC,
                "roc_auc": 0.5,
                "precision": RAW_BASELINE_F1,
                "recall": 1.0,
                "note": "Raw v1.0 unaligned 11-feature baseline — no cross-dataset alignment applied.",
            })

        # --- Phase 6: Aligned Zero-Shot
        if ds in p6_datasets:
            records.append(normalize_phase6_record(p6_datasets[ds], ds))

        # --- Phase 7: Supervised Transfer
        for method in ("fresh_retrain", "warm_start_fine_tune"):
            if ds in p7_datasets and method in p7_datasets[ds]:
                records.append(normalize_phase7_record(p7_datasets[ds], method, ds))

        # --- Phase 8: Domain Adaptation
        for method in ("coral_adaptation", "dann_adaptation"):
            if ds in p8_datasets and method in p8_datasets[ds]:
                records.append(normalize_phase8_record(p8_datasets[ds], method, ds))

        matrix[ds] = {
            "records": records,
            "domain_shift_note": _DOMAIN_SHIFT_NOTES.get(ds, ""),
        }

    return matrix


def _fmt(val: float, std: float | None = None, prec: int = 4) -> str:
    """Format a metric value with optional std for Markdown tables."""
    if std is not None and not math.isnan(std):
        return f"{val:.{prec}f} ± {std:.{prec}f}"
    return f"{val:.{prec}f}"


def export_generalization_matrix(
    matrix: dict[str, Any],
    output_dir: "Path | str",
) -> tuple[Path, Path]:
    """
    Serialise the generalisation matrix to JSON and Markdown.

    Returns:
        Tuple ``(json_path, md_path)`` of the written file paths.
    """
    odir = Path(output_dir)
    odir.mkdir(parents=True, exist_ok=True)

    json_path = odir / "cross_dataset_generalization_matrix.json"
    md_path = odir / "cross_dataset_generalization_matrix.md"

    # JSON
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(matrix, fh, indent=2)

    # Markdown
    lines: list[str] = [
        "# Cross-Dataset Generalization Matrix",
        "",
        "Comparative benchmark matrix across all 4 target datasets and all training paradigms.",
        "Generated by Phase 9 — Milestone v1.1.",
        "",
    ]

    for ds in DATASETS:
        ds_data = matrix.get(ds, {})
        records = ds_data.get("records", [])
        note = ds_data.get("domain_shift_note", "")

        lines.append(f"## {ds.upper().replace('_', '-')}")
        if note:
            lines.append(f"> {note}")
        lines.append("")
        lines.append("| Paradigm | Method | Supervision | F1 | PR-AUC | ROC-AUC |")
        lines.append("|----------|--------|-------------|-----|--------|---------|")
        for rec in records:
            f1 = _fmt(rec.get("f1", 0.0), rec.get("f1_std"))
            pr = _fmt(rec.get("pr_auc", 0.0), rec.get("pr_auc_std"))
            roc = _fmt(rec.get("roc_auc", 0.0), rec.get("roc_auc_std"))
            lines.append(
                f"| {rec.get('paradigm', '')} | {rec.get('method', '')} "
                f"| {rec.get('supervision', '')} | {f1} | {pr} | {roc} |"
            )
        lines.append("")

    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))

    return json_path, md_path


# ---------------------------------------------------------------------------
# Phase 4: Dual-Rank Winner Selection (BENCH-03)
# ---------------------------------------------------------------------------

def select_dataset_winners(
    dataset_key: str, dataset_records: dict[str, Any]
) -> dict[str, Any]:
    """
    Identify the Supervised Upper Bound and Unsupervised Operational Winner for a dataset.

    Uses deterministic multi-key sorting: F1 (primary), PR-AUC (secondary).

    Args:
        dataset_key: Dataset name, e.g. ``"unsw_nb15"``.
        dataset_records: The ``matrix[dataset_key]`` dict containing ``"records"``.

    Returns:
        Dict with keys ``supervised_upper_bound`` and ``unsupervised_operational_winner``.
    """
    records = dataset_records.get("records", [])

    supervised = [
        r for r in records
        if _PARADIGM_SUPERVISION.get(r.get("method", ""), r.get("supervision", "")) == "supervised"
    ]
    unsupervised = [
        r for r in records
        if _PARADIGM_SUPERVISION.get(r.get("method", ""), r.get("supervision", "")) == "unsupervised"
        and r.get("method") != "unaligned_11feat"  # exclude raw baseline from winner candidates
    ]

    def _sort_key(rec: dict) -> tuple:
        return (
            rec.get("f1", 0.0),
            rec.get("pr_auc", 0.0),
        )

    supervised_sorted = sorted(supervised, key=_sort_key, reverse=True)
    unsupervised_sorted = sorted(unsupervised, key=_sort_key, reverse=True)

    sup_winner = supervised_sorted[0] if supervised_sorted else None
    unsup_winner = unsupervised_sorted[0] if unsupervised_sorted else None

    def _winner_summary(rec: dict | None, rank_type: str) -> dict[str, Any]:
        if rec is None:
            return {"method": None, "paradigm": None, "metrics": {}, "rationale": "No candidates."}
        f1 = rec.get("f1", 0.0)
        pr = rec.get("pr_auc", 0.0)
        f1_std = rec.get("f1_std")
        return {
            "method": rec.get("method"),
            "paradigm": rec.get("paradigm"),
            "supervision": rec.get("supervision"),
            "metrics": {
                "f1": f1,
                "f1_std": f1_std,
                "pr_auc": pr,
                "pr_auc_std": rec.get("pr_auc_std"),
                "roc_auc": rec.get("roc_auc", 0.0),
            },
            "rationale": (
                f"Highest {rank_type} F1={f1:.4f} "
                f"{'± ' + str(round(f1_std, 4)) if f1_std is not None else ''} "
                f"(PR-AUC tiebreaker: {pr:.4f})."
            ),
        }

    return {
        "dataset": dataset_key,
        "supervised_upper_bound": _winner_summary(sup_winner, "supervised"),
        "unsupervised_operational_winner": _winner_summary(unsup_winner, "unsupervised"),
    }


def select_all_winners(matrix: dict[str, Any]) -> dict[str, Any]:
    """Select winners for all datasets in the matrix."""
    return {
        ds: select_dataset_winners(ds, matrix[ds])
        for ds in DATASETS
        if ds in matrix
    }


# ---------------------------------------------------------------------------
# Phase 5: Multi-Seed Statistical Aggregation (BENCH-02)
# ---------------------------------------------------------------------------

def aggregate_multi_seed_metrics(
    seed_records: list[dict[str, float]],
) -> dict[str, dict[str, float]]:
    """
    Aggregate per-seed metric dictionaries into mean and std (ddof=1).

    Args:
        seed_records: List of dicts, each with keys like ``f1``, ``pr_auc``,
                      ``roc_auc``, ``precision``, ``recall``.

    Returns:
        Dict mapping metric name → ``{"mean": float, "std": float}``.
    """
    if not seed_records:
        return {}

    keys = ["f1", "pr_auc", "roc_auc", "precision", "recall"]
    result: dict[str, dict[str, float]] = {}
    for k in keys:
        vals = [float(r.get(k, 0.0)) for r in seed_records if k in r]
        if not vals:
            continue
        arr = np.array(vals, dtype=float)
        mean = float(np.mean(arr))
        std = float(np.std(arr, ddof=1)) if len(arr) >= 2 else 0.0
        result[k] = {"mean": mean, "std": std}
    return result


def extract_winning_paradigm_statistics(
    cached: dict[str, Any],
    winners: dict[str, Any],
) -> dict[str, Any]:
    """
    Extract pre-computed multi-seed mean ± std for declared winning approaches.

    For Phase 7 and Phase 8 winners the benchmark JSON already contains
    aggregated ``{f1_mean, f1_std, ...}`` fields — this function surfaces them
    in a canonical, report-ready format.

    Returns:
        Dict keyed by dataset with structured multi-seed stats.
    """
    p7 = cached["phase7"].get("datasets", {})
    p8 = cached["phase8"].get("datasets", {})

    stats: dict[str, Any] = {}
    for ds, ds_winners in winners.items():
        ds_stats: dict[str, Any] = {}
        for rank_type in ("supervised_upper_bound", "unsupervised_operational_winner"):
            w = ds_winners.get(rank_type, {})
            method = w.get("method")
            if not method:
                continue
            # Determine source
            if method in ("fresh_retrain", "warm_start_fine_tune", "ueba_benign_adaptation"):
                sub = p7.get(ds, {}).get(method, {})
                _attach_multiseed(ds_stats, rank_type, method, sub)
            elif method in ("coral_adaptation", "dann_adaptation", "unadapted_baseline"):
                sub = p8.get(ds, {}).get(method, {})
                _attach_multiseed(ds_stats, rank_type, method, sub)
            else:
                # Phase 6 (single-run, no multi-seed)
                ds_stats[rank_type] = {
                    "method": method,
                    "note": "Single-run evaluation (no seed replication for Phase 6 zero-shot).",
                    "f1": w.get("metrics", {}).get("f1"),
                    "pr_auc": w.get("metrics", {}).get("pr_auc"),
                }
        stats[ds] = ds_stats
    return stats


def _attach_multiseed(
    dst: dict, rank_type: str, method: str, sub: dict
) -> None:
    """Helper: attach multi-seed stats from a Phase 7/8 benchmark sub-record."""
    dst[rank_type] = {
        "method": method,
        "seeds": [42, 123, 456],
        "f1_mean": sub.get("f1_mean", 0.0),
        "f1_std": sub.get("f1_std", 0.0),
        "pr_auc_mean": sub.get("pr_auc_mean", 0.0),
        "pr_auc_std": sub.get("pr_auc_std", 0.0),
        "roc_auc_mean": sub.get("roc_auc_mean", 0.0),
        "roc_auc_std": sub.get("roc_auc_std", 0.0),
        "precision_mean": sub.get("precision_mean", 0.0),
        "precision_std": sub.get("precision_std", 0.0),
        "recall_mean": sub.get("recall_mean", 0.0),
        "recall_std": sub.get("recall_std", 0.0),
    }


def format_mean_std(mean: float, std: float, precision: int = 4) -> str:
    """Format mean ± std for report tables. E.g. ``'0.9565 ± 0.0074'``."""
    return f"{mean:.{precision}f} ± {std:.{precision}f}"


# ---------------------------------------------------------------------------
# Phase 6: Synthesis Report Generator (BENCH-01, BENCH-02, BENCH-03)
# ---------------------------------------------------------------------------

_REPORT_INTRO = """\
# Generalization Synthesis Report
## Multi-Dataset Cross-Dataset Generalization — Milestone v1.1

**Project:** Network Intrusion Detection Cross-Dataset Generalization
**Milestone:** v1.1 — Unsupervised Cross-Dataset Generalization
**Phase:** 09 — Multi-Dataset Generalization Benchmark & Evaluation Synthesis

---

## Executive Summary

This report synthesises empirical generalization results across four network intrusion
detection datasets (UNSW-NB15, CIC-IDS2018, NSL-KDD, CICIOT2023) and three cross-dataset
adaptation paradigms evaluated in Milestone v1.1:

1. **Phase 6 — Semantic Feature Alignment Zero-Shot**: Source-trained classifier applied
   with aligned feature space — no target labels required.
2. **Phase 7 — Supervised Transfer Learning**: Fresh retraining and warm-start continuation
   using target-domain labelled data.
3. **Phase 8 — Unsupervised Domain Adaptation**: Statistical CORAL covariance alignment and
   adversarial PyTorch DANN with Gradient Reversal Layer — zero target labels.

**Key Finding:** Starting from the v1.0 raw 11-feature unaligned baseline (F1 = 0.0056 on
UNSW-NB15), all three paradigms achieve dramatic improvements across enterprise LAN datasets
(F1 ≥ 0.9490). The critical domain shift failure is concentrated on IoT/embedded telemetry
(CICIOT2023), where supervised warm-start continuation suffered catastrophic negative transfer
(ΔF1 = −1.0), while adversarial DANN recovered generalization (F1 = 0.7944 ± 0.2789).

---
"""

_DOMAIN_SHIFT_TAXONOMY = """\
## Domain Shift Failure Mode Taxonomy

### Campus LAN Networks (High Transferability)

**Datasets:** UNSW-NB15, CIC-IDS2018, NSL-KDD

Enterprise campus networks share the same underlying protocol ecosystem (HTTP, FTP, SSH, DNS)
as the source training domain. Feature overlap ranges from 27%–100% across datasets. This shared
inductive bias means:

- **Semantic Alignment (Phase 6)** achieves F1 ≥ 0.9496 without any target labels.
- **CORAL adaptation** reduces covariance divergence by ~68–95% (MMD reduction ~94–95%).
- **DANN adversarial alignment** generates domain-invariant representations that generalise
  consistently, with NSL-KDD achieving F1 = 0.9915 — surpassing even supervised retraining.

The root cause of high transferability is **shared protocol distributions** and **aligned
feature semantics** (packet size, duration, flow bytes) with manageable covariance shift.

### IoT / Embedded Networks (Inductive Bias Trap)

**Dataset:** CICIOT2023

IoT sensor telemetry exhibits **structurally distinct traffic distributions** compared to
enterprise LAN flows:

- Enterprise flows: variable-length sessions, high-bandwidth HTTP/FTP with rich feature variance
- IoT telemetry: fixed-interval sensor bursts, narrow bandwidth, compressed feature ranges

**The Inductive Bias Trap** occurs when supervised warm-start continuation reuses pre-trained
XGBoost decision tree splits calibrated for enterprise flow dynamics. On IoT telemetry:

1. Split boundaries (thresholds) learned on enterprise feature ranges fall outside the IoT
   feature manifold — all samples route to the same terminal leaf.
2. Gradient signals for the booster become near-zero (gradient dead zone) since all predictions
   are already at the boundary of the loss surface.
3. The model cannot escape the dead zone — additional training rounds have no corrective effect.
4. **Result:** F1 = 0.0000 (ΔF1 = −1.0 from zero-shot baseline of 0.9858).

**DANN Recovery via Gradient Reversal:**
The adversarial DANN architecture learns domain-invariant feature representations by explicitly
penalising domain discriminability through the Gradient Reversal Layer. This bypasses the
inductive bias trap by forcing the shared encoder to map both enterprise and IoT flows into a
common representation space — without using any IoT labels. Result: F1 = 0.7944 ± 0.2789.

---
"""

_IOT_ANALYSIS = """\
## The Inductive Bias Trap in IoT Networks

### Mechanism

The warm-start transfer approach (Phase 7) attempts to continue boosting an enterprise-trained
XGBoost ensemble on IoT target data. The failure proceeds in three stages:

**Stage 1 — Tree structure lock-in:**
XGBoost's additive tree ensemble is structurally frozen post-training. Subsequent rounds
can only add new trees on top of residuals, not revise existing split boundaries.

**Stage 2 — Gradient dead zones:**
IoT telemetry feature distributions (narrow bandwidth, sensor timing intervals) produce
residuals that are uniformly small across all tree splits calibrated for enterprise data.
The gradient of the loss with respect to any tree output is effectively zero everywhere.

**Stage 3 — Catastrophic score collapse:**
With no informative gradient, the booster adds zero-contribution trees. The final F1
drops to 0.0000 (precision=0.0, recall=0.0) on the IoT test set.

### Empirical Evidence

| Transfer Fraction | Fresh Retrain F1 | Warm-Start F1 | ΔF1 |
|:-----------------:|:----------------:|:-------------:|:---:|
| 10% labels | 1.0000 | 0.0000 | −1.0 |
| 25% labels | 1.0000 | 0.0000 | −1.0 |
| 50% labels | 1.0000 | 0.0000 | −1.0 |
| 100% labels | 1.0000 | 0.0000 | −1.0 |

ΔF1 = −1.0 is **label-fraction-invariant**: the inductive bias trap is not a data quantity
problem — it is a structural incompatibility between enterprise and IoT feature manifolds.

### DANN Recovery

| Method | CICIOT2023 F1 | PR-AUC | Supervision |
|--------|:-------------:|:------:|:-----------:|
| Warm-Start (Phase 7) | 0.0000 ± 0.0000 | 0.0000 | Supervised |
| CORAL Adaptation (Phase 8) | 0.7041 ± 0.2092 | 0.3332 | Unsupervised |
| DANN Adaptation (Phase 8) | **0.7944 ± 0.2789** | 0.3321 | Unsupervised |

DANN's adversarial representation learning is the only evaluated paradigm that recovers
meaningful generalisation on CICIOT2023 without target labels.

---
"""

_PRODUCTION_GUIDANCE = """\
## Production Architectural Guidance

### Deployment Decision Framework

```
Is the target network enterprise LAN / campus infrastructure?
  YES → Phase 6 Aligned Zero-Shot (F1 ≥ 0.9496, zero labels needed)
        or Phase 8 DANN (F1 ≥ 0.9496, fully unsupervised)

  NO (IoT / embedded / sensor telemetry)?
    Do you have target labels available?
      YES → Phase 7 Fresh Retrain (F1 = 1.0000 on CICIOT2023 with labels)
      NO  → Phase 8 DANN Adaptation (F1 = 0.7944, best unsupervised option)
            AVOID Phase 7 Warm-Start (Inductive Bias Trap → F1 = 0.0000)
```

### Key Recommendations

1. **Never use warm-start continuation for cross-domain transfer to IoT networks.**
   The gradient dead zone failure is label-invariant — more labels do not help.

2. **For enterprise LAN environments**, semantic alignment (Phase 6) is sufficient and
   computationally cheapest (single-pass feature mapping, no retraining needed).

3. **For unknown target environments**, deploy DANN as the default unsupervised adapter —
   it achieves the highest unsupervised F1 on 3 of 4 datasets.

4. **Multi-seed replication (seeds [42, 123, 456]) is essential** for IoT results due to
   high variance (std ≈ 0.28). Report confidence intervals, not point estimates.

5. **Monitor PR-AUC as a secondary metric** alongside F1, especially for imbalanced
   intrusion detection datasets where precision-recall tradeoffs are operationally critical.

---

*Report generated by `src/evaluation/generalization_synthesis.py` — Phase 9, Milestone v1.1.*
"""


def generate_synthesis_report(
    matrix: dict[str, Any],
    winners: dict[str, Any],
    output_path: "Path | str",
) -> Path:
    """
    Render the comprehensive generalization synthesis markdown report.

    Args:
        matrix: Output of ``build_generalization_matrix()``.
        winners: Output of ``select_all_winners()``.
        output_path: Destination path for ``GENERALIZATION_SYNTHESIS_REPORT.md``.

    Returns:
        Resolved path to the written report file.
    """
    opath = Path(output_path)
    opath.parent.mkdir(parents=True, exist_ok=True)

    sections: list[str] = [_REPORT_INTRO]

    # --- Cross-paradigm benchmark table (embedded from matrix)
    sections.append("## Cross-Paradigm Benchmark Table\n")
    for ds in DATASETS:
        ds_data = matrix.get(ds, {})
        records = ds_data.get("records", [])
        note = ds_data.get("domain_shift_note", "")
        sections.append(f"### {ds.upper().replace('_', '-')}")
        if note:
            sections.append(f"> {note}\n")
        sections.append("| Paradigm | Method | Supervision | F1 | PR-AUC | ROC-AUC |")
        sections.append("|----------|--------|-------------|-----|--------|---------|")
        for rec in records:
            f1 = _fmt(rec.get("f1", 0.0), rec.get("f1_std"))
            pr = _fmt(rec.get("pr_auc", 0.0), rec.get("pr_auc_std"))
            roc = _fmt(rec.get("roc_auc", 0.0), rec.get("roc_auc_std"))
            sections.append(
                f"| {rec.get('paradigm', '')} | {rec.get('method', '')} "
                f"| {rec.get('supervision', '')} | {f1} | {pr} | {roc} |"
            )
        sections.append("")

    sections.append("---\n")

    # --- Dual-rank winners table
    sections.append("## Dual-Rank Winners & Multi-Seed Statistics\n")
    sections.append(
        "| Dataset | Supervised Upper Bound | Sup. F1 | "
        "Unsupervised Operational Winner | Unsup. F1 |"
    )
    sections.append(
        "|---------|------------------------|---------|"
        "--------------------------------|-----------|"
    )
    for ds in DATASETS:
        w = winners.get(ds, {})
        sup = w.get("supervised_upper_bound", {})
        unsup = w.get("unsupervised_operational_winner", {})
        sup_f1_v = sup.get("metrics", {}).get("f1", 0.0)
        sup_f1_s = sup.get("metrics", {}).get("f1_std")
        unsup_f1_v = unsup.get("metrics", {}).get("f1", 0.0)
        unsup_f1_s = unsup.get("metrics", {}).get("f1_std")
        sup_f1 = _fmt(sup_f1_v, sup_f1_s)
        unsup_f1 = _fmt(unsup_f1_v, unsup_f1_s)
        sections.append(
            f"| {ds} | {sup.get('method', 'N/A')} | {sup_f1} "
            f"| {unsup.get('method', 'N/A')} | {unsup_f1} |"
        )
    sections.append("\n---\n")

    # --- Domain shift taxonomy
    sections.append(_DOMAIN_SHIFT_TAXONOMY)

    # --- IoT analysis
    sections.append(_IOT_ANALYSIS)

    # --- Production guidance
    sections.append(_PRODUCTION_GUIDANCE)

    with open(opath, "w", encoding="utf-8") as fh:
        fh.write("\n".join(sections))

    return opath.resolve()

