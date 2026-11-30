"""Unit tests for common.protocol (copied from artnet_sniffer T01)."""

import unittest

from common.protocol import (
    ARTNET_ID,
    ArtDmxPacket,
    ArtNetPacket,
    ArtNetParseError,
    build_artdmx,
    get_chip,
    parse_packet,
)


def dmx_raw(
    opcode: int = 0x5000,
    protver: int = 14,
    sequence: int = 1,
    physical: int = 0,
    sub_uni: int = 0,
    net: int = 0,
    length: int = 2,
    data: bytes = b"\x01\x02",
    trailing: bytes = b"",
    raw_len: int | None = None,
) -> bytes:
    """Build a raw ArtDmx-style datagram for parse tests."""
    raw = (
        ARTNET_ID
        + opcode.to_bytes(2, "little")
        + protver.to_bytes(2, "big")
        + bytes([sequence, physical, sub_uni, net])
        + length.to_bytes(2, "big")
        + data
        + trailing
    )
    if raw_len is not None:
        raw = raw[:raw_len]
    return raw


class RoundTripTests(unittest.TestCase):
    """Test 1: build -> parse round trip."""

    def test_round_trip_port_addresses_and_lengths(self) -> None:
        for port_address in (0, 1, 255, 256, 32767):
            for length in (1, 416, 512):
                data = bytes((i * 7 + 3) % 256 for i in range(length))
                packet = parse_packet(build_artdmx(port_address, data, sequence=9))
                self.assertIsInstance(packet, ArtDmxPacket)
                self.assertEqual(packet.port_address, port_address)
                self.assertEqual(packet.sequence, 9)
                self.assertEqual(packet.length, length)
                self.assertEqual(packet.data, data)


class BuildBytesTests(unittest.TestCase):
    """Test 2: exact byte layout of build_artdmx."""

    def test_build_artdmx_exact_bytes(self) -> None:
        raw = build_artdmx(0, b"\x01\x02", sequence=5)
        self.assertEqual(
            raw,
            b"Art-Net\x00"
            + b"\x00\x50"
            + b"\x00\x0e"
            + b"\x05\x00"
            + b"\x00\x00"
            + b"\x00\x02"
            + b"\x01\x02",
        )


class UniverseLabelTests(unittest.TestCase):
    """Test 3: universe_label formatting."""

    def test_universe_label(self) -> None:
        for port_address, label in (
            (0, "0.0.0"),
            (0x0123, "1.2.3"),
            (32767, "127.15.15"),
        ):
            packet = parse_packet(build_artdmx(port_address, b"\x00"))
            self.assertEqual(packet.universe_label, label)


class ValidationErrorTests(unittest.TestCase):
    """Test 4: every validation error with its exact message."""

    def test_too_short(self) -> None:
        with self.assertRaises(ArtNetParseError) as ctx:
            parse_packet(ARTNET_ID[:9])
        self.assertEqual(str(ctx.exception), "too short")

    def test_bad_id(self) -> None:
        with self.assertRaises(ArtNetParseError) as ctx:
            parse_packet(b"XXXXXXXX" + b"\x00\x50")
        self.assertEqual(str(ctx.exception), "bad id")

    def test_truncated_header(self) -> None:
        with self.assertRaises(ArtNetParseError) as ctx:
            parse_packet(dmx_raw(raw_len=17))
        self.assertEqual(str(ctx.exception), "truncated header")

    def test_old_protocol_version(self) -> None:
        with self.assertRaises(ArtNetParseError) as ctx:
            parse_packet(dmx_raw(protver=13))
        self.assertEqual(str(ctx.exception), "old protocol version")

    def test_bad_length_zero(self) -> None:
        with self.assertRaises(ArtNetParseError) as ctx:
            parse_packet(dmx_raw(length=0, data=b""))
        self.assertEqual(str(ctx.exception), "bad length")

    def test_bad_length_too_big(self) -> None:
        with self.assertRaises(ArtNetParseError) as ctx:
            parse_packet(dmx_raw(length=513, data=b"\x00" * 513))
        self.assertEqual(str(ctx.exception), "bad length")

    def test_truncated_data(self) -> None:
        with self.assertRaises(ArtNetParseError) as ctx:
            parse_packet(dmx_raw(length=512, data=b"\x00" * 100))
        self.assertEqual(str(ctx.exception), "truncated data")


class TrailingBytesTests(unittest.TestCase):
    """Test 5: extra bytes after 18 + Length are ignored."""

    def test_trailing_bytes_ignored(self) -> None:
        packet = parse_packet(build_artdmx(256, b"\x01\x02") + b"\xAA\xBB\xCC")
        self.assertEqual(packet.length, 2)
        self.assertEqual(len(packet.data), 2)
        self.assertEqual(packet.data, b"\x01\x02")


class ArtNzsTests(unittest.TestCase):
    """Test 6: ArtNzs parses with name "ArtNzs"."""

    def test_artnzs_name(self) -> None:
        raw = build_artdmx(0, b"\x00\xFF")
        raw = raw[:8] + (0x5100).to_bytes(2, "little") + raw[10:]
        packet = parse_packet(raw)
        self.assertEqual(packet.opcode, 0x5100)
        self.assertEqual(packet.name, "ArtNzs")


class NonDmxPacketsTests(unittest.TestCase):
    """Test 7: ArtPoll / ArtSync / unknown opcodes."""

    def test_artpoll(self) -> None:
        packet = parse_packet(ARTNET_ID + (0x2000).to_bytes(2, "little"))
        self.assertIsInstance(packet, ArtNetPacket)
        self.assertEqual(packet.name, "ArtPoll")

    def test_artsync(self) -> None:
        packet = parse_packet(ARTNET_ID + (0x5200).to_bytes(2, "little"))
        self.assertIsInstance(packet, ArtNetPacket)
        self.assertEqual(packet.name, "ArtSync")

    def test_unknown_opcode(self) -> None:
        packet = parse_packet(ARTNET_ID + (0x9999).to_bytes(2, "little"))
        self.assertIsInstance(packet, ArtNetPacket)
        self.assertEqual(packet.name, "Unknown")


class NetMaskingTests(unittest.TestCase):
    """Test 8: Net byte high bit is masked to 0x7F."""

    def test_net_high_bit_masked(self) -> None:
        raw = build_artdmx(0x7F00, b"\x01")
        raw = raw[:15] + b"\xFF" + raw[16:]  # corrupt Net byte (offset 15)
        packet = parse_packet(raw)
        self.assertEqual(packet.net, 0x7F)
        self.assertEqual(packet.port_address, 0x7F00)


class GetChipTests(unittest.TestCase):
    """Test 9: get_chip returns (R, G, B, W) or None."""

    def test_chips_present(self) -> None:
        data = bytes(range(8))
        self.assertEqual(get_chip(data, 0), (0, 1, 2, 3))
        self.assertEqual(get_chip(data, 1), (4, 5, 6, 7))

    def test_chip_beyond_data_is_none(self) -> None:
        self.assertIsNone(get_chip(bytes(range(8)), 2))
        self.assertIsNone(get_chip(bytes(range(6)), 1))


class BuildValidationTests(unittest.TestCase):
    """Test 10: build_artdmx input validation."""

    def test_port_address_too_big(self) -> None:
        with self.assertRaises(ValueError):
            build_artdmx(32768, b"\x00")

    def test_empty_data(self) -> None:
        with self.assertRaises(ValueError):
            build_artdmx(0, b"")

    def test_data_too_long(self) -> None:
        with self.assertRaises(ValueError):
            build_artdmx(0, b"\x00" * 513)

    def test_sequence_too_big(self) -> None:
        with self.assertRaises(ValueError):
            build_artdmx(0, b"\x00", sequence=256)


if __name__ == "__main__":
    unittest.main()
