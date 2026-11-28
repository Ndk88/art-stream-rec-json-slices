"""Tests for artnet/receiver.py and sniffer.py (T04).

All sockets bind to 127.0.0.1 with port 0 (OS-assigned) and are closed
via addCleanup.
"""

import contextlib
import io
import socket
import time
import unittest

import sniffer
from artnet.protocol import build_artdmx
from artnet.receiver import open_socket, run
from artnet.stats import Stats


class TestOpenSocket(unittest.TestCase):
    def test_open_socket_returns_bound_udp_socket(self):
        sock = open_socket("127.0.0.1", 0)
        self.addCleanup(sock.close)
        self.assertEqual(sock.family, socket.AF_INET)
        self.assertEqual(sock.type, socket.SOCK_DGRAM)
        self.assertGreater(sock.getsockname()[1], 0)

    def test_bind_taken_port_raises_oserror(self):
        taken = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(taken.close)
        taken.bind(("127.0.0.1", 0))
        port = taken.getsockname()[1]
        with self.assertRaises(OSError):
            open_socket("127.0.0.1", port)


class TestRun(unittest.TestCase):
    def _open_receiver(self) -> socket.socket:
        sock = open_socket("127.0.0.1", 0)
        self.addCleanup(sock.close)
        return sock

    def test_run_counts_packets_invalid_frames(self):
        sock = self._open_receiver()
        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(sender.close)
        dest = ("127.0.0.1", sock.getsockname()[1])
        for i in range(10):
            sender.sendto(build_artdmx(3, bytes(8), sequence=i + 1), dest)
        sender.sendto(b"garbage", dest)
        stats = Stats()
        frames: list[float] = []
        run(sock, stats, frames.append, refresh_hz=20, duration=0.3)
        self.assertEqual(stats.total_packets, 10)
        self.assertEqual(stats.invalid_packets, 1)
        universes = stats.universes()
        self.assertEqual(len(universes), 1)
        self.assertEqual(universes[0].source_ip, "127.0.0.1")
        self.assertEqual(universes[0].lost_total, 0)
        self.assertGreaterEqual(len(frames), 3)
        self.assertLessEqual(len(frames), 8)

    def test_run_returns_within_duration_without_packets(self):
        sock = self._open_receiver()
        stats = Stats()
        start = time.monotonic()
        run(sock, stats, lambda now: None, refresh_hz=10, duration=0.2)
        self.assertLess(time.monotonic() - start, 0.5)


class TestSnifferMain(unittest.TestCase):
    def test_main_short_run_prints_frames_and_summary(self):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = sniffer.main(
                ["--host", "127.0.0.1", "--port", "0", "--duration", "0.2", "--rows", "5"]
            )
        self.assertEqual(rc, 0)
        text = out.getvalue()
        self.assertIn("Art-Net sniffer", text)
        self.assertIn("\x1b[?25l", text)
        self.assertIn("\x1b[?25h", text)
        self.assertIn("stopped: total 0", text)

    def test_main_port_taken_returns_1_and_uses_reuse_hint(self):
        taken = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(taken.close)
        taken.bind(("127.0.0.1", 0))
        port = taken.getsockname()[1]
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = sniffer.main(["--host", "127.0.0.1", "--port", str(port)])
        self.assertEqual(rc, 1)
        text = err.getvalue()
        self.assertIn("error: cannot bind", text)
        self.assertIn("--reuse", text)


class TestParseArgs(unittest.TestCase):
    def test_defaults(self):
        args = sniffer.parse_args([])
        self.assertEqual(args.host, "0.0.0.0")
        self.assertEqual(args.port, 6454)
        self.assertEqual(args.refresh, 10.0)
        self.assertIsNone(args.duration)
        self.assertFalse(args.reuse)
        self.assertGreaterEqual(args.rows, 1)


if __name__ == "__main__":
    unittest.main()