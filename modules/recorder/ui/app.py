"""Main window and wiring for the recorder (R09).

The only tkinter layer that knows about the worker: form validation,
button states, 100 ms polling of the worker status and messages, and the
settings save on server start and on close. No printing.
"""

import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

from recorder.core.fields import parse_form, validate_form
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
SERVER_START_TEXT: str = "\u25B6  Start server"
SERVER_STOP_TEXT: str = "\u25A0  Stop server"
RECORD_START_TEXT: str = "\u25CF  Start record"
RECORD_STOP_TEXT: str = "\u25A0  Stop record"
BUTTON_STYLE: str = "Big.TButton"
INDICATOR_SIZE: int = 22
STATE_COLORS: dict[str, str] = {
    "stopped": "#9e9e9e",
    "listening": "#2e7d32",
    "armed": "#f9a825",
    "recording": "#c62828",
    "saving": "#1565c0",
}


def indicator_color(state: str) -> str:
    """Return the indicator dot color for a worker state (unknown -> stopped)."""
    return STATE_COLORS.get(state, STATE_COLORS["stopped"])


class RecorderApp:
    """Main window: form, Start/Stop server + Start/Stop record buttons, status view."""

    def __init__(self, root: tk.Tk, settings_path: Path) -> None:
        """Build the window, load settings into the form, start polling."""
        self.root: tk.Tk = root
        self.settings_path: Path = settings_path
        self.worker: Worker | None = None
        self.form = FormPanel(root, load_settings(settings_path), on_change=self._update_buttons)
        self.form.grid(row=0, column=0, sticky="nsw", padx=4, pady=4)
        right = ttk.Frame(root)  # right column: button row on top, status view below
        right.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
        buttons = ttk.Frame(right)
        buttons.pack(fill="x")
        self.button_font = tkfont.nametofont("TkDefaultFont").copy()  # keep referenced!
        self.button_font.configure(size=int(self.button_font.actual("size")) + 3, weight="bold")
        ttk.Style(root).configure(BUTTON_STYLE, font=self.button_font, padding=(14, 6))
        self.server_button = ttk.Button(
            buttons, text=SERVER_START_TEXT, style=BUTTON_STYLE, command=self.toggle_server
        )
        self.server_button.pack(side="left", padx=(0, 6))
        self.record_button = ttk.Button(
            buttons, text=RECORD_START_TEXT, style=BUTTON_STYLE, command=self.toggle_record
        )
        self.record_button.pack(side="left", padx=(0, 12))
        self.indicator = tk.Canvas(
            buttons,
            width=INDICATOR_SIZE,
            height=INDICATOR_SIZE,
            highlightthickness=0,
            background=root.cget("background"),
        )
        self._dot = self.indicator.create_oval(
            2, 2, INDICATOR_SIZE - 2, INDICATOR_SIZE - 2, outline="",
            fill=indicator_color("stopped"),
        )
        self.indicator.pack(side="left")
        self.state_var = tk.StringVar(root, value="stopped")
        state_label = ttk.Label(buttons, textvariable=self.state_var, font=self.button_font)
        state_label.pack(side="left", padx=(6, 0))
        self.status_view = StatusView(right)
        self.status_view.pack(fill="both", expand=True, pady=(4, 0))
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)
        root.title(TITLE)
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
        values = self.form.get_values()
        if self.form.refresh():
            self.status_view.log("fix the highlighted fields first")
            return False
        config = parse_form(values)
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
        self._update_buttons()

    def toggle_record(self) -> None:
        """Start or stop the current recording via the worker."""
        if self.worker is None:
            return
        if self.worker.status().state in RECORDING_STATES:
            self.worker.stop_record()
        else:
            self.worker.start_record()

    def close(self) -> None:
        """Save settings, stop the worker, destroy the window."""
        self._save(self.form.get_values())
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        self.root.after_cancel(self._poll_id)
        self.root.destroy()

    # --- internals -----------------------------------------------------------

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
            self._update_buttons()
        self._poll_id = self.root.after(POLL_MS, self._poll)

    def _poll_once(self) -> None:
        """Push the worker status and messages into the status view."""
        if self.worker is None:
            return
        status = self.worker.status()
        self.status_view.show(status)
        for line in self.worker.take_messages():
            self.status_view.log(line)
        self._update_buttons(status.state)

    def _update_buttons(self, state: str | None = None) -> None:
        """Set both button texts/states and the state indicator dot."""
        if self.worker is None:
            self.server_button.configure(
                text=SERVER_START_TEXT,
                state="normal" if not validate_form(self.form.get_values()) else "disabled",
            )
            self.record_button.configure(text=RECORD_START_TEXT, state="disabled")
            self._show_state("stopped")
            return
        state = state if state is not None else self.worker.status().state
        self.server_button.configure(
            text=SERVER_STOP_TEXT, state="disabled" if state in BUSY_STATES else "normal"
        )
        recording = state in RECORDING_STATES
        self.record_button.configure(
            text=RECORD_STOP_TEXT if recording else RECORD_START_TEXT,
            state="disabled" if state == STATE_SAVING else "normal",
        )
        self._show_state(state)

    def _show_state(self, state: str) -> None:
        """Set the indicator dot color and the state word next to it."""
        self.indicator.itemconfigure(self._dot, fill=indicator_color(state))
        self.state_var.set(state)
