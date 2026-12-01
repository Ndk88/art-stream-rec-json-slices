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
from recorder.tests.test_worker import Sender
from recorder.ui.app import (
    BUTTON_STYLE,
    RECORD_START_TEXT,
    RECORD_STOP_TEXT,
    SERVER_START_TEXT,
    SERVER_STOP_TEXT,
    STATE_COLORS,
    TITLE,
    RecorderApp,
    indicator_color,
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
        return self.app.status_view.log_lines()

    def dot_color(self) -> str:
        return str(self.app.indicator.itemcget(self.app._dot, "fill"))

    def test_initial(self) -> None:
        self.assertEqual(self.root.title(), TITLE)
        self.assertEqual(self.app.form.entries["port"].get(), str(self.port))
        self.assertEqual(self.app.server_button.cget("text"), SERVER_START_TEXT)
        self.assertEqual(str(self.app.server_button.cget("style")), BUTTON_STYLE)
        self.assertEqual(self.app.button_font.actual("weight"), "bold")
        self.assertEqual(self.app.state_var.get(), "stopped")
        self.assertEqual(self.dot_color(), STATE_COLORS["stopped"])
        self.assertEqual(str(self.app.server_button.cget("state")), "normal")
        self.assertEqual(str(self.app.record_button.cget("state")), "disabled")

    def test_invalid_form(self) -> None:
        self.app.form.vars["sequence_name"].set("")
        self.assertEqual(str(self.app.server_button.cget("state")), "disabled")
        self.assertFalse(self.app.start_server())
        self.assertEqual(self.log(), ["fix the highlighted fields first"])
        self.assertIsNone(self.app.worker)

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
        self.assertTrue(self.pump(lambda: any(l.startswith("listening on") for l in self.log())))
        self.app.toggle_record()
        self.assertTrue(
            self.pump(
                lambda: self.app.record_button.cget("text") == RECORD_STOP_TEXT, timeout=3.0
            )
        )
        self.assertEqual(str(self.app.server_button.cget("state")), "disabled")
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
        self.app.stop_server()
        self.assertIsNone(self.app.worker)
        self.assertFalse(self.app.form.locked)
        self.assertEqual(self.log()[-1], "stopped")

    def test_indicator_color(self) -> None:
        for state in ("stopped", "listening", "armed", "recording", "saving"):
            self.assertEqual(indicator_color(state), STATE_COLORS[state])
        self.assertEqual(indicator_color("weird"), STATE_COLORS["stopped"])
        self.assertEqual(len(set(STATE_COLORS.values())), len(STATE_COLORS))

    def test_indicator_follows_server(self) -> None:
        self.assertTrue(self.app.start_server())
        self.assertTrue(self.pump(lambda: self.app.state_var.get() == "listening", timeout=3.0))
        self.assertEqual(self.dot_color(), STATE_COLORS["listening"])
        self.app.stop_server()
        self.assertEqual(self.app.state_var.get(), "stopped")
        self.assertEqual(self.dot_color(), STATE_COLORS["stopped"])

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


if __name__ == "__main__":
    unittest.main()
