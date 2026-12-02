"""Canvas progress bar for the recorder (R19).

The ttk Progressbar cannot change its colour on Windows and cannot show text,
so the bar is a ``tk.Canvas``. A pure function (:func:`bar_view`) decides WHAT
is shown; the widget only draws it.
"""

import tkinter as tk
from dataclasses import dataclass

from recorder.core.worker import (STATE_ARMED, STATE_LISTENING, STATE_RECORDING,
                                  STATE_SAVING, WorkerStatus)

BAR_HEIGHT: int = 26
TRACK_COLOR: str = "#e0e0e0"
TEXT_COLOR: str = "#212121"
BAR_COLORS: dict[str, str] = {
    "armed": "#ffca28",      # amber: waiting for Art-Net
    "recording": "#66bb6a",  # green: recording
    "saving": "#64b5f6",     # blue: writing the zip
    "saved": "#81c784",      # light green: done
    "failed": "#e57373",     # light red: not saved
}
PULSE_WIDTH: float = 0.2     # part of the bar width
PULSE_PERIOD: float = 1.6    # seconds for one left-right-left cycle
ANIMATION_MS: int = 40
OUTCOME_SAVED, OUTCOME_FAILED = "saved", "failed"


@dataclass(frozen=True, slots=True)
class BarView:
    """What the progress bar shows: a mode, an optional fill and a caption."""

    mode: str                # "empty" | "fill" | "pulse"
    fraction: float = 0.0    # 0..1, only for "fill"
    color: str = ""
    text: str = ""


EMPTY: BarView = BarView("empty")


def bar_view(status: WorkerStatus | None,
             outcome: tuple[str, str] | None) -> BarView:
    """Decide what the bar shows for a worker status and the last outcome.

    ``status`` None means the server is stopped; ``outcome`` is
    ``(OUTCOME_SAVED, file name)`` or ``(OUTCOME_FAILED, reason)``.
    """
    if status is None:
        return EMPTY
    seconds = status.frames / status.fps if status.fps else 0.0
    if status.state == STATE_ARMED:
        return BarView("pulse", color=BAR_COLORS["armed"], text="Waiting for Art-Net...")
    if status.state == STATE_RECORDING:
        if status.target_frames > 0:
            fraction = min(1.0, status.frames / status.target_frames)
            total = status.target_frames / status.fps
            return BarView("fill", fraction, BAR_COLORS["recording"],
                           f"Recording {seconds:.1f} / {total:.1f} s  ({fraction * 100:.0f}%)")
        return BarView("pulse", color=BAR_COLORS["recording"],
                       text=f"Recording {seconds:.1f} s  (manual stop)")
    if status.state == STATE_SAVING:
        return BarView("pulse", color=BAR_COLORS["saving"], text="Saving...")
    if status.state == STATE_LISTENING and outcome is not None:
        if outcome[0] == OUTCOME_SAVED:
            return BarView("fill", 1.0, BAR_COLORS["saved"], f"Saved: {outcome[1]}")
        if outcome[0] == OUTCOME_FAILED:
            return BarView("fill", 1.0, BAR_COLORS["failed"], f"Not saved: {outcome[1]}")
    return BarView("empty", text="Ready to record")


def pulse_span(t: float, width: int) -> tuple[int, int]:
    """The ``x0, x1`` of the sliding pulse block at time ``t`` over ``width``."""
    block = int(width * PULSE_WIDTH)
    phase = (t % PULSE_PERIOD) / PULSE_PERIOD
    position = 2 * phase if phase < 0.5 else 2 - 2 * phase
    x0 = int((width - block) * position)
    return x0, x0 + block


class ProgressBar(tk.Canvas):
    """A coloured canvas bar with a centred caption and an optional pulse."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, height=BAR_HEIGHT, background=TRACK_COLOR,
                         highlightthickness=0, borderwidth=0)
        self.view = EMPTY
        self._block = self.create_rectangle(0, 0, 0, 0, width=0)
        self._text = self.create_text(0, 0, fill=TEXT_COLOR, text="")
        self._t = 0.0
        self._after_id: str | None = None
        self.bind("<Configure>", lambda event: self._draw())

    def set_view(self, view: BarView) -> None:
        """Store a new view and start/stop the pulse animation as needed."""
        if view == self.view:
            return
        self.view = view
        if view.mode == "pulse" and self._after_id is None:
            self._after_id = self.after(ANIMATION_MS, self._animate)
        if view.mode != "pulse" and self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None
        self._draw()

    def text(self) -> str:
        """The caption currently drawn on the bar."""
        return str(self.itemcget(self._text, "text"))

    def bar_width(self) -> int:
        """The drawable width (a not-yet-shown window reports width 1)."""
        width = self.winfo_width()
        return width if width > 1 else self.winfo_reqwidth()

    def destroy(self) -> None:
        """Cancel the animation timer, then destroy the canvas."""
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None
        super().destroy()

    def _animate(self) -> None:
        """Advance the pulse clock, redraw, and schedule the next step."""
        self._t += ANIMATION_MS / 1000
        self._draw()
        self._after_id = self.after(ANIMATION_MS, self._animate)

    def _draw(self) -> None:
        """Draw the block and the caption for the current view."""
        width = self.bar_width()
        height = max(self.winfo_height(), BAR_HEIGHT)
        if self.view.mode == "fill":
            x0, x1 = 0, int(width * self.view.fraction)
        elif self.view.mode == "pulse":
            x0, x1 = pulse_span(self._t, width)
        else:
            x0, x1 = 0, 0
        self.coords(self._block, x0, 0, x1, height)
        self.itemconfigure(self._block, fill=self.view.color or TRACK_COLOR)
        self.coords(self._text, width // 2, height // 2)
        self.itemconfigure(self._text, text=self.view.text)
