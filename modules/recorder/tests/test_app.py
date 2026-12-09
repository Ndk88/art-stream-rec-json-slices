"""Tests for recorder.ui.app (R09)."""

import gc
import json
import socket
import tempfile
import time
import tkinter as tk
import unittest
from collections.abc import Callable
from pathlib import Path

from recorder.core.fields import DEFAULTS
from recorder.core.settings import SETTINGS_FILE
from recorder.tests.test_form import BAD, OK, SAME
from recorder.tests.test_worker import Sender
from recorder.ui.app import (
    BUTTON_COLORS,
    LOCKED,
    POINTER,
    READY,
    RECORD_START_TEXT,
    RECORD_STOP_TEXT,
    SERVER_START_TEXT,
    SERVER_STOP_TEXT,
    STOP,
    TITLE,
    RecorderApp,
    initial_geometry,
)


def free_port() -> int:
    """Ask the OS for a free UDP port on 127.0.0.1."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class AppTests(unittest.TestCase):
    """UI-level tests: a real Tk window with a withdrawn root."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.settings = self.dir / SETTINGS_FILE
        self.out = self.dir / "out"
        self.port = free_port()
        values = dict(DEFAULTS)
        values.update({"installation_name": "App Test", "sequence_name": "Run", "chips": "256",
                       "fps": "30", "duration_s": "1", "part_seconds": "1", "ip": "127.0.0.1",
                       "port": str(self.port), "output_dir": str(self.out)})
        self.settings.write_text(json.dumps(values), encoding="utf-8")
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = RecorderApp(self.root, self.settings)

    def tearDown(self) -> None:
        if self.app.worker is not None:
            self.app.worker.stop()
        try:
            self.root.after_cancel(self.app._poll_id)
            self.root.destroy()
        except tk.TclError:
            pass
        del self.app, self.root
        gc.collect()
        self._tmp.cleanup()

    def pump(self, predicate: Callable[[], bool], timeout: float = 8.0) -> bool:
        """Poll: root.update(), then the predicate, until True or timeout."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.root.update()
            if predicate():
                return True
            time.sleep(0.02)
        return predicate()

    def log(self) -> list[str]:
        """All lines of the app log."""
        return self.app.status_view.messages()

    def color(self, button: tk.Button) -> str:
        return str(button.cget("background"))

    def test_initial(self) -> None:
        self.assertEqual(self.root.title(), TITLE)
        self.assertEqual(self.app.form.entries["port"].get(), str(self.port))
        self.assertEqual(self.app.server_button.cget("text"), SERVER_START_TEXT)
        self.assertIsInstance(self.app.server_button, tk.Button)
        self.assertEqual(str(self.app.server_button.cget("image")), "")
        self.assertEqual(self.color(self.app.server_button), BUTTON_COLORS[READY][0])
        self.assertEqual(self.color(self.app.record_button), BUTTON_COLORS[LOCKED][0])
        self.assertEqual(self.app.button_font.actual("weight"), "bold")
        self.assertFalse(hasattr(self.app, "indicator"))
        self.assertEqual(self.log(), [])
        self.assertEqual(str(self.app.server_button.cget("state")), "normal")
        self.assertEqual(str(self.app.record_button.cget("state")), "disabled")

    def test_invalid_form(self) -> None:
        self.app.form.vars["sequence_name"].set("")
        self.assertEqual(str(self.app.server_button.cget("state")), "disabled")
        self.assertEqual(self.color(self.app.server_button), BUTTON_COLORS[LOCKED][0])
        self.assertFalse(self.app.start_server())
        self.assertEqual(self.log(), ["fix the highlighted fields first"])
        self.assertIsNone(self.app.worker)
        self.app.form.vars["sequence_name"].set("Run")
        self.assertEqual(self.color(self.app.server_button), BUTTON_COLORS[READY][0])

    def test_port_busy(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as busy:
            busy.bind(("127.0.0.1", self.port))
            self.assertFalse(self.app.start_server())
        self.assertTrue(
            self.log()[-1].startswith(f"error: cannot listen on 127.0.0.1:{self.port}: ")
        )
        self.assertFalse(self.app.form.locked)

    def test_record_flow(self) -> None:
        self.assertTrue(self.app.start_server())
        self.assertTrue(self.app.form.locked)
        self.assertEqual(self.app.server_button.cget("text"), SERVER_STOP_TEXT)
        self.assertEqual(self.color(self.app.server_button), BUTTON_COLORS[STOP][0])
        self.assertTrue(self.pump(lambda: any(l.startswith("listening on") for l in self.log())))
        self.assertIn("state: listening", self.log())
        self.assertEqual(self.color(self.app.record_button), BUTTON_COLORS[READY][0])
        self.app.toggle_record()
        self.assertTrue(
            self.pump(
                lambda: self.app.record_button.cget("text") == RECORD_STOP_TEXT, timeout=3.0
            )
        )
        self.assertEqual(str(self.app.server_button.cget("state")), "disabled")
        self.assertEqual(self.color(self.app.server_button), BUTTON_COLORS[LOCKED][0])
        self.assertEqual(self.color(self.app.record_button), BUTTON_COLORS[STOP][0])
        with Sender(self.app.worker.address, 5.0):
            self.assertTrue(self.pump(lambda: any(l.startswith("saved: ") for l in self.log())))
        self.assertTrue((self.out / "App_Test_Run_v1.zip").is_file())
        self.assertTrue(
            self.pump(
                lambda: self.app.record_button.cget("text") == RECORD_START_TEXT
                and str(self.app.server_button.cget("state")) == "normal",
                timeout=3.0,
            )
        )
        self.assertEqual(str(self.app.server_button.cget("state")), "normal")
        self.assertEqual(len(self.app.status_view.table.get_children()), 2)
        self.assertEqual(self.app.status_view.progress.text(), "Saved: App_Test_Run_v1.zip")
        self.app.stop_server()
        self.assertIsNone(self.app.worker)
        self.assertFalse(self.app.form.locked)
        self.assertEqual(self.app.status_view.table.get_children(), ())
        self.assertEqual(self.app.status_view.line_var.get(), "server stopped")
        self.assertEqual(self.app.status_view.progress.text(), "")
        self.assertEqual(self.log()[-2:], ["stopped", "state: stopped"])
        states = [l for l in self.log() if l.startswith("state: ")]
        self.assertEqual(states[0], "state: listening")
        self.assertIn("state: recording", states)
        for first, second in zip(states, states[1:]):
            self.assertNotEqual(first, second)

    def test_initial_geometry(self) -> None:
        self.assertEqual(initial_geometry(1920, 1080), "1600x950")
        self.assertEqual(initial_geometry(1366, 768), "1286x648")
        self.assertEqual(initial_geometry(2560, 1440), "1600x950")

    def test_button_colors(self) -> None:
        self.assertEqual(set(BUTTON_COLORS), {READY, STOP, LOCKED})
        self.assertEqual(len({BUTTON_COLORS[kind][0] for kind in (READY, STOP, LOCKED)}), 3)

    def test_buttons_in_blocks(self) -> None:
        self.assertIs(self.app.record_button.master, self.app.form.record_slot)
        self.assertIs(self.app.server_button.master, self.app.form.server_slot)
        for button in (self.app.record_button, self.app.server_button):
            self.assertEqual(button.pack_info()["fill"], "x")
            self.assertEqual(int(str(button.cget("pady"))), 6)

    def test_right_column(self) -> None:
        right = self.app.status_view.master
        self.assertEqual(right.winfo_children(), [self.app.status_view])

    def test_title(self) -> None:
        self.assertEqual(self.app.root.title(), "Art-Stream Recorder 0.1.3")

    def test_close_saves_settings(self) -> None:
        self.app.form.vars["chips"].set("300")
        self.app.close()
        saved = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(saved["chips"], "300")

    def test_close_stops_worker(self) -> None:
        self.assertTrue(self.app.start_server())
        worker = self.app.worker
        self.assertIsNotNone(worker)
        self.app.close()
        self.assertIsNone(self.app.worker)
        self.assertEqual(worker.status().state, "stopped")

    def test_output_folder_is_a_file(self) -> None:
        file_path = self.dir / "not_a_folder"
        file_path.write_bytes(b"data")
        self.app.form.vars["output_dir"].set(str(file_path))
        self.assertFalse(self.app.start_server())
        self.assertTrue(self.log()[-1].startswith("error: output folder: "))
        self.assertIsNone(self.app.worker)
        self.assertFalse(self.app.form.locked)

    def test_missing_output_folder_is_created(self) -> None:
        self.assertFalse(self.out.exists())
        self.assertTrue(self.app.start_server())
        self.assertTrue(self.out.is_dir())

    def test_worker_dies(self) -> None:
        self.assertTrue(self.app.start_server())
        self.assertTrue(self.pump(lambda: any(l.startswith("listening on") for l in self.log())))
        worker = self.app.worker
        self.assertIsNotNone(worker)
        worker.stop()
        self.assertTrue(self.pump(lambda: self.app.worker is None, timeout=3.0))
        self.assertIn("server stopped unexpectedly", self.log())
        self.assertFalse(self.app.form.locked)
        self.assertEqual(self.app.server_button.cget("text"), SERVER_START_TEXT)
        self.assertEqual(self.app.status_view.table.get_children(), ())
        self.assertEqual(self.app.status_view.line_var.get(), "server stopped")

    def test_hover(self) -> None:
        button = self.app.server_button
        self.assertNotEqual(button.bind("<Enter>"), "")
        self.assertNotEqual(button.bind("<Leave>"), "")
        self.assertEqual(self.color(button), BUTTON_COLORS[READY][0])
        self.app._hover(button, True)
        self.assertEqual(self.color(button), BUTTON_COLORS[READY][1])
        self.app._update_buttons()
        self.assertEqual(self.color(button), BUTTON_COLORS[READY][1])
        self.app._hover(button, False)
        self.assertEqual(self.color(button), BUTTON_COLORS[READY][0])
        self.app._hover(self.app.record_button, True)
        self.assertEqual(self.color(self.app.record_button), BUTTON_COLORS[LOCKED][0])

    def test_cursor(self) -> None:
        self.assertEqual(str(self.app.server_button.cget("cursor")), POINTER)
        self.assertEqual(str(self.app.record_button.cget("cursor")), "")
        self.app.form.vars["sequence_name"].set("")
        self.assertEqual(str(self.app.server_button.cget("cursor")), "")


class PatchAppTests(unittest.TestCase):
    """App tests with a patch CSV linked in the settings (R29)."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.settings = self.dir / SETTINGS_FILE
        self.out = self.dir / "out"
        self.port = free_port()
        values = dict(DEFAULTS)
        values.update({"installation_name": "App Test", "sequence_name": "Run", "chips": "256",
                       "fps": "30", "duration_s": "1", "part_seconds": "1", "ip": "127.0.0.1",
                       "port": str(self.port), "output_dir": str(self.out)})
        self.patch_csv = self.dir / "p.csv"
        self.patch_csv.write_bytes(OK)
        values["patch_csv"] = str(self.patch_csv)
        self.settings.write_text(json.dumps(values), encoding="utf-8")
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = RecorderApp(self.root, self.settings)

    def tearDown(self) -> None:
        if self.app.worker is not None:
            self.app.worker.stop()
        try:
            self.root.after_cancel(self.app._poll_id)
            self.root.destroy()
        except tk.TclError:
            pass
        del self.app, self.root
        gc.collect()
        self._tmp.cleanup()

    def log(self) -> list[str]:
        """All lines of the app log."""
        return self.app.status_view.messages()

    def test_patch_logged_at_start(self) -> None:
        self.assertEqual(
            self.log()[:3],
            [
                "patch p.csv: 3 chips, 2 universes (U1-U2), 1-2 chips/universe",
                "patch: U1: 2 chips, C1-C8",
                "patch: U2: 1 chips, C1-C4",
            ],
        )
        self.assertEqual(self.app.server_button.kind, READY)

    def test_unlink_logged(self) -> None:
        self.app.form._unlink_patch()
        self.assertEqual(self.log()[-1], "patch CSV unlinked: manual mapping")

    def test_unchanged_on_start(self) -> None:
        self.assertTrue(self.app.start_server())
        self.assertNotIn("patch CSV changed on disk, reloaded", self.log())

    def test_changed_on_start(self) -> None:
        self.patch_csv.write_bytes(SAME)
        self.assertTrue(self.app.start_server())
        lines = self.log()
        index = lines.index("patch CSV changed on disk, reloaded")
        self.assertEqual(
            lines[index + 1], "patch p.csv: 2 chips, 2 universes (U1-U2), 1 chips/universe"
        )
        self.assertEqual(self.app.worker.config.layout.chips, 2)
        self.assertEqual(self.app.worker.config.layout.source, "p.csv")

    def test_bad_on_start(self) -> None:
        self.patch_csv.write_bytes(BAD)
        self.assertFalse(self.app.start_server())
        self.assertIn("error: patch: row 2: CHIP_ID 2, expected 1", self.log())
        self.assertEqual(self.log()[-1], "fix the highlighted fields first")
        self.app._update_buttons()
        self.assertEqual(self.app.server_button.kind, LOCKED)

    def test_export_mvr(self) -> None:
        target = self.dir / "p.mvr"
        self.assertTrue(self.app.export_mvr(target))
        self.assertTrue(target.is_file())
        self.assertEqual(self.log()[-1], "saved: p.mvr (MVR 1.5): 3 chips, 2 universes")

    def test_export_mvr_errors(self) -> None:
        target = self.dir / "p.mvr"
        self.patch_csv.write_bytes(b"CHIP_ID,X,Y,Z,U,C\n1,a,0,0,1,1\n")
        self.assertFalse(self.app.export_mvr(target))
        self.assertFalse(target.exists())
        lines = self.log()
        index = lines.index("patch CSV changed on disk, reloaded")
        self.assertEqual(
            lines[index + 1:],
            [
                "patch p.csv: 1 chips, 1 universes (U1), 1 chips/universe",
                "patch: U1: 1 chips, C1-C4",
                "warning: mvr export blocked: 1 error(s) in X/Y/Z/U",
                "warning: mvr: row 2: X 'a' is not a number",
                "error: mvr p.mvr not saved: 1 error(s)",
                "error: mvr: row 2: X 'a' is not a number",
            ],
        )

    def test_export_mvr_replaced(self) -> None:
        target = self.dir / "p.mvr"
        self.assertTrue(self.app.export_mvr(target))
        self.assertTrue(self.app.export_mvr(target))
        self.assertEqual(
            self.log()[-1], "saved: p.mvr (MVR 1.5, replaced): 3 chips, 2 universes"
        )

    def test_xyz_errors_do_not_block_recording(self) -> None:
        self.patch_csv.write_bytes(b"CHIP_ID,X,Y,Z,U,C\n1,a,0,0,1,1\n")
        self.assertTrue(self.app.start_server())
        self.assertIn("warning: mvr export blocked: 1 error(s) in X/Y/Z/U", self.log())


if __name__ == "__main__":
    unittest.main()
