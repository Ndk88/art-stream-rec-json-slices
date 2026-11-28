"""Tests for tools/send_test.py (T05).

All sockets bind to 127.0.0.1 with port 0 (OS-assigned) and are closed
via addCleanup. Output of send_test.main is captured with contextlib
redirects.
"""

import contextlib
import io
import unittest

from artnet.receiver import open_socket, run
from artnet.stats import Stats
from tools import send_test


class TestMakeFrame(unittest.TestCase):
    def test_static_alternates_red_and_blue_for_every_frame(self):
        expected = bytes([255, 0, 0, 0, 0, 0, 255, 0, 255, 0, 0, 0])
        self.assertEqual(send_test.make_frame("static", 3, 0), expected)
        self.assertEqual(send_test.make_frame("static", 3, 99), expected)

    def test_chase_has_white_only_on_moving_chip(self):
        self.assertEqual(
            send_test.make_frame("chase", 4, 0),
            bytes([0, 0, 0, 255, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]),
        )
        self.assertEqual(
            send_test.make_frame("chase", 4, 5),
            bytes([0, 0, 0, 0, 0, 0, 0, 255, 0, 0, 0, 0, 0, 0, 0, 0]),
        )

    def test_rainbow_colors_at_fixed_frames(self):
        self.assertEqual(
            send_test.make_frame("rainbow", 2, 0), bytes([255, 0, 0, 0, 0, 255, 255, 0])
        )
        self.assertEqual(
            send_test.make_frame("rainbow", 2, 30)[0:4], bytes([128, 255, 0, 0])
        )

    def test_frame_length_is_four_bytes_per_chip(self):
        self.assertEqual(len(send_test.make_frame("rainbow", 104, 7)), 416)
        self.assertEqual(len(send_test.make_frame("static", 128, 0)), 512)

    def test_invalid_pattern_or_chip_count_raises_value_error(self):
        with self.assertRaises(ValueError):
            send_test.make_frame("bogus", 4, 0)
        with self.assertRaises(ValueError):
            send_test.make_frame("static", 0, 0)
        with self.assertRaises(ValueError):
            send_test.make_frame("static", 129, 0)


class TestSequenceAndDrop(unittest.TestCase):
    def test_sequence_for_wraps_from_255_to_1(self):
        self.assertEqual(send_test.sequence_for(0), 1)
        self.assertEqual(send_test.sequence_for(254), 255)
        self.assertEqual(send_test.sequence_for(255), 1)
        self.assertEqual(send_test.sequence_for(509), 255)

    def test_should_drop_never_drops_without_interval(self):
        for frame_index in range(10):
            self.assertFalse(send_test.should_drop(frame_index, 0))

    def test_should_drop_every_third_frame(self):
        for frame_index in range(6):
            self.assertEqual(send_test.should_drop(frame_index, 3), frame_index in (2, 5))


class TestMainIntegration(unittest.TestCase):
    def _bound_port(self):
        """Open a receiver socket and return the socket and its OS-assigned port."""
        sock = open_socket("127.0.0.1", 0)
        self.addCleanup(sock.close)
        return sock, sock.getsockname()[1]

    def test_main_sends_all_universes_without_loss(self):
        sock, port = self._bound_port()
        stats = Stats()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
            io.StringIO()
        ):
            rc = send_test.main(
                ["--port", str(port), "--universes", "3", "--fps", "50",
                 "--duration", "0.3", "--chips", "8"]
            )
        self.assertEqual(rc, 0)
        run(sock, stats, lambda now: None, duration=0.1)
        universes = stats.universes()
        self.assertEqual([u.port_address for u in universes], [0, 1, 2])
        self.assertEqual(stats.total_packets % 3, 0)
        self.assertGreaterEqual(stats.total_packets, 36)
        self.assertLessEqual(stats.total_packets, 54)
        for universe in universes:
            self.assertEqual(universe.lost_total, 0)

    def test_main_drop_every_reports_loss_without_reorder(self):
        sock, port = self._bound_port()
        stats = Stats()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
            io.StringIO()
        ):
            rc = send_test.main(
                ["--port", str(port), "--fps", "100", "--duration", "0.2",
                 "--drop-every", "3", "--chips", "4"]
            )
        self.assertEqual(rc, 0)
        run(sock, stats, lambda now: None, duration=0.1)
        universes = stats.universes()
        self.assertEqual(len(universes), 1)
        self.assertGreater(universes[0].lost_total, 0)
        self.assertEqual(universes[0].reordered_total, 0)

    def test_main_no_seq_sends_zero_sequence(self):
        sock, port = self._bound_port()
        stats = Stats()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
            io.StringIO()
        ):
            rc = send_test.main(
                ["--port", str(port), "--fps", "50", "--duration", "0.3",
                 "--chips", "4", "--no-seq"]
            )
        self.assertEqual(rc, 0)
        run(sock, stats, lambda now: None, duration=0.1)
        universes = stats.universes()
        self.assertEqual(len(universes), 1)
        self.assertEqual(universes[0].last_packet.sequence, 0)


class TestMainArgs(unittest.TestCase):
    def test_bad_chips_returns_2_and_error_on_stderr(self):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = send_test.main(["--chips", "200", "--duration", "0.1"])
        self.assertEqual(rc, 2)
        self.assertTrue(err.getvalue().startswith("error:"))
        self.assertEqual(out.getvalue(), "")

    def test_parse_args_defaults(self):
        args = send_test.parse_args([])
        self.assertEqual(args.host, "127.0.0.1")
        self.assertEqual(args.port, 6454)
        self.assertEqual(args.universes, 1)
        self.assertEqual(args.start, 0)
        self.assertEqual(args.chips, 104)
        self.assertEqual(args.fps, 44.0)
        self.assertEqual(args.duration, 5.0)
        self.assertEqual(args.pattern, "rainbow")
        self.assertEqual(args.drop_every, 0)
        self.assertFalse(args.no_seq)
        self.assertFalse(args.broadcast)


if __name__ == "__main__":
    unittest.main()
