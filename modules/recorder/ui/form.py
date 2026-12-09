"""Input form panel for the recorder (R07; tip column per ARCHITECTURE 12.2).

Thin tkinter layer: the form only shows fields, filters typing and shows the
grey tip texts, error messages, the output file name and the calculated
summary line produced by recorder.core.fields and recorder.core.tips.
"""

import tkinter as tk
from collections.abc import Callable, Mapping
from pathlib import Path
from tkinter import filedialog, ttk

from recorder.core.fields import (
    DEFAULTS,
    LAYOUT_KEYS,
    allow_digits_input,
    allow_ip_input,
    allow_name_input,
    allow_text_input,
    is_patch_mode,
    summary_line,
    validate_form,
)
from recorder.core.mvr_export import (
    MVR_VERSION_TEXT,
    mvr_file_text,
    mvr_status,
    mvr_target,
)
from recorder.core.patch_csv import PatchResult, patch_tip, read_patch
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
TIP_OK_STYLE: str = "TipOk.TLabel"     # tip background, foreground OK_COLOR
TIP_STYLES: dict[str, str] = {
    "normal": TIP_STYLE,
    "error": TIP_ERROR_STYLE,
    "ok": TIP_OK_STYLE,
}
OK_COLOR: str = "#2e7d32"
TIP_BACKGROUND: str = "#e6e8ef"
TIP_COLOR: str = "#455a64"
POINTER: str = "hand2"
COMPRESSION_TITLE: str = "Compression Method"
SEQUENCE_TITLE: str = "Sequence (Show)"
NETWORK_TITLE: str = "Network"
MAPPING_TITLE: str = "Input Mapping"
MVR_TITLE: str = "MVR"
PATCH_LABEL: str = "Patch CSV"
PATCH_FILETYPES: tuple[tuple[str, str], ...] = (("CSV files", "*.csv"),)
FROM_PATCH: str = "from CSV"           # shown in a mapping entry without a CSV value
FROM_PATCH_TIP: str = "From the patch CSV"
EXPORT_MVR_TEXT: str = f"Export MVR ({MVR_VERSION_TEXT})"      # "Export MVR (1.5)"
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
        MAPPING_TITLE,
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
        on_patch: Callable[[PatchResult | None], None] | None = None,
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
        style.configure(
            TIP_OK_STYLE,
            background=TIP_BACKGROUND,
            foreground=OK_COLOR,
            padding=(6, 1),
        )
        self.vars: dict[str, tk.StringVar] = {}
        self.entries: dict[str, ttk.Entry] = {}
        self.tip_labels: dict[str, ttk.Label] = {}
        self.summary_var = tk.StringVar(self, value="")
        self.output_name_var = tk.StringVar(self, value="")
        self.mvr_file_var = tk.StringVar(self, value="")
        self.fps_choice = tk.StringVar(self, value=FPS_PRESETS[-1])
        self.locked: bool = False
        self.on_change: Callable[[], None] | None = None
        self.on_patch: Callable[[PatchResult | None], None] | None = None
        self.on_export: Callable[[Path], None] | None = None
        self.patch: PatchResult | None = None
        self._patch_path: str = ""
        self._patch_vars: dict[str, tk.StringVar] = {}
        self._loading: bool = False
        self._loop_blend_var = tk.StringVar(self, value="0")
        self._checkboxes: list[ttk.Checkbutton] = []
        self._radios: list[ttk.Radiobutton] = []
        self._compression_radios: list[ttk.Radiobutton] = []

        for key in DEFAULTS:
            if key != "fps":
                self.vars[key] = tk.StringVar(self, value="")
        self.vars["fps_custom"] = tk.StringVar(self, value="")
        for key in LAYOUT_KEYS:
            self._patch_vars[key] = tk.StringVar(self, value="")
        for variable in (*self.vars.values(), self.fps_choice):
            variable.trace_add("write", lambda *_: self._changed())

        self._build()
        self.set_values(values)
        self.on_change = on_change
        self.on_patch = on_patch

    def _build(self) -> None:
        """Create the layout blocks, top to bottom."""
        for title, fields in SECTIONS:
            block = self._block(title)
            offset = 2 if title == MAPPING_TITLE else 0
            if offset:
                self._build_patch_rows(block)
            for row, (key, label, kind) in enumerate(fields):
                self._field_row(block, row + offset, key, label, kind)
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
            elif title == MAPPING_TITLE:
                self._build_mvr_block()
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

    def _build_patch_rows(self, block: ttk.LabelFrame) -> None:
        """Patch CSV row (row 0) and the Browse/Unlink row (row 1)."""
        self._label(block, 0, PATCH_LABEL)
        entry = ttk.Entry(
            block,
            textvariable=self.vars["patch_csv"],
            width=ENTRY_WIDTH,
            state="readonly",
        )
        entry.grid(row=0, column=1, sticky="we", pady=1)
        self.entries["patch_csv"] = entry
        self._tip(block, 0, "patch_csv")
        tip = self.tip_labels["patch_csv"]
        tip.configure(wraplength=tip.winfo_reqwidth())  # wrap inside the tip column
        box = ttk.Frame(block)
        box.grid(row=1, column=1, sticky="w", pady=(0, 2))
        self._patch_buttons: list[ttk.Button] = []
        for text, command in (("Browse...", self._browse_patch),
                              ("Unlink", self._unlink_patch)):
            button = ttk.Button(box, text=text, command=command, cursor=POINTER)
            button.pack(side="left", padx=(0, 6))
            self._patch_buttons.append(button)

    def _build_mvr_block(self) -> None:
        """MVR block: folder row, file name, Export MVR button and the status tip."""
        block = self._block(MVR_TITLE)
        self._label(block, 0, "MVR Folder")
        entry = ttk.Entry(
            block, textvariable=self.vars["mvr_dir"], width=ENTRY_WIDTH
        )
        entry.grid(row=0, column=1, sticky="we", pady=1)
        self.entries["mvr_dir"] = entry
        self._mvr_browse_button = ttk.Button(
            block, text="Browse...", command=self._browse_mvr, cursor=POINTER
        )
        self._mvr_browse_button.grid(row=0, column=2, sticky="w", padx=(8, 0))
        self._label(block, 1, "MVR File")
        ttk.Label(block, textvariable=self.mvr_file_var).grid(
            row=1, column=1, columnspan=2, sticky="w"
        )
        self.export_button = ttk.Button(
            block, text=EXPORT_MVR_TEXT, command=self._export_mvr, cursor=POINTER
        )
        self.export_button.grid(row=2, column=1, sticky="we", pady=(4, 2))
        self.mvr_tip = ttk.Label(block, style=TIP_STYLE, anchor="w")
        self.mvr_tip.grid(row=2, column=2, sticky="we", padx=(8, 0), pady=(4, 2))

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

    def load_patch(self) -> None:
        """Read the patch CSV named in vars["patch_csv"]; notify on_patch when set."""
        path = self.vars["patch_csv"].get().strip()
        self._patch_path = path
        self.patch = read_patch(Path(path)) if path else None
        self._apply_mapping_mode()
        if self.on_patch is not None:
            self.on_patch(self.patch)

    def reload_patch(self) -> bool:
        """Re-read the linked file; True when its content changed (no on_patch call)."""
        if self._patch_path == "":
            return False
        patch = read_patch(Path(self._patch_path))
        if self.patch is not None and patch.sha256 == self.patch.sha256:
            return False
        self.patch = patch
        self._apply_mapping_mode()
        self.refresh()
        return True

    def _browse_patch(self) -> None:
        """Open the CSV file picker and link the chosen file."""
        chosen = filedialog.askopenfilename(parent=self, filetypes=PATCH_FILETYPES)
        if chosen:
            self.vars["patch_csv"].set(chosen)

    def _unlink_patch(self) -> None:
        """Unlink the patch CSV; the form goes back to manual mapping."""
        self.vars["patch_csv"].set("")

    @property
    def patch_path(self) -> str:
        """The path of the linked patch CSV ("" in manual mode)."""
        return self._patch_path

    def _browse_mvr(self) -> None:
        """Open the folder picker and store the chosen MVR folder."""
        chosen = filedialog.askdirectory(parent=self)
        if chosen:
            self.vars["mvr_dir"].set(chosen)

    def _export_mvr(self) -> None:
        """Hand the MVR target (folder + patch file name) to on_export; no dialog."""
        target = mvr_target(self.vars["mvr_dir"].get(), self._patch_path)
        if target is not None and self.on_export is not None:
            self.on_export(target)

    def _apply_export_state(self) -> None:
        """Enable Export MVR only when unlocked and a valid patch is linked."""
        enabled = (
            not self.locked
            and self.patch is not None
            and self.patch.layout is not None
            and self.patch.mvr_error_count == 0
        )
        self.export_button.configure(
            state="normal" if enabled else "disabled",
            cursor=POINTER if enabled else "",
        )

    def _patch_text(self, key: str) -> str:
        """Text of one mapping entry in patch mode (FROM_PATCH without a layout)."""
        layout = self.patch.layout if self.patch is not None else None
        if layout is None:
            return FROM_PATCH
        if key == "chips":
            return str(layout.chips)
        if key == "start_universe":
            return str(layout.slices[0].port_address)
        if key == "start_channel":
            return str(layout.slices[0].dmx_offset + 1)
        return FROM_PATCH  # chips_per_universe

    def _apply_mapping_mode(self) -> None:
        """Show the CSV values in the mapping entries in patch mode, manual in manual."""
        patch_mode = self._patch_path != ""
        for key in LAYOUT_KEYS:
            entry = self.entries[key]
            if patch_mode:
                self._patch_vars[key].set(self._patch_text(key))
                entry.configure(textvariable=self._patch_vars[key], state="disabled")
            else:
                entry.configure(
                    textvariable=self.vars[key],
                    state="disabled" if self.locked else "normal",
                )

    # --- behaviour -----------------------------------------------------------

    def _changed(self) -> None:
        """Trace callback: load a changed patch, keep the fps entry state fresh."""
        if self._loading:
            return
        path = self.vars["patch_csv"].get().strip()
        if path != self._patch_path:
            self.load_patch()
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
        errors = validate_form(values, self.patch)
        patch_mode = is_patch_mode(values)
        for key, label in self.tip_labels.items():
            if key in errors:
                label.configure(text=capitalize(errors[key]), style=TIP_ERROR_STYLE)
            elif key == "patch_csv" and patch_mode and self.patch is not None:
                label.configure(text=patch_tip(self.patch), style=TIP_OK_STYLE)
            elif patch_mode and key in LAYOUT_KEYS:
                label.configure(text=FROM_PATCH_TIP, style=TIP_STYLE)
            else:
                label.configure(text=field_tip(key, values), style=TIP_STYLE)
        if "output_dir" in errors:
            self.folder_error.configure(text=capitalize(errors["output_dir"]))
            self.folder_error.grid()
        else:
            self.folder_error.grid_remove()
        self.output_name_var.set(output_file_name(values) or "-")
        self.summary_var.set(summary_line(values, self.patch))
        self.mvr_file_var.set(mvr_file_text(values["mvr_dir"], self._patch_path))
        text, kind = mvr_status(self.patch)
        self.mvr_tip.configure(text=text, style=TIP_STYLES[kind])
        self._apply_export_state()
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
            self._mvr_browse_button,
            *self._patch_buttons,
        ):
            widget.configure(state=state, cursor="" if locked else POINTER)
        self._loop_blend_check.configure(state="disabled")
        self.entries["patch_csv"].configure(
            state="disabled" if locked else "readonly"
        )
        if not locked:
            self._apply_fps_custom_state()
        self._apply_mapping_mode()
        self._apply_export_state()
