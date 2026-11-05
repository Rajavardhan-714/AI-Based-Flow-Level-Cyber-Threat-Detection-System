"""
Semantic Feature Alignment Engine.

Translates diverse intrusion detection datasets (UNSW-NB15, CSE-CIC-IDS2018,
NSL-KDD, and CIC-IoT-2023) into the canonical CIC-IDS2017 77-feature space.
Implements decisions D-01, D-02, D-04, and D-05 for Milestone v1.1.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from src.data.loaders.base import STANDARD_METADATA_COLUMNS

logger = logging.getLogger(__name__)

CONFIG_DIR = Path(__file__).resolve().parent.parent.parent / "configs" / "feature_alignments"

# Canonical 77-feature ordered reference list for CIC-IDS2017
CIC_IDS2017_ORDERED_FEATURES: list[str] = [
    "Destination Port",
    "Flow Duration",
    "Total Fwd Packets",
    "Total Backward Packets",
    "Fwd Packets Length Total",
    "Bwd Packets Length Total",
    "Fwd Packet Length Max",
    "Fwd Packet Length Min",
    "Fwd Packet Length Mean",
    "Fwd Packet Length Std",
    "Bwd Packet Length Max",
    "Bwd Packet Length Min",
    "Bwd Packet Length Mean",
    "Bwd Packet Length Std",
    "Flow Bytes/s",
    "Flow Packets/s",
    "Flow IAT Mean",
    "Flow IAT Std",
    "Flow IAT Max",
    "Flow IAT Min",
    "Fwd IAT Total",
    "Fwd IAT Mean",
    "Fwd IAT Std",
    "Fwd IAT Max",
    "Fwd IAT Min",
    "Bwd IAT Total",
    "Bwd IAT Mean",
    "Bwd IAT Std",
    "Bwd IAT Max",
    "Bwd IAT Min",
    "Fwd PSH Flags",
    "Bwd PSH Flags",
    "Fwd URG Flags",
    "Bwd URG Flags",
    "Fwd Header Length",
    "Bwd Header Length",
    "Fwd Packets/s",
    "Bwd Packets/s",
    "Min Packet Length",
    "Max Packet Length",
    "Packet Length Mean",
    "Packet Length Std",
    "Packet Length Variance",
    "FIN Flag Count",
    "SYN Flag Count",
    "RST Flag Count",
    "PSH Flag Count",
    "ACK Flag Count",
    "URG Flag Count",
    "CWE Flag Count",
    "ECE Flag Count",
    "Down/Up Ratio",
    "Average Packet Size",
    "Avg Fwd Segment Size",
    "Avg Bwd Segment Size",
    "Fwd Avg Bytes/Bulk",
    "Fwd Avg Packets/Bulk",
    "Fwd Avg Bulk Rate",
    "Bwd Avg Bytes/Bulk",
    "Bwd Avg Packets/Bulk",
    "Bwd Avg Bulk Rate",
    "Subflow Fwd Packets",
    "Subflow Fwd Bytes",
    "Subflow Bwd Packets",
    "Subflow Bwd Bytes",
    "Init_Win_bytes_forward",
    "Init_Win_bytes_backward",
    "act_data_pkt_fwd",
    "min_seg_size_forward",
    "Active Mean",
    "Active Std",
    "Active Max",
    "Active Min",
    "Idle Mean",
    "Idle Std",
    "Idle Max",
    "Idle Min",
]


FEATURE_NAME_ALIASES: dict[str, list[str]] = {
    "Protocol": ["Protocol", "protocol_standard"],
    "Destination Port": ["Destination Port", "Dst Port"],
    "Min Packet Length": ["Min Packet Length", "Packet Length Min"],
    "Packet Length Min": ["Packet Length Min", "Min Packet Length"],
    "Max Packet Length": ["Max Packet Length", "Packet Length Max"],
    "Packet Length Max": ["Packet Length Max", "Max Packet Length"],
    "Average Packet Size": ["Average Packet Size", "Avg Packet Size"],
    "Avg Packet Size": ["Avg Packet Size", "Average Packet Size"],
    "Init_Win_bytes_forward": ["Init_Win_bytes_forward", "Init Fwd Win Bytes"],
    "Init Fwd Win Bytes": ["Init Fwd Win Bytes", "Init_Win_bytes_forward"],
    "Init_Win_bytes_backward": ["Init_Win_bytes_backward", "Init Bwd Win Bytes"],
    "Init Bwd Win Bytes": ["Init Bwd Win Bytes", "Init_Win_bytes_backward"],
    "act_data_pkt_fwd": ["act_data_pkt_fwd", "Fwd Act Data Packets"],
    "Fwd Act Data Packets": ["Fwd Act Data Packets", "act_data_pkt_fwd"],
    "min_seg_size_forward": ["min_seg_size_forward", "Fwd Seg Size Min"],
    "Fwd Seg Size Min": ["Fwd Seg Size Min", "min_seg_size_forward"],
}


class FeatureAligner:
    """
    Transforms arbitrary intrusion flow records into the canonical CIC-IDS2017 feature ontology.
    """

    def __init__(
        self,
        dataset_name: str,
        config_path: str | Path | None = None,
        reference_columns: list[str] | None = None,
        imputation_strategy: str = "nan",
        reference_medians: dict[str, float] | None = None,
    ) -> None:
        """
        Initialize the FeatureAligner.

        Args:
            dataset_name: Target dataset identifier (e.g. 'unsw_nb15').
            config_path: Optional custom path to YAML alignment file.
            reference_columns: Ordered target feature list (defaults to CIC-IDS2017 77 features).
            imputation_strategy: How to fill unmappable features ('nan', 'zero', 'median').
            reference_medians: Optional dictionary of median values from source training data.
        """
        self.dataset_name = dataset_name.lower().replace("-", "_")
        self.config_path = (
            Path(config_path) if config_path else (CONFIG_DIR / f"{self.dataset_name}.yaml")
        )
        self.reference_columns = (
            list(reference_columns) if reference_columns is not None else list(CIC_IDS2017_ORDERED_FEATURES)
        )
        self.imputation_strategy = imputation_strategy
        self.reference_medians = reference_medians or {}
        self.mapping_config = self._load_config()

    def _load_config(self) -> dict[str, Any]:
        """Load YAML alignment specification."""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Feature alignment config not found: {self.config_path}")
        with open(self.config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        if not isinstance(cfg, dict):
            raise ValueError(f"Invalid YAML config at {self.config_path}")
        return cfg

    def _apply_direct(self, df: pd.DataFrame, source_col: str) -> pd.Series:
        """Direct physical column mapping."""
        if source_col in df.columns:
            return pd.to_numeric(df[source_col], errors="coerce").astype(np.float32)
        return pd.Series(np.nan, index=df.index, dtype=np.float32)

    def _apply_derived(self, df: pd.DataFrame, formula: str) -> pd.Series:
        """
        Safely evaluate mathematical expressions using pandas eval with zero-division handling.
        """
        try:
            # Replace zero denominators safely
            res = df.eval(formula, engine="python")
            res = pd.to_numeric(res, errors="coerce").astype(np.float32)
            # Replace +/- inf with nan
            res = res.replace([np.inf, -np.inf], np.nan)
            return res
        except Exception as e:
            logger.debug(f"Derived formula '{formula}' evaluation error: {e}")
            return pd.Series(np.nan, index=df.index, dtype=np.float32)

    def _apply_proxy(self, df: pd.DataFrame, target_feat: str, proxy_rule: dict[str, Any]) -> pd.Series:
        """
        Execute domain protocol proxy derivation rules.
        """
        rule_type = proxy_rule.get("type")
        n = len(df)
        idx = df.index

        if rule_type == "tcp_flag_from_state":
            pos_states = set(proxy_rule.get("positive_states", []))
            res = pd.Series(0.0, index=idx, dtype=np.float32)
            if "state" in df.columns:
                state_str = df["state"].astype(str)
                res = np.where(state_str.isin(pos_states), 1.0, 0.0)

            fallback_col = proxy_rule.get("fallback_latency_col")
            if fallback_col and fallback_col in df.columns:
                lat = pd.to_numeric(df[fallback_col], errors="coerce").fillna(0.0)
                res = np.where((res == 1.0) | (lat > 0.0), 1.0, 0.0)

            return pd.Series(res, index=idx, dtype=np.float32)

        elif rule_type == "tcp_flag_from_kdd_status":
            pos_flags = set(proxy_rule.get("positive_flags", []))
            if "flag" in df.columns:
                flag_str = df["flag"].astype(str)
                res = np.where(flag_str.isin(pos_flags), 1.0, 0.0)
                return pd.Series(res, index=idx, dtype=np.float32)
            return pd.Series(0.0, index=idx, dtype=np.float32)

        elif rule_type == "unit_scale":
            col = proxy_rule.get("source_col")
            scale = float(proxy_rule.get("scale_factor", 1.0))
            if col and col in df.columns:
                val = pd.to_numeric(df[col], errors="coerce").astype(np.float32)
                return val * scale
            return pd.Series(np.nan, index=idx, dtype=np.float32)

        elif rule_type == "weighted_iat":
            fwd_col = proxy_rule.get("fwd_iat_col")
            bwd_col = proxy_rule.get("bwd_iat_col")
            fwd_pkt = proxy_rule.get("fwd_pkt_col")
            bwd_pkt = proxy_rule.get("bwd_pkt_col")
            scale = float(proxy_rule.get("scale_factor", 1.0))

            if all(c in df.columns for c in [fwd_col, bwd_col, fwd_pkt, bwd_pkt]):
                sinpkt = pd.to_numeric(df[fwd_col], errors="coerce").fillna(0.0)
                dinpkt = pd.to_numeric(df[bwd_col], errors="coerce").fillna(0.0)
                spkts = pd.to_numeric(df[fwd_pkt], errors="coerce").fillna(1.0)
                dpkts = pd.to_numeric(df[bwd_pkt], errors="coerce").fillna(0.0)
                denom = (spkts + dpkts).replace(0, 1.0)
                weighted = ((sinpkt * spkts) + (dinpkt * dpkts)) / denom
                return (weighted * scale).astype(np.float32)
            return pd.Series(np.nan, index=idx, dtype=np.float32)

        elif rule_type == "jitter_proxy":
            s_jit = proxy_rule.get("source_jitter_col")
            d_jit = proxy_rule.get("dest_jitter_col")
            scale = float(proxy_rule.get("scale_factor", 1.0))

            if s_jit in df.columns and d_jit in df.columns:
                sj = pd.to_numeric(df[s_jit], errors="coerce").fillna(0.0)
                dj = pd.to_numeric(df[d_jit], errors="coerce").fillna(0.0)
                mean_jit = ((sj + dj) / 2.0) * scale
                return mean_jit.astype(np.float32)
            return pd.Series(np.nan, index=idx, dtype=np.float32)

        elif rule_type == "rate_duration_packets":
            rate_col = proxy_rule.get("rate_col")
            dur_col = proxy_rule.get("dur_col")
            if rate_col in df.columns and dur_col in df.columns:
                rate = pd.to_numeric(df[rate_col], errors="coerce").fillna(0.0)
                dur = pd.to_numeric(df[dur_col], errors="coerce").fillna(0.0)
                pkts = (rate * dur).round().astype(np.float32)
                return pkts
            return pd.Series(np.nan, index=idx, dtype=np.float32)

        elif rule_type == "bytes_to_packets":
            col = proxy_rule.get("source_col")
            mtu = float(proxy_rule.get("mtu", 512))
            if col and col in df.columns:
                b = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
                pkts = np.maximum(1.0, np.floor(b / mtu)).astype(np.float32)
                return pd.Series(pkts, index=idx, dtype=np.float32)
            return pd.Series(np.nan, index=idx, dtype=np.float32)

        elif rule_type == "count_duration_rate":
            cnt_col = proxy_rule.get("count_col")
            dur_col = proxy_rule.get("dur_col")
            if cnt_col in df.columns and dur_col in df.columns:
                cnt = pd.to_numeric(df[cnt_col], errors="coerce").fillna(0.0)
                dur = pd.to_numeric(df[dur_col], errors="coerce").replace(0.0, 0.001)
                rate = (cnt / dur).astype(np.float32)
                return rate
            return pd.Series(np.nan, index=idx, dtype=np.float32)

        elif rule_type == "count_duration_iat":
            cnt_col = proxy_rule.get("count_col")
            dur_col = proxy_rule.get("dur_col")
            if cnt_col in df.columns and dur_col in df.columns:
                cnt = pd.to_numeric(df[cnt_col], errors="coerce").replace(0.0, 1.0)
                dur = pd.to_numeric(df[dur_col], errors="coerce").fillna(0.0)
                iat = ((dur / cnt) * 1e6).astype(np.float32)
                return iat
            return pd.Series(np.nan, index=idx, dtype=np.float32)

        elif rule_type == "bytes_per_pkt":
            col = proxy_rule.get("bytes_col")
            if col and col in df.columns:
                b = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
                pkts = np.maximum(1.0, np.floor(b / 512))
                return (b / pkts).astype(np.float32)
            return pd.Series(np.nan, index=idx, dtype=np.float32)

        return pd.Series(np.nan, index=idx, dtype=np.float32)

    def align(self, df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        """
        Align source DataFrame to canonical 77-feature reference space.

        Args:
            df: Input DataFrame containing source dataset features.

        Returns:
            Tuple of (aligned_df, alignment_mask):
            - aligned_df: Contains 77 reference features in exact canonical order,
              plus the 5 standard metadata columns.
            - alignment_mask: Boolean DataFrame tracking which features were
              derived (True) vs imputed (False).
        """
        df_copy = df.copy()
        idx = df_copy.index
        mappings = self.mapping_config.get("mappings", {})

        aligned_data: dict[str, pd.Series] = {}
        mask_data: dict[str, pd.Series] = {}

        for feat in self.reference_columns:
            # Check for direct mapping or alias
            rule = None
            if feat in mappings:
                rule = mappings[feat]
            else:
                for alias in FEATURE_NAME_ALIASES.get(feat, []):
                    if alias in mappings:
                        rule = mappings[alias]
                        break

            if rule is not None:
                tier = rule.get("tier", "unmappable")

                if tier == "direct":
                    series = self._apply_direct(df_copy, rule["source_col"])
                    aligned_data[feat] = series
                    mask_data[feat] = ~series.isna()

                elif tier == "derived":
                    series = self._apply_derived(df_copy, rule["formula"])
                    aligned_data[feat] = series
                    mask_data[feat] = ~series.isna()

                elif tier == "proxy":
                    series = self._apply_proxy(df_copy, feat, rule["proxy_rule"])
                    aligned_data[feat] = series
                    mask_data[feat] = ~series.isna()

                else:
                    aligned_data[feat] = pd.Series(np.nan, index=idx, dtype=np.float32)
                    mask_data[feat] = pd.Series(False, index=idx, dtype=bool)

            elif feat == "Protocol" and "protocol_standard" in df_copy.columns:
                proto_map = {"TCP": 6.0, "UDP": 17.0, "ICMP": 1.0}
                series = df_copy["protocol_standard"].astype(str).map(lambda p: proto_map.get(p.upper(), 0.0)).astype(np.float32)
                aligned_data[feat] = series
                mask_data[feat] = pd.Series(True, index=idx, dtype=bool)
            else:
                aligned_data[feat] = pd.Series(np.nan, index=idx, dtype=np.float32)
                mask_data[feat] = pd.Series(False, index=idx, dtype=bool)

        aligned_df = pd.DataFrame(aligned_data, index=idx)
        mask_df = pd.DataFrame(mask_data, index=idx)

        # Apply imputation strategy on missing values
        if self.imputation_strategy == "zero":
            aligned_df = aligned_df.fillna(0.0)
        elif self.imputation_strategy == "median":
            for col in aligned_df.columns:
                med = self.reference_medians.get(col, 0.0)
                aligned_df[col] = aligned_df[col].fillna(med)

        # Non-destructive metadata passthrough
        for meta_col in STANDARD_METADATA_COLUMNS:
            if meta_col in df_copy.columns:
                aligned_df[meta_col] = df_copy[meta_col]

        # Preserve any additional timestamp / id identifiers
        for aux_col in ["Timestamp", "flow_timestamp", "flow_uid", "Flow_ID"]:
            if aux_col in df_copy.columns:
                aligned_df[aux_col] = df_copy[aux_col]

        return aligned_df, mask_df

    def get_coverage_ratio(self, mask_df: pd.DataFrame) -> float:
        """
        Calculate overall alignment coverage ratio across all flows.
        """
        if mask_df.empty or len(self.reference_columns) == 0:
            return 0.0
        # Only evaluate on reference feature columns
        feat_mask = mask_df[self.reference_columns]
        return float(feat_mask.mean().mean())
