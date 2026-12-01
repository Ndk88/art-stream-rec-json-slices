"""Tests for recorder.ui.status_view (R08, layout R12, labels/times R17)."""

import gc
import re
import tkinter as tk
import unittest
from datetime import datetime

from recorder.core.assembler import UniverseStatus
from recorder.core.worker import WorkerStatus
from recorder.ui.status_view import (MAX_LOG_LINES, StatusView, ignored_text,
                                     log_kind, log_stamp, progress_percent,
                                     status_line, universe_label, universe_row)


def status(frames: int = 120, target: int = 600, universes: tuple = ()) -> WorkerStatus:
    return WorkerStatus("recording", frames, target, 60, {"missing_frames": 2, "lost_packets": 3},
                        universes, 1000, 4)


class TestUniverseLabel(unittest.TestCase):
    def test_universe_label(self) -> None:
        for port, expected in ((0, "0.0.0 (U0)"), (10, "0.0.10 (U10)"), (15, "0.0.15 (U15)"),
                               (16, "0.1.0 (U16)"), (256, "1.0.0 (U256)"),
                               (32767, "127.15.15 (U32767)")):
            with self.subTest(port=port):
                self.assertEqual(universe_label(port), expected)


class TestUniverseRow(unittest.TestCase):
    def test_row_values(self) -> None:
        self.assertEqual(universe_row(UniverseStatus(291, 10, 1, 0.0123, 416, 59.6)),
                         ("1.2.3 (U291)", "10", "60", "1", "12 ms", "416"))

    def test_pps_default(self) -> None:
        self.assertEqual(universe_row(UniverseStatus(0, 0, 0, None, 0))[2], "0")

    def test_age_never(self) -> None:
        self.assertEqual(universe_row(UniverseStatus(0, 0, 0, None, 0))[4], "never")

    def test_age_stale(self) -> None:
        self.assertEqual(universe_row(UniverseStatus(0, 0, 0, 3.4, 0))[4], "stale 3 s")

    def test_age_fresh(self) -> None:
        self.assertEqual(universe_row(UniverseStatus(0, 0, 0, 1.0, 0))[4], "1000 ms")


class TestIgnoredText(unittest.TestCase):
    def test_cases(self) -> None:
        self.assertEqual(ignored_text(()), "")
        self.assertEqual(ignored_text((7,)), " | ignored universes: 0.0.7 (U7)")
        self.assertEqual(
            ignored_text((1, 2, 3, 4, 5, 6)),
            " | ignored universes: 0.0.1 (U1), 0.0.2 (U2), 0.0.3 (U3), 0.0.4 (U4) (+2 more)")


class TestStatusLine(unittest.TestCase):
    def test_recording(self) -> None:
        self.assertEqual(status_line(status()),
                         "recording | frames 120/600 (2.0 s) | missing 2 | lost 3 | packets 1000 | invalid 4")

    def test_listening_no_target(self) -> None:
        self.assertEqual(status_line(WorkerStatus("listening", 0, 0, 60, {}, (), 5, 0)),
                         "listening | frames 0 (0.0 s) | missing 0 | lost 0 | packets 5 | invalid 0")

    def test_ignored(self) -> None:
        self.assertEqual(
            status_line(WorkerStatus("listening", 0, 0, 60, {}, (), 5, 0, (16,))),
            "listening | frames 0 (0.0 s) | missing 0 | lost 0 | packets 5 | invalid 0"
            " | ignored universes: 0.1.0 (U16)")


class TestLogStamp(unittest.TestCase):
    def test_stamp(self) -> None:
        self.assertEqual(log_stamp(datetime(2026, 12, 1, 14, 3, 7, 42_999)),
                         "[14:03:07:042]")
        self.assertEqual(log_stamp(datetime(2026, 12, 1, 9, 0, 0, 0)),
                         "[09:00:00:000]")


class TestLogKind(unittest.TestCase):
    def test_kind(self) -> None:
        for line, expected in (
                ("error: disk full", "error"),
                ("error: output folder: gone", "error"),
                ("cannot save settings: denied", "error"),
                ("server stopped unexpectedly", "error"),
                ("recording aborted", "error"),
                ("saved: C:/shows/a_b_v1.zip", "success"),
                ("listening on 0.0.0.0:6454", "normal"),
                ("state: recording", "normal"),
                ("saving", "normal")):
            with self.subTest(line=line):
                self.assertEqual(log_kind(line), expected)


class TestProgressPercent(unittest.TestCase):
    def test_cases(self) -> None:
        self.assertEqual(progress_percent(status(120, 600)), 20.0)
        self.assertEqual(progress_percent(status(700, 600)), 100.0)
        self.assertEqual(progress_percent(status(120, 0)), 0.0)


class TestStatusView(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        self.view = StatusView(self.root)
        self.view.pack()

    def tearDown(self) -> None:
        self.root.destroy()
        del self.root
        gc.collect()  # free Tk variables in the main thread (worker threads must never do it)

    def test_show_updates_rows_line_and_progress(self) -> None:
        universes = (UniverseStatus(0, 1, 0, 0.01, 512), UniverseStatus(1, 2, 0, None, 0))
        self.view.show(status(universes=universes))
        first, second = self.view.table.get_children()
        self.assertEqual(self.view.table.item(second, "values")[0], "0.0.1 (U1)")
        self.assertEqual(self.view.line_var.get(), status_line(status(universes=universes)))
        self.assertEqual(float(self.view.progress.cget("value")), 20.0)

        hot = (UniverseStatus(0, 9, 0, 0.01, 512), UniverseStatus(1, 9, 0, None, 0))
        self.view.show(status(universes=hot))
        self.assertEqual(self.view.table.get_children(), (first, second))
        self.assertEqual(str(self.view.table.item(first, "values")[1]), "9")

        self.view.show(status(universes=(universes[0],)))
        self.assertEqual(len(self.view.table.get_children()), 1)

    def test_layout(self) -> None:
        slaves = self.view.pack_slaves()
        self.assertIs(slaves[0], self.view.progress)
        self.assertIs(slaves[-1], self.view.paned)
        self.assertEqual(len(self.view.paned.panes()), 2)
        table = self.view.table
        columns = ("universe", "packets", "pps", "lost", "age", "length")
        self.assertEqual(table.cget("columns"), columns)
        self.assertEqual([table.heading(c, "text") for c in columns],
                         ["Universe", "Packets", "P/Sec", "Lost", "Last packet", "Length"])
        for column in ("universe", "packets", "pps", "age"):
            self.assertEqual(str(table.column(column, "anchor")), "center")
        self.assertNotEqual(str(table.cget("yscrollcommand")), "")
        self.assertNotEqual(str(self.view.log_text.cget("yscrollcommand")), "")
        self.assertEqual(str(self.view.log_text.cget("font")), "TkDefaultFont")
        self.assertNotEqual(self.view.line_label.bind("<Configure>"), "")

    def test_log_and_truncation(self) -> None:
        self.view.log("first")
        self.view.log("second")
        self.assertEqual(self.view.messages(), ["first", "second"])
        for i in range(MAX_LOG_LINES + 20):
            self.view.log(f"line {i}")
        lines = self.view.messages()
        self.assertEqual(len(lines), MAX_LOG_LINES)
        self.assertEqual(lines[-1], f"line {MAX_LOG_LINES + 19}")
        stamp = re.compile(r"^\[\d\d:\d\d:\d\d:\d\d\d\] ")
        for line in self.view.log_lines():
            self.assertRegex(line, stamp)
        self.assertEqual(self.view.log_text.cget("state"), "disabled")

    def test_log_colors(self) -> None:
        self.view.log("saved: a.zip")
        self.view.log("error: boom")
        self.view.log("saving")
        self.assertEqual(self.view.log_text.tag_names("1.20"), ("success",))
        self.assertEqual(self.view.log_text.tag_names("2.20"), ("error",))
        self.assertEqual(self.view.log_text.tag_names("3.16"), ())


if __name__ == "__main__":
    unittest.main()
