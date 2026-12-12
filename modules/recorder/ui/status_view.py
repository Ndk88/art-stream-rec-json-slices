"""Status panel for the recorder (R08, layout R12, labels and log times R17, bar R20).

The pure functions hold all text formatting; the widget only displays their
results. The UI never touches the worker or the assembler directly: it
receives WorkerStatus snapshots from the app.
"""

import tkinter as tk
from datetime import datetime
from tkinter import font as tkfont
from tkinter import ttk

from recorder.core.assembler import UniverseStatus
from recorder.core.worker import (STATE_ARMED, STATE_RECORDING, STATE_SAVING,
                                  WorkerStatus)
from recorder.ui.progress_bar import (OUTCOME_FAILED, OUTCOME_SAVED, ProgressBar,
                                      bar_view)

COLUMNS: tuple[str, ...] = ("universe", "packets", "pps", "lost", "age", "length")
HEADINGS: tuple[str, ...] = ("Universe", "Packets", "P/Sec", "Lost",
                             "Last packet", "Length")
COLUMN_WIDTHS: tuple[int, ...] = (150, 90, 70, 70, 100, 70)
STALE_AFTER: float = 1.0
MAX_LOG_LINES: int = 500
MAX_IGNORED_SHOWN: int = 4
WARNING_COLOR: str = "#e65100"     # orange: ignored universes, log warnings
LOG_COLORS: dict[str, str] = {"error": "#c62828", "success": "#2e7d32",
                              "warning": WARNING_COLOR}
STOPPED_LINE: str = "server stopped"
STATE_TEXT: dict[str, str] = {"listening": "server listening", "armed": "record armed"}
RECORD_STATES: tuple[str, ...] = (STATE_ARMED, STATE_RECORDING, STATE_SAVING)
LOST_NOTES: dict[str, str] = {"shared": " (shared seq)", "mixed": " (mixed seq)"}


def universe_label(port_address: int) -> str:
    """Art-Net ``N.S.U`` and the plain (port-address) universe number."""
    p = port_address
    return f"{p >> 8}.{(p >> 4) & 0x0F}.{p & 0x0F} (U{p})"


def universe_row(u: UniverseStatus) -> tuple[str, ...]:
    """One table row (all strings) for a layout universe status."""
    if u.age is None:
        age = "never"
    elif u.age > STALE_AFTER:
        age = f"stale {u.age:.0f} s"
    else:
        age = f"{u.age * 1000:.0f} ms"
    lost = "-" if u.lost is None else str(u.lost)
    return (universe_label(u.port_address), str(u.packets), f"{u.pps:.0f}",
            lost, age, str(u.length))


def log_stamp(t: datetime) -> str:
    """``[HH:MM:SS:mmm]`` time stamp for a log line."""
    return f"[{t:%H:%M:%S}:{t.microsecond // 1000:03d}]"


def log_kind(line: str) -> str:
    """Log colour kind of a line: error, success, warning or normal."""
    if (line.startswith("error") or line.startswith("cannot")
            or line.endswith("unexpectedly") or line == "recording aborted"):
        return "error"
    if line.startswith("saved:"):
        return "success"
    if line.startswith("warning:"):
        return "warning"
    return "normal"


def ignored_text(ports: tuple[int, ...]) -> str:
    """Orange line listing up to MAX_IGNORED_SHOWN ignored universes."""
    if not ports:
        return ""
    labels = ", ".join(universe_label(p) for p in ports[:MAX_IGNORED_SHOWN])
    if len(ports) > MAX_IGNORED_SHOWN:
        labels += f" (+{len(ports) - MAX_IGNORED_SHOWN} more)"
    return f"Ignored universes (not in the layout): {labels}"


def lost_text(s: WorkerStatus) -> str:
    """Lost-packets part of the status line, with the sequence-mode note."""
    if s.seq_mode == "off" and s.packets > 0:
        return "lost n/a (seq off)"
    lost = s.counters.get("lost_packets", 0)
    return f"lost {lost}{LOST_NOTES.get(s.seq_mode, '')}"


def status_line(s: WorkerStatus) -> str:
    """One-line summary of a worker status snapshot."""
    seconds = s.frames / s.fps if s.fps else 0.0
    frames_text = f"{s.frames}/{s.target_frames}" if s.target_frames else str(s.frames)
    missing = s.counters.get("missing_frames", 0)
    state = STATE_TEXT.get(s.state, s.state)
    return (f"{state} | frames {frames_text} ({seconds:.1f} s) | missing {missing}"
            f" | {lost_text(s)} | packets {s.packets} | invalid {s.invalid}")


def saved_name(line: str) -> str:
    """The file name of a ``saved: <path>`` log line."""
    path = line.removeprefix("saved:").strip()
    return path.replace("\\", "/").rsplit("/", 1)[-1]


class StatusView(ttk.Frame):
    """Progress bar, status line, ignored line, and a pannable table + log."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master)
        self.outcome: tuple[str, str] | None = None     # last save outcome
        self._state: str = ""                            # last state given to show()
        self.progress = ProgressBar(self)
        self.progress.pack(fill="x", padx=4, pady=(4, 2))
        self.line_var = tk.StringVar(self, value=STOPPED_LINE)
        self.line_label = ttk.Label(self, textvariable=self.line_var)
        self.line_label.bind("<Configure>",
                             lambda event: self.line_label.configure(wraplength=event.width))
        self.line_label.pack(fill="x", padx=6)
        self.ignored_font = tkfont.nametofont("TkDefaultFont").copy()   # keep referenced!
        self.ignored_font.configure(weight="bold")
        self.ignored_var = tk.StringVar(self, value="")
        self.ignored_label = ttk.Label(self, textvariable=self.ignored_var,
                                       foreground=WARNING_COLOR, font=self.ignored_font)
        self.ignored_label.bind("<Configure>",
                                lambda event: self.ignored_label.configure(wraplength=event.width))
        self._anchor = ttk.Frame(self, height=1)
        self._anchor.pack(fill="x")
        # the ignored line is packed with before=self._anchor, so it always sits under line_label

        self.paned = ttk.PanedWindow(self, orient="vertical")
        self.paned.pack(fill="both", expand=True, padx=4, pady=2)

        table_box = ttk.Frame(self.paned)
        self.table = ttk.Treeview(table_box, show="headings", columns=COLUMNS, height=10)
        for column, heading, width in zip(COLUMNS, HEADINGS, COLUMN_WIDTHS):
            self.table.heading(column, text=heading, anchor="center")
            self.table.column(column, width=width, anchor="center")
        self.table_scroll = ttk.Scrollbar(table_box, orient="vertical",
                                          command=self.table.yview)
        self.table.configure(yscrollcommand=self.table_scroll.set)
        self.table_scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)

        log_box = ttk.Frame(self.paned)
        self.log_text = tk.Text(log_box, height=8, state="disabled", wrap="none",
                                font=tkfont.nametofont("TkDefaultFont"))
        for kind, color in LOG_COLORS.items():
            self.log_text.tag_configure(kind, foreground=color)
        self.log_scroll = ttk.Scrollbar(log_box, orient="vertical",
                                        command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=self.log_scroll.set)
        self.log_scroll.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)

        self.paned.add(table_box, weight=3)
        self.paned.add(log_box, weight=1)

    def _show_ignored(self, text: str) -> None:
        """Show or hide the orange ignored-universes line."""
        self.ignored_var.set(text)
        if text and self.ignored_label.winfo_manager() == "":
            self.ignored_label.pack(fill="x", padx=6, before=self._anchor)
        elif not text and self.ignored_label.winfo_manager() != "":
            self.ignored_label.pack_forget()

    def show(self, s: WorkerStatus) -> None:
        """Update the table, the status line, the ignored line and the bar."""
        rows = [universe_row(u) for u in s.universes]
        existing = self.table.get_children()
        if len(rows) != len(existing):
            self.table.delete(*existing)
            for row in rows:
                self.table.insert("", "end", values=row)
        else:
            for item, row in zip(existing, rows):
                self.table.item(item, values=row)
        self.line_var.set(status_line(s))
        self._show_ignored(ignored_text(s.ignored))
        if s.state == STATE_ARMED:
            self.outcome = None      # a new recording starts
        self._state = s.state
        self.progress.set_view(bar_view(s, self.outcome))

    def clear(self) -> None:
        """Reset the panel to the server-stopped look; the log stays."""
        self.table.delete(*self.table.get_children())
        self.line_var.set(STOPPED_LINE)
        self._show_ignored("")
        self.outcome = None
        self._state = ""
        self.progress.set_view(bar_view(None, None))

    def log(self, line: str) -> None:
        """Append one stamped, coloured log line; keep at most MAX_LOG_LINES."""
        kind = log_kind(line)
        if kind == "success":
            self.outcome = (OUTCOME_SAVED, saved_name(line))
        elif kind == "error" and self._state in RECORD_STATES:
            self.outcome = (OUTCOME_FAILED, "see the log")
        tags = () if kind == "normal" else (kind,)
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{log_stamp(datetime.now())} {line}\n", tags)
        lines = self.log_lines()
        extra = len(lines) - MAX_LOG_LINES
        if extra > 0:
            self.log_text.delete("1.0", f"{extra + 1}.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def log_lines(self) -> list[str]:
        """All currently visible log lines (with time stamps), oldest first."""
        return self.log_text.get("1.0", "end-1c").splitlines()

    def messages(self) -> list[str]:
        """The log lines without their time stamps, oldest first."""
        return [line.split("] ", 1)[1] if line.startswith("[") else line
                for line in self.log_lines()]
