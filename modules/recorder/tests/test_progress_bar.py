"""Tests for recorder.ui.progress_bar (R19)."""

import gc
import tkinter as tk
import unittest

from recorder.core.worker import WorkerStatus
from recorder.ui.progress_bar import (ANIMATION_MS, BAR_COLORS, BAR_HEIGHT, EMPTY,
                                      BarView, ProgressBar, bar_view, pulse_span)


def st(state: str, frames: int = 0, target: int = 0) -> WorkerStatus:
    return WorkerStatus(state, frames, target, 60, {}, (), 0, 0)


class TestBarView(unittest.TestCase):
    def test_none_is_empty(self) -> None:
        self.assertEqual(bar_view(None, None), EMPTY)
        self.assertEqual(bar_view(None, ("saved", "a.zip")), EMPTY)

    def test_listening_no_outcome(self) -> None:
        self.assertEqual(bar_view(st("listening"), None),
                         BarView("empty", text="Ready to record"))

    def test_armed(self) -> None:
        self.assertEqual(bar_view(st("armed", 0, 600), None),
                         BarView("pulse", color=BAR_COLORS["armed"],
                                 text="Waiting for Art-Net..."))

    def test_recording_with_target(self) -> None:
        self.assertEqual(bar_view(st("recording", 150, 600), None),
                         BarView("fill", 0.25, BAR_COLORS["recording"],
                                 "Recording 2.5 / 10.0 s  (25%)"))
        self.assertEqual(bar_view(st("recording", 700, 600), None).fraction, 1.0)

    def test_recording_manual_stop(self) -> None:
        self.assertEqual(bar_view(st("recording", 1422, 0), None),
                         BarView("pulse", color=BAR_COLORS["recording"],
                                 text="Recording 23.7 s  (manual stop)"))

    def test_saving(self) -> None:
        for target in (0, 600):
            with self.subTest(target=target):
                self.assertEqual(bar_view(st("saving", 0, target), None),
                                 BarView("pulse", color=BAR_COLORS["saving"],
                                         text="Saving..."))

    def test_listening_outcome(self) -> None:
        self.assertEqual(bar_view(st("listening"), ("saved", "A_B_v1.zip")),
                         BarView("fill", 1.0, BAR_COLORS["saved"], "Saved: A_B_v1.zip"))
        self.assertEqual(bar_view(st("listening"), ("failed", "see the log")),
                         BarView("fill", 1.0, BAR_COLORS["failed"], "Not saved: see the log"))

    def test_armed_ignores_outcome(self) -> None:
        self.assertEqual(bar_view(st("armed", 0, 600), ("saved", "A_B_v1.zip")).mode, "pulse")


class TestPulseSpan(unittest.TestCase):
    def test_key_points(self) -> None:
        for t, expected in ((0.0, (0, 100)), (0.4, (200, 300)),
                            (0.8, (400, 500)), (1.6, (0, 100))):
            with self.subTest(t=t):
                self.assertEqual(pulse_span(t, 500), expected)

    def test_within_width(self) -> None:
        for i in range(40):
            x0, x1 = pulse_span(i * 0.05, 333)
            self.assertTrue(0 <= x0 < x1 <= 333, (i, x0, x1))


class TestProgressBar(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        self.bar = ProgressBar(self.root)
        self.bar.pack(fill="x")
        self.root.geometry("500x40")
        self.root.update_idletasks()

    def tearDown(self) -> None:
        self.root.destroy()
        del self.root
        del self.bar
        gc.collect()  # free Tk variables in the main thread (worker threads must never do it)

    def test_initial(self) -> None:
        self.assertEqual(int(self.bar.cget("height")), BAR_HEIGHT)
        self.assertEqual(self.bar.view, EMPTY)
        self.assertEqual(self.bar.text(), "")

    def test_fill(self) -> None:
        self.bar.set_view(BarView("fill", 0.5, "#123456", "half"))
        self.root.update_idletasks()
        coords = self.bar.coords(self.bar._block)
        self.assertEqual(coords[0], 0)
        self.assertAlmostEqual(coords[2], self.bar.bar_width() / 2, delta=1)
        self.assertEqual(str(self.bar.itemcget(self.bar._block, "fill")), "#123456")
        self.assertEqual(self.bar.text(), "half")
        self.assertIsNone(self.bar._after_id)

    def test_pulse_animates_and_stops(self) -> None:
        self.bar.set_view(BarView("pulse", color="#ffca28", text="wait"))
        self.assertIsNotNone(self.bar._after_id)
        before = self.bar.coords(self.bar._block)
        for _ in range(5):
            self.root.after(ANIMATION_MS * 2)
            self.root.update()
        after = self.bar.coords(self.bar._block)
        self.assertNotEqual(before, after)
        self.bar.set_view(EMPTY)
        self.assertIsNone(self.bar._after_id)
        self.assertEqual(self.bar.coords(self.bar._block)[2], 0)

    def test_equal_pulse_keeps_after_id(self) -> None:
        view = BarView("pulse", color="#ffca28", text="wait")
        self.bar.set_view(view)
        first = self.bar._after_id
        self.assertIsNotNone(first)
        self.bar.set_view(view)
        self.assertEqual(self.bar._after_id, first)


if __name__ == "__main__":
    unittest.main()
