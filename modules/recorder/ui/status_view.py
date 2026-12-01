"""Status panel for the recorder (R08).

The three module functions are pure and hold all text formatting; the
widget only displays their results. The UI never touches the worker or
the assembler directly: it receives WorkerStatus snapshots from the app.
"""

import tkinter as tk
from tkinter import ttk

from recorder.core.assembler import UniverseStatus
from recorder.core.worker import WorkerStatus

COLUMNS = ("universe", "port", "packets", "lost", "age", "length")
HEADINGS = ("Universe", "Port", "Packets", "Lost", "Last packet", "Length")
STALE_AFTER: float = 1.0
MAX_LOG_LINES: int = 500


def universe_row(u: UniverseStatus) -> tuple[str, ...]:
    """One table row (all strings) for a layout universe status."""
    if u.age is None:
        age = "never"
    elif u.age > STALE_AFTER:
        age = f"stale {u.age:.0f} s"
    else:
        age = f"{u.age * 1000:.0f} ms"
    p = u.port_address
    return (f"{p >> 8}.{(p >> 4) & 0x0F}.{p & 0x0F}", str(p), str(u.packets),
            str(u.lost), age, str(u.length))


def status_line(s: WorkerStatus) -> str:
    """One-line summary of a worker status snapshot."""
    seconds = s.frames / s.fps if s.fps else 0.0
    frames_text = f"{s.frames}/{s.target_frames}" if s.target_frames else str(s.frames)
    missing = s.counters.get("missing_frames", 0)
    lost = s.counters.get("lost_packets", 0)
    return (f"{s.state} | frames {frames_text} ({seconds:.1f} s) | missing {missing}"
            f" | lost {lost} | packets {s.packets} | invalid {s.invalid}")


def progress_percent(s: WorkerStatus) -> float:
    """Recorded progress in percent (0.0 without a target, capped at 100.0)."""
    if s.target_frames <= 0:
        return 0.0
    return min(100.0, 100.0 * s.frames / s.target_frames)


class StatusView(ttk.Frame):
    """Universe table, status line, progress bar and message log."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master)
        self.table = ttk.Treeview(self, show="headings", columns=COLUMNS, height=10)
        for column, heading in zip(COLUMNS, HEADINGS):
            self.table.heading(column, text=heading)
            self.table.column(column, width=80, anchor="w")
        self.table.pack(fill="x", padx=4, pady=(4, 2))
        self.line_var = tk.StringVar(self, value="stopped")
        ttk.Label(self, textvariable=self.line_var).pack(fill="x", padx=6)
        self.progress = ttk.Progressbar(self, maximum=100.0)
        self.progress.pack(fill="x", padx=4, pady=2)
        self.log_text = tk.Text(self, height=8, state="disabled")
        self.log_text.pack(fill="both", expand=True, padx=4, pady=2)

    def show(self, s: WorkerStatus) -> None:
        """Update the table, the status line and the progress bar."""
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
        self.progress.configure(value=progress_percent(s))

    def log(self, line: str) -> None:
        """Append one log line; keep at most MAX_LOG_LINES, scroll to the end."""
        self.log_text.configure(state="normal")
        self.log_text.insert("end", line + "\n")
        lines = self.log_lines()
        extra = len(lines) - MAX_LOG_LINES
        if extra > 0:
            self.log_text.delete("1.0", f"{extra + 1}.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def log_lines(self) -> list[str]:
        """All currently visible log lines, oldest first."""
        return self.log_text.get("1.0", "end-1c").splitlines()
