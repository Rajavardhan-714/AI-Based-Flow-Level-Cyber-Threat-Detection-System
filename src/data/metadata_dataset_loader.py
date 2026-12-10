"""
Metadata-Preserving Multi-Dataset Loader.

Loads network intrusion datasets that retain entity and temporal metadata
(`src_ip`, `dst_ip`, `src_port`, `dst_port`, `timestamp`, `is_attack`) and converts
them into standardized DataFrames and chronological `FlowEvent` sequences for
`temporal_entity_analyzer.py`.

Supported schemas:
- `unsw_nb15`: UNSW-NB15 raw CSVs (`srcip`, `sport`, `dstip`, `dsport`, `stime`, `label`)
- `cic_ids2017_traffic`: CIC-IDS2017 TrafficLabelling CSVs (`Source IP`, `Destination IP`, `Destination Port`, `Timestamp`, `Label`)
- `netflow_v2`: NetFlow v2 / TON_IoT CSVs (`IPV4_SRC_ADDR`, `IPV4_DST_ADDR`, `L4_DST_PORT`, `FLOW_START_MILLISECONDS`/`ts`, `Label`)
- `generic`: Canonical (`src_ip`, `dst_ip`, `dst_port`, `timestamp`, `is_attack`)
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
import pandas as pd

from src.models.temporal_entity_analyzer import (
    EntityWindowFeatures,
    FlowEvent,
    LeadTimeReport,
    analyze_lead_time,
    compute_windowed_sequence_features,
)


def _strip_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [str(c).strip() for c in out.columns]
    return out


def detect_metadata_schema(columns: Iterable[str]) -> str:
    """Infer dataset metadata schema from column names (case-sensitive after strip)."""
    cols = {str(c).strip() for c in columns}
    cols_lower = {c.lower() for c in cols}

    if {"srcip", "dstip", "stime"}.issubset(cols_lower):
        return "unsw_nb15"
    if {"Source IP", "Destination IP", "Timestamp"}.issubset(cols):
        return "cic_ids2017_traffic"
    if {"IPV4_SRC_ADDR", "IPV4_DST_ADDR"}.issubset(cols):
        return "netflow_v2"
    if {"src_ip", "dst_ip", "timestamp"}.issubset(cols_lower):
        return "generic"

    raise ValueError(
        "Unrecognized metadata dataset schema; expected UNSW-NB15, CIC-IDS2017 "
        "TrafficLabelling, NetFlow v2, or generic (src_ip, dst_ip, timestamp) columns."
    )


def _parse_port(value: object) -> int:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return 0
    text = str(value).strip()
    if not text or text == "-":
        return 0
    try:
        if text.lower().startswith("0x"):
            return int(text, 16)
        return int(float(text))
    except (ValueError, TypeError):
        return 0


def _parse_timestamp_value(value: object) -> float:
    if isinstance(value, (int, float, np.integer, np.floating)):
        num = float(value)
        if np.isnan(num):
            raise ValueError("NaN timestamp")
        return num / 1000.0 if num > 1e11 else num

    text = str(value).strip()
    # Numeric string
    try:
        num = float(text)
    except ValueError:
        pass
    else:
        if np.isnan(num):
            raise ValueError(f"NaN timestamp value {text!r}")
        return num / 1000.0 if num > 1e11 else num

    for fmt in (
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
    ):
        try:
            dt = datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            continue

    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _parse_is_attack(value: object) -> int:
    if isinstance(value, (bool, np.bool_)):
        return int(value)
    if isinstance(value, (int, float, np.integer, np.floating)):
        return 1 if float(value) > 0 else 0
    text = str(value).strip().lower()
    if text in {"", "0", "benign", "normal", "false", "no"}:
        return 0
    return 1


def load_metadata_dataframe(
    source: str | Path | pd.DataFrame,
    schema: str | None = None,
) -> pd.DataFrame:
    """
    Load a CSV/Parquet path or DataFrame containing entity & temporal metadata and
    append canonical `timestamp`, `src_ip`, `dst_ip`, `src_port`, `dst_port`,
    `is_attack`, and `label_raw` columns, sorted chronologically.
    """
    if isinstance(source, pd.DataFrame):
        df = _strip_columns(source)
    else:
        path = Path(source)
        if path.suffix.lower() == ".parquet":
            df = _strip_columns(pd.read_parquet(path))
        else:
            df = _strip_columns(pd.read_csv(path, low_memory=False))

    detected = schema or detect_metadata_schema(df.columns)
    col_map_lower = {c.lower(): c for c in df.columns}

    if detected == "unsw_nb15":
        ts_col = col_map_lower["stime"]
        src_col = col_map_lower["srcip"]
        dst_col = col_map_lower["dstip"]
        sport_col = col_map_lower.get("sport")
        dsport_col = col_map_lower.get("dsport")
        lbl_col = col_map_lower.get("label") or col_map_lower.get("attack_cat")
    elif detected == "cic_ids2017_traffic":
        ts_col = "Timestamp"
        src_col = "Source IP"
        dst_col = "Destination IP"
        sport_col = "Source Port" if "Source Port" in df.columns else None
        dsport_col = "Destination Port" if "Destination Port" in df.columns else None
        lbl_col = "Label" if "Label" in df.columns else None
    elif detected == "netflow_v2":
        ts_col = (
            "FLOW_START_MILLISECONDS"
            if "FLOW_START_MILLISECONDS" in df.columns
            else col_map_lower.get("ts") or col_map_lower["timestamp"]
        )
        src_col = "IPV4_SRC_ADDR"
        dst_col = "IPV4_DST_ADDR"
        sport_col = "L4_SRC_PORT" if "L4_SRC_PORT" in df.columns else None
        dsport_col = "L4_DST_PORT" if "L4_DST_PORT" in df.columns else None
        lbl_col = "Label" if "Label" in df.columns else col_map_lower.get("attack")
    elif detected == "generic":
        ts_col = col_map_lower["timestamp"]
        src_col = col_map_lower["src_ip"]
        dst_col = col_map_lower["dst_ip"]
        sport_col = col_map_lower.get("src_port")
        dsport_col = col_map_lower.get("dst_port")
        lbl_col = col_map_lower.get("is_attack") or col_map_lower.get("label")
    else:
        raise ValueError(f"Unsupported schema: {detected}")

    out = df.copy()
    out["timestamp"] = [_parse_timestamp_value(v) for v in out[ts_col]]
    out["src_ip"] = out[src_col].astype(str).str.strip()
    out["dst_ip"] = out[dst_col].astype(str).str.strip()
    out["src_port"] = [_parse_port(v) for v in out[sport_col]] if sport_col else 0
    out["dst_port"] = [_parse_port(v) for v in out[dsport_col]] if dsport_col else 0

    if lbl_col:
        out["label_raw"] = out[lbl_col].astype(str).str.strip()
        out["is_attack"] = [_parse_is_attack(v) for v in out[lbl_col]]
    else:
        out["label_raw"] = "unknown"
        out["is_attack"] = 0

    return out.sort_values("timestamp", kind="mergesort").reset_index(drop=True)


def dataframe_to_flow_events(
    df: pd.DataFrame,
    risk_scores: Sequence[float] | None = None,
) -> list[FlowEvent]:
    """
    Convert a standardized metadata DataFrame into chronological FlowEvents.
    If `risk_scores` is omitted, uses `fused_risk` column if present, else `is_attack`.
    """
    if risk_scores is not None:
        if len(risk_scores) != len(df):
            raise ValueError("risk_scores length must match DataFrame length")
        scores = [float(s) for s in risk_scores]
    elif "fused_risk" in df.columns:
        scores = [float(s) for s in df["fused_risk"]]
    else:
        scores = [float(a) for a in df["is_attack"]]

    events: list[FlowEvent] = []
    for row, score in zip(df.itertuples(index=False), scores):
        events.append(
            FlowEvent(
                timestamp=float(row.timestamp),
                src_ip=str(row.src_ip),
                dst_ip=str(row.dst_ip),
                dst_port=int(row.dst_port),
                risk_score=score,
                is_confirmed_attack=bool(row.is_attack),
            )
        )
    return sorted(events, key=lambda e: e.timestamp)


def analyze_metadata_dataset(
    source: str | Path | pd.DataFrame,
    schema: str | None = None,
    risk_scores: Sequence[float] | None = None,
    window_seconds: float = 300.0,
    early_warning_threshold: float = 0.45,
) -> tuple[pd.DataFrame, list[EntityWindowFeatures], dict[str, LeadTimeReport]]:
    """
    Load a metadata-bearing dataset, run rolling entity/window feature extraction,
    and compute per-entity early-warning lead-time reports.
    """
    df = load_metadata_dataframe(source, schema=schema)
    events = dataframe_to_flow_events(df, risk_scores=risk_scores)
    seq = compute_windowed_sequence_features(events, window_seconds=window_seconds)
    reports = analyze_lead_time(
        events, seq, early_warning_threshold=early_warning_threshold
    )
    return df, seq, reports
