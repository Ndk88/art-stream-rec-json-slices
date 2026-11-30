"""Per-universe Art-Net statistics (T02).

Implements docs/ARCHITECTURE.md section 4.2.
Pure logic only: no sockets, no printing, no time calls.
Every time value comes in as ``now: float``.
"""

import collections
from dataclasses import dataclass, field

from artnet.protocol import ArtDmxPacket, ArtNetPacket


def sequence_gap(prev: int, cur: int) -> int:
    """Return the number of lost packets between two sequence numbers.

    Sequence space is 1..255 with 255 wrapping to 1; 0 means disabled.
    Returns 0 for in-order (or disabled), a positive count for lost
    packets, or -1 for a duplicate or out-of-order packet.
    """
    if prev == 0 or cur == 0:
        return 0
    d = (cur - prev) % 255
    if d == 1:
        return 0
    if 2 <= d <= 128:
        return d - 1
    return -1


def _prune(arrivals: "collections.deque[float]", now: float, pps_window: float) -> None:
    """Drop timestamps outside ``(now - pps_window, now]`` from the left."""
    limit = now - pps_window
    while arrivals and arrivals[0] <= limit:
        arrivals.popleft()


@dataclass
class UniverseState:
    """Mutable per-universe state, keyed by port_address."""

    port_address: int
    label: str
    source_ip: str
    last_packet: ArtDmxPacket
    packets_total: int = 0
    lost_total: int = 0
    reordered_total: int = 0
    last_seen: float = 0.0
    arrivals: "collections.deque[float]" = field(default_factory=collections.deque)


class Stats:
    """Collects packet counters and per-universe sequence/pp statistics."""

    def __init__(self, pps_window: float = 1.0, stale_after: float = 3.0) -> None:
        """Create empty stats with the given pps window and stale timeout."""
        self.pps_window: float = pps_window
        self.stale_after: float = stale_after
        self.total_packets: int = 0
        self.invalid_packets: int = 0
        self.opcode_counts: dict[str, int] = {}
        self.started_at: float | None = None
        self._universes: dict[int, UniverseState] = {}

    def on_packet(self, packet: ArtDmxPacket | ArtNetPacket, source_ip: str, now: float) -> None:
        """Record one valid packet at time ``now`` from ``source_ip``."""
        if self.started_at is None:
            self.started_at = now
        self.total_packets += 1
        self.opcode_counts[packet.name] = self.opcode_counts.get(packet.name, 0) + 1
        if not isinstance(packet, ArtDmxPacket):
            return
        state = self._universes.get(packet.port_address)
        if state is None:
            state = UniverseState(
                port_address=packet.port_address,
                label=packet.universe_label,
                source_ip=source_ip,
                last_packet=packet,
                packets_total=1,
                last_seen=now,
            )
            self._universes[packet.port_address] = state
        else:
            state.packets_total += 1
            gap = sequence_gap(state.last_packet.sequence, packet.sequence)
            if gap > 0:
                state.lost_total += gap
            elif gap < 0:
                state.reordered_total += 1
            state.source_ip = source_ip
        state.last_packet = packet
        state.last_seen = now
        state.arrivals.append(now)
        _prune(state.arrivals, now, self.pps_window)

    def on_invalid(self, now: float) -> None:
        """Record one unparseable datagram at time ``now``."""
        if self.started_at is None:
            self.started_at = now
        self.invalid_packets += 1

    def universes(self) -> list[UniverseState]:
        """Return all universe states sorted by port_address."""
        return sorted(self._universes.values(), key=lambda s: s.port_address)

    def universe_pps(self, port_address: int, now: float) -> float:
        """Return packets/second over the window ending at ``now``.

        Unknown port_address returns 0.0. Old timestamps are dropped.
        """
        state = self._universes.get(port_address)
        if state is None:
            return 0.0
        _prune(state.arrivals, now, self.pps_window)
        return len(state.arrivals) / self.pps_window

    def is_stale(self, port_address: int, now: float) -> bool:
        """Return True if the universe is unknown or quiet for over stale_after seconds."""
        state = self._universes.get(port_address)
        if state is None:
            return True
        return now - state.last_seen > self.stale_after