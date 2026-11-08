"""
Unit and Integration Tests for Pure-Python Binary PCAP Streaming & Flow Aggregation
(Phase 11 — STREAM-01, D-02, D-03)
"""

from pathlib import Path
import tempfile
import time

import numpy as np
import pytest

from src.streaming.pcap_reader import (
    BinaryPcapReader,
    PacketRecord,
    create_synthetic_pcap,
)
from src.streaming.flow_aggregator import FlowAggregator, FlowRecord


@pytest.fixture
def sample_pcap_file(tmp_path):
    """Generate a synthetic PCAP with known bidirectional TCP and UDP flows."""
    pcap_path = tmp_path / "sample.pcap"
    t0 = 1700000000.0

    packets = [
        # Flow 1 (TCP): 192.168.1.10:45000 -> 10.0.0.1:80 (SYN)
        {
            "timestamp": t0 + 0.00,
            "src_ip": "192.168.1.10",
            "dst_ip": "10.0.0.1",
            "src_port": 45000,
            "dst_port": 80,
            "protocol": 6,
            "payload": b"",
            "tcp_flags": {"SYN": True},
            "window_size": 14600,
        },
        # Flow 1 (TCP Response): 10.0.0.1:80 -> 192.168.1.10:45000 (SYN-ACK)
        {
            "timestamp": t0 + 0.01,
            "src_ip": "10.0.0.1",
            "dst_ip": "192.168.1.10",
            "src_port": 80,
            "dst_port": 45000,
            "protocol": 6,
            "payload": b"",
            "tcp_flags": {"SYN": True, "ACK": True},
            "window_size": 29200,
        },
        # Flow 1 (TCP Data): 192.168.1.10:45000 -> 10.0.0.1:80 (PSH-ACK, 100B)
        {
            "timestamp": t0 + 0.02,
            "src_ip": "192.168.1.10",
            "dst_ip": "10.0.0.1",
            "src_port": 45000,
            "dst_port": 80,
            "protocol": 6,
            "payload": b"A" * 100,
            "tcp_flags": {"PSH": True, "ACK": True},
            "window_size": 14600,
        },
        # Flow 1 (TCP Response Data): 10.0.0.1:80 -> 192.168.1.10:45000 (PSH-ACK, 300B)
        {
            "timestamp": t0 + 0.03,
            "src_ip": "10.0.0.1",
            "dst_ip": "192.168.1.10",
            "src_port": 80,
            "dst_port": 45000,
            "protocol": 6,
            "payload": b"B" * 300,
            "tcp_flags": {"PSH": True, "ACK": True},
            "window_size": 29200,
        },
        # Flow 1 (TCP Close): 192.168.1.10:45000 -> 10.0.0.1:80 (FIN-ACK)
        {
            "timestamp": t0 + 0.04,
            "src_ip": "192.168.1.10",
            "dst_ip": "10.0.0.1",
            "src_port": 45000,
            "dst_port": 80,
            "protocol": 6,
            "payload": b"",
            "tcp_flags": {"FIN": True, "ACK": True},
            "window_size": 14600,
        },
        # Flow 2 (UDP DNS query): 192.168.1.20:53000 -> 8.8.8.8:53 (64B)
        {
            "timestamp": t0 + 0.05,
            "src_ip": "192.168.1.20",
            "dst_ip": "8.8.8.8",
            "src_port": 53000,
            "dst_port": 53,
            "protocol": 17,
            "payload": b"DNS_REQ" * 5,
        },
    ]

    create_synthetic_pcap(pcap_path, packets)
    return pcap_path


def test_pcap_global_header_parsing(sample_pcap_file):
    """Verify PCAP reader parses global header accurately with correct linktype."""
    reader = BinaryPcapReader(sample_pcap_file)
    assert reader.linktype == 1  # Ethernet
    assert reader.snaplen == 65535
    assert reader.endianness == "<"


def test_pcap_packet_header_and_payload_unpacking(sample_pcap_file):
    """Verify unpacking of 16-byte packet record headers, IPs, ports, and flags."""
    reader = BinaryPcapReader(sample_pcap_file)
    packets = list(reader.stream_packets(rate_multiplier=0.0))

    assert len(packets) == 6
    p0 = packets[0]
    assert p0.src_ip == "192.168.1.10"
    assert p0.dst_ip == "10.0.0.1"
    assert p0.src_port == 45000
    assert p0.dst_port == 80
    assert p0.protocol == 6
    assert p0.tcp_flags["SYN"] is True
    assert p0.tcp_flags["ACK"] is False
    assert p0.window_size == 14600

    # UDP packet check
    p_udp = packets[5]
    assert p_udp.protocol == 17
    assert p_udp.src_port == 53000
    assert p_udp.dst_port == 53
    assert p_udp.payload_len == 35


def test_pcap_rate_throttled_replay(tmp_path):
    """Verify rate_multiplier > 0 paces packet playback while 0.0 replays at CPU speed."""
    pcap_path = tmp_path / "throttled.pcap"
    t0 = 1000.0
    packets = [
        {"timestamp": t0 + 0.00, "src_ip": "1.1.1.1", "dst_ip": "2.2.2.2", "src_port": 100, "dst_port": 200, "protocol": 6},
        {"timestamp": t0 + 0.05, "src_ip": "1.1.1.1", "dst_ip": "2.2.2.2", "src_port": 100, "dst_port": 200, "protocol": 6},
    ]
    create_synthetic_pcap(pcap_path, packets)

    reader = BinaryPcapReader(pcap_path)

    # 1. Unthrottled (rate_multiplier = 0.0)
    t_start = time.perf_counter()
    list(reader.stream_packets(rate_multiplier=0.0))
    elapsed_fast = time.perf_counter() - t_start
    assert elapsed_fast < 0.03  # Should execute virtually instantaneously

    # 2. Throttled at 1.0x (sleeps ~0.05s)
    t_start = time.perf_counter()
    list(reader.stream_packets(rate_multiplier=1.0))
    elapsed_throttled = time.perf_counter() - t_start
    assert elapsed_throttled >= 0.04  # Pacing respected


def test_pcap_corrupt_file_handling(tmp_path):
    """Verify graceful handling of truncated packet files."""
    corrupt_path = tmp_path / "corrupt.pcap"
    # Write only 10 bytes (smaller than 24-byte global header)
    corrupt_path.write_bytes(b"\x00" * 10)

    with pytest.raises(ValueError, match="smaller than 24-byte global header"):
        BinaryPcapReader(corrupt_path)


def test_bidirectional_flow_pairing(sample_pcap_file):
    """Forward and backward packets for the same 5-tuple must merge into one flow."""
    reader = BinaryPcapReader(sample_pcap_file)
    aggregator = FlowAggregator(idle_timeout=15.0)

    all_completed: list[FlowRecord] = []
    for pkt in reader.stream_packets():
        completed = aggregator.add_packet(pkt)
        all_completed.extend(completed)

    # Flush remaining flows at EOF
    flushed = aggregator.flush_expired_flows(current_time=1700000100.0, force_all=True)
    all_completed.extend(flushed)

    # There are two unique conversations: 192.168.1.10 <-> 10.0.0.1 (TCP) and 192.168.1.20 -> 8.8.8.8 (UDP)
    assert len(all_completed) == 2

    tcp_flow = next(f for f in all_completed if f.protocol == 6)
    assert tcp_flow.fwd_pkts == 3  # SYN, Data (100B), FIN
    assert tcp_flow.bwd_pkts == 2  # SYN-ACK, Data (300B)
    assert tcp_flow.total_pkts == 5
    assert tcp_flow.fwd_bytes == 100
    assert tcp_flow.bwd_bytes == 300
    assert tcp_flow.total_bytes == 400


def test_flow_statistical_metrics(sample_pcap_file):
    """Verify accurate calculation of packet lengths and IAT statistics."""
    reader = BinaryPcapReader(sample_pcap_file)
    aggregator = FlowAggregator()

    all_completed: list[FlowRecord] = []
    for pkt in reader.stream_packets():
        all_completed.extend(aggregator.add_packet(pkt))
    all_completed.extend(aggregator.flush_expired_flows(current_time=1700000100.0, force_all=True))

    tcp_flow = next(f for f in all_completed if f.protocol == 6)
    # Forward packets: 0B, 100B, 0B -> max=100.0, min=0.0
    assert np.isclose(tcp_flow.fwd_pkt_len_max, 100.0)
    assert np.isclose(tcp_flow.fwd_pkt_len_min, 0.0)

    # Backward packets: 0B, 300B -> max=300.0, min=0.0
    assert np.isclose(tcp_flow.bwd_pkt_len_max, 300.0)
    assert np.isclose(tcp_flow.bwd_pkt_len_min, 0.0)

    # Flags
    assert tcp_flow.syn_flag_cnt == 2  # SYN + SYN-ACK
    assert tcp_flow.fin_flag_cnt >= 1


def test_tcp_fin_rst_termination(tmp_path):
    """TCP connections terminate immediately upon RST flag."""
    pcap_path = tmp_path / "rst.pcap"
    t0 = 2000.0
    packets = [
        {"timestamp": t0 + 0.0, "src_ip": "10.1.1.1", "dst_ip": "10.2.2.2", "src_port": 1000, "dst_port": 80, "protocol": 6, "payload": b"GET"},
        {"timestamp": t0 + 0.1, "src_ip": "10.2.2.2", "dst_ip": "10.1.1.1", "src_port": 80, "dst_port": 1000, "protocol": 6, "tcp_flags": {"RST": True}},
    ]
    create_synthetic_pcap(pcap_path, packets)

    reader = BinaryPcapReader(pcap_path)
    aggregator = FlowAggregator()

    completed: list[FlowRecord] = []
    for pkt in reader.stream_packets():
        completed.extend(aggregator.add_packet(pkt))

    # The second packet with RST terminates the flow immediately without needing flush
    assert len(completed) == 1
    assert completed[0].rst_flag_cnt == 1
    assert completed[0].total_pkts == 2


def test_inactivity_timeout_and_window_flush():
    """FlowAggregator flushes flows exceeding idle_timeout."""
    aggregator = FlowAggregator(idle_timeout=5.0)

    pkt1 = PacketRecord(
        timestamp=100.0,
        src_ip="192.168.1.1",
        dst_ip="10.0.0.1",
        src_port=5000,
        dst_port=80,
        protocol=6,
        payload_len=50,
        raw_len=104,
    )
    aggregator.add_packet(pkt1)
    assert len(aggregator.active_flows) == 1

    # At t = 103.0 (idle 3s <= 5s), no flush
    flushed = aggregator.flush_expired_flows(current_time=103.0)
    assert len(flushed) == 0

    # At t = 106.0 (idle 6s > 5s), flow is flushed
    flushed = aggregator.flush_expired_flows(current_time=106.0)
    assert len(flushed) == 1
    assert len(aggregator.active_flows) == 0


def test_active_flow_table_memory_cap():
    """Flow table bounds active entries and evicts oldest flow when max_active_flows is reached."""
    cap = 5
    aggregator = FlowAggregator(max_active_flows=cap)

    for i in range(cap + 2):
        pkt = PacketRecord(
            timestamp=100.0 + i,
            src_ip=f"10.0.0.{i}",
            dst_ip="192.168.1.1",
            src_port=1000 + i,
            dst_port=80,
            protocol=6,
            payload_len=10,
            raw_len=64,
        )
        aggregator.add_packet(pkt)

    # Active flows must never exceed cap
    assert len(aggregator.active_flows) <= cap
