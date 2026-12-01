"""Main window and wiring for the recorder (R09).

The only tkinter layer that knows about the worker: form validation,
button states, 100 ms polling of the worker status and messages, and the
settings save on server start and on close. No printing.
"""

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from recorder.core.fields import parse_form, validate_form
from recorder.core.settings import load_settings, save_settings
from recorder.core.worker import (
    RECORDER_VERSION,
    STATE_ARMED,
    STATE_RECORDING,
    STATE_SAVING,
    Worker,
)
from recorder.ui.form import FormPanel
from recorder.ui.status_view import StatusView

POLL_MS: int = 100
TITLE: str = f"Art-Stream Recorder {RECORDER_VERSION}"
BUSY_STATES: tuple[str, ...] = (STATE_ARMED, STATE_RECORDING, STATE_SAVING)
RECORDING_STATES: tuple[str, ...] = (STATE_ARMED, STATE_RECORDING)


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
        self.server_button = ttk.Button(buttons, text="Start server", command=self.toggle_server)
        self.server_button.pack(side="left", padx=(0, 6))
        self.record_button = ttk.Button(buttons, text="Start record", command=self.toggle_record)
        self.record_button.pack(side="left")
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

        Returns False and logs why when the form is invalid or the port
        cannot be bound; the form stays unlocked then.
        """
        values = self.form.get_values()
        if self.form.refresh():
            self.status_view.log("fix the highlighted fields first")
            return False
        config = parse_form(values)
        self._save(values)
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
        """Set both button texts and states from the current worker state."""
        if self.worker is None:
            self.server_button.configure(
                text="Start server",
                state="normal" if not validate_form(self.form.get_values()) else "disabled",
            )
            self.record_button.configure(text="Start record", state="disabled")
            return
        state = state if state is not None else self.worker.status().state
        self.server_button.configure(
            text="Stop server", state="disabled" if state in BUSY_STATES else "normal"
        )
        recording = state in RECORDING_STATES
        self.record_button.configure(
            text="Stop record" if recording else "Start record",
            state="disabled" if state == STATE_SAVING else "normal",
        )
