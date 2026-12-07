"""Input form panel for the recorder (R07; tip column per ARCHITECTURE 12.2).

Thin tkinter layer: the form only shows fields, filters typing and shows the
grey tip texts, error messages, the output file name and the calculated
summary line produced by recorder.core.fields and recorder.core.tips.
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
    validate_form,
)
from recorder.core.tips import field_tip, output_file_name
from recorder.core.writer import COMPRESSION_LABELS, COMPRESSION_METHODS

TEXT, NAME, DIGITS, IP, PATH = "text", "name", "digits", "ip", "path"
FPS_PRESETS: tuple[str, ...] = ("30", "60")
FPS_CUSTOM: str = "custom"
ERROR_COLOR: str = "#c62828"
LABEL_WIDTH: int = 20
ENTRY_WIDTH: int = 32
TIP_WIDTH: int = 50
SUMMARY_WRAP: int = 700
TIP_STYLE: str = "Tip.TLabel"
TIP_ERROR_STYLE: str = "TipError.TLabel"
TIP_BACKGROUND: str = "#e6e8ef"
TIP_COLOR: str = "#455a64"
POINTER: str = "hand2"
COMPRESSION_TITLE: str = "Compression Method"
SEQUENCE_TITLE: str = "Sequence (Show)"
NETWORK_TITLE: str = "Network"
SECTIONS = (  # (title, ((key, label, kind), ...)), in this order
    (
        SEQUENCE_TITLE,
        (
            ("installation_name", "Installation Name", NAME),
            ("sequence_name", "Sequence Name", NAME),
            ("sequence_version", "Sequence Version", DIGITS),
            ("duration_s", "Sequence Duration", DIGITS),
            ("part_seconds", "Sequence Slice Length", DIGITS),
        ),
    ),
    (
        "Input Mapping",
        (
            ("chips_tag", "Chips Tag", TEXT),
            ("chips", "Chips Count", DIGITS),
            ("start_universe", "Start Universe", DIGITS),
            ("start_channel", "Start Channel", DIGITS),
            ("chips_per_universe", "Chips Per Universe", DIGITS),
        ),
    ),
    (NETWORK_TITLE, (("ip", "Listen IP", IP), ("port", "UDP Port", DIGITS))),
)
FILTERS: dict[str, Callable[[str], bool]] = {
    TEXT: allow_text_input,
    NAME: allow_name_input,
    DIGITS: allow_digits_input,
    IP: allow_ip_input,
}


def capitalize(text: str) -> str:
    """Uppercase the first character, keep the rest unchanged ("" -> "")."""
    return text[:1].upper() + text[1:]


class FormPanel(ttk.Frame):
    """The recorder input form: sections, tip column, typing filters and summary."""

    def __init__(
        self,
        master: tk.Misc,
        values: Mapping[str, str],
        on_change: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        style = ttk.Style(self)
        style.configure(
            TIP_STYLE, background=TIP_BACKGROUND, foreground=TIP_COLOR, padding=(6, 1)
        )
        style.configure(
            TIP_ERROR_STYLE,
            background=TIP_BACKGROUND,
            foreground=ERROR_COLOR,
            padding=(6, 1),
        )
        self.vars: dict[str, tk.StringVar] = {}
        self.entries: dict[str, ttk.Entry] = {}
        self.tip_labels: dict[str, ttk.Label] = {}
        self.summary_var = tk.StringVar(self, value="")
        self.output_name_var = tk.StringVar(self, value="")
        self.fps_choice = tk.StringVar(self, value=FPS_PRESETS[-1])
        self.locked: bool = False
        self.on_change: Callable[[], None] | None = None
        self._loading: bool = False
        self._loop_blend_var = tk.StringVar(self, value="0")
        self._checkboxes: list[ttk.Checkbutton] = []
        self._radios: list[ttk.Radiobutton] = []
        self._compression_radios: list[ttk.Radiobutton] = []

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
            block = self._block(title)
            for row, (key, label, kind) in enumerate(fields):
                self._field_row(block, row, key, label, kind)
            if title == SEQUENCE_TITLE:
                self._build_fps_row(block, len(fields))
                self._field_row(
                    block, len(fields) + 1, "developer_notes", "Developer Notes", TEXT
                )
                self.record_slot = self._slot(block, len(fields) + 2)
            elif title == NETWORK_TITLE:
                self._check(
                    block,
                    len(fields),
                    "wait_complete",
                    "Wait for complete source frames",
                )
                self.server_slot = self._slot(block, len(fields) + 1)
        self._build_post_processing()
        self._build_output_folder()
        self.summary_label = ttk.Label(
            self, textvariable=self.summary_var, wraplength=SUMMARY_WRAP, justify="left"
        )
        self.summary_label.pack(fill="x", padx=6, pady=(4, 2))

    def _block(self, title: str) -> ttk.LabelFrame:
        """One titled block with the shared three-column grid (label, input, tip)."""
        block = ttk.LabelFrame(self, text=title, padding=(6, 2))
        block.pack(fill="x", padx=4, pady=2)
        probe = ttk.Label(block, width=LABEL_WIDTH)  # as wide as every field label
        block.columnconfigure(0, minsize=probe.winfo_reqwidth())
        probe.destroy()
        return block

    def _label(self, block: ttk.LabelFrame, row: int, text: str) -> None:
        """Field label in column 0, equally wide in every block."""
        ttk.Label(block, text=text, width=LABEL_WIDTH).grid(
            row=row, column=0, sticky="w"
        )

    def _tip(self, block: ttk.LabelFrame, row: int, key: str) -> None:
        """Grey tip label in the shared tip column (column 2)."""
        tip = ttk.Label(block, style=TIP_STYLE, width=TIP_WIDTH, anchor="w")
        tip.grid(row=row, column=2, sticky="we", padx=(8, 0), pady=1)
        self.tip_labels[key] = tip

    def _check(
        self, block: ttk.LabelFrame, row: int, key: str, text: str
    ) -> ttk.Checkbutton:
        """Checkbox in column 0 spanning the input column."""
        check = ttk.Checkbutton(
            block,
            text=text,
            variable=self.vars[key],
            onvalue="1",
            offvalue="0",
            cursor=POINTER,
        )
        check.grid(row=row, column=0, columnspan=2, sticky="w")
        self._checkboxes.append(check)
        return check

    def _field_row(
        self, block: ttk.LabelFrame, row: int, key: str, label: str, kind: str
    ) -> None:
        """One row: label, filtered entry, tip."""
        self._label(block, row, label)
        entry = ttk.Entry(block, textvariable=self.vars[key], width=ENTRY_WIDTH)
        if kind in FILTERS:
            self._set_filter(entry, kind)
        entry.grid(row=row, column=1, sticky="we", pady=1)
        self.entries[key] = entry
        self._tip(block, row, key)

    def _slot(self, block: ttk.LabelFrame, row: int) -> ttk.Frame:
        """An empty frame at the bottom of the block; the app puts its buttons in it."""
        slot = ttk.Frame(block)
        slot.grid(row=row, column=0, columnspan=3, sticky="we", pady=(6, 2))
        return slot

    def _set_filter(self, entry: ttk.Entry, kind: str) -> None:
        """Attach the typing filter so wrong characters cannot be entered."""
        entry.configure(
            validate="key", validatecommand=(self.register(FILTERS[kind]), "%P")
        )

    def _build_fps_row(self, block: ttk.LabelFrame, row: int) -> None:
        """FPS row: radiobuttons 30/60/Custom and the fps_custom entry in one frame."""
        self._label(block, row, "Sequence Fps")
        box = ttk.Frame(block)
        box.grid(row=row, column=1, sticky="we")
        for choice in (*FPS_PRESETS, FPS_CUSTOM):
            radio = ttk.Radiobutton(
                box,
                text=choice.capitalize(),
                value=choice,
                variable=self.fps_choice,
                cursor=POINTER,
            )
            radio.pack(side="left", padx=(0, 6))
            self._radios.append(radio)
        entry = ttk.Entry(
            box, textvariable=self.vars["fps_custom"], width=5
        )  # small minimum
        self._set_filter(entry, DIGITS)
        entry.pack(side="left", fill="x", expand=True)
        self.entries["fps_custom"] = entry
        self._tip(block, row, "fps")

    def _build_post_processing(self) -> None:
        """Skip-first-frames row and the always-disabled Loop blend checkbox."""
        block = self._block("Post-processing")
        check = self._check(block, 0, "skip_enabled", "Skip first frames")
        check.grid_configure(columnspan=1)
        entry = ttk.Entry(
            block, textvariable=self.vars["skip_frames"], width=ENTRY_WIDTH
        )
        self._set_filter(entry, DIGITS)
        entry.grid(row=0, column=1, sticky="we", pady=1)
        self.entries["skip_frames"] = entry
        self._tip(block, 0, "skip_frames")
        self._loop_blend_check = ttk.Checkbutton(
            block,
            text="Loop blend (in development)",
            variable=self._loop_blend_var,
            state="disabled",
        )
        self._loop_blend_check.grid(row=1, column=0, columnspan=2, sticky="w")

    def _build_output_folder(self) -> None:
        """Output block: folder row, file name, hidden error and the compression radios."""
        block = self._block("Output")
        self._label(block, 0, "Folder")
        entry = ttk.Entry(
            block, textvariable=self.vars["output_dir"], width=ENTRY_WIDTH
        )
        entry.grid(row=0, column=1, sticky="we", pady=1)
        self.entries["output_dir"] = entry
        self._browse_button = ttk.Button(
            block, text="Browse...", command=self._browse, cursor=POINTER
        )
        self._browse_button.grid(row=0, column=2, sticky="w", padx=(8, 0))
        self._label(block, 1, "Output file name")
        ttk.Label(block, textvariable=self.output_name_var).grid(
            row=1, column=1, columnspan=2, sticky="w"
        )
        self.folder_error: ttk.Label = ttk.Label(
            block, style=TIP_ERROR_STYLE, anchor="w"
        )
        self.folder_error.grid(row=2, column=1, columnspan=2, sticky="we")
        self.folder_error.grid_remove()
        self._label(block, 3, COMPRESSION_TITLE)
        box = ttk.Frame(block)
        box.grid(row=3, column=1, columnspan=2, sticky="w")
        for name in COMPRESSION_METHODS:
            radio = ttk.Radiobutton(
                box,
                text=COMPRESSION_LABELS[name],
                value=name,
                variable=self.vars["compression"],
                cursor=POINTER,
            )
            radio.pack(side="left", padx=(0, 12))
            self._compression_radios.append(radio)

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
        return {
            key: (fps if key == "fps" else self.vars[key].get()) for key in DEFAULTS
        }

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
        """Re-run validation; show tips or errors, the output file name and the summary."""
        values = self.get_values()
        errors = validate_form(values)
        for key, label in self.tip_labels.items():
            if key in errors:
                label.configure(text=capitalize(errors[key]), style=TIP_ERROR_STYLE)
            else:
                label.configure(text=field_tip(key, values), style=TIP_STYLE)
        if "output_dir" in errors:
            self.folder_error.configure(text=capitalize(errors["output_dir"]))
            self.folder_error.grid()
        else:
            self.folder_error.grid_remove()
        self.output_name_var.set(output_file_name(values) or "-")
        self.summary_var.set(summary_line(values))
        return errors

    def set_locked(self, locked: bool) -> None:
        """Enable or disable all inputs; the Loop blend checkbox stays always disabled."""
        self.locked = locked
        state = "disabled" if locked else "normal"
        for entry in self.entries.values():
            entry.configure(state=state)
        for widget in (
            *self._checkboxes,
            *self._radios,
            *self._compression_radios,
            self._browse_button,
        ):
            widget.configure(state=state, cursor="" if locked else POINTER)
        self._loop_blend_check.configure(state="disabled")
        if not locked:
            self._apply_fps_custom_state()
