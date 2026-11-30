# R02 — Recording session

## Goal
Implement `recorder/core/session.py` exactly as specified in
`modules/recorder/docs/ARCHITECTURE.md` section 5. Follow the pseudocode in 5.3 line by line.
Pure logic: no sockets, no `time` calls, no printing. Time always comes in as `now`.

## Files
- create `modules/recorder/core/session.py`
- create `modules/recorder/tests/test_session.py`
- update `modules/recorder/docs/progress.md`

Do NOT modify `assembler.py`. Imports: `math`, `collections.deque`, `dataclasses.dataclass`,
`from common.format import MAX_FPS`, `from recorder.core.assembler import FrameAssembler`.

## Test helpers (put in test_session.py exactly like this)
```python
def new_session(fps: int = 10, chips: int = 1, cpu: int = 0, **kwargs: object) -> RecordingSession:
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
    return [f[0] for f in frames]
```
With `prime` at 10 fps the measured source period is 0.1 s, so the first tick is at 0.05
and ticks follow at 0.15, 0.25, 0.35, ...

## Tests (modules/recorder/tests/test_session.py) — all required
1. FrameClock(10, 10.0): `due(9.99) == []`; `due(10.0) == [10.0]`; `due(10.0) == []`;
   `due(10.25)` has 2 items, assertAlmostEqual to 10.1 and 10.2; `due(9.0) == []`.
2. Exact ticks (subTest fps 30, 44, 60): `FrameClock(fps, 123.456)`;
   `[len(c.due(123.456 + i / fps)) for i in range(1000)] == [1] * 1000`.
3. ValueError (subTest) for `new_session(fps=0)`, `fps=61`, `skip_frames=-1`, `duration_frames=-1`.
4. Session resets the assembler: one packet into a fresh 1-chip assembler (complete_count 1),
   then `RecordingSession(asm, 10)` -> `asm.complete_count == 0`.
5. Arming: `tick(0.0) == []`; send values 1..4 at 0.0, 0.1, 0.2, 0.3; `tick(0.39) == []`,
   state ARMED; send 5 at 0.4; `values(tick(0.4)) == [1, 2, 3, 4]`, state RECORDING;
   `values(tick(0.45)) == [5]`; `frames_out == 5`.
6. Source period: `new_session(fps=5)`, `prime`; `values(tick(0.46)) == [1, 3, 5]`.
7. Holds: `prime`; `values(tick(0.45)) == [1, 2, 3, 4, 5]`; `values(tick(0.55)) == [5]`,
   `missing_frames == 1`; send 6 at 0.6; `values(tick(0.75)) == [6, 6]`, `missing_frames == 2`,
   `frames_out == 8`.
8. Duration: `new_session(duration_frames=3)`, `prime`; `values(tick(0.45)) == [1, 2, 3]`,
   state DONE; `tick(2.0) == []`; `frames_out == 3`.
9. Skip: `new_session(skip_frames=2)`, `prime`; `values(tick(0.45)) == [3, 4, 5]`;
   `post_skip_frames == 2`; `frames_out == 3`.
10. Skipped frames are not counted as missing: `new_session(skip_frames=6)`, `prime`;
    `tick(0.55) == []`, `post_skip_frames == 6`, `missing_frames == 0`;
    `values(tick(0.65)) == [5]`, `missing_frames == 1`.
11. Wait mode off: `new_session(chips=2, cpu=1, wait_complete=False)` (2 universes, stride 8).
    `tick(0.0) == []`; send 5 to port 0 at 0.0; `tick(0.0) == []` and state RECORDING;
    `tick(0.05) == [bytes([5] * 4) + bytes(4)]`; `partial_source_frames == 1`,
    `first_frame_partial == 1`; send 6 to port 0 and 9 to port 1 at 0.1;
    `tick(0.15) == [bytes([6] * 4) + bytes([9] * 4)]`; partial still 1; `missing_frames == 0`.
12. Wait mode off, full first frame: same session type; send 5 to ports 0 and 1 at 0.0;
    `tick(0.0)`, `tick(0.05)`, `tick(0.15)` -> `first_frame_partial == 0`,
    `partial_source_frames == 1` (the 0.15 tick saw no new packets).
13. Stop: `stop()` on a new session -> STOPPED; after `prime`, `tick(1.0) == []`.
    Second session: `prime`, `tick(0.45)`, `stop()` -> STOPPED, `tick(5.0) == []`, `frames_out == 5`.
14. Debug counters: `new_session(skip_frames=1)`, `prime`, send value 9 at 0.5 with seq=8,
    `tick(0.65)`; `debug_counters() == {"post_skip_frames": 1, "recorded_frames_raw": 6,
    "missing_frames": 1, "partial_source_frames": 0, "lost_packets": 2, "first_frame_partial": 0}`.
15. Jitter (subTest over `(rec_fps, src_fps, step)` = (60, 60, 1), (30, 60, 2), (30, 30, 1)):
    ```python
    rnd = random.Random(1)
    s = new_session(fps=rec_fps, chips=256, duration_frames=rec_fps * 20)
    events = sorted((1.0 + i / src_fps + rnd.uniform(0, 0.006), port, i)
                    for i in range(src_fps * 23) for port in (0, 1))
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
    ```
    Assert `len(out) == rec_fps * 20`, `v[0] == 0`, and
    `{(b - a) % 256 for a, b in zip(v, v[1:])} == {step}` (no doubled or skipped frames).

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (R01 tests too), < 5 s.
- No `time` import, no sockets, no prints in `session.py`.
- `modules/recorder/docs/progress.md`: R02 = done, one note line.
