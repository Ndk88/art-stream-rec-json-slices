"""Input form panel for the recorder (R07).

Thin tkinter layer: the form only shows fields, filters typing and shows the
error messages and the calculated summary line produced by recorder.core.fields.
"""

import tkinter as tk
from collections.abc import Callable, Mapping
from tkinter import filedialog, ttk

from recorder.core.fields import (
    DEFAULTS,
    allow_digits_input,
    allow_ip_input,
    allow_name_input,
    allow_text_input,
    summary_line,
    universe_hint,
    validate_form,
)

TEXT, NAME, DIGITS, IP, PATH = "text", "name", "digits", "ip", "path"
FPS_PRESETS: tuple[str, ...] = ("30", "60")
FPS_CUSTOM: str = "custom"
ERROR_COLOR: str = "#c62828"
SUMMARY_WRAP: int = 440
SECTIONS = (                       # (title, ((key, label, kind), ...)), in this order
    ("Show", (("installation_name", "Installation name", NAME), ("chips_tag", "Chips tag", TEXT),
              ("chips", "Chips count", DIGITS), ("sequence_name", "Sequence name", NAME),
              ("sequence_version", "Sequence version", DIGITS),
              ("duration_s", "Duration, s (0 = manual stop)", DIGITS),
              ("part_seconds", "Part length, s", DIGITS), ("developer_notes", "Developer notes", TEXT))),
    ("Input mapping", (("start_universe", "Start universe (port-address)", DIGITS),
                       ("start_channel", "Start channel", DIGITS),
                       ("chips_per_universe", "Chips per universe (0 = auto)", DIGITS))),
    ("Network", (("ip", "Listen IP", IP), ("port", "UDP port", DIGITS))),
)
FILTERS: dict[str, Callable[[str], bool]] = {
    TEXT: allow_text_input, NAME: allow_name_input, DIGITS: allow_digits_input,
    IP: allow_ip_input,
}


class FormPanel(ttk.Frame):
    """The recorder input form: sections, typing filters, errors and summary line."""

    def __init__(self, master: tk.Misc, values: Mapping[str, str],
                 on_change: Callable[[], None] | None = None) -> None:
        super().__init__(master)
        self.vars: dict[str, tk.StringVar] = {}
        self.entries: dict[str, ttk.Entry] = {}
        self.error_labels: dict[str, ttk.Label] = {}
        self.summary_var = tk.StringVar(self, value="")
        self.hint_var = tk.StringVar(self, value="")
        self.fps_choice = tk.StringVar(self, value=FPS_PRESETS[-1])
        self.locked: bool = False
        self.on_change: Callable[[], None] | None = None
        self._loading: bool = False
        self._loop_blend_var = tk.StringVar(self, value="0")
        self._checkboxes: list[ttk.Checkbutton] = []
        self._radios: list[ttk.Radiobutton] = []

        for key in DEFAULTS:
            if key != "fps":
                self.vars[key] = tk.StringVar(self, value="")
        self.vars["fps_custom"] = tk.StringVar(self, value="")
        for variable in (*self.vars.values(), self.fps_choice):
            variable.trace_add("write", lambda *_: self._changed())

        self._build()
        self.set_values(values)
        self.on_change = on_change

    def _build(self) -> None:
        """Create the layout blocks, top to bottom."""
        for title, fields in SECTIONS:
            block = ttk.LabelFrame(self, text=title)
            block.pack(fill="x", padx=4, pady=2)
            if title == "Show":
                self._build_show(block, fields)
            elif title == "Input mapping":
                self._build_mapping(block, fields)
            else:
                self._build_network(block, fields)
        self._build_post_processing()
        self._build_output_folder()
        self.summary_label = ttk.Label(self, textvariable=self.summary_var,
                                       wraplength=SUMMARY_WRAP, justify="left")
        self.summary_label.pack(fill="x", padx=6, pady=(4, 2))

    def _field_row(self, block: ttk.LabelFrame, row: int, key: str, label: str, kind: str) -> None:
        """One row: label, filtered entry, error label."""
        ttk.Label(block, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8))
        entry = ttk.Entry(block, textvariable=self.vars[key], width=20)
        if kind in FILTERS:
            self._set_filter(entry, kind)
        entry.grid(row=row, column=1, sticky="we")
        error = ttk.Label(block, text="")
        error.grid(row=row, column=2, sticky="w", padx=(8, 0))
        self.entries[key] = entry
        self.error_labels[key] = error
        block.columnconfigure(1, weight=1)

    def _set_filter(self, entry: ttk.Entry, kind: str) -> None:
        """Attach the typing filter so wrong characters cannot be entered."""
        entry.configure(validate="key", validatecommand=(self.register(FILTERS[kind]), "%P"))

    def _build_show(self, block: ttk.LabelFrame, fields: tuple) -> None:
        for row, (key, label, kind) in enumerate(fields):
            self._field_row(block, row, key, label, kind)
        row = len(fields)
        ttk.Label(block, text="FPS").grid(row=row, column=0, sticky="w", padx=(0, 8))
        fps_frame = ttk.Frame(block)
        fps_frame.grid(row=row, column=1, sticky="w")
        for choice in (*FPS_PRESETS, FPS_CUSTOM):
            radio = ttk.Radiobutton(fps_frame, text=choice, value=choice, variable=self.fps_choice)
            radio.pack(side="left", padx=(0, 6))
            self._radios.append(radio)
        entry = ttk.Entry(fps_frame, textvariable=self.vars["fps_custom"], width=5)
        self._set_filter(entry, DIGITS)
        entry.pack(side="left")
        self.entries["fps_custom"] = entry
        error = ttk.Label(block, text="")
        error.grid(row=row, column=2, sticky="w", padx=(8, 0))
        self.error_labels["fps"] = error

    def _build_mapping(self, block: ttk.LabelFrame, fields: tuple) -> None:
        for row, (key, label, kind) in enumerate(fields):
            self._field_row(block, row, key, label, kind)
        ttk.Label(block, textvariable=self.hint_var).grid(row=0, column=3, sticky="w", padx=(8, 0))

    def _build_network(self, block: ttk.LabelFrame, fields: tuple) -> None:
        for row, (key, label, kind) in enumerate(fields):
            self._field_row(block, row, key, label, kind)
        check = ttk.Checkbutton(block, text="Wait for complete source frames",
                                variable=self.vars["wait_complete"], onvalue="1", offvalue="0")
        check.grid(row=len(fields), column=0, columnspan=3, sticky="w")
        self._checkboxes.append(check)

    def _build_post_processing(self) -> None:
        block = ttk.LabelFrame(self, text="Post-processing")
        block.pack(fill="x", padx=4, pady=2)
        check = ttk.Checkbutton(block, text="Skip first frames",
                                variable=self.vars["skip_enabled"], onvalue="1", offvalue="0")
        check.grid(row=0, column=0, sticky="w")
        self._checkboxes.append(check)
        entry = ttk.Entry(block, textvariable=self.vars["skip_frames"], width=10)
        self._set_filter(entry, DIGITS)
        entry.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.entries["skip_frames"] = entry
        error = ttk.Label(block, text="")
        error.grid(row=0, column=2, sticky="w", padx=(8, 0))
        self.error_labels["skip_frames"] = error
        loop_blend = ttk.Checkbutton(block, text="Loop blend (in development)",
                                     variable=self._loop_blend_var, state="disabled")
        loop_blend.grid(row=1, column=0, sticky="w")
        self._loop_blend_check = loop_blend

    def _build_output_folder(self) -> None:
        block = ttk.LabelFrame(self, text="Output folder")
        block.pack(fill="x", padx=4, pady=2)
        entry = ttk.Entry(block, textvariable=self.vars["output_dir"], width=40)
        entry.grid(row=0, column=0, sticky="we")
        self.entries["output_dir"] = entry
        self._browse_button = ttk.Button(block, text="Browse...", command=self._browse)
        self._browse_button.grid(row=0, column=1, padx=(8, 0))
        error = ttk.Label(block, text="")
        error.grid(row=1, column=0, columnspan=2, sticky="w")
        self.error_labels["output_dir"] = error
        block.columnconfigure(0, weight=1)

    def _browse(self) -> None:
        """Open the folder picker and store the chosen path."""
        chosen = filedialog.askdirectory(parent=self)
        if chosen:
            self.vars["output_dir"].set(chosen)

    # --- behaviour -----------------------------------------------------------

    def _changed(self) -> None:
        """Trace callback: keep the fps entry state fresh, refresh, notify."""
        if self._loading:
            return
        if not self.locked:
            self._apply_fps_custom_state()
        self.refresh()
        if self.on_change is not None:
            self.on_change()

    def _apply_fps_custom_state(self) -> None:
        """The fps_custom entry is editable only when the choice is 'custom'."""
        state = "normal" if self.fps_choice.get() == FPS_CUSTOM else "disabled"
        self.entries["fps_custom"].configure(state=state)

    def get_values(self) -> dict[str, str]:
        """All form values as a dict with exactly the DEFAULTS keys in DEFAULTS order."""
        choice = self.fps_choice.get()
        fps = choice if choice in FPS_PRESETS else self.vars["fps_custom"].get()
        return {key: (fps if key == "fps" else self.vars[key].get()) for key in DEFAULTS}

    def set_values(self, values: Mapping[str, str]) -> None:
        """Fill the form from values (missing keys take DEFAULTS); one on_change call."""
        self._loading = True
        for key, default in DEFAULTS.items():
            value = values.get(key, default)
            if key == "fps":
                if value in FPS_PRESETS:
                    self.fps_choice.set(value)
                    self.vars["fps_custom"].set("")
                else:
                    self.fps_choice.set(FPS_CUSTOM)
                    self.vars["fps_custom"].set(value)
            else:
                self.vars[key].set(value)
        self._loading = False
        self._changed()

    def refresh(self) -> dict[str, str]:
        """Re-run validation; show error labels, the universe hint and the summary."""
        errors = validate_form(self.get_values())
        for key, label in self.error_labels.items():
            message = errors.get(key, "")
            if message:
                label.configure(text=message, foreground=ERROR_COLOR)
            else:
                label.configure(text="")
        self.hint_var.set(universe_hint(self.vars["start_universe"].get()))
        self.summary_var.set(summary_line(self.get_values()))
        return errors

    def set_locked(self, locked: bool) -> None:
        """Enable or disable all inputs; the Loop blend checkbox stays always disabled."""
        self.locked = locked
        state = "disabled" if locked else "normal"
        for entry in self.entries.values():
            entry.configure(state=state)
        for widget in (*self._checkboxes, *self._radios, self._browse_button):
            widget.configure(state=state)
        self._loop_blend_check.configure(state="disabled")
        if not locked:
            self._apply_fps_custom_state()
