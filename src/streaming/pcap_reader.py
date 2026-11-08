"""
Pure-Python Binary PCAP Replay Reader (Phase 11 — STREAM-01, D-02, D-03)

Implements a zero-dependency standard library binary PCAP parser and rate-controlled
streaming replay generator. Unpacks standard libpcap global and packet record headers
using Python struct and socket, with zero reliance on Npcap/libpcap drivers or Scapy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import io
import logging
from pathlib import Path
import socket
import struct
import time
from typing import Generator, Iterator

logger = logging.getLogger(__name__)

# Libpcap magic numbers
PCAP_MAGIC_SAME_ENDIAN_MICRO = 0xA1B2C3D4
PCAP_MAGIC_SWAPPED_ENDIAN_MICRO = 0xD4C3B2A1
PCAP_MAGIC_SAME_ENDIAN_NANO = 0xA1B23C4D
PCAP_MAGIC_SWAPPED_ENDIAN_NANO = 0x4D3CB2A1


@dataclass
class PacketRecord:
    """Parsed packet record containing 5-tuple, protocol metrics, and TCP flags."""

    timestamp: float
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: int
    payload_len: int
    raw_len: int
    tcp_flags: dict[str, bool] = field(default_factory=lambda: {
        "FIN": False,
        "SYN": False,
        "RST": False,
        "PSH": False,
        "ACK": False,
        "URG": False,
    })
    window_size: int = 0

    @property
    def flow_key(self) -> tuple[str, str, int, int, int]:
        """Directional 5-tuple key: (src_ip, dst_ip, src_port, dst_port, protocol)."""
        return (self.src_ip, self.dst_ip, self.src_port, self.dst_port, self.protocol)

    @property
    def canonical_flow_key(self) -> tuple[tuple[str, int], tuple[str, int], int]:
        """Bidirectional canonical key: (min(endpoint), max(endpoint), protocol)."""
        ep1 = (self.src_ip, self.src_port)
        ep2 = (self.dst_ip, self.dst_port)
        return (min(ep1, ep2), max(ep1, ep2), self.protocol)


class BinaryPcapReader:
    """
    Zero-dependency pure-Python binary PCAP parser and streaming replay generator.
    """

    def __init__(self, filepath: str | Path, rate_multiplier: float = 0.0) -> None:
        self.filepath = Path(filepath)
        if not self.filepath.exists():
            raise FileNotFoundError(f"PCAP file not found: {self.filepath}")

        self.rate_multiplier = float(rate_multiplier)
        self.endianness: str = "<"  # Little-endian default
        self.is_nanosecond: bool = False
        self.snaplen: int = 65535
        self.linktype: int = 1  # 1 = LINKTYPE_ETHERNET

        self._read_global_header()

    def _read_global_header(self) -> None:
        """Parse 24-byte libpcap global file header and determine endianness."""
        with open(self.filepath, "rb") as f:
            header_bytes = f.read(24)
            if len(header_bytes) < 24:
                raise ValueError(f"Corrupt PCAP: File size {len(header_bytes)} bytes is smaller than 24-byte global header.")

            # Test magic number
            magic = struct.unpack("<I", header_bytes[0:4])[0]
            if magic in (PCAP_MAGIC_SAME_ENDIAN_MICRO, PCAP_MAGIC_SAME_ENDIAN_NANO):
                self.endianness = "<"
                self.is_nanosecond = (magic == PCAP_MAGIC_SAME_ENDIAN_NANO)
            elif magic in (PCAP_MAGIC_SWAPPED_ENDIAN_MICRO, PCAP_MAGIC_SWAPPED_ENDIAN_NANO):
                self.endianness = ">"
                self.is_nanosecond = (magic == PCAP_MAGIC_SWAPPED_ENDIAN_NANO)
            else:
                # Try big-endian magic detection
                magic_be = struct.unpack(">I", header_bytes[0:4])[0]
                if magic_be in (PCAP_MAGIC_SAME_ENDIAN_MICRO, PCAP_MAGIC_SAME_ENDIAN_NANO):
                    self.endianness = ">"
                    self.is_nanosecond = (magic_be == PCAP_MAGIC_SAME_ENDIAN_NANO)
                elif magic_be in (PCAP_MAGIC_SWAPPED_ENDIAN_MICRO, PCAP_MAGIC_SWAPPED_ENDIAN_NANO):
                    self.endianness = "<"
                    self.is_nanosecond = (magic_be == PCAP_MAGIC_SWAPPED_ENDIAN_NANO)
                else:
                    raise ValueError(f"Unknown PCAP magic number: 0x{magic:08x} / 0x{magic_be:08x}")

            fmt = f"{self.endianness}IHHiIII"
            _, ver_major, ver_minor, thiszone, sigfigs, snaplen, linktype = struct.unpack(fmt, header_bytes)

            self.snaplen = snaplen
            self.linktype = linktype

            logger.debug(
                "Parsed PCAP header: endianness=%s, version=%d.%d, snaplen=%d, linktype=%d",
                self.endianness,
                ver_major,
                ver_minor,
                snaplen,
                linktype,
            )

    def _parse_packet(self, raw_packet: bytes, ts: float) -> PacketRecord | None:
        """
        Unpack raw frame into PacketRecord.
        Supports Ethernet II frames encapsulating IPv4 with TCP or UDP transport.
        """
        if len(raw_packet) < 14:
            return None

        # 1. Ethernet Header (14 bytes)
        eth_type = struct.unpack("!H", raw_packet[12:14])[0]
        ip_offset = 14

        # Handle 802.1Q VLAN tagging (EtherType 0x8100)
        if eth_type == 0x8100:
            if len(raw_packet) < 18:
                return None
            eth_type = struct.unpack("!H", raw_packet[16:18])[0]
            ip_offset = 18

        # Filter non-IPv4 frames (EtherType 0x0800)
        if eth_type != 0x0800:
            return None

        # 2. IPv4 Header
        ip_data = raw_packet[ip_offset:]
        if len(ip_data) < 20:
            return None

        ver_ihl = ip_data[0]
        version = ver_ihl >> 4
        ihl = (ver_ihl & 0x0F) * 4

        if version != 4 or len(ip_data) < ihl:
            return None

        total_len = struct.unpack("!H", ip_data[2:4])[0]
        protocol = ip_data[9]
        src_ip = socket.inet_ntoa(ip_data[12:16])
        dst_ip = socket.inet_ntoa(ip_data[16:20])

        transport_data = ip_data[ihl:]
        src_port = 0
        dst_port = 0
        payload_len = max(0, total_len - ihl)
        window_size = 0
        tcp_flags = {
            "FIN": False,
            "SYN": False,
            "RST": False,
            "PSH": False,
            "ACK": False,
            "URG": False,
        }

        # 3. Transport Layer (TCP = 6, UDP = 17)
        if protocol == 6 and len(transport_data) >= 20:
            src_port, dst_port = struct.unpack("!HH", transport_data[0:4])
            data_offset = (transport_data[12] >> 4) * 4
            flags_byte = transport_data[13]
            window_size = struct.unpack("!H", transport_data[14:16])[0]

            tcp_flags = {
                "FIN": bool(flags_byte & 0x01),
                "SYN": bool(flags_byte & 0x02),
                "RST": bool(flags_byte & 0x04),
                "PSH": bool(flags_byte & 0x08),
                "ACK": bool(flags_byte & 0x10),
                "URG": bool(flags_byte & 0x20),
            }
            payload_len = max(0, total_len - ihl - data_offset)

        elif protocol == 17 and len(transport_data) >= 8:
            src_port, dst_port, udp_len = struct.unpack("!HHH", transport_data[0:6])
            payload_len = max(0, udp_len - 8)

        return PacketRecord(
            timestamp=ts,
            src_ip=src_ip,
            dst_ip=dst_ip,
            src_port=src_port,
            dst_port=dst_port,
            protocol=protocol,
            payload_len=payload_len,
            raw_len=len(raw_packet),
            tcp_flags=tcp_flags,
            window_size=window_size,
        )

    def stream_packets(
        self,
        rate_multiplier: float = 0.0,
        loop: bool = False,
        max_packets: int | None = None,
    ) -> Generator[PacketRecord, None, None]:
        """
        Stream packet records sequentially from PCAP file.

        Args:
            rate_multiplier: Playback rate multiplier. 0.0 means unthrottled maximum CPU speed.
                             1.0 = real-time, 2.0 = 2x speed, 0.5 = half speed.
            loop: Whether to loop continuously from the beginning upon EOF.
            max_packets: Maximum number of packets to yield before stopping.

        Yields:
            PacketRecord instances.
        """
        pkt_hdr_fmt = f"{self.endianness}IIII"
        pkt_count = 0
        prev_pkt_ts: float | None = None

        while True:
            with open(self.filepath, "rb") as f:
                f.seek(24)  # Skip 24-byte global header

                while True:
                    if max_packets is not None and pkt_count >= max_packets:
                        return

                    hdr_bytes = f.read(16)
                    if len(hdr_bytes) < 16:
                        break  # Clean EOF or end of capture

                    ts_sec, ts_usec, incl_len, _ = struct.unpack(pkt_hdr_fmt, hdr_bytes)

                    # Timestamp computation
                    if self.is_nanosecond:
                        pkt_ts = ts_sec + (ts_usec / 1_000_000_000.0)
                    else:
                        pkt_ts = ts_sec + (ts_usec / 1_000_000.0)

                    packet_bytes = f.read(incl_len)
                    if len(packet_bytes) < incl_len:
                        logger.warning("Truncated packet at end of PCAP file: read %d of %d bytes", len(packet_bytes), incl_len)
                        break

                    # Rate throttling
                    if rate_multiplier > 0.0 and prev_pkt_ts is not None:
                        delta_ts = pkt_ts - prev_pkt_ts
                        if delta_ts > 0:
                            sleep_duration = delta_ts / rate_multiplier
                            # Cap sleep at 1.0 second to prevent indefinite stalls on long idle gaps
                            if sleep_duration > 0.0001:
                                time.sleep(min(sleep_duration, 1.0))

                    prev_pkt_ts = pkt_ts

                    record = self._parse_packet(packet_bytes, pkt_ts)
                    if record is not None:
                        pkt_count += 1
                        yield record

            if not loop:
                break

    def read_packets(
        self,
        rate_multiplier: float | None = None,
        loop: bool = False,
        max_packets: int | None = None,
    ) -> Generator[PacketRecord, None, None]:
        """Convenience alias for stream_packets."""
        mult = self.rate_multiplier if rate_multiplier is None else float(rate_multiplier)
        return self.stream_packets(rate_multiplier=mult, loop=loop, max_packets=max_packets)



def create_synthetic_pcap(
    filepath: str | Path,
    packets: list[dict] | None = None,
    num_packets: int = 100,
    num_flows: int = 10,
) -> Path:
    """
    Utility helper to build valid binary PCAP files for deterministic testing.

    Args:
        filepath: Target destination file path.
        packets: Optional list of packet definitions. If None, auto-generates
                 num_packets across num_flows bidirectional TCP connections.
        num_packets: Number of packets to generate if packets is None.
        num_flows: Number of distinct flows to generate if packets is None.

    Returns:
        Path to generated PCAP file.
    """
    out_p = Path(filepath)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    if packets is None:
        t0 = 1700000000.0
        packets = []
        for i in range(num_packets):
            flow_idx = i % max(1, num_flows)
            src_ip = f"192.168.1.{10 + flow_idx}"
            dst_ip = "10.0.0.1"
            src_port = 40000 + flow_idx
            dst_port = 80 if flow_idx % 2 == 0 else 443
            is_bwd = (i // max(1, num_flows)) % 2 == 1
            if is_bwd:
                src_ip, dst_ip = dst_ip, src_ip
                src_port, dst_port = dst_port, src_port
            packets.append(
                {
                    "timestamp": t0 + (i * 0.001),
                    "src_ip": src_ip,
                    "dst_ip": dst_ip,
                    "src_port": src_port,
                    "dst_port": dst_port,
                    "protocol": 6,
                    "payload": b"GET /index.html HTTP/1.1\r\n" if not is_bwd else b"HTTP/1.1 200 OK\r\n",
                    "tcp_flags": {"ACK": True, "PSH": True},
                    "window_size": 29200,
                }
            )

    with open(out_p, "wb") as f:
        # Write 24-byte global header (Little-endian, microsecond, Ethernet)
        # magic=0xa1b2c3d4, v_maj=2, v_min=4, zone=0, sig=0, snap=65535, link=1
        f.write(struct.pack("<IHHiIII", PCAP_MAGIC_SAME_ENDIAN_MICRO, 2, 4, 0, 0, 65535, 1))

        for pkt in packets:
            ts = float(pkt.get("timestamp", time.time()))
            ts_sec = int(ts)
            ts_usec = int((ts - ts_sec) * 1_000_000)

            src_ip_bytes = socket.inet_aton(pkt.get("src_ip", "192.168.1.10"))
            dst_ip_bytes = socket.inet_aton(pkt.get("dst_ip", "10.0.0.1"))
            src_port = int(pkt.get("src_port", 12345))
            dst_port = int(pkt.get("dst_port", 80))
            proto = int(pkt.get("protocol", 6))

            raw_payload = pkt.get("payload", b"")
            if isinstance(raw_payload, str):
                raw_payload = raw_payload.encode("utf-8")

            # 1. Transport Header
            if proto == 6:  # TCP
                flags_dict = pkt.get("tcp_flags") or {}
                flags_byte = (
                    (1 if flags_dict.get("FIN") else 0)
                    | (2 if flags_dict.get("SYN") else 0)
                    | (4 if flags_dict.get("RST") else 0)
                    | (8 if flags_dict.get("PSH") else 0)
                    | (16 if flags_dict.get("ACK") else 0)
                    | (32 if flags_dict.get("URG") else 0)
                )
                win_size = int(pkt.get("window_size", 8192))
                # seq=1, ack_seq=0, data_offset=5 (20 bytes), flags, win, checksum=0, urg=0
                transport_hdr = struct.pack("!HHIIBBHHH", src_port, dst_port, 1, 0, (5 << 4), flags_byte, win_size, 0, 0)
            elif proto == 17:  # UDP
                udp_len = 8 + len(raw_payload)
                transport_hdr = struct.pack("!HHHH", src_port, dst_port, udp_len, 0)
            else:
                transport_hdr = b""

            # 2. IPv4 Header (20 bytes)
            ip_tot_len = 20 + len(transport_hdr) + len(raw_payload)
            # ver_ihl = 0x45 (ver 4, ihl 5 = 20 bytes), tos=0, id=1, frag=0, ttl=64, proto, chk=0
            ip_hdr = struct.pack(
                "!BBHHHBBH4s4s",
                0x45, 0, ip_tot_len, 1, 0, 64, proto, 0, src_ip_bytes, dst_ip_bytes
            )

            # 3. Ethernet Header (14 bytes)
            # dst_mac (6B), src_mac (6B), eth_type=0x0800 (IPv4)
            eth_hdr = struct.pack("!6s6sH", b"\x00\x11\x22\x33\x44\x55", b"\x66\x77\x88\x99\xaa\xbb", 0x0800)

            full_frame = eth_hdr + ip_hdr + transport_hdr + raw_payload
            incl_len = len(full_frame)
            orig_len = incl_len

            # 16-byte Packet Record Header
            f.write(struct.pack("<IIII", ts_sec, ts_usec, incl_len, orig_len))
            f.write(full_frame)

    return out_p

