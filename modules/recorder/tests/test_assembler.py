"""Tests for recorder.core.assembler (R01)."""

import unittest

from common.format import make_layout
from common.protocol import OP_NZS, ArtDmxPacket, build_artdmx, parse_packet
from recorder.core.assembler import FrameAssembler, UniverseStatus, sequence_gap


def pkt(port: int, data: bytes, seq: int = 0) -> ArtDmxPacket:
    """Build and parse an ArtDmx packet for the given port and data."""
    return parse_packet(build_artdmx(port, data, seq))


class TestSequenceGap(unittest.TestCase):
    def test_sequence_gap(self):
        rows = [
            (10, 11, 0),
            (255, 1, 0),
            (10, 13, 2),
            (254, 2, 2),
            (10, 10, -1),
            (13, 10, -1),
            (0, 50, 0),
            (50, 0, 0),
        ]
        for prev, cur, expected in rows:
            with self.subTest(prev=prev, cur=cur):
                self.assertEqual(sequence_gap(prev, cur), expected)


class TestAssembler(unittest.TestCase):
    def make(self) -> FrameAssembler:
        """Main fixture: 3 universes at ports 5, 6, 7; offset 2; stride 20."""
        return FrameAssembler(make_layout(5, 5, 3, 2))

    def test_new_assembler(self):
        asm = self.make()
        self.assertEqual(asm.build_frame(), bytes(20))
        self.assertIsNone(asm.latest_complete())
        self.assertEqual(asm.complete_count, 0)

    def test_completion(self):
        asm = self.make()
        u5 = bytes([9, 9]) + bytes(range(1, 9))
        u6 = bytes([9, 9]) + bytes(range(11, 19))
        u7 = bytes([9, 9]) + bytes(range(21, 25)) + bytes([77] * 4)
        self.assertFalse(asm.on_packet(pkt(5, u5), 1.0))
        self.assertFalse(asm.on_packet(pkt(6, u6), 1.1))
        self.assertFalse(asm.on_packet(pkt(5, u5), 1.2))
        self.assertTrue(asm.on_packet(pkt(7, u7), 1.3))
        expected = bytes(range(1, 9)) + bytes(range(11, 19)) + bytes(range(21, 25))
        self.assertEqual(asm.latest_complete(), expected)
        self.assertEqual(asm.complete_count, 1)
        self.assertFalse(asm.on_packet(pkt(7, u7), 1.4))
        self.assertEqual(asm.complete_count, 1)

    def test_short_data(self):
        asm = self.make()
        asm.on_packet(pkt(5, bytes([0, 0, 1, 2, 3])), 1.0)
        self.assertEqual(asm.build_frame(), bytes([1, 2, 3]) + bytes(17))

    def test_ignored_packets(self):
        asm = self.make()
        self.assertFalse(asm.on_packet(pkt(4, b"\x01" * 8), 0.5))
        self.assertFalse(asm.on_packet(pkt(8, b"\x02" * 8), 0.6))
        raw = bytearray(build_artdmx(5, b"\x03" * 8))
        raw[8:10] = OP_NZS.to_bytes(2, "little")
        self.assertFalse(asm.on_packet(parse_packet(bytes(raw)), 0.7))
        self.assertEqual(asm.build_frame(), bytes(20))
        self.assertEqual([item.packets for item in asm.universe_status(1.0)], [0, 0, 0])
        self.assertEqual(asm.ignored_ports(), (4, 8))

    def test_ignored_ports_sorted_unique_and_kept(self):
        asm = self.make()
        self.assertEqual(asm.ignored_ports(), ())
        for port in (300, 2, 300, 9):
            asm.on_packet(pkt(port, b"\x00" * 8), 1.0)
        asm.on_packet(pkt(5, b"\x00" * 8), 2.0)
        self.assertEqual(asm.ignored_ports(), (2, 9, 300))
        asm.reset_counters()
        self.assertEqual(asm.ignored_ports(), (2, 9, 300))

    def test_loss(self):
        asm = self.make()
        for seq in (1, 2, 5):
            asm.on_packet(pkt(5, b"\x10" * 8, seq), 1.0)
        for seq in (254, 255, 1):
            asm.on_packet(pkt(6, b"\x20" * 8, seq), 2.0)
        for seq in (10, 9, 10):
            asm.on_packet(pkt(7, b"\x30" * 8, seq), 3.0)
        self.assertEqual(asm.lost_packets(), 2)
        self.assertEqual([s.lost for s in asm.universe_status(10.0)], [2, 0, 0])

    def test_first_packet_never_loss(self):
        asm = self.make()
        asm.on_packet(pkt(5, b"\x11" * 8, 200), 1.0)
        self.assertEqual(asm.lost_packets(), 0)

    def test_snapshot(self):
        asm = self.make()
        self.assertEqual(asm.snapshot(), (bytes(20), 3))
        asm.on_packet(pkt(6, bytes([0, 0]) + bytes([1] * 8)), 1.0)
        self.assertEqual(asm.snapshot(), (bytes(8) + bytes([1] * 8) + bytes(4), 2))
        self.assertEqual(asm.snapshot()[1], 3)
        self.assertEqual(asm.complete_count, 0)

    def test_status(self):
        asm = self.make()
        asm.on_packet(pkt(5, b"\x41" * 10), 2.0)
        asm.on_packet(pkt(5, b"\x42" * 12), 3.0)
        status = asm.universe_status(3.5)
        self.assertEqual(status[0], UniverseStatus(5, 2, 0, 0.5, 12, 1.0))
        self.assertEqual(status[1], UniverseStatus(6, 0, 0, None, 0, 0.0))
        self.assertEqual([s.port_address for s in status], [5, 6, 7])

    def test_pps(self):
        asm = self.make()
        for i in range(60):
            asm.on_packet(pkt(5, b"\x41" * 10), 10.0 + i / 60)
        self.assertEqual(asm.universe_status(10.99)[0].pps, 60.0)
        self.assertEqual(asm.universe_status(11.505)[0].pps, 29.0)
        self.assertEqual(asm.universe_status(12.0)[0].pps, 0.0)
        self.assertEqual(asm.universe_status(12.0)[0].packets, 60)

    def test_reset_counters(self):
        asm = self.make()
        data = bytes([0, 0]) + bytes([3] * 8)
        for port in (5, 6, 7):
            asm.on_packet(pkt(port, data, 1), 1.0)
        self.assertFalse(asm.on_packet(pkt(5, data, 4), 2.0))
        self.assertEqual(asm.lost_packets(), 2)
        asm.reset_counters()
        self.assertEqual(asm.complete_count, 0)
        self.assertEqual(asm.lost_packets(), 0)
        self.assertIsNone(asm.latest_complete())
        self.assertEqual(asm.build_frame(), bytes([3] * 20))
        self.assertEqual([s.packets for s in asm.universe_status(10.0)], [0, 0, 0])
        self.assertFalse(asm.on_packet(pkt(5, data, 5), 3.0))
        self.assertEqual(asm.lost_packets(), 0)

    def test_twelve_universes(self):
        asm = FrameAssembler(make_layout(1536, 0, 1, 0))
        results = [asm.on_packet(pkt(p, bytes([p]) * 512), float(p)) for p in range(12)]
        self.assertEqual(results, [False] * 11 + [True])
        frame = asm.latest_complete()
        self.assertEqual(len(frame), 6144)
        self.assertEqual(frame[-512:], bytes([11]) * 512)


if __name__ == "__main__":
    unittest.main()
