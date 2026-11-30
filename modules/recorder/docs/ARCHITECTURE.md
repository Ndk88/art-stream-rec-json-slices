# recorder — Architecture

Read-only for the implementing agent. Changes are made by the user/reviewer only.
Sections marked **(outline)** get their exact API before the matching task is issued.

## 1. Goal

Desktop app (tkinter) that listens to Art-Net, records a light show at a chosen frame rate
and saves it as one JSON v1 zip (`docs/JSON-V1-SPEC.md`). Standard library only,
Python 3.13, Windows 11.

## 2. File layout

```
modules/recorder/
  __init__.py              empty
  run_recorder.py          R06  entry point (starts the window)
  core/                    logic, no tkinter, fully unit-tested
    __init__.py            empty
    assembler.py           R01  ArtDmx packets -> complete source frames
    session.py             R02  frame clock, recording states, skip, duration, counters
    writer.py              R03  parts to disk, meta.json, zip
    settings.py            R04  settings.json load/save
    worker.py              R04  background thread: UDP receive + session, queue to UI
  ui/                      tkinter only, thin
    __init__.py            empty
    form.py                R05  input fields, calculated line, validation
    status_view.py         R06  universe table, counters, progress
    app.py                 R06  main window, buttons, wiring
  tests/
    __init__.py            empty
    test_<file>.py         one per core file
  docs/  ARCHITECTURE.md  progress.md  tasks/
```

Entry point is `run_recorder.py`, NOT `recorder.py`: a file named like its package would
shadow the package on import. `run_recorder.py` puts `modules/` at the front of `sys.path`:
`sys.path.insert(0, str(Path(__file__).resolve().parent.parent))`.

Dependency direction: `common` <- `core.assembler` <- `core.session` <- `core.writer`
<- `core.worker` <- `ui.*` <- `run_recorder.py`.

## 3. Data flow

```
worker thread:
  UDP packet -> parse_packet -> FrameAssembler.on_packet      (assembler: R01)
              if it returned True -> RecordingSession.on_source_frame(latest_complete(), now)
  every loop -> RecordingSession.tick(now) -> frames -> PartWriter.add_frame
  ~10 Hz     -> status snapshot -> queue.Queue -> UI
UI thread (tkinter mainloop):
  root.after(100 ms) -> read queue -> update table/counters
  buttons -> command queue -> worker
```

Frame model (decided):
- **Source frame** = all universes of the layout received at least once since the previous
  source frame ("complete"). Built by the assembler; the worker passes it to the session
  together with its arrival time.
- **Recorded frame** = what the recorder's own clock takes at `fps` ticks per second.
  Wait mode ON (default): for each tick the session picks the newest source frame that
  arrived **at or before the tick's own time** (not "now" of the loop, which can be late);
  if it is the same source frame as for the previous tick, `missing_frames += 1`.
  Wait mode OFF: `assembler.snapshot()`; if any universe had no packet since the previous tick,
  `partial_source_frames += 1`.
- Clock phase (wait mode): the session waits for 5 source frames, measures the source period
  from them and puts the first tick **half a source period after the first source frame**.
  Ticks then fall between source frames, so jitter cannot cause doubled/skipped frames
  (verified by simulation: 60->60, 30->30, 60->30 fps with 6 ms network and 15 ms loop jitter).
  Recording still begins with the very first source frame (the 5 frames are kept in history).
- Recording always starts on the first source data after "Start record"
  (the old "Start recording on first packet" checkbox is not needed).

## 4. core/assembler.py (R01)

```python
def sequence_gap(prev: int, cur: int) -> int
```
Same rules as the sniffer (sequence space 1..255, 0 = disabled):
- `prev == 0` or `cur == 0` -> 0
- `d = (cur - prev) % 255`; `d == 1` -> 0; `2 <= d <= 128` -> `d - 1`; otherwise -> -1

| prev | cur | result |
|---|---|---|
| 10 | 11 | 0 |
| 255 | 1 | 0 |
| 10 | 13 | 2 |
| 254 | 2 | 2 |
| 10 | 10 | -1 |
| 13 | 10 | -1 |
| 0 | 50 | 0 |
| 50 | 0 | 0 |

```python
@dataclass
class UniverseTrack:                 # mutable receive state of one layout universe
    port_address: int
    data: bytes = b""                # DMX data of the newest packet
    sequence: int = 0                # sequence of the newest packet
    packets: int = 0
    lost: int = 0
    last_seen: float | None = None   # `now` of the newest packet

@dataclass(frozen=True, slots=True)
class UniverseStatus:                # read-only view for the UI
    port_address: int
    packets: int
    lost: int
    age: float | None                # now - last_seen, None if never received
    length: int                      # len(data) of the newest packet

class FrameAssembler:
    def __init__(self, layout: Layout) -> None
    layout: Layout                   # attribute
    complete_count: int              # attribute: complete source frames since start / last reset
    def on_packet(self, packet: ArtDmxPacket, now: float) -> bool
    def build_frame(self) -> bytes
    def latest_complete(self) -> bytes | None
    def snapshot(self) -> tuple[bytes, int]
    def lost_packets(self) -> int
    def universe_status(self, now: float) -> list[UniverseStatus]
    def reset_counters(self) -> None
```

Private state: `_slices = layout.universe_slices()`, `_ports` (their port-addresses in order),
`_tracks: dict[int, UniverseTrack]`, `_pending: set[int]`, `_stale: set[int]`,
`_latest: bytes | None`. At start `_pending` and `_stale` hold all ports, `_latest` is None,
`complete_count` is 0.

`on_packet(packet, now)`:
1. If `packet.opcode != OP_DMX` (ArtNzs is ignored) or its port_address is not in the layout:
   return False, change nothing.
2. Track update: if `track.last_seen is not None`, `gap = sequence_gap(track.sequence,
   packet.sequence)`, and `gap > 0` adds to `track.lost`. Then set `sequence`, `data`,
   `last_seen = now`, `packets += 1`.
3. Remove the port from `_pending` and from `_stale`.
4. If `_pending` is now empty: `_latest = build_frame()`, `complete_count += 1`,
   `_pending` = all ports again, return True. Otherwise return False.

`build_frame()`: concatenation over the slices in order. For each slice:
`chunk = track.data[dmx_offset : dmx_offset + byte_count]`, padded with zero bytes to
`byte_count` (universe never received or packet too short -> zeros). Length = `layout.stride`.

`snapshot()`: returns `(build_frame(), len(_stale))`, then `_stale` = all ports again.
It does not change `complete_count` or `_latest`.

`universe_status(now)`: one item per layout universe, ascending port-address.

`reset_counters()` (called when recording starts): `complete_count = 0`; every track
`packets = 0`, `lost = 0` (keep `data`, `sequence`, `last_seen`); `_pending` and `_stale` =
all ports; `_latest = None` (recording waits for a NEW complete frame).

## 5. core/session.py (R02)

### 5.1 Constants

```python
ARMED: str = "armed"            # waiting for source data
RECORDING: str = "recording"
DONE: str = "done"              # duration reached
STOPPED: str = "stopped"        # stopped by the user
CLOCK_EPSILON: float = 1e-9
HISTORY_SIZE: int = 32          # source frames kept for tick selection
ARM_FRAMES: int = 5             # source frames needed to measure the source period
```

### 5.2 FrameClock

```python
class FrameClock:
    def __init__(self, fps: int, start: float) -> None
    def due(self, now: float) -> list[float]
```
Tick i (i = 0, 1, 2, ...) is at `start + i / fps`. `due(now)` returns the times of the ticks
that became due since the previous call, oldest first, and remembers how many it has given:
- `now < start` -> `[]`
- `total = math.floor((now - start) * fps + CLOCK_EPSILON) + 1` (ticks due up to now);
  return `[start + i / fps for i in range(given, total)]`, then `given = max(given, total)`.
Always compute from `start` and `i` (never add 1/fps repeatedly: that drifts).

### 5.3 SessionCounters and RecordingSession

```python
@dataclass
class SessionCounters:
    missing_frames: int = 0
    partial_source_frames: int = 0
    first_frame_partial: int = 0
    post_skip_frames: int = 0

class RecordingSession:
    def __init__(self, assembler: FrameAssembler, fps: int, wait_complete: bool = True,
                 skip_frames: int = 0, duration_frames: int = 0) -> None
    # public attributes: assembler, fps, wait_complete, skip_frames, duration_frames,
    #                    state (starts ARMED), frames_out (starts 0), counters (SessionCounters)
    def on_source_frame(self, frame: bytes, now: float) -> None
    def tick(self, now: float) -> list[bytes]
    def stop(self) -> None
    def debug_counters(self) -> dict[str, int]
```
Private state: `_clock: FrameClock | None = None`,
`_history: deque[tuple[float, int, bytes]] = deque(maxlen=HISTORY_SIZE)` holding
`(arrival time, source index, frame)`, `_source_index = 0`, `_last_index = 0`.

`__init__`: ValueError if fps not in 1..MAX_FPS, or skip_frames < 0, or duration_frames < 0.
Calls `assembler.reset_counters()`. `duration_frames = 0` means "until stop()".

`on_source_frame(frame, now)`: `_source_index += 1`; append `(now, _source_index, frame)`.

`stop()`: if state is ARMED or RECORDING -> STOPPED. Otherwise nothing.

`debug_counters()` returns exactly these keys:
`post_skip_frames`, `missing_frames`, `partial_source_frames`, `first_frame_partial` (from
`counters`), `recorded_frames_raw = assembler.complete_count`,
`lost_packets = assembler.lost_packets()`.

Pseudocode (implement exactly this logic):

```
tick(now):
    if state in (DONE, STOPPED): return []
    if state == ARMED and not _arm(now): return []
    out = []
    for tick_time in _clock.due(now):
        frame, missing, partial = _take(tick_time)
        if counters.post_skip_frames < skip_frames:
            counters.post_skip_frames += 1
            continue                          # skipped frames do not touch other counters
        if missing: counters.missing_frames += 1
        if partial:
            counters.partial_source_frames += 1
            if frames_out == 0: counters.first_frame_partial = 1
        out.append(frame); frames_out += 1
        if duration_frames > 0 and frames_out >= duration_frames:
            state = DONE; break
    return out

_arm(now) -> bool:
    if wait_complete:
        if len(_history) < ARM_FRAMES: return False
        first_time = _history[0][0]
        period = (_history[ARM_FRAMES - 1][0] - first_time) / (ARM_FRAMES - 1)
        start = first_time + period / 2
    else:
        if no universe in assembler.universe_status(now) has packets > 0: return False
        start = now + 0.5 / fps
    _clock = FrameClock(fps, start); state = RECORDING; return True

_take(tick_time) -> (frame, missing, partial):
    if wait_complete:
        chosen = _history[0]
        for item in _history:                 # history is in arrival order
            if item[0] <= tick_time: chosen = item
        missing = (chosen[1] == _last_index); _last_index = chosen[1]
        return chosen[2], missing, False
    frame, stale = assembler.snapshot()
    return frame, False, stale > 0
```

## 6. core/writer.py (R03, outline)

- `PartWriter(temp_dir, stride, frames_per_part)`: `add_frame(frame)`; every
  `frames_per_part` frames it encodes the part (`encode_part`), checks it with `validate_part`
  and writes `seq_NNNN.json` (`dumps_compact`) into `temp_dir`. Memory holds one part at most.
- `finish(...) -> Path`: writes the last part, builds `meta.json` (`build_meta`,
  `build_debug`), checks it with `validate_meta`, zips everything (`ZIP_DEFLATED`, level 9)
  as `<out_dir>/<zip_base_name>.zip.part`, renames it to `.zip`, deletes `temp_dir`.
- `frames_per_part = part_seconds * fps`.

## 7. core/settings.py and core/worker.py (R04, outline)

- `settings.json` next to `run_recorder.py`: all UI field values; missing or broken file ->
  defaults; unknown keys ignored.
- Worker thread owns the socket, assembler, session and writer. UI talks to it only through
  two `queue.Queue` objects (commands in, status snapshots out). Socket timeout 5 ms.
- Status snapshot (~10 Hz): state, elapsed seconds, recorded frames, counters,
  `universe_status` list, last error text.

## 8. UI (R05, R06, outline)

Left column, "Show": Installation name, Chips tag, Chips count, Sequence name,
Sequence version (int), Duration in seconds (0 = manual stop), FPS (30 / 60 / custom 1..60),
Part length in seconds (default 60), Developer notes.
"Input mapping": Start universe (port-address, with "N.S.U" hint), Start channel,
Chips per universe (0 = auto).
Calculated line (read-only): chips per universe, universes, stride, total frames, parts.
"Post-processing": Skip first frames (checkbox + count); Loop blend (disabled,
label "in development").
Output folder + Browse.

Right column: IP, UDP port, Start/Stop server, universe status table, Start/Stop record,
checkbox "Wait for complete source frames" (default on),
progress bar (when duration > 0), log lines.
