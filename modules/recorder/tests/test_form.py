"""Tests for recorder.ui.form (R07; tip column per R16, patch row per R28)."""

import gc
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import filedialog, ttk

from recorder.core.fields import DEFAULTS
from recorder.core.tips import FIELD_TIPS
from recorder.ui.form import (
    EXPORT_MVR_TEXT,
    FormPanel,
    POINTER,
    SUMMARY_WRAP,
    TIP_ERROR_STYLE,
    TIP_OK_STYLE,
    TIP_STYLE,
    capitalize,
)

OK = b"CHIP_ID,X,Y,Z,U,C\n1,0,0,0,1,1\n2,0,0,0,1,5\n3,0,0,0,2,1\n"
SAME = b"CHIP_ID,X,Y,Z,U,C\n1,0,0,0,1,1\n2,0,0,0,2,1\n"
BAD = b"CHIP_ID,X,Y,Z,U,C\n2,0,0,0,1,1\n"
XYZ_BAD = b"CHIP_ID,X,Y,Z,U,C\n1,a,0,0,1,1\n"
MAP: tuple[str, ...] = ("chips", "start_universe", "start_channel", "chips_per_universe")


def good() -> dict[str, str]:
    values = dict(DEFAULTS)
    values["output_dir"] = "C:\\Users\\Андрей\\shows"
    return values


def block(form: FormPanel, title: str) -> ttk.LabelFrame:
    """The child of the form that is a LabelFrame with the given title."""
    for child in form.winfo_children():
        if isinstance(child, ttk.LabelFrame) and str(child.cget("text")) == title:
            return child
    raise AssertionError(f"block {title!r} not found")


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
                      developer_notes="hello", compression="bzip2")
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

    def test_tips_column(self) -> None:
        self.assertEqual(set(self.form.tip_labels), set(FIELD_TIPS))
        self.form.refresh()
        for key, tip in FIELD_TIPS.items():
            label = self.form.tip_labels[key]
            if key == "start_universe":
                tip += ": 0.0.0 (U0)"
            elif key == "chips_per_universe":
                tip += " (now 128)"
            with self.subTest(key=key):
                self.assertEqual(label.cget("text"), tip)
                self.assertEqual(label.cget("style"), TIP_STYLE)
        self.assertEqual(
            self.form.summary_var.get(),
            "128 chips/universe | 1 universes | stride 416 | 600 frames | 1 slices",
        )

    def test_errors_and_summary(self) -> None:
        self.assertEqual(self.form.refresh(), {})
        self.assertEqual(self.form.output_name_var.get(), "Installation_Sequence_v1.zip")
        self.assertFalse(self.form.folder_error.grid_info())
        self.form.vars["sequence_name"].set("")
        self.form.vars["start_universe"].set("291")
        self.assertEqual(self.form.tip_labels["sequence_name"].cget("text"), "Required")
        self.assertEqual(self.form.tip_labels["sequence_name"].cget("style"), TIP_ERROR_STYLE)
        self.assertEqual(self.form.tip_labels["start_universe"].cget("text"),
                         "First universe: 1.2.3 (U291)")
        self.form.fps_choice.set("custom")
        self.assertEqual(self.form.tip_labels["fps"].cget("text"), "Numbers only")
        self.assertEqual(self.form.summary_var.get(), "Check the highlighted fields")
        self.form.vars["fps_custom"].set("44")
        self.assertEqual(self.form.tip_labels["fps"].cget("text"), "Frames per second, 1..60")
        self.assertEqual(self.form.tip_labels["fps"].cget("style"), TIP_STYLE)
        self.form.vars["sequence_name"].set("Back")
        self.assertEqual(self.form.tip_labels["sequence_name"].cget("text"),
                         "Latin letters, up to 40; part of the file name")

    def test_output_name_and_folder_error(self) -> None:
        self.form.vars["output_dir"].set("")
        errors = self.form.refresh()
        self.assertEqual(errors, {"output_dir": "choose an output folder"})
        self.assertTrue(self.form.folder_error.grid_info())
        self.assertEqual(self.form.folder_error.cget("text"), "Choose an output folder")
        self.form.vars["installation_name"].set("")
        self.form.refresh()
        self.assertEqual(self.form.output_name_var.get(), "-")
        self.assertEqual(self.form.tip_labels["installation_name"].cget("text"), "Required")
        self.form.vars["output_dir"].set("D:\\shows")
        self.form.vars["installation_name"].set("Hall")
        self.form.refresh()
        self.assertFalse(self.form.folder_error.grid_info())
        self.assertEqual(self.form.output_name_var.get(), "Hall_Sequence_v1.zip")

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

    def test_labels(self) -> None:
        texts = [str(w.cget("text")) for block in self.form.winfo_children()
                 for w in block.winfo_children() if isinstance(w, ttk.Label)]
        for text in ("Sequence Duration", "Sequence Slice Length", "Sequence Fps",
                     "Start Universe", "Chips Per Universe", "Output file name",
                     "Compression Method"):
            self.assertIn(text, texts)
        for text in texts:
            self.assertNotIn("(0=", text)
            self.assertNotIn("port-address", text)

    def test_block_titles(self) -> None:
        frames = [c for c in self.form.winfo_children() if isinstance(c, ttk.LabelFrame)]
        self.assertEqual(
            [str(c.cget("text")) for c in frames],
            ["Sequence (Show)", "Input Mapping", "MVR", "Network",
             "Post-processing", "Output"],
        )

    def test_sequence_rows(self) -> None:
        b = block(self.form, "Sequence (Show)")
        labels = [w for w in b.winfo_children()
                  if isinstance(w, ttk.Label) and int(str(w.grid_info()["column"])) == 0]
        labels.sort(key=lambda w: int(str(w.grid_info()["row"])))
        self.assertEqual(
            [str(w.cget("text")) for w in labels],
            ["Installation Name", "Sequence Name", "Sequence Version",
             "Sequence Duration", "Sequence Slice Length", "Sequence Fps",
             "Developer Notes"],
        )
        self.assertIs(self.form.record_slot.master, b)
        info = self.form.record_slot.grid_info()
        self.assertEqual(int(str(info["row"])), 7)
        self.assertEqual(int(str(info["column"])), 0)
        self.assertEqual(int(str(info["columnspan"])), 3)
        self.assertIn("e", str(info["sticky"]))
        self.assertIn("w", str(info["sticky"]))

    def test_input_mapping_rows(self) -> None:
        b = block(self.form, "Input Mapping")
        labels = [w for w in b.winfo_children()
                  if isinstance(w, ttk.Label) and int(str(w.grid_info()["column"])) == 0]
        labels.sort(key=lambda w: int(str(w.grid_info()["row"])))
        self.assertEqual(
            [str(w.cget("text")) for w in labels],
            ["Patch CSV", "Chips Tag", "Chips Count", "Start Universe",
             "Start Channel", "Chips Per Universe"],
        )

    def test_server_slot(self) -> None:
        self.assertIs(self.form.server_slot.master, block(self.form, "Network"))
        info = self.form.server_slot.grid_info()
        self.assertEqual(int(str(info["row"])), 3)
        self.assertEqual(int(str(info["columnspan"])), 3)
        self.assertIn("e", str(info["sticky"]))
        self.assertIn("w", str(info["sticky"]))

    def test_compression_radios(self) -> None:
        radios = self.form._compression_radios
        self.assertEqual([str(r.cget("text")) for r in radios],
                         ["deflate9", "bzip2", "LZMA"])
        self.assertEqual([str(r.cget("value")) for r in radios],
                         ["deflate9", "bzip2", "lzma"])
        self.assertEqual(self.form.get_values()["compression"], "lzma")
        self.form.vars["compression"].set("deflate9")
        self.assertEqual(self.form.get_values()["compression"], "deflate9")
        for radio in radios:
            self.assertEqual(str(radio.cget("cursor")), POINTER)
        self.form.set_locked(True)
        for radio in radios:
            self.assertEqual(str(radio.cget("state")), "disabled")
            self.assertEqual(str(radio.cget("cursor")), "")
        self.form.set_locked(False)
        for radio in radios:
            self.assertEqual(str(radio.cget("state")), "normal")
            self.assertEqual(str(radio.cget("cursor")), POINTER)

    def test_fps_row(self) -> None:
        self.assertEqual([str(r.cget("text")) for r in self.form._radios], ["30", "60", "Custom"])
        entry = self.form.entries["fps_custom"]
        self.assertIn("e", entry.master.grid_info()["sticky"])
        self.assertIn("w", entry.master.grid_info()["sticky"])
        self.assertEqual(entry.pack_info()["fill"], "x")
        self.assertEqual(int(str(entry.cget("width"))), 5)

    def test_tip_column_aligned(self) -> None:
        self.root.update_idletasks()
        xs = {key: tip.winfo_x() for key, tip in self.form.tip_labels.items()}
        self.assertEqual(len(set(xs.values())), 1, xs)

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

    def test_pointer_cursor(self) -> None:
        widgets = (*self.form._radios, *self.form._checkboxes, self.form._browse_button)
        for widget in widgets:
            self.assertEqual(str(widget.cget("cursor")), POINTER)
        self.assertEqual(str(self.form._loop_blend_check.cget("cursor")), "")
        self.form.set_locked(True)
        for widget in widgets:
            self.assertEqual(str(widget.cget("cursor")), "")
        self.form.set_locked(False)
        for widget in widgets:
            self.assertEqual(str(widget.cget("cursor")), POINTER)


class TestPatchRow(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "p.csv"
        self.path.write_bytes(OK)
        self.root = tk.Tk()
        self.root.withdraw()
        self.patches: list = []
        self.form = FormPanel(self.root, good(), None, self.patches.append)
        self.form.pack()

    def tearDown(self) -> None:
        self.root.destroy()
        del self.root
        gc.collect()  # free Tk variables in the main thread (worker threads must never do it)
        self.tmp.cleanup()

    def test_manual(self) -> None:
        tip = self.form.tip_labels["patch_csv"]
        self.assertEqual(str(tip.cget("text")), FIELD_TIPS["patch_csv"])
        self.assertEqual(str(tip.cget("style")), TIP_STYLE)
        self.assertEqual(str(self.form.entries["patch_csv"].cget("state")), "readonly")
        self.assertIsNone(self.form.patch)
        self.assertEqual([str(b.cget("text")) for b in self.form._patch_buttons],
                         ["Browse...", "Unlink"])

    def test_loaded(self) -> None:
        self.form.vars["patch_csv"].set(str(self.path))
        self.assertEqual(self.form.patch.layout.chips, 3)
        tip = self.form.tip_labels["patch_csv"]
        self.assertEqual(str(tip.cget("text")),
                         "3 chips, 2 universes (U1-U2), 1-2 chips/universe")
        self.assertEqual(str(tip.cget("style")), TIP_OK_STYLE)
        self.assertEqual([self.form.entries[k].get() for k in MAP],
                         ["3", "1", "1", "from CSV"])
        for key in MAP:
            with self.subTest(key=key):
                self.assertEqual(str(self.form.entries[key].cget("state")), "disabled")
                self.assertEqual(str(self.form.tip_labels[key].cget("text")),
                                 "From the patch CSV")
        self.assertEqual(self.form.summary_var.get(),
                         "1-2 chips/universe | 2 universes | stride 12 | 600 frames | 1 slices")
        self.assertEqual(self.form.get_values()["chips"], "104")
        self.assertEqual(self.patches, [self.form.patch])

    def test_errors(self) -> None:
        self.path.write_bytes(BAD)
        self.form.vars["patch_csv"].set(str(self.path))
        tip = self.form.tip_labels["patch_csv"]
        self.assertEqual(str(tip.cget("text")), "Row 2: CHIP_ID 2, expected 1")
        self.assertEqual(str(tip.cget("style")), TIP_ERROR_STYLE)
        self.assertEqual([self.form.entries[k].get() for k in MAP],
                         ["from CSV"] * 4)
        self.assertEqual(self.form.summary_var.get(), "Check the highlighted fields")

    def test_unlink(self) -> None:
        self.form.vars["patch_csv"].set(str(self.path))
        self.form._unlink_patch()
        self.assertIsNone(self.form.patch)
        self.assertEqual(self.form.entries["chips"].get(), "104")
        self.assertEqual(str(self.form.entries["chips"].cget("state")), "normal")
        self.assertIsNone(self.patches[-1])

    def test_reload(self) -> None:
        self.form.vars["patch_csv"].set(str(self.path))
        self.assertFalse(self.form.reload_patch())
        self.path.write_bytes(SAME)
        self.assertTrue(self.form.reload_patch())
        self.assertEqual(self.form.patch.layout.chips, 2)
        self.assertEqual(self.form.entries["chips"].get(), "2")
        self.assertEqual(len(self.patches), 1)
        self.form.vars["patch_csv"].set("")
        self.assertFalse(self.form.reload_patch())

    def test_lock(self) -> None:
        self.form.vars["patch_csv"].set(str(self.path))
        self.form.set_locked(True)
        self.assertEqual(str(self.form.entries["patch_csv"].cget("state")), "disabled")
        for button in self.form._patch_buttons:
            self.assertEqual(str(button.cget("state")), "disabled")
            self.assertEqual(str(button.cget("cursor")), "")
        self.form.set_locked(False)
        self.assertEqual(str(self.form.entries["patch_csv"].cget("state")), "readonly")
        self.assertEqual(str(self.form.entries["chips"].cget("state")), "disabled")
        for button in self.form._patch_buttons:
            self.assertEqual(str(button.cget("state")), "normal")
            self.assertEqual(str(button.cget("cursor")), POINTER)

    def test_from_settings(self) -> None:
        values = good()
        values["patch_csv"] = str(self.path)
        calls: list = []
        form = FormPanel(self.root, values, None, calls.append)
        self.assertEqual(form.patch.layout.chips, 3)
        self.assertEqual(calls, [])


class TestExportMvr(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "p.csv"
        self.path.write_bytes(OK)
        self.root = tk.Tk()
        self.root.withdraw()
        self.form = FormPanel(self.root, good())
        self.form.pack()
        self.exports: list = []
        self.form.on_export = self.exports.append

    def tearDown(self) -> None:
        self.root.destroy()
        del self.root
        gc.collect()  # free Tk variables in the main thread (worker threads must never do it)
        self.tmp.cleanup()

    def state(self) -> tuple[str, str]:
        """(state, cursor) of the Export MVR button."""
        button = self.form.export_button
        return str(button.cget("state")), str(button.cget("cursor"))

    def tip(self) -> tuple[str, str]:
        """(text, style) of the MVR status tip."""
        return (str(self.form.mvr_tip.cget("text")), str(self.form.mvr_tip.cget("style")))

    def test_text(self) -> None:
        self.assertEqual(EXPORT_MVR_TEXT, "Export MVR (1.5)")
        self.assertEqual(str(self.form.export_button.cget("text")), EXPORT_MVR_TEXT)

    def test_state(self) -> None:
        self.assertEqual(self.state(), ("disabled", ""))
        self.assertEqual(self.tip(), ("Link a patch CSV first", TIP_STYLE))
        self.form.vars["patch_csv"].set(str(self.path))
        self.assertEqual(self.form.patch_path, str(self.path))
        self.assertEqual(self.state(), ("normal", POINTER))
        self.assertEqual(self.tip(), ("Ready: 3 chips, 2 universes", TIP_OK_STYLE))
        self.form.set_locked(True)
        self.assertEqual(self.state(), ("disabled", ""))
        self.form.set_locked(False)
        self.assertEqual(self.state(), ("normal", POINTER))
        self.path.write_bytes(XYZ_BAD)
        self.assertTrue(self.form.reload_patch())
        self.assertEqual(self.state(), ("disabled", ""))
        self.assertEqual(self.tip(), ("Blocked: 1 error(s) in X/Y/Z/U, see log",
                                      TIP_ERROR_STYLE))
        self.assertEqual(str(self.form.tip_labels["patch_csv"].cget("style")),
                         TIP_OK_STYLE)
        self.path.write_bytes(BAD)
        self.assertTrue(self.form.reload_patch())
        self.assertEqual(self.state(), ("disabled", ""))
        self.assertEqual(self.tip(), ("Fix the patch CSV errors first", TIP_ERROR_STYLE))
        self.form._unlink_patch()
        self.assertEqual(self.form.patch_path, "")
        self.assertEqual(self.state(), ("disabled", ""))

    def test_mvr_block(self) -> None:
        b = block(self.form, "MVR")
        labels = [w for w in b.winfo_children()
                  if isinstance(w, ttk.Label) and int(str(w.grid_info()["column"])) == 0]
        labels.sort(key=lambda w: int(str(w.grid_info()["row"])))
        self.assertEqual([str(w.cget("text")) for w in labels],
                         ["MVR Folder", "MVR File"])
        self.assertEqual(self.form.mvr_file_var.get(), "-")
        self.form.vars["patch_csv"].set(str(self.path))
        self.assertEqual(self.form.mvr_file_var.get(), "p.mvr (next to the patch CSV)")
        self.form.vars["mvr_dir"].set("D:/mvr")
        self.assertEqual(self.form.mvr_file_var.get(), "p.mvr")
        self.assertEqual(self.form.get_values()["mvr_dir"], "D:/mvr")
        self.form.set_locked(True)
        self.assertEqual(str(self.form.entries["mvr_dir"].cget("state")), "disabled")
        self.assertEqual(str(self.form._mvr_browse_button.cget("state")), "disabled")

    def test_export_target(self) -> None:
        self.form.vars["patch_csv"].set(str(self.path))
        self.form._export_mvr()
        out = Path(self.tmp.name) / "out"
        self.form.vars["mvr_dir"].set(str(out))
        self.form._export_mvr()
        self.assertEqual(self.exports, [self.path.parent / "p.mvr", out / "p.mvr"])

    def test_browse_mvr(self) -> None:
        results = ["D:/mvr", ""]
        original = filedialog.askdirectory

        def fake(**kwargs: object) -> str:
            return results.pop(0)

        try:
            filedialog.askdirectory = fake
            self.form._browse_mvr()
            self.form._browse_mvr()
        finally:
            filedialog.askdirectory = original
        self.assertEqual(self.form.vars["mvr_dir"].get(), "D:/mvr")


class TestCapitalize(unittest.TestCase):
    def test_capitalize(self) -> None:
        cases = (("", ""), ("required", "Required"), ("Numbers only", "Numbers only"),
                 ("choose an output folder", "Choose an output folder"))
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(capitalize(text), expected)


if __name__ == "__main__":
    unittest.main()
