"""Tests for recorder.core.session (R02)."""

import random
import unittest

from common.format import make_layout
from common.protocol import build_artdmx, parse_packet
from recorder.core.assembler import FrameAssembler
from recorder.core.session import (
    ARMED,
    DONE,
    RECORDING,
    STOPPED,
    FrameClock,
    RecordingSession,
    idle_text,
)


def new_session(fps: int = 10, chips: int = 1, cpu: int = 0, **kwargs: object) -> RecordingSession:
    """Create a session around a fresh assembler with one layout port."""
    return RecordingSession(FrameAssembler(make_layout(chips, 0, 1, cpu)), fps, **kwargs)


def send(s: RecordingSession, port: int, value: int, now: float, seq: int = 0, size: int = 4) -> None:
    """Feed one packet like the worker does: completed frames go to the session."""
    asm = s.assembler
    if asm.on_packet(parse_packet(build_artdmx(port, bytes([value] * size), seq)), now):
        s.on_source_frame(asm.latest_complete(), now)


def prime(s: RecordingSession) -> None:
    """5 source frames with values 1..5 at t = 0.0, 0.1, 0.2, 0.3, 0.4 (sequence 1..5)."""
    for i in range(5):
        send(s, 0, i + 1, i / 10, seq=i + 1)


def values(frames: list[bytes]) -> list[int]:
    """First byte of each recorded frame."""
    return [f[0] for f in frames]


class TestFrameClock(unittest.TestCase):
    def test_basic(self):
        """due() emits ticks from start, never repeats, ignores old times."""
        c = FrameClock(10, 10.0)
        self.assertEqual(c.due(9.99), [])
        self.assertEqual(c.due(10.0), [10.0])
        self.assertEqual(c.due(10.0), [])
        out = c.due(10.25)
        self.assertEqual(len(out), 2)
        self.assertAlmostEqual(out[0], 10.1)
        self.assertAlmostEqual(out[1], 10.2)
        self.assertEqual(c.due(9.0), [])

    def test_exact_ticks(self):
        """Each 1/fps step yields exactly one tick for several fps values."""
        for fps in (30, 44, 60):
            with self.subTest(fps=fps):
                c = FrameClock(fps, 123.456)
                counts = [len(c.due(123.456 + i / fps)) for i in range(1000)]
                self.assertEqual(counts, [1] * 1000)


class TestSessionInit(unittest.TestCase):
    def test_validation(self):
        """fps outside 1..60 and negative skip/duration raise ValueError."""
        with self.assertRaises(ValueError):
            new_session(fps=0)
        with self.assertRaises(ValueError):
            new_session(fps=61)
        with self.assertRaises(ValueError):
            new_session(skip_frames=-1)
        with self.assertRaises(ValueError):
            new_session(duration_frames=-1)

    def test_resets_assembler(self):
        """Creating a session resets the assembler counters."""
        asm = FrameAssembler(make_layout(1, 0, 1, 0))
        asm.on_packet(parse_packet(build_artdmx(0, bytes(4), 1)), 0.0)
        self.assertEqual(asm.complete_count, 1)
        RecordingSession(asm, 10)
        self.assertEqual(asm.complete_count, 0)


class TestRecordingBehavior(unittest.TestCase):
    def test_arming(self):
        """Arms only after 5 source frames; first ticks pick earlier frames."""
        s = new_session()
        self.assertEqual(s.tick(0.0), [])
        for i in range(4):
            send(s, 0, i + 1, i / 10, seq=i + 1)
        self.assertEqual(s.tick(0.39), [])
        self.assertEqual(s.state, ARMED)
        send(s, 0, 5, 0.4, seq=5)
        self.assertEqual(values(s.tick(0.4)), [1, 2, 3, 4])
        self.assertEqual(s.state, RECORDING)
        self.assertEqual(values(s.tick(0.45)), [5])
        self.assertEqual(s.frames_out, 5)

    def test_source_period(self):
        """Arming measures the source period: at 5 fps ticks fall between sources."""
        s = new_session(fps=5)
        prime(s)
        self.assertEqual(values(s.tick(0.46)), [1, 3, 5])

    def test_holds(self):
        """With no new source data the last frame is repeated and counted missing."""
        s = new_session()
        prime(s)
        self.assertEqual(values(s.tick(0.45)), [1, 2, 3, 4, 5])
        self.assertEqual(values(s.tick(0.55)), [5])
        self.assertEqual(s.counters.missing_frames, 1)
        send(s, 0, 6, 0.6, seq=6)
        self.assertEqual(values(s.tick(0.75)), [6, 6])
        self.assertEqual(s.counters.missing_frames, 2)
        self.assertEqual(s.frames_out, 8)

    def test_duration(self):
        """duration_frames stops the session at DONE."""
        s = new_session(duration_frames=3)
        prime(s)
        self.assertEqual(values(s.tick(0.45)), [1, 2, 3])
        self.assertEqual(s.state, DONE)
        self.assertEqual(s.tick(2.0), [])
        self.assertEqual(s.frames_out, 3)

    def test_skip(self):
        """skip_frames drops the first recorded frames and counts them."""
        s = new_session(skip_frames=2)
        prime(s)
        self.assertEqual(values(s.tick(0.45)), [3, 4, 5])
        self.assertEqual(s.counters.post_skip_frames, 2)
        self.assertEqual(s.frames_out, 3)

    def test_skip_not_missing(self):
        """Skipped frames do not touch other counters."""
        s = new_session(skip_frames=6)
        prime(s)
        self.assertEqual(s.tick(0.55), [])
        self.assertEqual(s.counters.post_skip_frames, 6)
        self.assertEqual(s.counters.missing_frames, 0)
        self.assertEqual(values(s.tick(0.65)), [5])
        self.assertEqual(s.counters.missing_frames, 1)

    def test_wait_off(self):
        """wait mode off: live snapshot, stale universes count as partial."""
        s = new_session(chips=2, cpu=1, wait_complete=False)
        self.assertEqual(s.tick(0.0), [])
        send(s, 0, 5, 0.0)
        self.assertEqual(s.tick(0.0), [])
        self.assertEqual(s.state, RECORDING)
        self.assertEqual(s.tick(0.05), [bytes([5] * 4) + bytes(4)])
        self.assertEqual(s.counters.partial_source_frames, 1)
        self.assertEqual(s.counters.first_frame_partial, 1)
        send(s, 0, 6, 0.1)
        send(s, 1, 9, 0.1)
        self.assertEqual(s.tick(0.15), [bytes([6] * 4) + bytes([9] * 4)])
        self.assertEqual(s.counters.partial_source_frames, 1)
        self.assertEqual(s.counters.missing_frames, 0)

    def test_wait_off_full_first(self):
        """Full first frame: first_frame_partial stays 0, stale later frame partial."""
        s = new_session(chips=2, cpu=1, wait_complete=False)
        send(s, 0, 5, 0.0)
        send(s, 1, 5, 0.0)
        self.assertEqual(s.tick(0.0), [])
        self.assertEqual(s.tick(0.05), [bytes([5] * 8)])
        self.assertEqual(s.tick(0.15), [bytes([5] * 8)])
        self.assertEqual(s.counters.first_frame_partial, 0)
        self.assertEqual(s.counters.partial_source_frames, 1)

    def test_stop(self):
        """stop() freezes the session whether armed or recording."""
        s = new_session()
        s.stop()
        self.assertEqual(s.state, STOPPED)
        prime(s)
        self.assertEqual(s.tick(1.0), [])

        s2 = new_session()
        prime(s2)
        s2.tick(0.45)
        s2.stop()
        self.assertEqual(s2.state, STOPPED)
        self.assertEqual(s2.tick(5.0), [])
        self.assertEqual(s2.frames_out, 5)

    def test_debug_counters(self):
        """debug_counters returns exactly the documented keys and values."""
        s = new_session(skip_frames=1)
        prime(s)
        send(s, 0, 9, 0.5, seq=8)  # gap after sequence 5: two lost packets
        s.tick(0.65)
        self.assertEqual(
            s.debug_counters(),
            {
                "post_skip_frames": 1,
                "recorded_frames_raw": 6,
                "missing_frames": 1,
                "partial_source_frames": 0,
                "lost_packets": 2,
                "first_frame_partial": 0,
            },
        )

    def test_jitter(self):
        """Jitter simulation: continuous frame sequence for three fps pairs."""
        for rec_fps, src_fps, step in ((60, 60, 1), (30, 60, 2), (30, 30, 1)):
            with self.subTest(rec_fps=rec_fps, src_fps=src_fps, step=step):
                rnd = random.Random(1)
                s = new_session(fps=rec_fps, chips=256, duration_frames=rec_fps * 20)
                events = sorted(
                    (1.0 + i / src_fps + rnd.uniform(0, 0.006), port, i)
                    for i in range(src_fps * 23)
                    for port in (0, 1)
                )
                out: list[bytes] = []
                now, k = 0.0, 0
                while s.state != DONE and now < 30.0:
                    while k < len(events) and events[k][0] <= now:
                        t, port, i = events[k]
                        send(s, port, i % 256, t, size=512)
                        k += 1
                    out += s.tick(now)
                    now += 0.005 + rnd.uniform(0, 0.010)
                v = values(out)
                self.assertEqual(len(out), rec_fps * 20)
                self.assertEqual(v[0], 0)
                self.assertEqual({(b - a) % 256 for a, b in zip(v, v[1:])}, {step})

    def test_start_on_change_zeros(self):
        """Idle frames equal to the idle frame are dropped until the first change."""
        s = new_session(start_on_change=True)
        self.assertFalse(s.changed)
        for i in range(10):
            send(s, 0, 0, i / 10)
        self.assertEqual(s.tick(1.0), [])
        self.assertEqual(s.state, ARMED)
        for i in range(5):
            send(s, 0, i + 1, 1.0 + i / 10)
        self.assertTrue(s.changed)
        self.assertEqual(values(s.tick(1.45)), [1, 2, 3, 4, 5])
        self.assertEqual(s.state, RECORDING)

    def test_start_on_change_idle_value(self):
        """The idle frame is the last data before Start Record, not always black."""
        asm = FrameAssembler(make_layout(1, 0, 1, 0))
        asm.on_packet(parse_packet(build_artdmx(0, bytes([7] * 4), 0)), 0.0)
        s = RecordingSession(asm, 10, start_on_change=True)
        for i in range(6):
            send(s, 0, 7, 0.1 + i / 10)
        self.assertEqual(s.tick(1.0), [])
        for i in range(5):
            send(s, 0, 8 + i, 1.0 + i / 10)
        self.assertEqual(values(s.tick(1.45)), [8, 9, 10, 11, 12])

    def test_start_on_change_wait_off(self):
        """Wait mode off: stay armed until the first changed frame, then snapshot."""
        s = new_session(wait_complete=False, start_on_change=True)
        send(s, 0, 0, 0.0)
        self.assertEqual(s.tick(0.5), [])
        self.assertEqual(s.state, ARMED)
        send(s, 0, 3, 0.6)
        self.assertEqual(s.tick(0.6), [])
        self.assertEqual(s.state, RECORDING)
        self.assertEqual(values(s.tick(0.65)), [3])

    def test_start_on_change_off_by_default(self):
        """With the option off (default) idle frames are recorded at once."""
        s = new_session()
        self.assertTrue(s.changed)
        for i in range(5):
            send(s, 0, 0, i / 10)
        self.assertEqual(values(s.tick(0.45)), [0, 0, 0, 0, 0])

    def test_idle_text(self):
        """idle_text reports black or the number of lit channels."""
        self.assertEqual(idle_text(bytes(8)), "idle frame: black")
        self.assertEqual(
            idle_text(bytes([0, 5, 0, 255])),
            "warning: idle frame is not black (2 channels lit)",
        )
        self.assertEqual(new_session(start_on_change=True).idle, bytes(4))


if __name__ == "__main__":
    unittest.main()

