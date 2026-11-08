"""
Streaming Log Ingestion Parsers for Zeek and Suricata (Phase 11 — STREAM-02, D-02, D-05)

Parses streaming network flow logs from Zeek (conn.log in both TSV with #fields header
and newline-delimited JSON) and Suricata (eve.json NDJSON flow events) into standardized
RawFlowEvent objects ready for canonical feature normalization.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from typing import Generator, Iterable

logger = logging.getLogger(__name__)

PROTO_NAME_TO_INT: dict[str, int] = {
    "tcp": 6,
    "udp": 17,
    "icmp": 1,
    "gre": 47,
    "ipv6": 41,
    "esp": 50,
    "ah": 51,
}


@dataclass
class RawFlowEvent:
    """Standardized intermediate flow event representation parsed from telemetry logs."""

    timestamp: float
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: int
    duration: float
    fwd_pkts: int = 0
    bwd_pkts: int = 0
    fwd_bytes: int = 0
    bwd_bytes: int = 0
    conn_state: str = "UNKNOWN"
    tcp_flags: dict[str, int] = field(default_factory=lambda: {
        "SYN": 0,
        "FIN": 0,
        "RST": 0,
        "PSH": 0,
        "ACK": 0,
        "URG": 0,
    })
    source_format: str = "generic"

    @property
    def total_pkts(self) -> int:
        return self.fwd_pkts + self.bwd_pkts

    @property
    def total_bytes(self) -> int:
        return self.fwd_bytes + self.bwd_bytes

    @property
    def flow_id(self) -> str:
        """Canonical 5-tuple identifier for this flow."""
        return f"{self.src_ip}:{self.src_port}->{self.dst_ip}:{self.dst_port}/{self.protocol}"



class ZeekConnLogParser:
    """
    Parser for Zeek (formerly Bro) conn.log telemetry in both TSV and JSON formats.
    """

    def __init__(self) -> None:
        self.fields: list[str] | None = None
        self.separator: str = "\t"

    def _parse_tsv_line(self, line: str) -> RawFlowEvent | None:
        """Parse a tab-delimited Zeek conn.log line using cached #fields definition."""
        if line.startswith("#"):
            if line.startswith("#separator"):
                parts = line.split(maxsplit=1)
                if len(parts) > 1:
                    sep_part = parts[1].strip()
                    if sep_part.startswith("\\x"):
                        try:
                            self.separator = chr(int(sep_part[2:], 16))
                        except Exception:
                            self.separator = "\t"
                    else:
                        self.separator = sep_part
                else:
                    self.separator = "\t"
            elif line.startswith("#fields"):
                self.fields = line.strip().split(self.separator)[1:]
            return None

        if not self.fields:
            # Fallback default Zeek conn.log fields if header was omitted
            self.fields = [
                "ts", "uid", "id.orig_h", "id.orig_p", "id.resp_h", "id.resp_p",
                "proto", "service", "duration", "orig_bytes", "resp_bytes",
                "conn_state", "local_orig", "local_resp", "missed_bytes",
                "history", "orig_pkts", "orig_ip_bytes", "resp_pkts", "resp_ip_bytes",
            ]

        parts = line.strip().split(self.separator)
        if len(parts) != len(self.fields):
            # Line width mismatch, skip malformed line
            logger.debug("Zeek TSV line field count mismatch: expected %d, got %d", len(self.fields), len(parts))
            return None

        row = dict(zip(self.fields, parts))

        def _get_float(key: str, default: float = 0.0) -> float:
            val = row.get(key, "-")
            if val == "-" or val == "":
                return default
            try:
                return float(val)
            except ValueError:
                return default

        def _get_int(key: str, default: int = 0) -> int:
            val = row.get(key, "-")
            if val == "-" or val == "":
                return default
            try:
                return int(float(val))
            except ValueError:
                return default

        ts = _get_float("ts", 0.0)
        src_ip = row.get("id.orig_h", "0.0.0.0")
        dst_ip = row.get("id.resp_h", "0.0.0.0")
        src_port = _get_int("id.orig_p", 0)
        dst_port = _get_int("id.resp_p", 0)

        proto_str = row.get("proto", "tcp").lower()
        proto_int = PROTO_NAME_TO_INT.get(proto_str, 6)

        duration = _get_float("duration", 0.0)
        orig_bytes = _get_int("orig_bytes", 0)
        resp_bytes = _get_int("resp_bytes", 0)
        orig_pkts = _get_int("orig_pkts", 1 if orig_bytes > 0 else 0)
        resp_pkts = _get_int("resp_pkts", 1 if resp_bytes > 0 else 0)
        conn_state = row.get("conn_state", "SF")

        # Parse TCP flags from Zeek history string (e.g. "ShADdFfR")
        history = row.get("history", "")
        tcp_flags = {
            "SYN": 1 if ("S" in history or "s" in history) else 0,
            "FIN": 1 if ("F" in history or "f" in history) else 0,
            "RST": 1 if ("R" in history or "r" in history) else 0,
            "PSH": 1 if ("P" in history or "p" in history or "D" in history or "d" in history) else 0,
            "ACK": 1 if ("A" in history or "a" in history) else 0,
            "URG": 0,
        }

        return RawFlowEvent(
            timestamp=ts,
            src_ip=src_ip,
            dst_ip=dst_ip,
            src_port=src_port,
            dst_port=dst_port,
            protocol=proto_int,
            duration=duration,
            fwd_pkts=orig_pkts,
            bwd_pkts=resp_pkts,
            fwd_bytes=orig_bytes,
            bwd_bytes=resp_bytes,
            conn_state=conn_state,
            tcp_flags=tcp_flags,
            source_format="zeek_tsv",
        )

    def _parse_json_line(self, line: str) -> RawFlowEvent | None:
        """Parse a JSON formatted Zeek log line."""
        try:
            data = json.loads(line)
        except Exception:
            return None

        ts = float(data.get("ts", 0.0))
        src_ip = str(data.get("id.orig_h", data.get("src_ip", "0.0.0.0")))
        dst_ip = str(data.get("id.resp_h", data.get("dst_ip", "0.0.0.0")))
        src_port = int(data.get("id.orig_p", data.get("src_port", 0)))
        dst_port = int(data.get("id.resp_p", data.get("dst_port", 0)))

        proto_str = str(data.get("proto", "tcp")).lower()
        proto_int = PROTO_NAME_TO_INT.get(proto_str, 6)

        duration = float(data.get("duration", 0.0) or 0.0)
        orig_bytes = int(data.get("orig_bytes", 0) or 0)
        resp_bytes = int(data.get("resp_bytes", 0) or 0)
        orig_pkts = int(data.get("orig_pkts", 1 if orig_bytes > 0 else 0) or 0)
        resp_pkts = int(data.get("resp_pkts", 1 if resp_bytes > 0 else 0) or 0)
        conn_state = str(data.get("conn_state", "SF"))

        history = str(data.get("history", ""))
        tcp_flags = {
            "SYN": 1 if ("S" in history or "s" in history) else 0,
            "FIN": 1 if ("F" in history or "f" in history) else 0,
            "RST": 1 if ("R" in history or "r" in history) else 0,
            "PSH": 1 if ("P" in history or "p" in history or "D" in history or "d" in history) else 0,
            "ACK": 1 if ("A" in history or "a" in history) else 0,
            "URG": 0,
        }

        return RawFlowEvent(
            timestamp=ts,
            src_ip=src_ip,
            dst_ip=dst_ip,
            src_port=src_port,
            dst_port=dst_port,
            protocol=proto_int,
            duration=duration,
            fwd_pkts=orig_pkts,
            bwd_pkts=resp_pkts,
            fwd_bytes=orig_bytes,
            bwd_bytes=resp_bytes,
            conn_state=conn_state,
            tcp_flags=tcp_flags,
            source_format="zeek_json",
        )

    def parse_stream(self, stream: Iterable[str]) -> Generator[RawFlowEvent, None, None]:
        """
        Stream parser automatically detecting TSV vs JSON lines.
        """
        for raw_line in stream:
            line = raw_line.strip()
            if not line:
                continue

            if line.startswith("{"):
                event = self._parse_json_line(line)
            else:
                event = self._parse_tsv_line(line)

            if event is not None:
                yield event


class SuricataEveLogParser:
    """
    Parser for Suricata eve.json newline-delimited JSON flow events.
    """

    def parse_stream(self, stream: Iterable[str]) -> Generator[RawFlowEvent, None, None]:
        """
        Parses eve.json records, extracting 'flow' and 'netflow' event types.
        """
        for raw_line in stream:
            line = raw_line.strip()
            if not line or not line.startswith("{"):
                continue

            try:
                data = json.loads(line)
            except Exception:
                continue

            event_type = data.get("event_type")
            if event_type not in ("flow", "netflow"):
                continue

            # Extract timestamp
            ts_str = data.get("timestamp", "")
            ts = 0.0
            if ts_str:
                try:
                    import datetime
                    # Parse ISO timestamp e.g. 2026-11-08T12:00:00.123456+0000
                    clean_ts = ts_str.replace("Z", "+00:00")
                    dt = datetime.datetime.fromisoformat(clean_ts)
                    ts = dt.timestamp()
                except Exception:
                    ts = 0.0

            src_ip = str(data.get("src_ip", "0.0.0.0"))
            dst_ip = str(data.get("dest_ip", "0.0.0.0"))
            src_port = int(data.get("src_port", 0) or 0)
            dst_port = int(data.get("dest_port", 0) or 0)

            proto_str = str(data.get("proto", "TCP")).lower()
            proto_int = PROTO_NAME_TO_INT.get(proto_str, 6)

            flow_info = data.get("flow", {})
            duration = float(flow_info.get("age", 0.0) or 0.0)
            fwd_pkts = int(flow_info.get("pkts_toserver", 0) or 0)
            bwd_pkts = int(flow_info.get("pkts_toclient", 0) or 0)
            fwd_bytes = int(flow_info.get("bytes_toserver", 0) or 0)
            bwd_bytes = int(flow_info.get("bytes_toclient", 0) or 0)
            conn_state = str(flow_info.get("state", "established"))

            tcp_info = data.get("tcp", {})
            tcp_flags = {
                "SYN": 1 if tcp_info.get("syn") else 0,
                "FIN": 1 if tcp_info.get("fin") else 0,
                "RST": 1 if tcp_info.get("rst") else 0,
                "PSH": 1 if tcp_info.get("psh") else 0,
                "ACK": 1 if tcp_info.get("ack") else 0,
                "URG": 1 if tcp_info.get("urg") else 0,
            }

            yield RawFlowEvent(
                timestamp=ts,
                src_ip=src_ip,
                dst_ip=dst_ip,
                src_port=src_port,
                dst_port=dst_port,
                protocol=proto_int,
                duration=duration,
                fwd_pkts=fwd_pkts,
                bwd_pkts=bwd_pkts,
                fwd_bytes=fwd_bytes,
                bwd_bytes=bwd_bytes,
                conn_state=conn_state,
                tcp_flags=tcp_flags,
                source_format="suricata_eve",
            )


def create_log_parser(log_format: str) -> ZeekConnLogParser | SuricataEveLogParser:
    """Factory creating appropriate log parser by format name."""
    fmt = log_format.lower().strip()
    if fmt in ("zeek", "zeek_tsv", "zeek_json", "conn.log"):
        return ZeekConnLogParser()
    elif fmt in ("suricata", "suricata_eve", "eve", "eve.json"):
        return SuricataEveLogParser()
    else:
        raise ValueError(f"Unsupported log format: '{log_format}'. Supported: 'zeek', 'suricata'.")

