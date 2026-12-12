"""Recording session: frame clock, recording states, skip, duration, counters.

Pure logic: no sockets, no time calls, no printing. Time always
comes in as `now`.
"""

import math
from collections import deque
from dataclasses import dataclass

from common.format import MAX_FPS
from recorder.core.assembler import FrameAssembler

# --- constants -----------------------------------------------------------

ARMED: str = "armed"  # waiting for source data
RECORDING: str = "recording"
DONE: str = "done"  # duration reached
STOPPED: str = "stopped"  # stopped by the user
CLOCK_EPSILON: float = 1e-9
HISTORY_SIZE: int = 32  # source frames kept for tick selection
ARM_FRAMES: int = 5  # source frames needed to measure the source period


def idle_text(frame: bytes) -> str:
    """Log line for the idle frame: black, or how many channels are lit."""
    lit = sum(1 for byte in frame if byte)
    if lit == 0:
        return "idle frame: black"
    return f"warning: idle frame is not black ({lit} channels lit)"


class FrameClock:
    """Emits tick times 1/fps apart, tick i at start + i / fps."""

    def __init__(self, fps: int, start: float) -> None:
        """Create a clock whose tick 0 falls at time `start`."""
        self.fps: int = fps
        self.start: float = start
        self._given: int = 0

    def due(self, now: float) -> list[float]:
        """Tick times that became due since the previous call, oldest first."""
        if now < self.start:
            return []
        total = math.floor((now - self.start) * self.fps + CLOCK_EPSILON) + 1
        times = [self.start + i / self.fps for i in range(self._given, total)]
        self._given = max(self._given, total)
        return times


@dataclass
class SessionCounters:
    """Mutable debug counters of the session."""

    missing_frames: int = 0
    partial_source_frames: int = 0
    first_frame_partial: int = 0
    post_skip_frames: int = 0


class RecordingSession:
    """Drives a recording: arming, frame clock, skip, duration, counters.

    In wait mode (default) the session arms after ARM_FRAMES source
    frames, measures their period and starts the clock half a period
    after the first frame; each tick takes the newest source frame
    that arrived at or before the tick time. With wait mode off the
    clock starts at now + 0.5 / fps on the first packet and each tick
    takes a live snapshot, counting stale universes as partial.
    """

    def __init__(
        self,
        assembler: FrameAssembler,
        fps: int,
        wait_complete: bool = True,
        skip_frames: int = 0,
        duration_frames: int = 0,
        start_on_change: bool = False,
    ) -> None:
        """Create a session and reset the assembler for a new recording.

        Raises ValueError if fps is not in 1..MAX_FPS or skip_frames /
        duration_frames is negative. duration_frames 0 means "until stop()".
        With start_on_change the session stays armed until a source frame
        differs from the idle frame (the last data before Start Record).
        """
        if not 1 <= fps <= MAX_FPS:
            raise ValueError("fps must be in 1..60")
        if skip_frames < 0:
            raise ValueError("skip_frames must be >= 0")
        if duration_frames < 0:
            raise ValueError("duration_frames must be >= 0")
        self.assembler: FrameAssembler = assembler
        self.fps: int = fps
        self.wait_complete: bool = wait_complete
        self.skip_frames: int = skip_frames
        self.duration_frames: int = duration_frames
        self.start_on_change: bool = start_on_change
        self.changed: bool = not start_on_change
        self.state: str = ARMED
        self.frames_out: int = 0
        self.counters: SessionCounters = SessionCounters()
        self._clock: FrameClock | None = None
        self._history: deque[tuple[float, int, bytes]] = deque(maxlen=HISTORY_SIZE)
        self._source_index: int = 0
        self._last_index: int = 0
        assembler.reset_counters()
        self.idle: bytes = assembler.build_frame()

    def on_source_frame(self, frame: bytes, now: float) -> None:
        """Remember one complete source frame with its arrival time.

        With start_on_change, frames equal to the idle frame are dropped
        until the first change; the first changed frame is recorded.
        """
        if not self.changed:
            if frame == self.idle:
                return
            self.changed = True
        self._source_index += 1
        self._history.append((now, self._source_index, frame))

    def tick(self, now: float) -> list[bytes]:
        """Produce the recorded frames due at `now`; [] when idle or finished."""
        if self.state in (DONE, STOPPED):
            return []
        if self.state == ARMED and not self._arm(now):
            return []
        out: list[bytes] = []
        for tick_time in self._clock.due(now):  # type: ignore[union-attr]
            frame, missing, partial = self._take(tick_time)
            if self.counters.post_skip_frames < self.skip_frames:
                self.counters.post_skip_frames += 1
                continue  # skipped frames do not touch other counters
            if missing:
                self.counters.missing_frames += 1
            if partial:
                self.counters.partial_source_frames += 1
                if self.frames_out == 0:
                    self.counters.first_frame_partial = 1
            out.append(frame)
            self.frames_out += 1
            if self.duration_frames > 0 and self.frames_out >= self.duration_frames:
                self.state = DONE
                break
        return out

    def stop(self) -> None:
        """Stop the recording if it is armed or in progress."""
        if self.state in (ARMED, RECORDING):
            self.state = STOPPED

    def debug_counters(self) -> dict[str, int]:
        """Return the session debug counters with exactly the R02 keys."""
        return {
            "post_skip_frames": self.counters.post_skip_frames,
            "missing_frames": self.counters.missing_frames,
            "partial_source_frames": self.counters.partial_source_frames,
            "first_frame_partial": self.counters.first_frame_partial,
            "recorded_frames_raw": self.assembler.complete_count,
            "lost_packets": self.assembler.lost_packets(),
        }

    def _arm(self, now: float) -> bool:
        """Start the clock when enough source data is in; False when not ready."""
        if self.wait_complete:
            if len(self._history) < ARM_FRAMES:
                return False
            first_time = self._history[0][0]
            period = (self._history[ARM_FRAMES - 1][0] - first_time) / (ARM_FRAMES - 1)
            start = first_time + period / 2
        else:
            if not self.changed:
                return False
            if not any(u.packets > 0 for u in self.assembler.universe_status(now)):
                return False
            start = now + 0.5 / self.fps
        self._clock = FrameClock(self.fps, start)
        self.state = RECORDING
        return True

    def _take(self, tick_time: float) -> tuple[bytes, bool, bool]:
        """Pick the frame for one tick: (frame, missing, partial)."""
        if self.wait_complete:
            chosen = self._history[0]
            for item in self._history:  # history is in arrival order
                if item[0] <= tick_time:
                    chosen = item
            missing = chosen[1] == self._last_index
            self._last_index = chosen[1]
            return chosen[2], missing, False
        frame, stale = self.assembler.snapshot()
        return frame, False, stale > 0
