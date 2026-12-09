"""Main window and wiring for the recorder (R09).

The only tkinter layer that knows about the worker: form validation,
button states, 100 ms polling of the worker status and messages, and the
settings save on server start and on close. No printing.
"""

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

from recorder.core.fields import parse_form, validate_form
from recorder.core.mvr_export import export_mvr, mvr_log_lines
from recorder.core.patch_csv import PatchResult, patch_log_lines
from recorder.core.settings import load_settings, save_settings
from recorder.core.worker import (
    RECORDER_VERSION,
    STATE_ARMED,
    STATE_RECORDING,
    STATE_SAVING,
    Worker,
    prepare_output_dir,
)
from recorder.ui.form import FormPanel
from recorder.ui.status_view import StatusView

POLL_MS: int = 100
TITLE: str = f"Art-Stream Recorder {RECORDER_VERSION}"
BUSY_STATES: tuple[str, ...] = (STATE_ARMED, STATE_RECORDING, STATE_SAVING)
RECORDING_STATES: tuple[str, ...] = (STATE_ARMED, STATE_RECORDING)
SERVER_START_TEXT: str = "Start server"
SERVER_STOP_TEXT: str = "Stop server"
RECORD_START_TEXT: str = "Start record"
RECORD_STOP_TEXT: str = "Stop record"
READY, STOP, LOCKED = "ready", "stop", "locked"
BUTTON_COLORS: dict[str, tuple[str, str]] = {  # kind -> (background, background under the mouse)
    READY: ("#2e7d32", "#43a047"),    # green: can be started
    STOP: ("#c62828", "#e53935"),     # red: running, press to stop
    LOCKED: ("#9e9e9e", "#9e9e9e"),   # grey: not available now
}
POINTER: str = "hand2"
BUTTON_WIDTH: int = 14
WINDOW_SIZE: tuple[int, int] = (1600, 950)


def initial_geometry(screen_width: int, screen_height: int) -> str:
    """Window size: WINDOW_SIZE capped by the screen (minus desktop margins)."""
    return f"{min(WINDOW_SIZE[0], screen_width - 80)}x{min(WINDOW_SIZE[1], screen_height - 120)}"


class RecorderApp:
    """Main window: form, Start/Stop server + Start/Stop record buttons, status view."""

    def __init__(self, root: tk.Tk, settings_path: Path) -> None:
        """Build the window, load settings into the form, start polling."""
        self.root: tk.Tk = root
        self.settings_path: Path = settings_path
        self.worker: Worker | None = None
        self.form = FormPanel(root, load_settings(settings_path), on_change=self._update_buttons)
        self.form.grid(row=0, column=0, sticky="nsw", padx=4, pady=4)
        right = ttk.Frame(root)  # right column: only the status view
        right.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
        self.button_font = tkfont.nametofont("TkDefaultFont").copy()  # keep referenced!
        self.button_font.configure(size=int(self.button_font.actual("size")) + 3, weight="bold")
        self.record_button = self._make_button(
            self.form.record_slot, RECORD_START_TEXT, self.toggle_record
        )
        self.record_button.pack(fill="x")
        self.server_button = self._make_button(
            self.form.server_slot, SERVER_START_TEXT, self.toggle_server
        )
        self.server_button.pack(fill="x")
        self._last_state = "stopped"
        self.status_view = StatusView(right)
        self.status_view.pack(fill="both", expand=True)
        self.form.on_patch = self._log_patch
        self.form.on_export = self.export_mvr
        if self.form.patch is not None:  # the CSV from settings.json was loaded before the log existed
            self._log_patch(self.form.patch)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)
        root.title(TITLE)
        root.geometry(initial_geometry(root.winfo_screenwidth(), root.winfo_screenheight()))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._update_buttons()
        self._poll_id = root.after(POLL_MS, self._poll)

    def toggle_server(self) -> None:
        """Start or stop the server (the worker)."""
        if self.worker is None:
            self.start_server()
        else:
            self.stop_server()

    def start_server(self) -> bool:
        """Validate the form, save settings, create and start the worker.

        Returns False and logs why when the form is invalid, the output
        folder is unusable, or the port cannot be bound; the form stays
        unlocked then.
        """
        if self.form.reload_patch():
            self.status_view.log("patch CSV changed on disk, reloaded")
            self._log_patch(self.form.patch)
        values = self.form.get_values()
        if self.form.refresh():
            self.status_view.log("fix the highlighted fields first")
            return False
        config = parse_form(values, self.form.patch)
        self._save(values)
        try:
            prepare_output_dir(config.output_dir)
        except OSError as exc:
            self.status_view.log(f"error: output folder: {exc}")
            return False
        worker = Worker(config)
        try:
            worker.start()
        except OSError as exc:
            self.status_view.log(f"error: cannot listen on {config.ip}:{config.port}: {exc}")
            return False
        self.worker = worker
        self.form.set_locked(True)
        self._poll_once()
        return True

    def stop_server(self) -> None:
        """Stop the worker, unlock the form, refresh the buttons."""
        if self.worker is not None:
            self.worker.stop()
            self._poll_once()
            self.worker = None
        self.form.set_locked(False)
        self.status_view.clear()
        self._update_buttons()

    def toggle_record(self) -> None:
        """Start or stop the current recording via the worker."""
        if self.worker is None:
            return
        if self.worker.status().state in RECORDING_STATES:
            self.worker.stop_record()
        else:
            self.worker.start_record()

    def export_mvr(self, target: Path) -> bool:
        """Write the linked patch as an MVR file to target; log the result."""
        if self.form.reload_patch():
            self.status_view.log("patch CSV changed on disk, reloaded")
            self._log_patch(self.form.patch)
        if self.form.patch is None:
            return False
        result = export_mvr(self.form.patch, target, RECORDER_VERSION)
        for line in mvr_log_lines(result):
            self.status_view.log(line)
        return not result.errors

    def close(self) -> None:
        """Save settings, stop the worker, destroy the window."""
        self._save(self.form.get_values())
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        self.root.after_cancel(self._poll_id)
        self.root.destroy()

    # --- internals -----------------------------------------------------------

    def _log_patch(self, patch: PatchResult | None) -> None:
        """Log the loaded patch (summary, universes, warnings or errors) or an unlink."""
        if patch is None:
            self.status_view.log("patch CSV unlinked: manual mapping")
            return
        for line in patch_log_lines(patch):
            self.status_view.log(line)

    def _save(self, values: dict[str, str]) -> None:
        """Save settings; an OSError only goes to the log."""
        try:
            save_settings(self.settings_path, values)
        except OSError as exc:
            self.status_view.log(f"cannot save settings: {exc}")

    def _poll(self) -> None:
        """Poll tick: refresh from the worker, then reschedule."""
        self._poll_once()
        if self.worker is not None and not self.worker.is_alive():
            self.worker = None
            self.form.set_locked(False)
            self.status_view.log("server stopped unexpectedly")
            self.status_view.clear()
            self._update_buttons()
        self._poll_id = self.root.after(POLL_MS, self._poll)

    def _poll_once(self) -> None:
        """Push the worker status and messages into the status view."""
        if self.worker is None:
            return
        status = self.worker.status()
        for line in self.worker.take_messages():
            self.status_view.log(line)
        self.status_view.show(status)
        self._update_buttons(status.state)

    def _update_buttons(self, state: str | None = None) -> None:
        """Paint both buttons for the current worker state and log state changes."""
        if self.worker is None:
            kind = READY if not validate_form(self.form.get_values(), self.form.patch) else LOCKED
            self._paint(self.server_button, SERVER_START_TEXT, kind)
            self._paint(self.record_button, RECORD_START_TEXT, LOCKED)
            self._log_state("stopped")
            return
        state = state if state is not None else self.worker.status().state
        self._paint(
            self.server_button,
            SERVER_STOP_TEXT,
            LOCKED if state in BUSY_STATES else STOP,
        )
        if state in RECORDING_STATES:
            self._paint(self.record_button, RECORD_STOP_TEXT, STOP)
        else:
            self._paint(
                self.record_button,
                RECORD_START_TEXT,
                LOCKED if state == STATE_SAVING else READY,
            )
        self._log_state(state)

    def _log_state(self, state: str) -> None:
        """Log a state change once per change (the initial 'stopped' is not logged)."""
        if state != self._last_state:
            self._last_state = state
            self.status_view.log(f"state: {state}")

    def _make_button(self, parent: tk.Misc, text: str, command: Callable[[], None]) -> tk.Button:
        """Create a classic tk.Button (ttk buttons cannot be colored on Windows)."""
        button = tk.Button(
            parent,
            text=text,
            command=command,
            font=self.button_font,
            width=BUTTON_WIDTH,
            foreground="white",
            disabledforeground="#eeeeee",
            relief="flat",
            padx=10,
            pady=6,
        )
        button.kind = ""  # not painted yet
        button.bind("<Enter>", lambda event: self._hover(button, True))
        button.bind("<Leave>", lambda event: self._hover(button, False))
        return button

    def _hover(self, button: tk.Button, inside: bool) -> None:
        """Lighten (or restore) a READY/STOP button under the mouse."""
        kind = button.kind
        if kind in (READY, STOP):
            button.configure(background=BUTTON_COLORS[kind][1] if inside else BUTTON_COLORS[kind][0])

    def _paint(self, button: tk.Button, text: str, kind: str) -> None:
        """Set the button text, its ready/stop/locked colors and the cursor."""
        if button.kind == kind and str(button.cget("text")) == text:
            return  # a repaint must not remove the hover color
        background, active = BUTTON_COLORS[kind]
        button.kind = kind
        button.configure(
            text=text,
            background=background,
            activebackground=active,
            activeforeground="white",
            state="disabled" if kind == LOCKED else "normal",
            cursor="" if kind == LOCKED else POINTER,
        )
