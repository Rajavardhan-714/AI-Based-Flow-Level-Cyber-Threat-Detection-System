"""
Temporal & Entity-Level Behavioral Analysis for Streaming / Captured Flows.

Addresses Limitation 1 from README.md ("No temporal or entity features") for
all flows carrying timestamps and network entities (PCAP, Zeek, Suricata, and
SQLite-captured traffic):
1. Per-entity (src_ip) rolling UEBA baseline tracking (`EntityBaselineTracker`)
2. Time-windowed sequence feature extraction (`compute_windowed_sequence_features`)
3. Early-warning / lead-time analysis (`analyze_lead_time`)
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class FlowEvent:
    timestamp: float
    src_ip: str
    dst_ip: str
    dst_port: int
    risk_score: float
    bytes_total: float = 0.0
    is_confirmed_attack: bool = False


@dataclass(frozen=True)
class EntityWindowFeatures:
    src_ip: str
    timestamp: float
    flow_count_in_window: int
    unique_dst_ips: int
    unique_dst_ports: int
    mean_risk_in_window: float
    max_risk_in_window: float
    risk_trend_slope: float
    entity_risk_zscore: float


@dataclass(frozen=True)
class LeadTimeReport:
    src_ip: str
    first_early_warning_ts: float | None
    peak_or_attack_ts: float | None
    lead_time_seconds: float | None
    detected_early: bool


class EntityBaselineTracker:
    """
    Maintains a per-source-IP sliding window of recent flows to compute
    entity-level baselines, fan-out metrics, and rolling risk deviations.
    """

    def __init__(self, window_seconds: float = 300.0) -> None:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.window_seconds = float(window_seconds)
        self._history: dict[str, deque[FlowEvent]] = defaultdict(deque)

    def _evict_expired(self, src_ip: str, current_ts: float) -> deque[FlowEvent]:
        q = self._history[src_ip]
        cutoff = current_ts - self.window_seconds
        while q and q[0].timestamp < cutoff:
            q.popleft()
        return q

    def update(self, event: FlowEvent) -> EntityWindowFeatures:
        q = self._evict_expired(event.src_ip, event.timestamp)

        # Baseline z-score computed against prior window observations
        if len(q) >= 2:
            prior_risks = np.array([e.risk_score for e in q], dtype=np.float64)
            mean_r = float(prior_risks.mean())
            std_r = float(prior_risks.std())
            zscore = (event.risk_score - mean_r) / max(std_r, 1e-3)
        else:
            zscore = 0.0

        q.append(event)

        risks = np.array([e.risk_score for e in q], dtype=np.float64)
        times = np.array([e.timestamp - q[0].timestamp for e in q], dtype=np.float64)
        if len(q) >= 2 and float(np.ptp(times)) > 0.0:
            slope = float(np.polyfit(times, risks, 1)[0])
        else:
            slope = 0.0

        return EntityWindowFeatures(
            src_ip=event.src_ip,
            timestamp=event.timestamp,
            flow_count_in_window=len(q),
            unique_dst_ips=len({e.dst_ip for e in q}),
            unique_dst_ports=len({e.dst_port for e in q}),
            mean_risk_in_window=float(risks.mean()),
            max_risk_in_window=float(risks.max()),
            risk_trend_slope=slope,
            entity_risk_zscore=float(zscore),
        )


def compute_windowed_sequence_features(
    events: Sequence[FlowEvent],
    window_seconds: float = 300.0,
) -> list[EntityWindowFeatures]:
    """
    Process a chronologically ordered sequence of FlowEvents and return
    per-event rolling entity/window features.
    """
    ordered = sorted(events, key=lambda e: e.timestamp)
    tracker = EntityBaselineTracker(window_seconds=window_seconds)
    return [tracker.update(ev) for ev in ordered]


def analyze_lead_time(
    events: Sequence[FlowEvent],
    window_features: Sequence[EntityWindowFeatures],
    early_warning_threshold: float = 0.45,
) -> dict[str, LeadTimeReport]:
    """
    Measure early-warning lead time per entity: seconds between the first
    early-warning signal (mean_risk_in_window >= threshold or zscore >= 2.0)
    and the first confirmed attack event for that entity.
    """
    ordered = sorted(events, key=lambda e: e.timestamp)
    first_warning: dict[str, float] = {}
    first_attack: dict[str, float] = {}

    for ev, wf in zip(ordered, window_features):
        if ev.src_ip not in first_warning:
            if wf.mean_risk_in_window >= early_warning_threshold or wf.entity_risk_zscore >= 2.0:
                first_warning[ev.src_ip] = ev.timestamp
        if ev.is_confirmed_attack and ev.src_ip not in first_attack:
            first_attack[ev.src_ip] = ev.timestamp

    reports: dict[str, LeadTimeReport] = {}
    all_ips = sorted(set(first_warning) | set(first_attack))
    for ip in all_ips:
        warn_ts = first_warning.get(ip)
        atk_ts = first_attack.get(ip)
        if warn_ts is not None and atk_ts is not None:
            lead = max(0.0, atk_ts - warn_ts)
            early = warn_ts < atk_ts
        else:
            lead = None
            early = False
        reports[ip] = LeadTimeReport(
            src_ip=ip,
            first_early_warning_ts=warn_ts,
            peak_or_attack_ts=atk_ts,
            lead_time_seconds=lead,
            detected_early=early,
        )
    return reports


def _parse_event_ts(flow_timestamp: float, captured_at: str) -> float:
    if flow_timestamp and float(flow_timestamp) > 0.0:
        return float(flow_timestamp)
    dt = datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def load_flow_events_from_capture_db(
    db_path: str | Path,
    live_only: bool = True,
) -> list[FlowEvent]:
    """
    Load captured flows from the SQLite capture store (`flows` LEFT JOIN `labels`)
    as chronological FlowEvents for entity baseline and lead-time analysis.
    """
    query = """
        SELECT
            f.src_ip,
            f.dst_ip,
            f.dst_port,
            f.flow_timestamp,
            f.captured_at,
            f.fused_risk,
            f.is_threat,
            l.label_binary
        FROM flows f
        LEFT JOIN labels l ON f.flow_id = l.flow_id
    """
    if live_only:
        query += " WHERE f.is_training_eligible = 1"

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(query).fetchall()
    finally:
        conn.close()

    events: list[FlowEvent] = []
    for row in rows:
        ts = _parse_event_ts(row["flow_timestamp"], row["captured_at"])
        # Only operator-confirmed labels count as ground truth. `is_threat` is the
        # model's own fused-risk verdict, which is the same signal the early-warning
        # rule reads; treating it as confirmation collapses measured lead time to 0.
        confirmed = row["label_binary"] is not None and bool(row["label_binary"])
        events.append(
            FlowEvent(
                timestamp=ts,
                src_ip=str(row["src_ip"]),
                dst_ip=str(row["dst_ip"]),
                dst_port=int(row["dst_port"]),
                risk_score=float(row["fused_risk"]),
                is_confirmed_attack=confirmed,
            )
        )
    return sorted(events, key=lambda e: e.timestamp)


def analyze_captured_entities(
    db_path: str | Path,
    window_seconds: float = 300.0,
    early_warning_threshold: float = 0.45,
    live_only: bool = True,
) -> tuple[list[EntityWindowFeatures], dict[str, LeadTimeReport]]:
    """
    End-to-end helper: load captured SQLite flows, compute rolling entity
    UEBA/window features, and return per-entity lead-time reports.
    """
    events = load_flow_events_from_capture_db(db_path, live_only=live_only)
    seq = compute_windowed_sequence_features(events, window_seconds=window_seconds)
    reports = analyze_lead_time(
        events, seq, early_warning_threshold=early_warning_threshold
    )
    return seq, reports
