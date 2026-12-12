"""Frame assembler: ArtDmx packets -> complete source frames.

Pure logic: no sockets, no time calls, no printing. Time always comes
in as `now`.
"""

from collections import deque
from dataclasses import dataclass, field

from common.format import Layout
from common.protocol import OP_DMX, ArtDmxPacket

PPS_WINDOW: float = 1.0

SEQ_UNIVERSE: str = "universe"  # one counter per universe (Art-Net spec)
SEQ_SHARED: str = "shared"      # one counter over all universes (TouchDesigner)
SEQ_MIXED: str = "mixed"        # several sources in different modes
SEQ_OFF: str = "off"            # sequence 0 only: loss cannot be counted


def _prune(arrivals: deque[float], now: float) -> None:
    """Drop arrival times that fell out of the last PPS_WINDOW seconds."""
    while arrivals and arrivals[0] <= now - PPS_WINDOW:
        arrivals.popleft()


def sequence_gap(prev: int, cur: int) -> int:
    """Lost packets between two Art-Net sequence numbers.

    Sequence space is 1..255 with 0 = disabled. Returns the number of
    skipped packets, 0 when nothing is lost (or a value is disabled),
    or -1 when the order is impossible (duplicate or backwards).
    """
    if prev == 0 or cur == 0:
        return 0
    d = (cur - prev) % 255
    if d == 1:
        return 0
    if 2 <= d <= 128:
        return d - 1
    return -1


@dataclass
class SourceTrack:
    """Mutable sequence-counting state of one sender (source IP)."""

    sequence: int = 0  # sequence of the newest packet from this source
    numbered: bool = False  # True once a packet with sequence != 0 came in
    universe_steps: int = 0  # packets whose own universe counter went +1
    shared_steps: int = 0  # packets whose source counter went +1
    universe_lost: int = 0  # gaps counted per universe
    shared_lost: int = 0  # gaps counted over the source counter

    def mode(self) -> str:
        """Counter mode of this source: the counter with more steps wins."""
        if not self.numbered:
            return SEQ_OFF
        if self.shared_steps > self.universe_steps:
            return SEQ_SHARED
        return SEQ_UNIVERSE

    def lost(self) -> int:
        """Lost packets counted by the counter this source really uses."""
        mode = self.mode()
        if mode == SEQ_SHARED:
            return self.shared_lost
        if mode == SEQ_UNIVERSE:
            return self.universe_lost
        return 0


@dataclass
class UniverseTrack:
    """Mutable receive state of one layout universe."""

    port_address: int
    data: bytes = b""  # DMX data of the newest packet
    sequence: int = 0  # sequence of the newest packet
    source: str = ""  # sender of the newest packet
    packets: int = 0
    lost: int = 0
    last_seen: float | None = None  # `now` of the newest packet
    arrivals: deque[float] = field(default_factory=deque)  # `now` of recent packets


@dataclass(frozen=True, slots=True)
class UniverseStatus:
    """Read-only view of one universe for the UI."""

    port_address: int
    packets: int
    lost: int | None  # None when the source's mode is not per-universe
    age: float | None  # now - last_seen, None if never received
    length: int  # len(data) of the newest packet
    pps: float = 0.0  # packets per second over the last second


class FrameAssembler:
    """Collects ArtDmx packets into complete source frames of a layout.

    A source frame is complete when every universe of the layout has
    been received at least once since the previous complete frame.
    """

    def __init__(self, layout: Layout) -> None:
        """Start tracking every universe of the layout."""
        self.layout: Layout = layout
        self.complete_count: int = 0
        self._slices = layout.universe_slices()
        self._ports = [slice_.port_address for slice_ in self._slices]
        self._tracks = {
            port: UniverseTrack(port_address=port) for port in self._ports
        }
        self._pending: set[int] = set(self._ports)
        self._stale: set[int] = set(self._ports)
        self._ignored: set[int] = set()
        self._latest: bytes | None = None
        self._sources: dict[str, SourceTrack] = {}

    def on_packet(self, packet: ArtDmxPacket, now: float, source: str = "") -> bool:
        """Feed one parsed packet; return True when it completes a frame.

        `source` is the sender IP. ArtNzs packets are ignored. ArtDmx
        packets whose port-address is outside the layout are recorded as
        ignored universes.
        """
        if packet.opcode != OP_DMX:
            return False
        if packet.port_address not in self._tracks:
            self._ignored.add(packet.port_address)
            return False
        track = self._tracks[packet.port_address]
        self._count_sequence(track, packet.sequence, source)
        track.sequence = packet.sequence
        track.source = source
        track.data = packet.data
        track.last_seen = now
        track.packets += 1
        track.arrivals.append(now)
        _prune(track.arrivals, now)
        self._pending.discard(packet.port_address)
        self._stale.discard(packet.port_address)
        if not self._pending:
            self._latest = self.build_frame()
            self.complete_count += 1
            self._pending = set(self._ports)
            return True
        return False

    def build_frame(self) -> bytes:
        """Concatenate the newest slice of every universe into one frame.

        A universe that was never received, or a packet that is too
        short, is padded with zero bytes. Length is layout.stride.
        """
        parts: list[bytes] = []
        for slice_ in self._slices:
            track = self._tracks[slice_.port_address]
            end = slice_.dmx_offset + slice_.byte_count
            chunk = track.data[slice_.dmx_offset:end]
            parts.append(chunk + bytes(slice_.byte_count - len(chunk)))
        return b"".join(parts)

    def _count_sequence(self, track: UniverseTrack, sequence: int, source: str) -> None:
        """Count steps and gaps of the shared (source) and universe counters."""
        src = self._sources.get(source)
        if src is None:
            src = SourceTrack()
            self._sources[source] = src
        elif src.sequence != 0 and sequence != 0:
            gap = sequence_gap(src.sequence, sequence)
            if gap == 0:
                src.shared_steps += 1
            elif gap > 0:
                src.shared_lost += gap
        if track.last_seen is not None and track.sequence != 0 and sequence != 0:
            gap = sequence_gap(track.sequence, sequence)
            if gap == 0:
                src.universe_steps += 1
            elif gap > 0:
                track.lost += gap
                src.universe_lost += gap
        src.sequence = sequence
        if sequence != 0:
            src.numbered = True

    def latest_complete(self) -> bytes | None:
        """Frame of the newest complete source frame, or None."""
        return self._latest

    def snapshot(self) -> tuple[bytes, int]:
        """Return (frame, number of stale universes); then all are stale.

        Does not change complete_count or the latest complete frame.
        """
        frame = self.build_frame()
        stale = len(self._stale)
        self._stale = set(self._ports)
        return frame, stale

    def lost_packets(self) -> int:
        """Total sequence gaps counted by the counter each source uses."""
        return sum(src.lost() for src in self._sources.values())

    def sequence_mode(self) -> str:
        """SEQ_UNIVERSE / SEQ_SHARED / SEQ_MIXED / SEQ_OFF over all sources."""
        modes = {src.mode() for src in self._sources.values()} - {SEQ_OFF}
        if not modes:
            return SEQ_OFF
        if len(modes) == 1:
            return next(iter(modes))
        return SEQ_MIXED

    def ignored_ports(self) -> tuple[int, ...]:
        """Sorted port-addresses outside the layout seen since the server start."""
        return tuple(sorted(self._ignored))

    def universe_status(self, now: float) -> list[UniverseStatus]:
        """Status of every layout universe in ascending port-address order."""
        status: list[UniverseStatus] = []
        for port in self._ports:
            track = self._tracks[port]
            age = None if track.last_seen is None else now - track.last_seen
            _prune(track.arrivals, now)
            pps = len(track.arrivals) / PPS_WINDOW
            src = self._sources.get(track.source)
            lost = track.lost if src is not None and src.mode() == SEQ_UNIVERSE else None
            status.append(UniverseStatus(port, track.packets, lost, age, len(track.data), pps))
        return status

    def reset_counters(self) -> None:
        """Reset counters for a new recording; keep data, sequences and modes."""
        self.complete_count = 0
        for track in self._tracks.values():
            track.packets = 0
            track.lost = 0
        for src in self._sources.values():
            src.universe_lost = 0
            src.shared_lost = 0
        self._pending = set(self._ports)
        self._stale = set(self._ports)
        self._latest = None
