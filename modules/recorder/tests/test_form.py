"""Tests for recorder.ui.form (R07)."""

import gc
import tkinter as tk
import unittest

from recorder.core.fields import DEFAULTS
from recorder.ui.form import FormPanel, SUMMARY_WRAP


def good() -> dict[str, str]:
    values = dict(DEFAULTS)
    values["output_dir"] = "C:\\Users\\Андрей\\shows"
    return values


class TestFormPanel(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        self.calls = 0
        self.form = FormPanel(self.root, good(), self.count)
        self.form.pack()

    def tearDown(self) -> None:
        self.root.destroy()
        del self.root
        gc.collect()  # free Tk variables in the main thread (worker threads must never do it)

    def count(self) -> None:
        self.calls += 1

    def test_round_trip(self) -> None:
        self.assertEqual(self.form.get_values(), good())
        values = good()
        values.update(chips="1536", fps="44", wait_complete="0", skip_enabled="1",
                      developer_notes="hello")
        self.form.set_values(values)
        self.assertEqual(self.form.get_values(), values)
        self.assertEqual(self.form.fps_choice.get(), "custom")
        values["fps"] = "30"
        self.form.set_values(values)
        self.assertEqual(self.form.fps_choice.get(), "30")
        self.assertEqual(self.form.get_values()["fps"], "30")

    def test_set_values_fills_defaults(self) -> None:
        self.form.set_values({"chips": "7"})
        self.assertEqual(self.form.entries["chips"].get(), "7")
        self.assertEqual(self.form.entries["port"].get(), DEFAULTS["port"])
        self.assertEqual(list(self.form.get_values()), list(DEFAULTS))

    def test_typing_filters(self) -> None:
        cases = (
            ("sequence_name", "Радуга", "Sequence"),
            ("sequence_name", "_2", "Sequence_2"),
            ("chips", "x", "104"),
            ("chips", "5", "1045"),
            ("port", "-", "6454"),
            ("ip", "a", "0.0.0.0"),
            ("fps_custom", ".", ""),
            ("fps_custom", "4", "4"),
        )
        for key, typed, expected in cases:
            with self.subTest(key=key, typed=typed):
                entry = self.form.entries[key]
                entry.configure(state="normal")
                entry.insert("end", typed)
                self.assertEqual(entry.get(), expected)

    def test_output_folder_cyrillic(self) -> None:
        entry = self.form.entries["output_dir"]
        entry.delete("0", "end")
        entry.insert("end", "D:\\Шоу")
        self.assertEqual(self.form.get_values()["output_dir"], "D:\\Шоу")

    def test_errors_and_summary(self) -> None:
        self.assertEqual(self.form.refresh(), {})
        self.assertEqual(
            self.form.summary_var.get(),
            "128 chips/universe | 1 universes | stride 416 | 600 frames | 1 parts"
            " | file: Installation_Sequence_v1.zip",
        )
        self.assertEqual(self.form.hint_var.get(), "0.0.0")
        self.form.vars["sequence_name"].set("")
        self.form.vars["start_universe"].set("291")
        self.assertEqual(self.form.error_labels["sequence_name"].cget("text"), "required")
        self.assertEqual(self.form.hint_var.get(), "1.2.3")
        self.form.fps_choice.set("custom")
        self.assertEqual(self.form.error_labels["fps"].cget("text"), "numbers only")
        self.assertEqual(self.form.summary_var.get(), "check the highlighted fields")
        self.form.vars["fps_custom"].set("44")
        self.assertEqual(self.form.error_labels["fps"].cget("text"), "")
        self.form.vars["sequence_name"].set("Back")
        self.assertEqual(self.form.error_labels["sequence_name"].cget("text"), "")

    def test_name_length_limit(self) -> None:
        for key in ("installation_name", "sequence_name"):
            with self.subTest(key=key):
                entry = self.form.entries[key]
                entry.delete("0", "end")
                entry.insert("end", "x" * 40)
                entry.insert("end", "y")
                self.assertEqual(entry.get(), "x" * 40)
        chips = self.form.entries["chips_tag"]
        chips.insert("end", "z" * 50)
        self.assertEqual(len(chips.get()), 4 + 50)

    def test_summary_wraps(self) -> None:
        self.assertEqual(
            int(str(self.form.summary_label.cget("wraplength"))), SUMMARY_WRAP
        )

    def test_on_change(self) -> None:
        before = self.calls
        self.form.vars["chips"].set("50")
        self.assertGreater(self.calls, before)
        before = self.calls
        self.form.set_values(good())
        self.assertEqual(self.calls, before + 1)

    def test_lock(self) -> None:
        self.form.set_locked(True)
        self.assertTrue(self.form.locked)
        for key in ("sequence_name", "chips", "ip", "output_dir", "fps_custom"):
            self.assertEqual(str(self.form.entries[key].cget("state")), "disabled")
        self.form.set_locked(False)
        self.assertEqual(str(self.form.entries["chips"].cget("state")), "normal")
        self.assertEqual(str(self.form.entries["fps_custom"].cget("state")), "disabled")
        self.form.fps_choice.set("custom")
        self.assertEqual(str(self.form.entries["fps_custom"].cget("state")), "normal")


if __name__ == "__main__":
    unittest.main()
