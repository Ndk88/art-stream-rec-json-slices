"""Unit tests for artnet.stats (T02)."""

import unittest

from artnet.protocol import ARTNET_ID, ArtDmxPacket, build_artdmx, parse_packet
from artnet.stats import Stats, sequence_gap


def dmx(port_address: int, sequence: int = 0) -> ArtDmxPacket:
    """Build one parsed ArtDmx packet for the given port_address/sequence."""
    packet = parse_packet(build_artdmx(port_address, b"\x01\x02", sequence=sequence))
    assert isinstance(packet, ArtDmxPacket)
    return packet


def art_poll() -> object:
    """Build one parsed ArtPoll packet."""
    return parse_packet(ARTNET_ID + (0x2000).to_bytes(2, "little"))


class SequenceGapTests(unittest.TestCase):
    """Test 1: every row of the ARCHITECTURE.md 4.2 table."""

    def test_sequence_gap_table(self) -> None:
        rows = [
            (10, 11, 0),
            (255, 1, 0),
            (10, 13, 2),
            (254, 2, 2),
            (10, 10, -1),
            (13, 10, -1),
            (0, 50, 0),
        ]
        for prev, cur, expected in rows:
            with self.subTest(prev=prev, cur=cur):
                self.assertEqual(sequence_gap(prev, cur), expected)

    def test_sequence_gap_cur_disabled(self) -> None:
        self.assertEqual(sequence_gap(50, 0), 0)


class FirstPacketTests(unittest.TestCase):
    """Test 2: first DMX packet creates the universe state."""

    def test_first_packet_creates_universe(self) -> None:
        stats = Stats()
        stats.on_packet(dmx(0x0123, sequence=1), "192.168.1.10", now=5.0)
        (state,) = stats.universes()
        self.assertEqual(state.packets_total, 1)
        self.assertEqual(state.lost_total, 0)
        self.assertEqual(state.label, "1.2.3")
        self.assertEqual(state.source_ip, "192.168.1.10")
        self.assertEqual(state.last_seen, 5.0)


class LossTests(unittest.TestCase):
    """Test 3: sequences 1, 2, 5 -> lost_total == 2."""

    def test_loss_counts(self) -> None:
        stats = Stats()
        for seq in (1, 2, 5):
            stats.on_packet(dmx(0, sequence=seq), "127.0.0.1", now=float(seq))
        (state,) = stats.universes()
        self.assertEqual(state.lost_total, 2)


class WrapTests(unittest.TestCase):
    """Test 4: sequences 254, 255, 1, 2 -> no loss, no reorder."""

    def test_wrap_no_loss(self) -> None:
        stats = Stats()
        for seq in (254, 255, 1, 2):
            stats.on_packet(dmx(0, sequence=seq), "127.0.0.1", now=float(seq))
        (state,) = stats.universes()
        self.assertEqual(state.lost_total, 0)
        self.assertEqual(state.reordered_total, 0)


class ReorderTests(unittest.TestCase):
    """Tests 5+6: reorder detection and recovery after reorder."""

    def test_reorder_counts(self) -> None:
        stats = Stats()
        stats.on_packet(dmx(0, sequence=10), "127.0.0.1", now=10.0)
        stats.on_packet(dmx(0, sequence=9), "127.0.0.1", now=11.0)
        (state,) = stats.universes()
        self.assertEqual(state.reordered_total, 1)
        self.assertEqual(state.lost_total, 0)

    def test_recovery_after_reorder(self) -> None:
        stats = Stats()
        for seq, now in ((10, 10.0), (9, 11.0), (10, 12.0)):
            stats.on_packet(dmx(0, sequence=seq), "127.0.0.1", now=now)
        (state,) = stats.universes()
        self.assertEqual(state.reordered_total, 1)
        self.assertEqual(state.lost_total, 0)


class SequenceDisabledTests(unittest.TestCase):
    """Test 7: sequence 0 is disabled -> no loss, no reorder."""

    def test_disabled_sequence(self) -> None:
        stats = Stats()
        for now in (1.0, 2.0, 3.0):
            stats.on_packet(dmx(0, sequence=0), "127.0.0.1", now=now)
        (state,) = stats.universes()
        self.assertEqual(state.lost_total, 0)
        self.assertEqual(state.reordered_total, 0)


class PpsTests(unittest.TestCase):
    """Test 8: pps over the sliding window."""

    def test_pps_window(self) -> None:
        stats = Stats()
        addr = 0
        for i in range(44):
            stats.on_packet(dmx(addr, sequence=(i % 255) + 1), "127.0.0.1", now=100.0 + i / 44)
        self.assertAlmostEqual(stats.universe_pps(addr, 100.0 + 43 / 44), 44.0, delta=1.0)
        self.assertEqual(stats.universe_pps(addr, 105.0), 0.0)


class SortingTests(unittest.TestCase):
    """Test 9: universes() is sorted by port_address."""

    def test_universes_sorted(self) -> None:
        stats = Stats()
        for addr in (5, 1, 3):
            stats.on_packet(dmx(addr), "127.0.0.1", now=1.0)
        self.assertEqual([s.port_address for s in stats.universes()], [1, 3, 5])


class CounterTests(unittest.TestCase):
    """Test 10: total/invalid counters and opcode_counts."""

    def test_counters(self) -> None:
        stats = Stats()
        stats.on_packet(art_poll(), "127.0.0.1", now=1.0)
        stats.on_packet(dmx(0, sequence=1), "127.0.0.1", now=2.0)
        stats.on_packet(dmx(0, sequence=2), "127.0.0.1", now=3.0)
        stats.on_invalid(now=4.0)
        self.assertEqual(stats.total_packets, 3)
        self.assertEqual(stats.invalid_packets, 1)
        self.assertEqual(stats.opcode_counts, {"ArtPoll": 1, "ArtDmx": 2})
        self.assertEqual([s.port_address for s in stats.universes()], [0])

    def test_artpoll_creates_no_universe(self) -> None:
        stats = Stats()
        stats.on_packet(art_poll(), "127.0.0.1", now=1.0)
        self.assertEqual(stats.universes(), [])


class StartedAtTests(unittest.TestCase):
    """Test 11: started_at is the now of the very first event."""

    def test_started_at_set_once(self) -> None:
        stats = Stats()
        self.assertIsNone(stats.started_at)
        stats.on_packet(art_poll(), "127.0.0.1", now=7.5)
        self.assertEqual(stats.started_at, 7.5)
        stats.on_packet(dmx(0, sequence=1), "127.0.0.1", now=9.0)
        stats.on_invalid(now=10.0)
        self.assertEqual(stats.started_at, 7.5)

    def test_started_at_from_invalid(self) -> None:
        stats = Stats()
        stats.on_invalid(now=3.25)
        self.assertEqual(stats.started_at, 3.25)
        stats.on_packet(dmx(0), "127.0.0.1", now=4.0)
        self.assertEqual(stats.started_at, 3.25)


class StaleTests(unittest.TestCase):
    """Test 12: staleness detection and unknown-universe behavior."""

    def test_stale(self) -> None:
        stats = Stats(stale_after=3.0)
        stats.on_packet(dmx(0), "127.0.0.1", now=10.0)
        self.assertFalse(stats.is_stale(0, 12.9))
        self.assertTrue(stats.is_stale(0, 13.1))

    def test_unknown_universe(self) -> None:
        stats = Stats()
        self.assertTrue(stats.is_stale(1, 10.0))
        self.assertEqual(stats.universe_pps(1, 10.0), 0.0)


class SourceIpTests(unittest.TestCase):
    """Test 13: last source_ip wins."""

    def test_source_ip_last_wins(self) -> None:
        stats = Stats()
        stats.on_packet(dmx(0, sequence=1), "10.0.0.1", now=1.0)
        stats.on_packet(dmx(0, sequence=2), "10.0.0.2", now=2.0)
        (state,) = stats.universes()
        self.assertEqual(state.source_ip, "10.0.0.2")


if __name__ == "__main__":
    unittest.main()