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
  every loop -> RecordingSession.tick(now) -> frames -> PartWriter.add_frame
  ~10 Hz     -> status snapshot -> queue.Queue -> UI
UI thread (tkinter mainloop):
  root.after(100 ms) -> read queue -> update table/counters
  buttons -> command queue -> worker
```

Frame model (decided):
- **Source frame** = all universes of the layout received at least once since the previous
  source frame ("complete"). Built by the assembler.
- **Recorded frame** = what the recorder's own clock takes at `fps` ticks per second.
  Wait mode ON (default): the latest complete source frame; if no new one arrived since the
  previous tick, the previous frame is repeated and `missing_frames += 1`.
  Wait mode OFF: `assembler.snapshot()`; if any universe had no packet since the previous tick,
  `partial_source_frames += 1`.
- The clock starts at the first complete source frame (or first packet in wait-off mode)
  **plus half a frame period**, so ticks fall between source frames and network jitter
  does not cause double/skipped frames when the source runs at the same fps.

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

## 5. core/session.py (R02, outline)

- `FrameClock(fps, start)`: tick i is due at `start + i / fps`; `due(now)` returns how many
  ticks became due since the previous call (computed from absolute time, no drift).
- `RecordingSession(assembler, fps, wait_complete, skip_frames, duration_frames)` with states
  `ARMED` (waiting for the first complete frame / first packet) -> `RECORDING` ->
  `DONE` (duration reached) or `STOPPED` (user). `duration_frames = 0` means manual stop.
- `tick(now) -> list[bytes]`: frames to append to the writer (usually 0 or 1).
- First `skip_frames` recorded frames are dropped (`post_skip_frames`).
- Counters for debug: `missing_frames`, `partial_source_frames`, `first_frame_partial`,
  `post_skip_frames`; `recorded_frames_raw = assembler.complete_count`,
  `lost_packets = assembler.lost_packets()`.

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
checkboxes "Start recording on first packet" and "Wait for complete source frames",
progress bar (when duration > 0), log lines.
