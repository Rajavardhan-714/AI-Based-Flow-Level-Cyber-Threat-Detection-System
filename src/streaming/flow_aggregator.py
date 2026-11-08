"""
Bidirectional Flow State Tracker and Sliding-Window Flow Aggregator (Phase 11 — STREAM-01, D-02, D-03)

Tracks bidirectional TCP/UDP network flows from raw packet records, aggregates
directional packet lengths, byte volumes, inter-arrival times (IAT), and TCP flags.
Manages flow lifecycle with TCP FIN/RST termination, idle timeouts, sliding window
buffers, and hard table capacity limits.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
import logging
import math
from typing import Sequence

from src.streaming.pcap_reader import PacketRecord

logger = logging.getLogger(__name__)


def _compute_stats(values: Sequence[float]) -> tuple[float, float, float, float]:
    """Compute (min, max, mean, std) over numerical series."""
    if not values:
        return 0.0, 0.0, 0.0, 0.0
    v_min = float(min(values))
    v_max = float(max(values))
    v_mean = float(sum(values) / len(values))
    if len(values) > 1:
        variance = sum((x - v_mean) ** 2 for x in values) / (len(values) - 1)
        v_std = float(math.sqrt(max(0.0, variance)))
    else:
        v_std = 0.0
    return v_min, v_max, v_mean, v_std


@dataclass
class FlowRecord:
    """Aggregated bidirectional flow summary matching network flow feature schema."""

    # 5-tuple
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: int

    # Timing
    start_time: float
    end_time: float
    duration: float  # In seconds

    # Packet & byte counts
    fwd_pkts: int = 0
    bwd_pkts: int = 0
    total_pkts: int = 0
    fwd_bytes: int = 0
    bwd_bytes: int = 0
    total_bytes: int = 0

    # Packet length statistics
    fwd_pkt_len_min: float = 0.0
    fwd_pkt_len_max: float = 0.0
    fwd_pkt_len_mean: float = 0.0
    fwd_pkt_len_std: float = 0.0

    bwd_pkt_len_min: float = 0.0
    bwd_pkt_len_max: float = 0.0
    bwd_pkt_len_mean: float = 0.0
    bwd_pkt_len_std: float = 0.0

    pkt_len_min: float = 0.0
    pkt_len_max: float = 0.0
    pkt_len_mean: float = 0.0
    pkt_len_std: float = 0.0
    pkt_len_var: float = 0.0

    # Flow rates
    flow_bytes_per_sec: float = 0.0
    flow_pkts_per_sec: float = 0.0

    # Inter-arrival times (IAT)
    flow_iat_mean: float = 0.0
    flow_iat_std: float = 0.0
    flow_iat_max: float = 0.0
    flow_iat_min: float = 0.0

    fwd_iat_tot: float = 0.0
    fwd_iat_mean: float = 0.0
    fwd_iat_std: float = 0.0
    fwd_iat_max: float = 0.0
    fwd_iat_min: float = 0.0

    bwd_iat_tot: float = 0.0
    bwd_iat_mean: float = 0.0
    bwd_iat_std: float = 0.0
    bwd_iat_max: float = 0.0
    bwd_iat_min: float = 0.0

    # TCP Flags
    fin_flag_cnt: int = 0
    syn_flag_cnt: int = 0
    rst_flag_cnt: int = 0
    psh_flag_cnt: int = 0
    ack_flag_cnt: int = 0
    urg_flag_cnt: int = 0

    # Window sizes & Headers
    init_fwd_win_bytes: int = 0
    init_bwd_win_bytes: int = 0
    fwd_header_len: int = 0
    bwd_header_len: int = 0

    @property
    def flow_id(self) -> str:
        """Canonical 5-tuple identifier for this flow."""
        return f"{self.src_ip}:{self.src_port}->{self.dst_ip}:{self.dst_port}/{self.protocol}"



class FlowState:
    """Internal running accumulator for an active bidirectional network flow."""

    def __init__(self, first_packet: PacketRecord) -> None:
        # Canonical flow initiator
        self.src_ip = first_packet.src_ip
        self.dst_ip = first_packet.dst_ip
        self.src_port = first_packet.src_port
        self.dst_port = first_packet.dst_port
        self.protocol = first_packet.protocol

        self.start_time = first_packet.timestamp
        self.last_seen = first_packet.timestamp

        self.last_fwd_ts: float | None = None
        self.last_bwd_ts: float | None = None
        self.last_flow_ts = first_packet.timestamp

        self.fwd_pkts = 0
        self.bwd_pkts = 0
        self.fwd_bytes = 0
        self.bwd_bytes = 0

        self.fwd_pkt_lengths: list[float] = []
        self.bwd_pkt_lengths: list[float] = []
        self.all_pkt_lengths: list[float] = []

        self.flow_iats: list[float] = []
        self.fwd_iats: list[float] = []
        self.bwd_iats: list[float] = []

        self.fin_cnt = 0
        self.syn_cnt = 0
        self.rst_cnt = 0
        self.psh_cnt = 0
        self.ack_cnt = 0
        self.urg_cnt = 0

        self.init_fwd_win = 0
        self.init_bwd_win = 0
        self.fwd_header_len = 0
        self.bwd_header_len = 0

        self.is_finished = False

        # Ingest first packet
        self.add_packet(first_packet)

    def is_forward(self, packet: PacketRecord) -> bool:
        """True if packet travels in the initiator's direction."""
        return (packet.src_ip == self.src_ip and packet.src_port == self.src_port)

    def add_packet(self, packet: PacketRecord) -> None:
        """Incorporate new packet record into running flow statistics."""
        ts = packet.timestamp
        self.last_seen = max(self.last_seen, ts)
        pkt_len = float(packet.payload_len)
        self.all_pkt_lengths.append(pkt_len)

        # Flow-level IAT
        if self.fwd_pkts + self.bwd_pkts > 0:
            flow_iat = max(0.0, ts - self.last_flow_ts)
            self.flow_iats.append(flow_iat)
        self.last_flow_ts = ts

        # Direction-specific accounting
        if self.is_forward(packet):
            self.fwd_pkts += 1
            self.fwd_bytes += packet.payload_len
            self.fwd_pkt_lengths.append(pkt_len)
            self.fwd_header_len += 20 if packet.protocol == 6 else 8

            if self.init_fwd_win == 0 and packet.window_size > 0:
                self.init_fwd_win = packet.window_size

            if self.last_fwd_ts is not None:
                fwd_iat = max(0.0, ts - self.last_fwd_ts)
                self.fwd_iats.append(fwd_iat)
            self.last_fwd_ts = ts
        else:
            self.bwd_pkts += 1
            self.bwd_bytes += packet.payload_len
            self.bwd_pkt_lengths.append(pkt_len)
            self.bwd_header_len += 20 if packet.protocol == 6 else 8

            if self.init_bwd_win == 0 and packet.window_size > 0:
                self.init_bwd_win = packet.window_size

            if self.last_bwd_ts is not None:
                bwd_iat = max(0.0, ts - self.last_bwd_ts)
                self.bwd_iats.append(bwd_iat)
            self.last_bwd_ts = ts

        # Flags accounting
        if packet.tcp_flags.get("FIN"):
            self.fin_cnt += 1
        if packet.tcp_flags.get("SYN"):
            self.syn_cnt += 1
        if packet.tcp_flags.get("RST"):
            self.rst_cnt += 1
        if packet.tcp_flags.get("PSH"):
            self.psh_cnt += 1
        if packet.tcp_flags.get("ACK"):
            self.ack_cnt += 1
        if packet.tcp_flags.get("URG"):
            self.urg_cnt += 1

        # Check termination: RST or FIN flag terminates TCP flow
        if packet.protocol == 6:
            if packet.tcp_flags.get("RST"):
                self.is_finished = True
            elif packet.tcp_flags.get("FIN"):
                # If we've seen FIN from both sides or at least 2 packets with FIN
                if self.fin_cnt >= 2 or (self.fwd_pkts > 0 and self.bwd_pkts > 0 and self.fin_cnt >= 1):
                    self.is_finished = True

    def to_flow_record(self) -> FlowRecord:
        """Convert accumulated state into complete immutable FlowRecord."""
        duration = max(0.0, self.last_seen - self.start_time)
        tot_pkts = self.fwd_pkts + self.bwd_pkts
        tot_bytes = self.fwd_bytes + self.bwd_bytes

        # Packet length stats
        f_min, f_max, f_mean, f_std = _compute_stats(self.fwd_pkt_lengths)
        b_min, b_max, b_mean, b_std = _compute_stats(self.bwd_pkt_lengths)
        p_min, p_max, p_mean, p_std = _compute_stats(self.all_pkt_lengths)
        p_var = p_std ** 2

        # Rates (seconds)
        dur_div = max(duration, 0.000001)
        bytes_sec = tot_bytes / dur_div
        pkts_sec = tot_pkts / dur_div

        # IAT stats
        fl_iat_min, fl_iat_max, fl_iat_mean, fl_iat_std = _compute_stats(self.flow_iats)
        f_iat_min, f_iat_max, f_iat_mean, f_iat_std = _compute_stats(self.fwd_iats)
        b_iat_min, b_iat_max, b_iat_mean, b_iat_std = _compute_stats(self.bwd_iats)

        return FlowRecord(
            src_ip=self.src_ip,
            dst_ip=self.dst_ip,
            src_port=self.src_port,
            dst_port=self.dst_port,
            protocol=self.protocol,
            start_time=self.start_time,
            end_time=self.last_seen,
            duration=duration,
            fwd_pkts=self.fwd_pkts,
            bwd_pkts=self.bwd_pkts,
            total_pkts=tot_pkts,
            fwd_bytes=self.fwd_bytes,
            bwd_bytes=self.bwd_bytes,
            total_bytes=tot_bytes,
            fwd_pkt_len_min=f_min,
            fwd_pkt_len_max=f_max,
            fwd_pkt_len_mean=f_mean,
            fwd_pkt_len_std=f_std,
            bwd_pkt_len_min=b_min,
            bwd_pkt_len_max=b_max,
            bwd_pkt_len_mean=b_mean,
            bwd_pkt_len_std=b_std,
            pkt_len_min=p_min,
            pkt_len_max=p_max,
            pkt_len_mean=p_mean,
            pkt_len_std=p_std,
            pkt_len_var=p_var,
            flow_bytes_per_sec=bytes_sec,
            flow_pkts_per_sec=pkts_sec,
            flow_iat_mean=fl_iat_mean,
            flow_iat_std=fl_iat_std,
            flow_iat_max=fl_iat_max,
            flow_iat_min=fl_iat_min,
            fwd_iat_tot=float(sum(self.fwd_iats)),
            fwd_iat_mean=f_iat_mean,
            fwd_iat_std=f_iat_std,
            fwd_iat_max=f_iat_max,
            fwd_iat_min=f_iat_min,
            bwd_iat_tot=float(sum(self.bwd_iats)),
            bwd_iat_mean=b_iat_mean,
            bwd_iat_std=b_iat_std,
            bwd_iat_max=b_iat_max,
            bwd_iat_min=b_iat_min,
            fin_flag_cnt=self.fin_cnt,
            syn_flag_cnt=self.syn_cnt,
            rst_flag_cnt=self.rst_cnt,
            psh_flag_cnt=self.psh_cnt,
            ack_flag_cnt=self.ack_cnt,
            urg_flag_cnt=self.urg_cnt,
            init_fwd_win_bytes=self.init_fwd_win,
            init_bwd_win_bytes=self.init_bwd_win,
            fwd_header_len=self.fwd_header_len,
            bwd_header_len=self.bwd_header_len,
        )


class FlowAggregator:
    """
    Sliding/tumbling window flow aggregator with bidirectional tracking and memory caps.
    """

    def __init__(
        self,
        idle_timeout: float = 15.0,
        window_seconds: float = 5.0,
        max_active_flows: int = 50000,
    ) -> None:
        self.idle_timeout = float(idle_timeout)
        self.window_seconds = float(window_seconds)
        self.max_active_flows = int(max_active_flows)

        # OrderedDict stores active flows for LRU-style eviction
        self.active_flows: OrderedDict[tuple, FlowState] = OrderedDict()
        self.last_flush_time: float = 0.0

    def add_packet(self, packet: PacketRecord) -> list[FlowRecord]:
        """
        Process a new packet record.
        Returns a list of completed FlowRecords (e.g. from FIN/RST or capacity eviction).
        """
        completed: list[FlowRecord] = []
        key = packet.canonical_flow_key

        if key in self.active_flows:
            flow_state = self.active_flows[key]
            # Move to end for LRU recency
            self.active_flows.move_to_end(key)
            flow_state.add_packet(packet)
        else:
            # Enforce max capacity cap against state table exhaustion
            if len(self.active_flows) >= self.max_active_flows:
                # Evict oldest inactive flow (first item in OrderedDict)
                evicted_key, evicted_state = self.active_flows.popitem(last=False)
                completed.append(evicted_state.to_flow_record())
                logger.debug("Evicted oldest flow due to capacity cap: %s", evicted_key)

            flow_state = FlowState(packet)
            self.active_flows[key] = flow_state

        # Check if flow terminated (FIN/RST) or exceeded maximum window duration
        duration = flow_state.last_seen - flow_state.start_time
        if flow_state.is_finished or (self.window_seconds > 0 and duration >= self.window_seconds):
            completed.append(flow_state.to_flow_record())
            self.active_flows.pop(key, None)

        return completed

    def flush_expired_flows(self, current_time: float, force_all: bool = False) -> list[FlowRecord]:
        """
        Purge expired or idle flows exceeding idle_timeout, or flush all on stream EOF.
        """
        expired_records: list[FlowRecord] = []
        keys_to_remove: list[tuple] = []

        for key, flow_state in self.active_flows.items():
            if force_all or (current_time - flow_state.last_seen >= self.idle_timeout):
                expired_records.append(flow_state.to_flow_record())
                keys_to_remove.append(key)

        for key in keys_to_remove:
            self.active_flows.pop(key, None)

        return expired_records

    def flush_all(self) -> list[FlowRecord]:
        """Flush all remaining active flows unconditionally (e.g. at EOF)."""
        return self.flush_expired_flows(current_time=0.0, force_all=True)


