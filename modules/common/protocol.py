"""Art-Net protocol: constants, packet dataclasses, parse and build.

Copied unchanged from artnet_sniffer (see modules/common/docs/ARCHITECTURE.md 2).
Pure logic only: no sockets, no printing.
"""

import struct
from dataclasses import dataclass

# --- constants -----------------------------------------------------------

ARTNET_ID: bytes = b"Art-Net\x00"
ARTNET_PORT: int = 6454
PROTOCOL_VERSION: int = 14

OP_POLL: int = 0x2000
OP_POLL_REPLY: int = 0x2100
OP_DMX: int = 0x5000
OP_NZS: int = 0x5100
OP_SYNC: int = 0x5200

OPCODE_NAMES: dict[int, str] = {
    OP_POLL: "ArtPoll",
    OP_POLL_REPLY: "ArtPollReply",
    OP_DMX: "ArtDmx",
    OP_NZS: "ArtNzs",
    OP_SYNC: "ArtSync",
}

MAX_DMX_LENGTH: int = 512
CHANNELS_PER_CHIP: int = 4  # R, G, B, W

_HEADER_SIZE: int = 18  # 8 ID + 2 OpCode + 8 ArtDmx header fields


class ArtNetParseError(ValueError):
    """Raised when an incoming Art-Net datagram cannot be parsed."""


@dataclass(frozen=True, slots=True)
class ArtNetPacket:
    """Any non-DMX Art-Net packet (counted only)."""

    opcode: int
    name: str  # from OPCODE_NAMES, or "Unknown"


@dataclass(frozen=True, slots=True)
class ArtDmxPacket:
    """ArtDmx or ArtNzs packet (fully parsed)."""

    opcode: int
    protocol_version: int
    sequence: int
    physical: int  # StartCode for ArtNzs
    sub_uni: int
    net: int  # already masked with 0x7F
    length: int
    data: bytes

    @property
    def port_address(self) -> int:
        """Port-Address (0..32767) derived from Net and SubUni."""
        return ((self.net & 0x7F) << 8) | self.sub_uni

    @property
    def universe_label(self) -> str:
        """Human-readable universe label in "N.S.U" form."""
        return f"{self.net & 0x7F}.{self.sub_uni >> 4}.{self.sub_uni & 0x0F}"

    @property
    def name(self) -> str:
        """Packet name: "ArtDmx" or "ArtNzs"."""
        return "ArtDmx" if self.opcode == OP_DMX else "ArtNzs"


def parse_packet(raw: bytes) -> ArtDmxPacket | ArtNetPacket:
    """Parse one Art-Net datagram.

    Returns an ArtDmxPacket for ArtDmx/ArtNzs opcodes and an ArtNetPacket
    for anything else. Raises ArtNetParseError on malformed input
    (see ARCHITECTURE.md 3.3 for the validation rules and messages).
    """
    if len(raw) < 10:
        raise ArtNetParseError("too short")
    if raw[:8] != ARTNET_ID:
        raise ArtNetParseError("bad id")
    (opcode,) = struct.unpack_from("<H", raw, 8)
    if opcode not in (OP_DMX, OP_NZS):
        return ArtNetPacket(opcode=opcode, name=OPCODE_NAMES.get(opcode, "Unknown"))
    if len(raw) < _HEADER_SIZE:
        raise ArtNetParseError("truncated header")
    protver, sequence, physical, sub_uni, net, length = struct.unpack_from(
        ">HBBBBH", raw, 10
    )
    if protver < PROTOCOL_VERSION:
        raise ArtNetParseError("old protocol version")
    if length == 0 or length > MAX_DMX_LENGTH:
        raise ArtNetParseError("bad length")
    if len(raw) < _HEADER_SIZE + length:
        raise ArtNetParseError("truncated data")
    return ArtDmxPacket(
        opcode=opcode,
        protocol_version=protver,
        sequence=sequence,
        physical=physical,
        sub_uni=sub_uni,
        net=net & 0x7F,
        length=length,
        data=raw[_HEADER_SIZE : _HEADER_SIZE + length],
    )


def build_artdmx(
    port_address: int, data: bytes, sequence: int = 0, physical: int = 0
) -> bytes:
    """Build a complete ArtDmx datagram.

    Raises ValueError if port_address is not in 0..32767, len(data) is not
    in 1..512, or sequence is not in 0..255. Always writes ProtVer = 14.
    """
    if not 0 <= port_address <= 0x7FFF:
        raise ValueError("port_address out of range 0..32767")
    if not 1 <= len(data) <= MAX_DMX_LENGTH:
        raise ValueError("data length out of range 1..512")
    if not 0 <= sequence <= 255:
        raise ValueError("sequence out of range 0..255")
    net = (port_address >> 8) & 0x7F
    sub_uni = port_address & 0xFF
    header = struct.pack(
        ">HBBBBH", PROTOCOL_VERSION, sequence, physical, sub_uni, net, len(data)
    )
    return ARTNET_ID + struct.pack("<H", OP_DMX) + header + data


def get_chip(data: bytes, index: int) -> tuple[int, int, int, int] | None:
    """Return chip index (0-based) as an (R, G, B, W) tuple.

    Chip i uses data[i*4 : i*4+4]. Returns None if data has fewer than
    (index+1)*4 bytes.
    """
    if len(data) < (index + 1) * CHANNELS_PER_CHIP:
        return None
    return tuple(data[index * CHANNELS_PER_CHIP : (index + 1) * CHANNELS_PER_CHIP])
