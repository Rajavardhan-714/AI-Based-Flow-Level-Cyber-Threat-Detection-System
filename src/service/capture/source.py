"""
Fail-Closed Flow Source Classification (Phase 14 — CAP-02, D-01, D-02)

The server baseline is the ceiling: client declarations and automatic markers can
only downgrade a flow's source, never promote it. RFC 5737 TEST-NET endpoints and
known fixture flow-id prefixes are downgraded even when the client forgot a flag.
"""

from __future__ import annotations

import ipaddress
from typing import Iterable

SOURCE_RANK: dict[str, int] = {"live": 0, "replay": 1, "demo": 2}
RANK_SOURCE: dict[int, str] = {rank: name for name, rank in SOURCE_RANK.items()}

TEST_NET_V4: tuple[ipaddress.IPv4Network, ...] = tuple(
    ipaddress.ip_network(network)
    for network in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")
)

DEFAULT_DEMO_PREFIXES: tuple[str, ...] = (
    "flow-sample-",
    "sample-",
    "demo-",
    "replay-",
    "fixture-",
)


def _in_test_net(value: str | None) -> bool:
    """Return True only when value is an IPv4 address inside an RFC 5737 network."""
    if not isinstance(value, str) or not value:
        return False
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return any(address in network for network in TEST_NET_V4)


def classify_source(
    *,
    baseline: str,
    declared: Iterable[str | None],
    flow_id: str,
    src_ip: str,
    dst_ip: str,
    prefixes: tuple[str, ...] = DEFAULT_DEMO_PREFIXES,
) -> tuple[str, int, str]:
    """
    Classify a flow's source as the most restrictive marker that applies.

    Args:
        baseline: Server-configured baseline source (``live``, ``replay``, or ``demo``).
        declared: Client-supplied source declarations; unknown non-empty values
            fail closed to ``demo``.
        flow_id: Flow identifier, checked against the fixture prefixes.
        src_ip: Source address, checked against RFC 5737 TEST-NET ranges.
        dst_ip: Destination address, checked against RFC 5737 TEST-NET ranges.
        prefixes: Lower-cased fixture flow-id prefixes.

    Returns:
        ``(source, rank, reason)`` where the reason records the last marker
        applied in the fixed precedence order (baseline, client, TEST-NET,
        fixture flow-id).
    """
    rank = SOURCE_RANK.get(baseline, 0)
    reason = "server_baseline"

    for value in declared:
        normalized = (value or "").strip().lower()
        if not normalized:
            continue
        declared_rank = SOURCE_RANK.get(normalized)
        if declared_rank is None:
            declared_rank = 2
            marker_reason = f"invalid_declared:{normalized[:16]}"
        else:
            marker_reason = f"client:{normalized}"
        if declared_rank > rank:
            rank = declared_rank
            reason = marker_reason

    if any(_in_test_net(ip) for ip in (src_ip, dst_ip)):
        rank = 2
        reason = "auto:rfc5737"

    if (flow_id or "").lower().startswith(prefixes):
        rank = 2
        reason = "auto:fixture_flow_id"

    return RANK_SOURCE[rank], rank, reason
