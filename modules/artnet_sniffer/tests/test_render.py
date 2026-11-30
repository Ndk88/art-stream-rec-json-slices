"""Tests for artnet/render.py and artnet/terminal.py (T03)."""

import io
import unittest

from artnet.protocol import ArtDmxPacket, build_artdmx, parse_packet
from artnet.render import (
    _format_uptime,
    color_swatch,
    display_rgb,
    format_chip,
    render_table,
    strip_ansi,
)
from artnet.terminal import enable_vt_mode, write_frame
from artnet.stats import Stats


def _dmx(port_address: int, data: bytes, sequence: int = 0) -> ArtDmxPacket:
    """Build and parse an ArtDmx packet (test helper, no sockets)."""
    return parse_packet(build_artdmx(port_address, data, sequence=sequence))


def _example_stats() -> Stats:
    """The exact universe set from the ARCHITECTURE.md 4.3 example."""
    stats = Stats()
    stats.on_packet(
        _dmx(0, bytes([255, 128, 0, 10, 1, 2, 3, 4]) + bytes(408), sequence=7),
        "192.168.1.10",
        100.0,
    )
    stats.on_packet(_dmx(0x123, bytes([1, 2, 3])), "10.0.0.2", 100.5)
    for port in (10, 11, 12):
        stats.on_packet(_dmx(port, bytes(8)), "10.0.0.3", 100.9)
    return stats


# The example from ARCHITECTURE.md 4.3, ANSI stripped (swatches = two spaces).
EXAMPLE_LINES = [
    "Art-Net sniffer  bind 0.0.0.0:6454  uptime 00:00:01  total 5  invalid 0",
    "ArtDmx 5 | ArtNzs 0 | ArtPoll 0 | ArtPollReply 0 | ArtSync 0 | Unknown 0",
    "UNIV       ADDR  SOURCE             PPS   SEQ  LOST   OOO   LEN  CHIP 1                            CHIP 2",
    "0.0.0         0  192.168.1.10       0.0     7     0     0   416     255 128   0  10 | FF 80 00 0A       1   2   3   4 | 01 02 03 04",
    "0.0.10       10  10.0.0.3           1.0     0     0     0     8       0   0   0   0 | 00 00 00 00       0   0   0   0 | 00 00 00 00",
    "... 3 more universes",
]


class DisplayRgbTest(unittest.TestCase):
    def test_white_added_and_clipped(self) -> None:
        self.assertEqual(display_rgb(250, 0, 100, 10), (255, 10, 110))

    def test_no_white(self) -> None:
        self.assertEqual(display_rgb(10, 20, 30, 0), (10, 20, 30))


class ColorSwatchTest(unittest.TestCase):
    def test_exact_swatch(self) -> None:
        self.assertEqual(color_swatch(255, 128, 0, 10), "\x1b[48;2;255;138;10m  \x1b[0m")


class FormatChipTest(unittest.TestCase):
    def test_exact_string_and_width(self) -> None:
        chip = (255, 128, 0, 10)
        self.assertEqual(
            format_chip(chip),
            "\x1b[48;2;255;138;10m  \x1b[0m 255 128   0  10 | FF 80 00 0A",
        )
        self.assertEqual(len(strip_ansi(format_chip(chip))), 32)

    def test_none(self) -> None:
        self.assertEqual(format_chip(None), "-")


class StripAnsiTest(unittest.TestCase):
    def test_strips_all_sequence_forms(self) -> None:
        self.assertEqual(strip_ansi("\x1b[2mab\x1b[0mc\x1b[?25l"), "abc")


class RenderTableEmptyTest(unittest.TestCase):
    def test_empty_stats(self) -> None:
        lines = strip_ansi(render_table(Stats(), 0.0, "0.0.0.0:6454", 5)).split("\n")
        self.assertEqual(len(lines), 4)
        self.assertEqual(
            lines[0],
            "Art-Net sniffer  bind 0.0.0.0:6454  uptime 00:00:00  total 0  invalid 0",
        )
        self.assertEqual(
            lines[1],
            "ArtDmx 0 | ArtNzs 0 | ArtPoll 0 | ArtPollReply 0 | ArtSync 0 | Unknown 0",
        )
        self.assertEqual(lines[3], "waiting for Art-Net packets...")


class RenderTableExampleTest(unittest.TestCase):
    def test_matches_architecture_example(self) -> None:
        rendered = render_table(_example_stats(), 101.0, "0.0.0.0:6454", 2)
        self.assertEqual(strip_ansi(rendered).split("\n"), EXAMPLE_LINES)


class RenderTableStaleTest(unittest.TestCase):
    def test_stale_row_wrapped_and_marked(self) -> None:
        rendered = render_table(_example_stats(), 110.0, "0.0.0.0:6454", 10)
        lines = rendered.split("\n")
        row = lines[3]  # port_address 0 is the first universe row
        self.assertTrue(row.startswith("\x1b[2m"))
        self.assertTrue(row.endswith("\x1b[0m"))
        self.assertIn("stale", strip_ansi(row))
        self.assertIn("stale", strip_ansi(lines[4]))


class RenderTableShortDataTest(unittest.TestCase):
    def test_short_data_shows_dash_chips(self) -> None:
        stats = Stats()
        stats.on_packet(_dmx(0, bytes([1, 2, 3])), "127.0.0.1", 10.0)
        lines = strip_ansi(render_table(stats, 10.0, "0.0.0.0:6454", 5)).split("\n")
        row = lines[3]
        self.assertEqual(row.count("-"), 2)
        self.assertTrue(row.endswith("-"))


class FormatUptimeTest(unittest.TestCase):
    def test_hours_minutes_seconds(self) -> None:
        self.assertEqual(_format_uptime(3725.9), "01:02:05")

    def test_hours_over_99(self) -> None:
        self.assertEqual(_format_uptime(360000), "100:00:00")


class WriteFrameTest(unittest.TestCase):
    def test_frame_bytes(self) -> None:
        stream = io.StringIO()
        write_frame("a\nb", stream)
        self.assertEqual(stream.getvalue(), "\x1b[Ha\x1b[K\nb\x1b[K\n\x1b[J")


class EnableVtModeTest(unittest.TestCase):
    def test_does_not_raise(self) -> None:
        enable_vt_mode()  # must not raise on any platform


if __name__ == "__main__":
    unittest.main()
