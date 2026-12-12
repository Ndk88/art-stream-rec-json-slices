# recorder — Architecture

Read-only for the implementing agent. Changes are made by the user/reviewer only.
Sections marked **(outline)** get their exact API before the matching task is issued.

## 1. Goal

Desktop app (tkinter) that listens to Art-Net, records a light show at a chosen frame rate
and saves it as one JSON show zip, format version 2 (`docs/JSON-SPEC.md`). Standard library only,
Python 3.13, Windows 11.

## 2. File layout

```
modules/recorder/
  __init__.py              empty
  run_recorder.py          R09  entry point (starts the window)
  core/                    logic, no tkinter, fully unit-tested
    __init__.py            empty
    assembler.py           R01  ArtDmx packets -> complete source frames
    session.py             R02  frame clock, recording states, skip, duration, counters
    writer.py              R03  parts to disk, meta.json, zip
    fields.py              R04  form field rules: input filters, validation, RecordConfig
    patch_csv.py           R26  lighting patch CSV -> per-universe Layout, tips, log lines
    mvr_export.py          R30  patch CSV -> MVR file (scene + generated GDTF) for UE
    tips.py                R15  tip texts next to the inputs, output file name
    settings.py            R05  settings.json load/save
    worker.py              R06  background thread: UDP receive, session, writer, status
  ui/                      tkinter only, thin
    __init__.py            empty
    form.py                R07  input fields, calculated line, highlighting
    status_view.py         R08  universe table, counters, progress
    progress_bar.py        R19  canvas progress bar with text and activity
    app.py                 R09  main window, buttons, wiring
  tests/
    __init__.py            empty
    test_<file>.py         one per source file (ui tests open a hidden real window)
  docs/  ARCHITECTURE.md  progress.md  tasks/
```

Entry point is `run_recorder.py`, NOT `recorder.py`: a file named like its package would
shadow the package on import. `run_recorder.py` puts `modules/` at the front of `sys.path`:
`sys.path.insert(0, str(Path(__file__).resolve().parent.parent))`.

Dependency direction: `common` <- `core.assembler` <- `core.session` <- `core.writer`;
`common` <- `core.patch_csv` <- `core.fields` <- `core.settings`; `core.patch_csv` <- `core.mvr_export`; `core.fields` <- `core.tips`; `core.*` <- `core.worker` <- `ui.*` <- `run_recorder.py`.

## 3. Data flow

```
worker thread:
  UDP packet -> parse_packet -> FrameAssembler.on_packet      (assembler: R01)
              if it returned True -> RecordingSession.on_source_frame(latest_complete(), now)
  every loop -> RecordingSession.tick(now) -> frames -> PartWriter.add_frame
  ~10 Hz     -> status snapshot (stored under a lock) + message list
UI thread (tkinter mainloop):
  root.after(100 ms) -> worker.status(), worker.take_messages() -> update table/log
  buttons -> worker.start_record() / stop_record() (command queue)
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

## 4. core/assembler.py (R01; ignored universes: see 11.2; P/Sec: see 12.1)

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

## 6. core/writer.py (R03)

Why streaming: encoding a whole 12-universe part (22 million values) in one `json.dumps`
call blocks the worker loop for ~1.6 s, packets pile up in the socket buffer and get wrong
arrival times. Writing each frame as it comes costs ~0.35 ms per frame (2% of a 60 fps budget).

```python
ZIP_LEVEL: int = 9

class PartWriter:
    def __init__(self, temp_dir: Path, stride: int, frames_per_part: int) -> None
    # public attributes: temp_dir, stride, frames_per_part,
    #                    parts: list[PartInfo] (closed parts), frames_total: int
    def add_frame(self, frame: bytes) -> None
    def finish(self, out_dir: Path, info: ShowInfo, layout: Layout, fps: int,
               counters: Mapping[str, int], developer_notes: str, seq_id: str,
               recorded_at: str, recorder_version: str) -> Path
    def abort(self) -> None
```
Private state: `_file: BinaryIO | None` (open part file), `_part_frames: int`,
`_prev: bytes | None` (previous frame of the open part).

`__init__`: ValueError if stride < 1 or frames_per_part < 1.
`temp_dir.mkdir(parents=True, exist_ok=False)` (an existing folder raises FileExistsError).

`add_frame(frame)` — must produce files byte-identical to
`dumps_compact(encode_part(frames_of_that_part, stride))`:
```
if len(frame) != stride: raise ValueError
if _file is None:                                   # start a new part
    open temp_dir / part_file_name(len(parts)) for "wb"; write b'{"seq":['
    _part_frames = 0; _prev = None
else:
    write b","
if frame == _prev: write b"{}"
else: write b'{"d":' + dumps_compact(list(frame)) + b"}"; _prev = frame
_part_frames += 1; frames_total += 1
if _part_frames == frames_per_part: _close_part()
```
`_close_part()`: write `b"]}"`, close the file, `_file = None`, append
`PartInfo(part_file_name(len(parts)), frames_total - _part_frames + 1, _part_frames)`.

`finish(...)`, in this order:
1. Close the open part if any.
2. ValueError("no frames recorded") if `parts` is empty;
   ValueError if `layout.stride != stride`.
3. Self-check: for each part `json.loads` its file and `validate_part(doc, file, stride, frames)`;
   first error -> `raise ValueError(error)`. (Takes ~1.5 s per minute of 12 universes; fine at the end.)
4. `doc = {"meta": build_meta(info, layout, fps, parts, seq_id, recorded_at, recorder_version),
   "debug": build_debug(counters, developer_notes)}`; `validate_meta(doc)` error -> ValueError.
   Write `temp_dir / "meta.json"` = `dumps_compact(doc)`.
5. `out_dir.mkdir(parents=True, exist_ok=True)`; `base = zip_base_name(info.installation_name, info.sequence_name, info.sequence_version)`.
   Write `out_dir / (base + ".zip.part")` with `zipfile.ZipFile(..., "w", ZIP_DEFLATED,
   compresslevel=ZIP_LEVEL)`: parts in order (`zf.write(file, arcname=name)`), then meta.json.
6. `os.replace` the `.zip.part` to `out_dir / (base + ".zip")`.
7. `shutil.rmtree(temp_dir, ignore_errors=True)`; return the `.zip` path.
On any error before step 7 the temp folder is kept (useful for debugging).

`abort()`: close the open file if any, `shutil.rmtree(temp_dir, ignore_errors=True)`.

## 7. core/fields.py (R04; name length: see 11.1; slices wording, tips.py: see 12.1)

All form values travel as `dict[str, str]` (tkinter variables as text; checkboxes "0"/"1").
Rules decided by the user: every text field is **Latin only** (printable ASCII 32..126);
every number field accepts **digits only**. The output folder path is the one exception
(it may contain Cyrillic, e.g. `C:\Users\Андрей\...`, and is not part of the show data).

### 7.1 Constants (exact values)

```python
MAX_PARTS: int = 9999
DEFAULTS: dict[str, str] = {
    "installation_name": "Installation", "chips_tag": "chip", "chips": "104",
    "sequence_name": "Sequence", "sequence_version": "1", "duration_s": "10", "fps": "60",
    "part_seconds": "60", "developer_notes": "", "start_universe": "0", "start_channel": "1",
    "chips_per_universe": "0", "skip_enabled": "0", "skip_frames": "0", "wait_complete": "1",
    "ip": "0.0.0.0", "port": "6454", "output_dir": "",
}   # this key order is also the order in settings.json
REQUIRED_TEXT_KEYS: tuple[str, ...] = ("installation_name", "chips_tag", "sequence_name")
TEXT_KEYS: tuple[str, ...] = REQUIRED_TEXT_KEYS + ("developer_notes",)
INT_RANGES: dict[str, tuple[int, int]] = {
    "chips": (1, 100000), "sequence_version": (1, 9999), "duration_s": (0, 86400),
    "fps": (1, 60), "part_seconds": (1, 3600), "start_universe": (0, 32767),
    "start_channel": (1, 509), "chips_per_universe": (0, 128), "skip_frames": (0, 100000),
    "port": (1, 65535),
}
BOOL_KEYS: tuple[str, ...] = ("skip_enabled", "wait_complete")
LAYOUT_KEYS: tuple[str, ...] = ("chips", "start_universe", "start_channel", "chips_per_universe")
```

### 7.2 RecordConfig

```python
@dataclass(frozen=True, slots=True)
class RecordConfig:
    info: ShowInfo            # names stripped of surrounding spaces, sequence_version int
    layout: Layout            # make_layout(chips, start_universe, start_channel, chips_per_universe)
    fps: int
    duration_frames: int      # duration_s * fps (0 = manual stop)
    frames_per_part: int      # part_seconds * fps
    skip_frames: int          # skip_frames if skip_enabled == "1" else 0
    wait_complete: bool       # wait_complete == "1"
    developer_notes: str      # as typed (not stripped)
    ip: str
    port: int
    output_dir: Path
```

### 7.3 Functions

```python
def is_latin_text(text: str) -> bool        # all(32 <= ord(ch) <= 126 for ch in text); "" -> True
def allow_text_input(proposed: str) -> bool # Tk validatecommand: is_latin_text(proposed)
def allow_digits_input(proposed: str) -> bool
    # proposed == "" or (proposed.isascii() and proposed.isdigit())
def allow_ip_input(proposed: str) -> bool   # len <= 15 and only the characters 0-9 and "."
def is_ipv4(text: str) -> bool              # exactly 4 dot-separated parts, each ASCII digits,
                                            # at most 3 digits, value <= 255
def universe_hint(text: str) -> str
    # "" unless allow_digits_input(text), text != "" and int(text) <= 32767;
    # else f"{p >> 8}.{(p >> 4) & 0x0F}.{p & 0x0F}"   (291 -> "1.2.3")
def validate_form(values: Mapping[str, str]) -> dict[str, str]
def parse_form(values: Mapping[str, str]) -> RecordConfig
def summary_line(values: Mapping[str, str]) -> str
```

`validate_form(values)` returns `{key: message}` (empty = valid). A missing key counts as "".
Checks, each key gets at most one message:
1. TEXT_KEYS: not `is_latin_text` -> `"Latin letters only"`; else a REQUIRED_TEXT_KEYS value
   that is empty after `.strip()` -> `"required"`.
2. INT_RANGES (in dict order): not (`isascii()` and `isdigit()`) -> `"numbers only"`;
   out of range -> `f"must be {low}..{high}"`.
3. BOOL_KEYS: not "0" or "1" -> `"must be 0 or 1"`.
4. `ip`: not `is_ipv4` -> `"invalid IPv4 address"`.
5. `output_dir` empty after `.strip()` -> `"choose an output folder"`.
6. If all LAYOUT_KEYS passed step 2: `make_layout(...)` raising ValueError ->
   `errors["chips_per_universe"] = "layout does not fit Art-Net"`.
7. If `duration_s` and `part_seconds` passed step 2 and
   `math.ceil(duration_s / part_seconds) > MAX_PARTS` -> `errors["part_seconds"] = "more than 9999 parts"`.

`parse_form(values)`: if `validate_form` is not empty, take the alphabetically first key and
`raise ValueError(f"{key}: {message}")`; otherwise build RecordConfig as in 7.2.

`summary_line(values)`: if any of LAYOUT_KEYS, "fps", "duration_s", "part_seconds" has an
error -> `"check the highlighted fields"`. Else with `layout = make_layout(...)`,
`head = f"{layout.chips_per_universe} chips/universe | {layout.universes} universes | stride {layout.stride}"`,
`per_part = part_seconds * fps`:
- duration_s == 0 -> `f"{head} | manual stop | {per_part} frames per part"`
- else `frames = duration_s * fps` -> `f"{head} | {frames} frames | {math.ceil(frames / per_part)} parts"`

## 8. core/settings.py (R05)

```python
SETTINGS_FILE: str = "settings.json"
def load_settings(path: Path) -> dict[str, str]
def save_settings(path: Path, values: Mapping[str, str]) -> None
```
`load_settings`: start from `dict(DEFAULTS)` (a copy); read `json.loads(path.read_text(encoding="utf-8"))`;
on `OSError`, `UnicodeDecodeError`, `json.JSONDecodeError` or a non-dict -> return the copy.
For each key of DEFAULTS, take the file value only if it is a `str`. Unknown keys are ignored.
Never raises.

`save_settings`: `data = {key: str(values.get(key, DEFAULTS[key])) for key in DEFAULTS}`;
write `json.dumps(data, ensure_ascii=False, indent=2)` (UTF-8) to `path.name + ".tmp"` in the
same folder, then `os.replace` it onto `path`.

The app keeps `settings.json` next to `run_recorder.py`.

## 9. core/worker.py (R06; WorkerStatus.ignored: see 11.2)

### 9.1 Constants and helpers

```python
RECORDER_VERSION: str = "0.1.0"
RECV_BUFSIZE: int = 2048
SOCKET_TIMEOUT: float = 0.005
RCVBUF_BYTES: int = 8 * 1024 * 1024
STATUS_INTERVAL: float = 0.1
TEMP_PREFIX: str = "_recording_"
STATE_LISTENING = "listening"; STATE_ARMED = "armed"; STATE_RECORDING = "recording"
STATE_SAVING = "saving"; STATE_STOPPED = "stopped"          # all str

@dataclass(frozen=True, slots=True)
class WorkerStatus:
    state: str
    frames: int                     # session.frames_out, 0 without a session
    target_frames: int              # config.duration_frames
    fps: int
    counters: dict[str, int]        # session.debug_counters(), {} without a session
    universes: tuple[UniverseStatus, ...]
    packets: int                    # valid ArtDmx/ArtNzs packets received
    invalid: int                    # datagrams that raised ArtNetParseError

def now_text() -> str               # datetime.now().astimezone().replace(microsecond=0).isoformat()
def open_socket(ip: str, port: int) -> socket.socket
    # AF_INET/SOCK_DGRAM; try SO_RCVBUF = RCVBUF_BYTES (ignore OSError); bind((ip, port));
    # on bind failure close the socket and re-raise.
```

### 9.2 Worker

```python
class Worker:
    def __init__(self, config: RecordConfig, clock: Callable[[], float] = time.monotonic) -> None
    config: RecordConfig; assembler: FrameAssembler          # public attributes
    address -> tuple[str, int]      # @property: self._sock.getsockname()
    def start(self) -> None
    def start_record(self) -> None  # self._commands.put("start")
    def stop_record(self) -> None   # self._commands.put("stop")
    def stop(self, timeout: float = 5.0) -> None   # put("shutdown"), join the thread
    def status(self) -> WorkerStatus               # under self._lock
    def take_messages(self) -> list[str]           # under the lock: return the list, start a new one
```
Private state: `_clock`, `_commands: queue.Queue[str]`, `_lock = threading.Lock()`,
`_messages: list[str]`, `_status` (initially state STATE_STOPPED, frames 0,
target config.duration_frames, fps config.fps, {}, (), 0, 0), `_sock`, `_thread`,
`_session: RecordingSession | None`, `_writer: PartWriter | None`, `_seq_id`, `_recorded_at`,
`_packets = 0`, `_invalid = 0`. `_say(text)` appends a message under the lock.

The thread is the ONLY place that touches the socket, assembler, session and writer after
`start()`. The UI thread only calls the public methods.

Messages (exact): `f"listening on {ip}:{port}"`, `"record armed: waiting for Art-Net"`,
`"already recording"`, `"saving"`, `f"saved: {zip_path}"`, `f"error: {exc}"`,
`"recording aborted"`, `"stopped"`.

```
start():
    _sock = open_socket(config.ip, config.port)          # OSError goes to the caller
    _say(f"listening on {ip}:{port}") with (ip, port) = address
    _publish_status()
    _thread = threading.Thread(target=_run, name="artnet-worker", daemon=True); _thread.start()

_run():
    _sock.settimeout(SOCKET_TIMEOUT); next_status = 0.0
    try:
        while _handle_commands():
            _receive(); _record_step()
            now = _clock()
            if now >= next_status: _publish_status(); next_status = now + STATUS_INTERVAL
    finally:
        if _writer is not None: _writer.abort(); _writer = None; _say("recording aborted")
        _sock.close(); _say("stopped"); _publish_status(STATE_STOPPED)

_handle_commands() -> bool:          # False = shutdown
    loop: command = _commands.get_nowait() (queue.Empty -> return True)
        "shutdown" -> return False
        "start"    -> _begin_record()
        "stop"     -> if _session is not None: _session.stop()

_begin_record():
    if _writer is not None: _say("already recording"); return
    _seq_id = str(uuid.uuid4()); _recorded_at = now_text()
    try: _writer = PartWriter(config.output_dir / f"{TEMP_PREFIX}{_seq_id[:8]}",
                              config.layout.stride, config.frames_per_part)
    except OSError as exc: _say(f"error: {exc}"); return
    _session = RecordingSession(assembler, config.fps, config.wait_complete,
                                config.skip_frames, config.duration_frames)
    _say("record armed: waiting for Art-Net")

_receive():
    try: raw, _addr = _sock.recvfrom(RECV_BUFSIZE)
    except (TimeoutError, ConnectionResetError): return
    now = _clock()
    try: packet = parse_packet(raw)
    except ArtNetParseError: _invalid += 1; return
    if not isinstance(packet, ArtDmxPacket): return
    _packets += 1
    if assembler.on_packet(packet, now) and _session is not None and _writer is not None
            and _session.state in (ARMED, RECORDING):
        _session.on_source_frame(assembler.latest_complete(), now)

_record_step():
    if _session is None or _writer is None: return
    if _session.state in (ARMED, RECORDING):
        for frame in _session.tick(_clock()): _writer.add_frame(frame)
    if _session.state not in (ARMED, RECORDING): _save(_session, _writer)

_save(session, writer):
    _publish_status(STATE_SAVING); _say("saving")
    try:
        path = writer.finish(config.output_dir, config.info, config.layout, config.fps,
                             session.debug_counters(), config.developer_notes, _seq_id,
                             _recorded_at, RECORDER_VERSION)
        _say(f"saved: {path}")
    except (ValueError, OSError) as exc:
        if writer.frames_total == 0: writer.abort()      # nothing recorded: drop the temp folder
        _say(f"error: {exc}")
    _writer = None                                       # the session stays for the last status

_state() -> str:
    _writer is None or _session is None -> STATE_LISTENING
    _session.state == ARMED -> STATE_ARMED; RECORDING -> STATE_RECORDING; else STATE_SAVING

_publish_status(state=None): build WorkerStatus (state or _state(), counters from the session,
    universes = tuple(assembler.universe_status(_clock()))) and store it under the lock.
```
Saving runs in the worker thread: receiving pauses for ~2.5 s per minute of a 12-universe
show. This is fine because the recording is already finished.

## 10. UI (R07, R08, R09)

tkinter + ttk only. The UI never parses packets or writes files itself: it reads values,
calls `core` functions and the Worker's public methods.

Tests of `ui/` create a real window: `root = tk.Tk(); root.withdraw()` in `setUp`,
and in `tearDown`: `root.destroy(); del <every attribute holding the root or widgets>;
gc.collect()`. App tests also cancel the poll timer first, inside the same try as destroy:
`root.after_cancel(app._poll_id)` (otherwise Tcl prints "invalid command name ..._poll"). The `gc.collect()` is required: otherwise Python may free Tk variables later
inside the worker thread, and Tcl aborts the whole process
("Tcl_AsyncDelete: async handler deleted by the wrong thread").

### 10.1 ui/form.py (R07; NAME kind: see 11.1; layout REPLACED by 12.2)

```python
TEXT, DIGITS, IP, PATH = "text", "digits", "ip", "path"
FPS_PRESETS: tuple[str, ...] = ("30", "60")
FPS_CUSTOM: str = "custom"
ERROR_COLOR: str = "#c62828"
SECTIONS = (                       # (title, ((key, label, kind), ...)), in this order
    ("Show", (("installation_name", "Installation name", TEXT), ("chips_tag", "Chips tag", TEXT),
              ("chips", "Chips count", DIGITS), ("sequence_name", "Sequence name", TEXT),
              ("sequence_version", "Sequence version", DIGITS),
              ("duration_s", "Duration, s (0 = manual stop)", DIGITS),
              ("part_seconds", "Part length, s", DIGITS), ("developer_notes", "Developer notes", TEXT))),
    ("Input mapping", (("start_universe", "Start universe (port-address)", DIGITS),
                       ("start_channel", "Start channel", DIGITS),
                       ("chips_per_universe", "Chips per universe (0 = auto)", DIGITS))),
    ("Network", (("ip", "Listen IP", IP), ("port", "UDP port", DIGITS))),
)
FILTERS = {TEXT: allow_text_input, DIGITS: allow_digits_input, IP: allow_ip_input}

class FormPanel(ttk.Frame):
    def __init__(self, master: tk.Misc, values: Mapping[str, str],
                 on_change: Callable[[], None] | None = None) -> None
    # public attributes:
    vars: dict[str, tk.StringVar]      # every DEFAULTS key except "fps", plus "fps_custom"
    entries: dict[str, ttk.Entry]      # every text/number/ip key, "fps_custom", "output_dir"
    error_labels: dict[str, ttk.Label] # every entry key except "fps_custom", plus "fps"
    summary_var: tk.StringVar          # summary_line(values)
    hint_var: tk.StringVar             # universe_hint(start_universe)
    fps_choice: tk.StringVar           # "30", "60" or "custom"
    locked: bool
    on_change: Callable[[], None] | None
    def get_values(self) -> dict[str, str]
    def set_values(self, values: Mapping[str, str]) -> None
    def refresh(self) -> dict[str, str]
    def set_locked(self, locked: bool) -> None
```
Layout (top to bottom, one `ttk.LabelFrame` per block, `grid` inside each block):
1. "Show": a row per field (label, entry, error label), then the FPS row:
   radiobuttons 30 / 60 / custom (variable `fps_choice`) + a 5-character entry `fps_custom`
   (digits filter) packed in one small frame; its error label is `error_labels["fps"]`.
2. "Input mapping": rows per field; a label with `hint_var` to the right of the first row.
3. "Network": rows per field, then checkbox "Wait for complete source frames"
   (`vars["wait_complete"]`, onvalue "1", offvalue "0").
4. "Post-processing": checkbox "Skip first frames" (`vars["skip_enabled"]`) + entry
   `skip_frames` (digits) in the same row; second row: a DISABLED checkbox
   "Loop blend (in development)" that is never enabled.
5. "Output folder": entry `output_dir` (NO input filter: the path may contain Cyrillic),
   button "Browse..." (`filedialog.askdirectory`), error label below.
6. A label with `summary_var` under all blocks.

Input filter for an entry: `entry.configure(validate="key",
validatecommand=(self.register(FILTERS[kind]), "%P"))`, so wrong characters cannot be typed.

Behaviour:
- Every variable (all `vars`, `fps_choice`) has `trace_add("write", ...)` calling `_changed()`.
- `_changed()`: return if `_loading`; if not locked, `fps_custom` entry is "normal" only when
  `fps_choice` is "custom", else "disabled"; then `refresh()`; then `on_change()` if set.
- `get_values()`: dict with exactly the DEFAULTS keys in DEFAULTS order;
  `"fps"` = `fps_choice` if it is "30"/"60", else the `fps_custom` text.
- `set_values(values)`: `_loading = True`; for each DEFAULTS key take `values.get(key, DEFAULTS[key])`;
  for "fps": a preset value -> `fps_choice` = value, `fps_custom` = ""; else `fps_choice` = "custom",
  `fps_custom` = value. Then `_loading = False` and ONE `_changed()`.
- `refresh()`: `errors = validate_form(get_values())`; each error label shows `errors.get(key, "")`;
  `hint_var` = `universe_hint(start_universe)`; `summary_var` = `summary_line(values)`; return errors.
- `set_locked(locked)`: `locked` attribute; every entry, checkbox, radiobutton and the Browse
  button get state "disabled"/"normal" (the Loop blend checkbox stays disabled); after
  unlocking, re-apply the `fps_custom` rule.
- `on_change` is NOT called during construction: keep it `None` until `set_values` in
  `__init__` has finished, then store the argument. (The app's callback reads `app.form`,
  which does not exist yet while the form is being built.)

### 10.2 ui/status_view.py (R08; REPLACED by 11.3, 12.3 and 13.2)

```python
COLUMNS = ("universe", "port", "packets", "lost", "age", "length")
HEADINGS = ("Universe", "Port", "Packets", "Lost", "Last packet", "Length")
STALE_AFTER: float = 1.0
MAX_LOG_LINES: int = 500

def universe_row(u: UniverseStatus) -> tuple[str, ...]
    # (f"{p >> 8}.{(p >> 4) & 0x0F}.{p & 0x0F}", str(p), str(packets), str(lost), age, str(length))
    # age: None -> "never"; > STALE_AFTER -> f"stale {age:.0f} s"; else f"{age * 1000:.0f} ms"
def status_line(s: WorkerStatus) -> str
    # seconds = frames / fps (0.0 if fps is 0); frames text "frames/target" if target_frames else "frames"
    # f"{state} | frames {frames_text} ({seconds:.1f} s) | missing {counters.get('missing_frames', 0)}"
    # f" | lost {counters.get('lost_packets', 0)} | packets {packets} | invalid {invalid}"
def progress_percent(s: WorkerStatus) -> float
    # 0.0 if target_frames <= 0, else min(100.0, 100.0 * frames / target_frames)

class StatusView(ttk.Frame):
    table: ttk.Treeview          # show="headings", COLUMNS/HEADINGS, height 10
    line_var: tk.StringVar       # initial "stopped"
    progress: ttk.Progressbar    # maximum 100.0
    log_text: tk.Text            # state "disabled" except while appending
    def __init__(self, master: tk.Misc) -> None
    def show(self, s: WorkerStatus) -> None
    def log(self, line: str) -> None
    def log_lines(self) -> list[str]
```
- `show`: rows = `universe_row` for each universe. If the row count differs from the table,
  delete all items and insert new ones; else update the existing items in place
  (`table.item(item, values=row)`, keeps the item ids). Then `line_var` = `status_line(s)`,
  `progress.configure(value=progress_percent(s))`.
- `log(line)`: enable the Text, insert `line + "\n"` at the end, if there are more than
  MAX_LOG_LINES lines delete the oldest, scroll to the end, disable again.
- `log_lines()`: `log_text.get("1.0", "end-1c").splitlines()`.

### 10.3 ui/app.py and run_recorder.py (R09; buttons: see 12.4)

```python
POLL_MS: int = 100
TITLE: str = f"Art-Stream Recorder {RECORDER_VERSION}"

class RecorderApp:
    def __init__(self, root: tk.Tk, settings_path: Path) -> None
    # public attributes: root, settings_path, worker (Worker | None), form, status_view,
    #                    server_button, record_button
    def toggle_server(self) -> None
    def start_server(self) -> bool
    def stop_server(self) -> None
    def toggle_record(self) -> None
    def close(self) -> None
```
Layout (exactly this; the user checks it by eye):
```
root (grid)
  row 0, column 0: FormPanel                      sticky "nsw"
  row 0, column 1: right = ttk.Frame              sticky "nsew"
      buttons = ttk.Frame(right), pack(fill="x")  "Start server" and "Start record" side by side
      StatusView(right), pack(fill="both", expand=True)
  root.columnconfigure(1, weight=1); root.rowconfigure(0, weight=1)
```
Do NOT put the StatusView under the form: the form is tall, the log would be cut off.
`root.title(TITLE)`. `root.protocol("WM_DELETE_WINDOW", self.close)`.
The form is created with `on_change=self._update_buttons`.
At the end of `__init__`: `_update_buttons()` and `_poll_id = root.after(POLL_MS, _poll)`.

```
start_server() -> bool:
    values = form.get_values()
    if form.refresh(): status_view.log("fix the highlighted fields first"); return False
    config = parse_form(values); _save(values)
    worker = Worker(config)
    try: worker.start()
    except OSError as exc:
        status_view.log(f"error: cannot listen on {config.ip}:{config.port}: {exc}"); return False
    self.worker = worker; form.set_locked(True); _poll_once(); return True

stop_server():
    if worker is not None: worker.stop(); _poll_once(); worker = None
    form.set_locked(False); _update_buttons()

toggle_server(): start_server() if worker is None else stop_server()
toggle_record():
    if worker is None: return
    if worker.status().state in (STATE_ARMED, STATE_RECORDING): worker.stop_record()
    else: worker.start_record()

close():
    _save(form.get_values())
    if worker is not None: worker.stop(); worker = None
    root.after_cancel(_poll_id); root.destroy()

_save(values): save_settings(settings_path, values); on OSError log f"cannot save settings: {exc}"
_poll(): _poll_once(); _poll_id = root.after(POLL_MS, _poll)
_poll_once():
    if worker is None: return
    status = worker.status(); status_view.show(status)
    for line in worker.take_messages(): status_view.log(line)
    _update_buttons(status.state)

_update_buttons(state=None):
    if worker is None:
        server_button: text "Start server", state "normal" only if validate_form(form.get_values()) is empty
        record_button: text "Start record", state "disabled"; return
    state = state or worker.status().state
    server_button: text "Stop server", "disabled" while state is armed/recording/saving, else "normal"
    record_button: text "Stop record" while armed/recording, else "Start record";
                   "disabled" while saving, else "normal"
```
Stopping the server is impossible while a recording runs (button disabled), so a recording
can only be lost by closing the window.

`run_recorder.py`:
```python
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # before project imports
def main() -> int:
    root = tk.Tk()
    app = RecorderApp(root, Path(__file__).resolve().parent / SETTINGS_FILE)
    try:
        root.mainloop()
    except KeyboardInterrupt:      # Ctrl+C in the terminal: same as closing the window
        app.close()
    return 0
if __name__ == "__main__": sys.exit(main())
```

## 11. Changes after the first manual test (R10 - R14)

These sections CHANGE the earlier sections they name. Where they differ, section 11 wins.

### 11.1 Name length + file name in the summary (R10: fields.py, form.py)

Why: the zip name uses only the first 40 characters of each name (`sanitize_name`). A longer
name was silently cut, and two long names with the same start gave the same file -> the second
show replaced the first. Now the name fields cannot hold more than 40 characters, and the form
shows the exact file name before recording.

fields.py (changes section 7):
```python
from common.format import MAX_NAME_LENGTH, Layout, ShowInfo, make_layout, zip_base_name
NAME_KEYS: tuple[str, ...] = ("installation_name", "sequence_name")   # parts of the zip name

def allow_name_input(proposed: str) -> bool
    # Tk validatecommand for name fields: is_latin_text(proposed) and len(proposed) <= MAX_NAME_LENGTH (40)
```
- `validate_form`, TEXT_KEYS step: after the "required" check add
  `elif key in NAME_KEYS and len(text) > MAX_NAME_LENGTH: errors[key] = f"max {MAX_NAME_LENGTH} characters"`
  (so a key still gets at most one message; order: Latin -> required -> length).
- `summary_line`: build the same line as before (`line`), then: if none of
  `installation_name`, `sequence_name`, `sequence_version` has an error, return
  `f"{line} | file: {zip_base_name(inst, seq, int(version))}.zip"`, else return `line` unchanged.
  The "check the highlighted fields" case stays as it is.

form.py (changes section 10.1):
- `TEXT, NAME, DIGITS, IP, PATH = "text", "name", "digits", "ip", "path"`;
  `FILTERS[NAME] = allow_name_input`; in SECTIONS the kind of `installation_name` and
  `sequence_name` is NAME (all other fields unchanged).
- `SUMMARY_WRAP: int = 440`. The summary label is kept as `self.summary_label` and created with
  `wraplength=SUMMARY_WRAP, justify="left"`: a long file name wraps instead of making the form
  (and the whole window) wider.

### 11.2 Ignored universes (R11: assembler.py, worker.py)

Why: if the form says 128 chips but the source sends 3 universes, the extra universes were
dropped without any sign. Now they are listed in the status line.

assembler.py (changes section 4):
- private `self._ignored: set[int] = set()` created in `__init__`.
- `on_packet`: first `if packet.opcode != OP_DMX: return False` (ArtNzs is NOT "ignored");
  then if the port-address is not in the layout: `self._ignored.add(port_address)` and
  `return False`. The rest is unchanged.
- new `def ignored_ports(self) -> tuple[int, ...]`: `tuple(sorted(self._ignored))`.
- `reset_counters()` does NOT clear `_ignored` (it describes the network since the server start).

worker.py (changes section 9): `WorkerStatus` gets a LAST field with a default
`ignored: tuple[int, ...] = ()`; `_publish_status` passes `ignored=self.assembler.ignored_ports()`.
(The default keeps all existing `WorkerStatus(...)` calls in tests valid.)

### 11.3 Status panel layout (R12: status_view.py; changed by 12.3)

Replaces section 10.2. Pure functions:
```python
COLUMNS: tuple[str, ...] = ("universe", "packets", "lost", "age", "length")
HEADINGS: tuple[str, ...] = ("Universe (N.S.U & Number)", "Packets", "Lost", "Last packet", "Length")
COLUMN_WIDTHS: tuple[int, ...] = (190, 90, 70, 100, 70)
STALE_AFTER: float = 1.0
MAX_LOG_LINES: int = 500
MAX_IGNORED_SHOWN: int = 4

def universe_label(port_address: int) -> str
    # f"{p >> 8}.{(p >> 4) & 0x0F}.{p & 0x0F} & {p}"   10 -> "0.0.10 & 10", 16 -> "0.1.0 & 16"
def universe_row(u: UniverseStatus) -> tuple[str, ...]
    # (universe_label(p), str(packets), str(lost), age, str(length))   -- 5 values, age rule unchanged
def ignored_text(ports: tuple[int, ...]) -> str
    # "" for (); else f" | ignored universes: {labels}" where labels = ", ".join(universe_label(p)
    # for p in ports[:MAX_IGNORED_SHOWN]), plus f" (+{len(ports) - MAX_IGNORED_SHOWN} more)" if longer
def status_line(s: WorkerStatus) -> str
    # the old line + ignored_text(s.ignored)
def progress_percent(s: WorkerStatus) -> float      # unchanged
```
"N.S.U" is Art-Net's Net.Sub-Net.Universe; the number after "&" is the plain universe number
(port-address) that designers use.

Widget, top to bottom (all `pack`):
```
StatusView (ttk.Frame)
  progress   ttk.Progressbar(maximum=100.0)        pack(fill="x")
  label      textvariable=line_var                 pack(fill="x")
  paned      ttk.PanedWindow(orient="vertical")    pack(fill="both", expand=True)
     table_box (ttk.Frame): table (Treeview) + table_scroll (vertical ttk.Scrollbar, right)
     log_box   (ttk.Frame): log_text (tk.Text)  + log_scroll   (vertical ttk.Scrollbar, right)
     paned.add(table_box, weight=3); paned.add(log_box, weight=1)
```
- Public attributes: `progress`, `line_var`, `paned`, `table`, `table_scroll`, `log_text`, `log_scroll`.
- Every column: `table.heading(c, text=h, anchor="center")`, `table.column(c, width=w, anchor="center")`.
- Scrollbars: `ttk.Scrollbar(box, orient="vertical", command=widget.yview)` and
  `widget.configure(yscrollcommand=scrollbar.set)`; pack the scrollbar `side="right", fill="y"`
  BEFORE the widget (`side="left", fill="both", expand=True`).
- The user drags the border between the panes (built into ttk.PanedWindow).
- `show`, `log`, `log_lines` keep their behaviour.
- Tk returns some option values as Tcl objects, not str: compare `str(table.column(c, "anchor"))`.

### 11.4 Buttons and state indicator (R13: app.py; REPLACED by 12.4)

Changes section 10.3. Constants and one pure function:
```python
SERVER_START_TEXT: str = "▶  Start server"    # ▶ (two spaces before the words)
SERVER_STOP_TEXT: str = "■  Stop server"      # ■
RECORD_START_TEXT: str = "●  Start record"    # ●
RECORD_STOP_TEXT: str = "■  Stop record"      # ■
BUTTON_STYLE: str = "Big.TButton"
INDICATOR_SIZE: int = 22
STATE_COLORS: dict[str, str] = {"stopped": "#9e9e9e", "listening": "#2e7d32",
                                "armed": "#f9a825", "recording": "#c62828", "saving": "#1565c0"}
def indicator_color(state: str) -> str      # STATE_COLORS.get(state, STATE_COLORS["stopped"])
```
Write the symbols as `\u` escapes in the source (safe for any editor encoding).

In `__init__`, before the buttons:
```
self.button_font = tkfont.nametofont("TkDefaultFont").copy()      # keep it as an attribute!
self.button_font.configure(size=int(self.button_font.actual("size")) + 3, weight="bold")
ttk.Style(root).configure(BUTTON_STYLE, font=self.button_font, padding=(14, 6))
```
(`from tkinter import font as tkfont`. The Font object must stay referenced, otherwise Tk
deletes the font.) Button row, left to right: server button, record button (both
`style=BUTTON_STYLE`, texts from the constants), then
`self.indicator = tk.Canvas(buttons, width=INDICATOR_SIZE, height=INDICATOR_SIZE,
highlightthickness=0, background=root.cget("background"))` with one circle
`self._dot = indicator.create_oval(2, 2, INDICATOR_SIZE - 2, INDICATOR_SIZE - 2, outline="",
fill=indicator_color("stopped"))`, then a `ttk.Label` with `textvariable=self.state_var`
(`tk.StringVar(root, value="stopped")`, `font=self.button_font`).

`_update_buttons`: same logic as section 10.3 but with the text constants, and it ends with
`self._show_state("stopped")` when there is no worker, else `self._show_state(state)`.
```
_show_state(state): indicator.itemconfigure(_dot, fill=indicator_color(state)); state_var.set(state)
```
Windows ttk buttons cannot be colored reliably, so the color lives in the separate circle.

### 11.5 Output folder and disk errors (R14: worker.py, app.py)

Why: a deleted output folder is fine (it is created again), but a disk error DURING recording
(disk full, USB stick pulled, network share gone) raised OSError inside the worker thread:
the thread died, the recording was lost and the window still showed a running server whose
"Start record" did nothing. A wrong path (a file, a missing drive) was only noticed at
"Start record".

worker.py:
```python
WRITE_PROBE: str = ".write_test"

def prepare_output_dir(path: Path) -> None:
    """Create the folder if it is missing and prove it is writable. OSError if not."""
    path.mkdir(parents=True, exist_ok=True)
    probe = path / WRITE_PROBE
    probe.write_bytes(b"")
    probe.unlink()

class Worker:
    def is_alive(self) -> bool       # self._thread is not None and self._thread.is_alive()
```
`_record_step`, the ARMED/RECORDING branch becomes:
```
try:
    for frame in _session.tick(_clock()): _writer.add_frame(frame)
except OSError as exc:                       # disk full, folder or network share gone
    _writer.abort(); _writer = None; _session.stop()
    _say(f"error: recording lost: {exc}")
    return
```
The thread keeps running: the state goes back to "listening" and a new recording can start.

app.py:
- `start_server`: after `parse_form` and `_save`, before creating the Worker:
  `try: prepare_output_dir(config.output_dir) except OSError as exc:
  status_view.log(f"error: output folder: {exc}"); return False`.
- `_poll`: after `_poll_once()`, if `self.worker is not None and not self.worker.is_alive()`:
  `self.worker = None; form.set_locked(False); status_view.log("server stopped unexpectedly");
  _update_buttons()`. (`stop_server` sets `worker = None` itself, so a normal stop never
  reaches this branch.)

## 12. UI rework after the second review (R15 - R18)

These sections CHANGE the earlier sections they name. Where they differ, section 12 wins
(also over section 11). The user approved this look from screenshots of a reference build.

Summary of the visible changes:
- every input has a grey tip field on its right; all tip fields form one vertical column;
  a field error replaces the tip and is shown in red;
- labels "Duration (sec.)", "Slice Size (sec.)", "Start universe", "Chips per universe";
- "Output file name" row under the folder path; the summary line no longer shows the file;
- buttons without symbols, colored: green = can start, red = running (press to stop),
  grey = not available; no indicator dot and no state word;
- state changes, errors and saves go to the log; every log line starts with "[HH:MM:SS:mmm] ";
  errors red, "saved:" green, everything else black; the log uses the normal UI font;
- table: universes shown as "0.0.1 (U1)", new column "P/Sec" (packets per second);
- the window opens at 1600x950 (smaller on a smaller screen).

### 12.1 Core: slices wording, tips, packets per second (R15)

fields.py (changes sections 7 and 11.1):
- import line becomes `from common.format import MAX_NAME_LENGTH, Layout, ShowInfo, make_layout`
  (`zip_base_name` moves to tips.py).
- `validate_form`: the too-many-parts message becomes `"more than 9999 slices"`.
- `summary_line`: the file name part (`" | file: ..."`) is REMOVED, "part" becomes "slice",
  the error text starts with a capital letter:
```
errors in layout/fps/duration/part keys -> "Check the highlighted fields"
duration_s == 0 -> f"{head} | manual stop | {per_slice} frames per slice"
else            -> f"{head} | {frames} frames | {math.ceil(frames / per_slice)} slices"
                   (per_slice = part_seconds * fps; head unchanged)
```

NEW file `core/tips.py` (pure functions, no tkinter):
```python
from collections.abc import Mapping
from common.format import max_chips_per_universe, zip_base_name
from recorder.core.fields import NAME_KEYS, universe_hint, validate_form

def output_file_name(values: Mapping[str, str]) -> str
    # "" if validate_form(values) has an error for installation_name, sequence_name or
    # sequence_version; else f"{zip_base_name(inst, seq, int(version))}.zip".
    # Errors of other fields do not matter.

FIELD_TIPS: dict[str, str] = {          # exactly these 15 keys and texts
    "installation_name": "Latin letters, up to 40; part of the file name",
    "chips_tag": "Latin letters",
    "chips": "Total chips of the installation",
    "sequence_name": "Latin letters, up to 40; part of the file name",
    "sequence_version": "1..9999; part of the file name",
    "duration_s": "0 = manual stop",
    "part_seconds": "Seconds of animation per slice file",
    "developer_notes": "Optional, Latin letters",
    "fps": "Frames per second, 1..60",
    "start_universe": "First universe",
    "start_channel": "1..509, the same in every universe",
    "chips_per_universe": "0 = auto",
    "ip": "0.0.0.0 = all network cards",
    "port": "Art-Net uses 6454",
    "skip_frames": "Frames dropped at the start",
}

def field_tip(key: str, values: Mapping[str, str]) -> str
    # tip = FIELD_TIPS.get(key, "")   ("output_dir" has no tip -> "")
    # key "start_universe": if universe_hint(text) is not "" ->
    #     f"{tip}: {universe_hint(text)} (U{int(text)})"      "1" -> "First universe: 0.0.1 (U1)"
    # key "chips_per_universe" and its value is exactly "0" and start_channel is ASCII digits
    #     with 1 <= int <= 509 -> f"0 = auto (now {max_chips_per_universe(int(start_channel))})"
    #     ("0", channel "1" -> "0 = auto (now 128)"; channel "300" -> "(now 53)")
    # otherwise -> tip
```
(ASCII digits check: `text.isascii() and text.isdigit()`.)

assembler.py (changes section 4): packets per second per universe over the last second.
```python
from collections import deque
from dataclasses import dataclass, field
PPS_WINDOW: float = 1.0

def _prune(arrivals: deque[float], now: float) -> None
    # while arrivals and arrivals[0] <= now - PPS_WINDOW: arrivals.popleft()

UniverseTrack:  new LAST field  arrivals: deque[float] = field(default_factory=deque)
UniverseStatus: new LAST field  pps: float = 0.0     # the default keeps old calls valid
```
- `on_packet`, where `packets += 1` is done: also `track.arrivals.append(now)` and
  `_prune(track.arrivals, now)`.
- `universe_status(now)`: per universe `_prune(track.arrivals, now)`,
  `pps = len(track.arrivals) / PPS_WINDOW`, passed as the last argument.
- `reset_counters()` does not need to touch `arrivals`.

### 12.2 Form (R16: form.py) — replaces the layout part of 10.1 and 11.1

Constants (the others stay):
```python
from recorder.core.tips import field_tip, output_file_name     # universe_hint no longer imported
LABEL_WIDTH: int = 20          # characters
ENTRY_WIDTH: int = 32          # characters
TIP_WIDTH: int = 44            # characters
SUMMARY_WRAP: int = 700        # px (was 440)
TIP_STYLE: str = "Tip.TLabel"
TIP_ERROR_STYLE: str = "TipError.TLabel"
TIP_BACKGROUND: str = "#e6e8ef"
TIP_COLOR: str = "#455a64"
ERROR_COLOR: str = "#c62828"
```
SECTIONS labels change: `("duration_s", "Duration (sec.)", DIGITS)`,
`("part_seconds", "Slice Size (sec.)", DIGITS)`, `("start_universe", "Start universe", DIGITS)`,
`("chips_per_universe", "Chips per universe", DIGITS)`. Everything else in SECTIONS is unchanged.

```python
def capitalize(text: str) -> str      # text[:1].upper() + text[1:]   ("" -> "")
```

Public attributes, changes: `error_labels` -> `tip_labels: dict[str, ttk.Label]` (exactly the
15 FIELD_TIPS keys); `hint_var` REMOVED; new `output_name_var: tk.StringVar`; new
`folder_error: ttk.Label`. `vars`, `entries`, `summary_var`, `summary_label`, `fps_choice`,
`locked`, `on_change` and all methods keep their meaning.

In `__init__`, first thing after `super().__init__(master)`:
```
style = ttk.Style(self)
style.configure(TIP_STYLE, background=TIP_BACKGROUND, foreground=TIP_COLOR, padding=(6, 1))
style.configure(TIP_ERROR_STYLE, background=TIP_BACKGROUND, foreground=ERROR_COLOR, padding=(6, 1))
```

Every block uses `grid` with three columns: 0 = label, 1 = input, 2 = tip. Small helpers:
```
_block(title) -> ttk.LabelFrame:
    block = ttk.LabelFrame(self, text=title, padding=(6, 2)); block.pack(fill="x", padx=4, pady=2)
    probe = ttk.Label(block, width=LABEL_WIDTH)          # exactly as wide as a field label
    block.columnconfigure(0, minsize=probe.winfo_reqwidth()); probe.destroy()
    return block              # column 0 equally wide in EVERY block, also without labels
_label(block, row, text):   ttk.Label(block, text=text, width=LABEL_WIDTH).grid(row=row, column=0, sticky="w")
_tip(block, row, key):      tip = ttk.Label(block, style=TIP_STYLE, width=TIP_WIDTH, anchor="w")
                            tip.grid(row=row, column=2, sticky="we", padx=(8, 0), pady=1)
                            tip_labels[key] = tip
_check(block, row, key, text):
                            ttk.Checkbutton(block, text=text, variable=vars[key], onvalue="1",
                            offvalue="0").grid(row=row, column=0, columnspan=2, sticky="w");
                            append it to _checkboxes
```
Layout, top to bottom:
1. SECTIONS blocks ("Show", "Input mapping", "Network"): for each field row:
   `_label`, then `ttk.Entry(block, textvariable=vars[key], width=ENTRY_WIDTH)` with its filter,
   `grid(row=row, column=1, sticky="we", pady=1)`, stored in `entries`, then `_tip(block, row, key)`.
   - "Show" adds the FPS row after the fields: `_label(block, row, "FPS")`;
     `box = ttk.Frame(block)`, `box.grid(row=row, column=1, sticky="we")`; in the box the
     radiobuttons with `text=choice.capitalize()` ("30", "60", "Custom"; the VALUES stay
     "30", "60", "custom") packed `side="left", padx=(0, 6)`, then the `fps_custom` entry
     (digits filter, `width=5`: a small MINIMUM, without it the default 20 characters make
     the whole input column of "Show" wider) packed `side="left", fill="x", expand=True`
     so it stretches to the tip column;
     then `_tip(block, row, "fps")`.
   - "Network" adds `_check(block, len(fields), "wait_complete", "Wait for complete source frames")`.
   - "Input mapping" has NO extra hint label any more (the hint is inside the tip).
2. "Post-processing": `_check(block, 0, "skip_enabled", "Skip first frames")`, then that checkbox
   gets `grid_configure(columnspan=1)`; entry `skip_frames` (digits, width ENTRY_WIDTH) at
   row 0 column 1 `sticky="we"`; `_tip(block, 0, "skip_frames")`; row 1: the disabled
   "Loop blend (in development)" checkbox, `column=0, columnspan=2, sticky="w"`.
3. "Output folder":
   - row 0: `_label(block, 0, "Folder")`; entry `output_dir` (NO filter, width ENTRY_WIDTH)
     column 1 `sticky="we"`; button "Browse..." column 2 `sticky="w", padx=(8, 0)`;
   - row 1: `_label(block, 1, "Output file name")`; `ttk.Label(block, textvariable=output_name_var)`
     at column 1, `columnspan=2, sticky="w"`;
   - row 2: `folder_error = ttk.Label(block, style=TIP_ERROR_STYLE, anchor="w")` at column 1,
     `columnspan=2, sticky="we"`, then immediately `folder_error.grid_remove()` (hidden; it
     appears only while the folder has an error). There is NO tip for the folder.
4. `summary_label` (`textvariable=summary_var, wraplength=SUMMARY_WRAP, justify="left"`), as before.

`refresh()` (replaces 10.1):
```
values = get_values(); errors = validate_form(values)
for key, label in tip_labels.items():
    if key in errors: label.configure(text=capitalize(errors[key]), style=TIP_ERROR_STYLE)
    else:             label.configure(text=field_tip(key, values), style=TIP_STYLE)
if "output_dir" in errors: folder_error.configure(text=capitalize(errors["output_dir"])); folder_error.grid()
else:                      folder_error.grid_remove()
output_name_var.set(output_file_name(values) or "-")
summary_var.set(summary_line(values))
return errors
```
`grid_remove()` hides a widget but remembers its grid options; `grid()` without arguments
shows it again at the same place. `widget.grid_info()` is `{}` while it is hidden.

### 12.3 Status panel (R17: status_view.py) — changes 11.3; changed again by 13.2

```python
from datetime import datetime
from tkinter import font as tkfont
COLUMNS: tuple[str, ...] = ("universe", "packets", "pps", "lost", "age", "length")
HEADINGS: tuple[str, ...] = ("Universe", "Packets", "P/Sec", "Lost", "Last packet", "Length")
COLUMN_WIDTHS: tuple[int, ...] = (150, 90, 70, 70, 100, 70)
LOG_COLORS: dict[str, str] = {"error": "#c62828", "success": "#2e7d32"}   # "normal": default color

def universe_label(port_address: int) -> str
    # f"{p >> 8}.{(p >> 4) & 0x0F}.{p & 0x0F} (U{p})"     1 -> "0.0.1 (U1)", 16 -> "0.1.0 (U16)"
def universe_row(u: UniverseStatus) -> tuple[str, ...]
    # (universe_label(p), str(packets), f"{u.pps:.0f}", str(lost), age, str(length))  -- 6 values
def log_stamp(t: datetime) -> str
    # f"[{t:%H:%M:%S}:{t.microsecond // 1000:03d}]"   -> "[14:03:07:042]"
def log_kind(line: str) -> str
    # "error"   if line starts with "error" or "cannot", or ends with "unexpectedly",
    #           or line == "recording aborted"
    # "success" if line starts with "saved:"
    # "normal"  otherwise
```
`ignored_text` and `status_line` are unchanged (they use `universe_label`, so they show the
new "(U7)" form automatically).

Widget changes:
- the line label is kept as `self.line_label`; bind
  `line_label.bind("<Configure>", lambda event: line_label.configure(wraplength=event.width))`
  so a long status line wraps instead of making the window wider.
- `log_text = tk.Text(log_box, height=8, state="disabled", wrap="none",
  font=tkfont.nametofont("TkDefaultFont"))`; for each `kind, color` in LOG_COLORS:
  `log_text.tag_configure(kind, foreground=color)`.
- `log(line)`: `kind = log_kind(line)`, `tags = () if kind == "normal" else (kind,)`, insert
  `f"{log_stamp(datetime.now())} {line}\n"` with `tags`; the rest (MAX_LOG_LINES, scroll,
  disabled) unchanged.
- `log_lines()` unchanged (lines WITH the time stamp).
- NEW `messages(self) -> list[str]`: the log lines WITHOUT the stamp:
  `[line.split("] ", 1)[1] if line.startswith("[") else line for line in self.log_lines()]`.
  Tests and checks compare `messages()`.

### 12.4 Window and buttons (R18: app.py) — replaces 11.4; hover/cursor/clear: 13.3

REMOVE: `BUTTON_STYLE`, `INDICATOR_SIZE`, `STATE_COLORS`, `indicator_color`, the Canvas
(`indicator`, `_dot`), `state_var` and its label, `_show_state`, the `ttk.Style` button setup,
the `\u` symbols. Keep `button_font` (bold, size + 3, kept as an attribute).

```python
SERVER_START_TEXT: str = "Start server"
SERVER_STOP_TEXT: str = "Stop server"
RECORD_START_TEXT: str = "Start record"
RECORD_STOP_TEXT: str = "Stop record"
READY, STOP, LOCKED = "ready", "stop", "locked"
BUTTON_COLORS: dict[str, tuple[str, str]] = {   # kind -> (background, background under the mouse)
    READY: ("#2e7d32", "#388e3c"),    # green: can be started
    STOP: ("#c62828", "#d32f2f"),     # red: running, press to stop
    LOCKED: ("#9e9e9e", "#9e9e9e"),   # grey: not available now
}
BUTTON_WIDTH: int = 14                 # characters
WINDOW_SIZE: tuple[int, int] = (1600, 950)

def initial_geometry(screen_width: int, screen_height: int) -> str
    # f"{min(WINDOW_SIZE[0], screen_width - 80)}x{min(WINDOW_SIZE[1], screen_height - 120)}"
```
Buttons are CLASSIC `tk.Button`, not ttk: ttk buttons cannot be colored on Windows.
```
_make_button(parent, text, command) -> tk.Button:
    tk.Button(parent, text=text, command=command, font=self.button_font, width=BUTTON_WIDTH,
              foreground="white", disabledforeground="#eeeeee", relief="flat", padx=10, pady=6)
_paint(button, text, kind):
    background, active = BUTTON_COLORS[kind]
    button.configure(text=text, background=background, activebackground=active,
                     activeforeground="white", state="disabled" if kind == LOCKED else "normal")
```
Button row: server button `pack(side="left", padx=(0, 8))`, record button `pack(side="left")`.
Nothing else in the row. `self._last_state = "stopped"` is set before `StatusView` is created.
At the end of the window setup (after `root.title`):
`root.geometry(initial_geometry(root.winfo_screenwidth(), root.winfo_screenheight()))`.

`_update_buttons(state=None)` (same decisions as 10.3, now as colors):
```
if worker is None:
    _paint(server_button, SERVER_START_TEXT, READY if not validate_form(form.get_values()) else LOCKED)
    _paint(record_button, RECORD_START_TEXT, LOCKED)
    _log_state("stopped"); return
state = state if state is not None else worker.status().state
_paint(server_button, SERVER_STOP_TEXT, LOCKED if state in BUSY_STATES else STOP)
if state in RECORDING_STATES: _paint(record_button, RECORD_STOP_TEXT, STOP)
else: _paint(record_button, RECORD_START_TEXT, LOCKED if state == STATE_SAVING else READY)
_log_state(state)

_log_state(state):
    if state != self._last_state: self._last_state = state; status_view.log(f"state: {state}")
```
(`BUSY_STATES = (STATE_ARMED, STATE_RECORDING, STATE_SAVING)`,
`RECORDING_STATES = (STATE_ARMED, STATE_RECORDING)`.) The log therefore shows
"state: listening", "state: armed", "state: recording", "state: saving", ... once per change;
the very first "stopped" is not logged.

## 13. Progress bar, warnings, hover (R19 - R21)

After the first real recording from TouchDesigner (2026-12-02, 14 universes, no losses) the
user asked for UI changes. Approved from screenshots of a reference build. Section 13 wins
over sections 10 - 12 where they differ.

- the progress bar shows activity and a text in EVERY state, also for Duration = 0;
- ignored universes: own line under the status line, orange and bold;
- Stop server clears the table; the status line says "server stopped" / "server listening";
- hand cursor over every clickable widget; the colored buttons get lighter under the mouse.

### 13.1 ui/progress_bar.py (NEW, R19)

The ttk Progressbar cannot change its color on Windows and cannot show text, so the bar is
a `tk.Canvas`. A pure function decides WHAT is shown; the widget only draws it.

```python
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
    mode: str                # "empty" | "fill" | "pulse"
    fraction: float = 0.0    # 0..1, only for "fill"
    color: str = ""
    text: str = ""

EMPTY: BarView = BarView("empty")
```

`bar_view(status: WorkerStatus | None, outcome: tuple[str, str] | None) -> BarView`
(status None = server stopped; outcome = (OUTCOME_SAVED, file name) or
(OUTCOME_FAILED, reason) of the last recording). `seconds = frames / fps` (0.0 if fps is 0).
Checked in this order:
| condition | result |
|---|---|
| status is None | `EMPTY` |
| state armed | `BarView("pulse", color=BAR_COLORS["armed"], text="Waiting for Art-Net...")` |
| state recording, target_frames > 0 | `fraction = min(1.0, frames / target_frames)`, `total = target_frames / fps`; `BarView("fill", fraction, BAR_COLORS["recording"], f"Recording {seconds:.1f} / {total:.1f} s  ({fraction * 100:.0f}%)")` |
| state recording, target_frames == 0 | `BarView("pulse", color=BAR_COLORS["recording"], text=f"Recording {seconds:.1f} s  (manual stop)")` |
| state saving | `BarView("pulse", color=BAR_COLORS["saving"], text="Saving...")` |
| state listening and outcome saved | `BarView("fill", 1.0, BAR_COLORS["saved"], f"Saved: {name}")` |
| state listening and outcome failed | `BarView("fill", 1.0, BAR_COLORS["failed"], f"Not saved: {reason}")` |
| anything else | `BarView("empty", text="Ready to record")` |
(Two spaces before the "(" in the recording texts.)

`pulse_span(t: float, width: int) -> tuple[int, int]` — x0, x1 of the sliding block:
```
block = int(width * PULSE_WIDTH)
phase = (t % PULSE_PERIOD) / PULSE_PERIOD                  # 0..1
position = 2 * phase if phase < 0.5 else 2 - 2 * phase     # 0..1..0
x0 = int((width - block) * position); return x0, x0 + block
```
(width 500: t 0.0 -> (0, 100), t 0.4 -> (200, 300), t 0.8 -> (400, 500), t 1.6 -> (0, 100).)

`class ProgressBar(tk.Canvas)`:
- `__init__(master)`: `super().__init__(master, height=BAR_HEIGHT, background=TRACK_COLOR,
  highlightthickness=0, borderwidth=0)`; `self.view = EMPTY`;
  `self._block = self.create_rectangle(0, 0, 0, 0, width=0)`;
  `self._text = self.create_text(0, 0, fill=TEXT_COLOR, text="")` (created AFTER the block,
  so the text is on top); `self._t = 0.0`; `self._after_id: str | None = None`;
  `self.bind("<Configure>", lambda event: self._draw())`.
- `set_view(view)`: return at once if `view == self.view`. Else store it; if the new mode is
  "pulse" and `_after_id is None`: `_after_id = self.after(ANIMATION_MS, self._animate)`;
  if the mode is not "pulse" and `_after_id` is set: `after_cancel` it and set None;
  then `_draw()`.
- `text() -> str`: `str(self.itemcget(self._text, "text"))`.
- `bar_width() -> int`: `winfo_width()` if it is > 1, else `winfo_reqwidth()` (a window that
  is not shown yet, as in the tests, reports width 1).
- `destroy()`: cancel `_after_id` if set, then `super().destroy()`.
- `_animate()`: `_t += ANIMATION_MS / 1000`; `_draw()`; `_after_id = self.after(ANIMATION_MS, self._animate)`.
- `_draw()`: `width = bar_width()`, `height = max(winfo_height(), BAR_HEIGHT)`;
  x0, x1 = (0, int(width * fraction)) for "fill", `pulse_span(_t, width)` for "pulse",
  (0, 0) for "empty"; `coords(_block, x0, 0, x1, height)`;
  `itemconfigure(_block, fill=view.color or TRACK_COLOR)`;
  `coords(_text, width // 2, height // 2)`; `itemconfigure(_text, text=view.text)`.

### 13.2 ui/status_view.py (R20) — changes 11.3 / 12.3

```python
from recorder.core.worker import STATE_ARMED, STATE_RECORDING, STATE_SAVING, WorkerStatus
from recorder.ui.progress_bar import OUTCOME_FAILED, OUTCOME_SAVED, ProgressBar, bar_view
WARNING_COLOR: str = "#e65100"          # orange: ignored universes
STOPPED_LINE: str = "server stopped"
STATE_TEXT: dict[str, str] = {"listening": "server listening", "armed": "record armed"}
RECORD_STATES: tuple[str, ...] = (STATE_ARMED, STATE_RECORDING, STATE_SAVING)
```
- `progress_percent` is DELETED (the bar is computed by `bar_view`).
- `status_line(s)`: the first word is `STATE_TEXT.get(s.state, s.state)` and the ignored
  part is NOT in the line any more:
  `f"{state} | frames {frames_text} ({seconds:.1f} s) | missing {missing} | lost {lost} | packets {s.packets} | invalid {s.invalid}"`.
- `ignored_text(ports)`: `""` for no ports, else
  `f"Ignored universes (not in the layout): {labels}"` (labels and "(+N more)" unchanged).
- NEW `saved_name(line: str) -> str`: the file name of a `"saved: <path>"` line:
  `path = line.removeprefix("saved:").strip()`; `return path.replace("\\", "/").rsplit("/", 1)[-1]`.

Widget, top to bottom: `self.progress = ProgressBar(self)` (`pack(fill="x", padx=4, pady=(4, 2))`),
`line_label` (initial text `STOPPED_LINE`), then the hidden ignored line, then the paned window.
```
self.outcome: tuple[str, str] | None = None     # created before the widgets
self._state: str = ""                            # last state given to show()
self.ignored_font = tkfont.nametofont("TkDefaultFont").copy()   # keep referenced!
self.ignored_font.configure(weight="bold")
self.ignored_var = tk.StringVar(self, value="")
self.ignored_label = ttk.Label(self, textvariable=self.ignored_var,
                               foreground=WARNING_COLOR, font=self.ignored_font)
# wraplength follows the width, same <Configure> binding as line_label
self._anchor = ttk.Frame(self, height=1); self._anchor.pack(fill="x")
# the ignored line is packed with before=self._anchor, so it always sits under line_label
```
- `_show_ignored(text)`: `ignored_var.set(text)`; if text and `ignored_label.winfo_manager()`
  is `""`: `ignored_label.pack(fill="x", padx=6, before=self._anchor)`; if no text and it is
  packed: `ignored_label.pack_forget()`.
- `show(s)`: table as before; `line_var.set(status_line(s))`; `_show_ignored(ignored_text(s.ignored))`;
  if `s.state == STATE_ARMED`: `outcome = None` (a new recording starts);
  `_state = s.state`; `progress.set_view(bar_view(s, outcome))`.
- NEW `clear()`: delete all table rows; `line_var.set(STOPPED_LINE)`; `_show_ignored("")`;
  `outcome = None`; `_state = ""`; `progress.set_view(bar_view(None, None))`. The log stays.
- `log(line)`, before the insert: if `log_kind(line) == "success"`:
  `outcome = (OUTCOME_SAVED, saved_name(line))`; elif kind is "error" and
  `_state in RECORD_STATES`: `outcome = (OUTCOME_FAILED, "see the log")`.

### 13.3 ui/app.py and ui/form.py (R21)

app.py:
```python
BUTTON_COLORS = {READY: ("#2e7d32", "#43a047"), STOP: ("#c62828", "#e53935"),
                 LOCKED: ("#9e9e9e", "#9e9e9e")}   # (background, background under the mouse)
POINTER: str = "hand2"
```
- `_poll_once`: log the worker messages FIRST, then `status_view.show(status)` (so a "saved:"
  line sets the outcome before the bar is drawn), then `_update_buttons(status.state)`.
- `stop_server`: after `form.set_locked(False)` call `status_view.clear()`. The `_poll` branch
  for a worker that died also calls `status_view.clear()` after its log line.
- `_make_button`: after creating the tk.Button: `button.kind = ""` (not painted yet),
  `button.bind("<Enter>", lambda event: self._hover(button, True))`, same for `<Leave>` with
  False; return the button. (On Windows a tk.Button shows `activebackground` only while it
  is pressed, so the hover needs these bindings.)
- NEW `_hover(button, inside: bool)`: `kind = button.kind`; only for READY or STOP:
  `button.configure(background=BUTTON_COLORS[kind][1] if inside else BUTTON_COLORS[kind][0])`.
- `_paint(button, text, kind)`: return at once if `button.kind == kind` and the button text is
  already `text` (a repaint every 100 ms must not remove the hover color). Else
  `button.kind = kind` and configure as before (`activebackground` = the hover color) plus
  `cursor="" if kind == LOCKED else POINTER`.

form.py: `POINTER: str = "hand2"`. The checkboxes made by `_check`, the FPS radiobuttons and
the Browse button get `cursor=POINTER` when created (NOT the always-disabled Loop blend).
`set_locked` sets `cursor="" if locked else POINTER` on the same widgets as `state`.

## 14. Release 0.1.1: form regroup, buttons in the blocks, compression choice (R22 - R25)

Approved by the user from an annotated screenshot (2026-12-07). Section 14 wins over sections
6 - 13 where they differ. Goals:

- the "Show" block becomes "Sequence (Show)"; Chips Tag and Chips Count move to Input Mapping;
  some labels are renamed; Sequence Fps moves above Developer Notes;
- the Start/Stop record button sits at the bottom of the Sequence (Show) block, the
  Start/Stop server button at the bottom of the Network block, each as wide as its block
  (height, colors, hover, cursor unchanged);
- the "Output folder" block is renamed "Output";
- NEW: the zip compression method is chosen in the form: deflate9 (default, as before),
  bzip2 or LZMA. Goal: compare the methods on real animations, so after saving the log gets
  one line with the method, sizes, ratio and time.

`RECORDER_VERSION = "0.1.1"`. The JSON v1 format (meta.json, parts) does NOT change; the zip
itself stores the method of every entry.

### 14.1 core/writer.py (R22)

```python
ZIP_METHODS: dict[str, tuple[int, int | None]] = {   # name -> (zipfile method, compresslevel)
    "deflate9": (zipfile.ZIP_DEFLATED, 9),
    "bzip2": (zipfile.ZIP_BZIP2, 9),
    "lzma": (zipfile.ZIP_LZMA, None),    # zipfile has no level for LZMA
}
COMPRESSION_METHODS: tuple[str, ...] = tuple(ZIP_METHODS)   # ("deflate9", "bzip2", "lzma")
DEFAULT_COMPRESSION: str = "deflate9"
COMPRESSION_LABELS: dict[str, str] = {"deflate9": "deflate9", "bzip2": "bzip2", "lzma": "LZMA"}
MIB: int = 1024 * 1024
```
`ZIP_LEVEL` is DELETED (its value lives in `ZIP_METHODS["deflate9"]`).

`PartWriter`:
- new public attribute `raw_bytes: int = 0` (set in `__init__`).
- `finish(..., recorder_version: str, compression: str = DEFAULT_COMPRESSION) -> Path`
  (new LAST parameter with a default, so old calls keep working).
  - First line of `finish`: `if compression not in ZIP_METHODS: raise ValueError(f"unknown compression '{compression}'")`
    (before closing the part; the temp folder is kept).
  - Step 5 opens the zip with `method, level = ZIP_METHODS[compression]`,
    `zipfile.ZipFile(partial, "w", method, compresslevel=level)`.
  - Right before step 5: `raw_bytes` = sum of `stat().st_size` of every part file and of
    meta.json in temp_dir (the uncompressed size of the zip content).

New pure function (module level):
```python
def compression_line(method: str, raw_bytes: int, zip_bytes: int, seconds: float) -> str:
    ratio = raw_bytes / zip_bytes if zip_bytes > 0 else 0.0
    return (f"compression: {COMPRESSION_LABELS.get(method, method)}, "
            f"{raw_bytes / MIB:.2f} MB -> {zip_bytes / MIB:.2f} MB ({ratio:.1f}x), {seconds:.1f} s")
```
Examples: `compression_line("lzma", 16_520_012, 13_070, 1.284)` ->
`"compression: LZMA, 15.75 MB -> 0.01 MB (1264.0x), 1.3 s"`;
`compression_line("deflate9", 2 * MIB, MIB, 0.04)` -> `"compression: deflate9, 2.00 MB -> 1.00 MB (2.0x), 0.0 s"`;
`compression_line("bzip2", 10, 0, 0.0)` -> `"compression: bzip2, 0.00 MB -> 0.00 MB (0.0x), 0.0 s"`.

### 14.2 core/fields.py, settings.py, tips.py, worker.py (R23)

fields.py:
```python
from recorder.core.writer import COMPRESSION_METHODS, DEFAULT_COMPRESSION
```
- `DEFAULTS` gets a new LAST key `"compression": DEFAULT_COMPRESSION` (after "output_dir").
- `validate_form`: after the output_dir check:
  `if values.get("compression", "") not in COMPRESSION_METHODS: errors["compression"] = "unknown compression method"`.
- `RecordConfig` gets a new LAST field `compression: str = DEFAULT_COMPRESSION`;
  `parse_form` passes `compression=values["compression"]`.

settings.py — `load_settings`: after the loop, if `values["compression"] not in
COMPRESSION_METHODS`, set it back to `DEFAULTS["compression"]` (an old or hand-edited
settings.json must never block the server button with an error that has no tip label).
Import `COMPRESSION_METHODS` from `recorder.core.writer`.

tips.py — `FIELD_TIPS["duration_s"] = "Seconds of the entire animation, 0 = manual stop"`.
All other tips unchanged.

worker.py:
- `RECORDER_VERSION: str = "0.1.1"`.
- import `compression_line` from `recorder.core.writer`.
- `_save`: `started = time.perf_counter()` right before `writer.finish(...)`; the call gets
  `compression=self.config.compression` as its last argument; after it:
  `seconds = time.perf_counter() - started`, then
  `self._say(f"saved: {path}")` (unchanged, the UI parses this line), then
  `self._say(compression_line(self.config.compression, writer.raw_bytes, path.stat().st_size, seconds))`.
  `path.stat()` is inside the existing `try`, so an OSError is reported like before.
  (`perf_counter`, not `self._clock`: the injected clock is for frame timing and is faked in tests.)

`log_kind("compression: ...")` is "normal" (no change in status_view.py).

### 14.3 ui/form.py (R24)

```python
TIP_WIDTH: int = 50           # was 44: the new Sequence Duration tip is 48 characters
COMPRESSION_TITLE: str = "Compression Method"
SEQUENCE_TITLE: str = "Sequence (Show)"
NETWORK_TITLE: str = "Network"
SECTIONS = (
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
```
`developer_notes` is NOT in SECTIONS any more: it is built after the FPS row.

Rows of the Sequence (Show) block, top to bottom: the 5 SECTIONS fields (rows 0-4), the FPS
row with the label "Sequence Fps" (row 5), Developer Notes (`_field_row(block, 6,
"developer_notes", "Developer Notes", TEXT)`), then the record button slot (row 7).
Rows of the Network block: Listen IP, UDP Port, the "Wait for complete source frames"
checkbox (row 2), then the server button slot (row 3).

Button slots — empty frames; the app puts its buttons in them (the form knows nothing about
buttons):
```python
self.record_slot: ttk.Frame     # bottom of the Sequence (Show) block
self.server_slot: ttk.Frame     # bottom of the Network block
# both: slot = ttk.Frame(block)
#       slot.grid(row=<last row>, column=0, columnspan=3, sticky="we", pady=(6, 2))
```
`_build`: `if title == SEQUENCE_TITLE:` FPS row, Developer Notes row, record slot;
`elif title == NETWORK_TITLE:` checkbox, server slot.

Output block (`_build_output_folder`): the block title is "Output" (was "Output folder").
Rows: 0 Folder + Browse, 1 Output file name, 2 the hidden folder error (unchanged), and NEW
row 3: label `COMPRESSION_TITLE` (`_label`) and in column 1 (columnspan 2, sticky "w") a
`ttk.Frame` with three `ttk.Radiobutton`s packed `side="left", padx=(0, 12)`:
`text=COMPRESSION_LABELS[name]`, `value=name`, `variable=self.vars["compression"]`,
`cursor=POINTER`, for `name in COMPRESSION_METHODS` (texts "deflate9", "bzip2", "LZMA").
They are kept in a NEW list `self._compression_radios` (NOT in `_radios`, which stays the
FPS radios only). `self.vars["compression"]` already exists: `__init__` makes a StringVar
for every DEFAULTS key except "fps", and `get_values`/`set_values` need no change.
`set_locked` gives `_compression_radios` the same `state` and `cursor` as the FPS radios.
Import `COMPRESSION_LABELS, COMPRESSION_METHODS` from `recorder.core.writer`.

### 14.4 ui/app.py (R25)

- The `buttons` frame in the right column is DELETED. The right column holds only the
  StatusView: `self.status_view.pack(fill="both", expand=True)` (no top padding).
- `self.record_button = self._make_button(self.form.record_slot, RECORD_START_TEXT, self.toggle_record)`
  and `self.server_button = self._make_button(self.form.server_slot, SERVER_START_TEXT, self.toggle_server)`,
  each `.pack(fill="x")` — as wide as the block. `_make_button` is unchanged (same font,
  `pady=6`, so the height stays the same; `width=BUTTON_WIDTH` is only the minimum now).
- Create the button font BEFORE the buttons (it already is) and the form BEFORE the buttons.
- Nothing else changes: `_paint`, `_hover`, `_update_buttons`, `set_locked` (the form lock
  does not touch tk.Buttons in the slots).

## 15. Release 0.1.2: patch CSV and per-universe layout (R26 - R29)

Approved by the user on 2026-12-08. Section 15 wins over sections 6 - 14 where they differ.
Common C03/C04 (format version 2) must be done first: `Layout` is now a tuple of
`UniverseSlice`s with `source`/`source_sha`, `layout_from_struct` exists, meta.json has
`map_struct` (`docs/JSON-SPEC.md` 3.3, 6; `modules/common/docs/ARCHITECTURE.md` 5).

Goal: the lighting engineer's patch CSV is the master file of an installation. The user
links it once in the form; the recorder reads it, checks it and takes the universe layout
from it (any number of chips per universe). Without a CSV the four manual mapping fields
work as before ("manual" mapping).

Patch CSV contract (agreed by the user with the lighting engineer):
- the first six columns are exactly `CHIP_ID, X, Y, Z, U, C`, in this order (header row 1);
  more columns may follow, they are informational and ignored;
- `CHIP_ID` = chip number 1, 2, 3, ... in row order (chip 1 = first 4 values of a frame);
- `U` = universe = Art-Net port-address (`U = 1` is universe 0.0.1, the recorder's "U1");
- `C` = 1-based start channel of the chip in its universe; 4 channels per chip (RGBW), so
  inside a universe C grows by exactly 4; a new universe may start at any C;
- `X, Y, Z` are for UE only: only the header names are checked, never the values;
- CSV only (no xlsx); UTF-8 (a BOM is fine); delimiter `,` or `;`.

Also in 0.1.2 (user, 2026-12-08): LZMA becomes the default compression method. On a real
recording it packed 195x against 3.2x for deflate9 and was faster (see 14).

`RECORDER_VERSION = "0.1.2"`.

### 15.1 core/patch_csv.py (NEW, R26)

Pure logic plus one file read (like settings.py): no tkinter, no printing. Messages are part
of the API: write them exactly (lower case; the form capitalizes the first letter).

```python
REQUIRED_COLUMNS: tuple[str, ...] = ("CHIP_ID", "X", "Y", "Z", "U", "C")
INT_COLUMNS: dict[str, int] = {"CHIP_ID": 0, "U": 4, "C": 5}   # column name -> index
MAX_PATCH_ERRORS: int = 50          # errors kept in PatchResult.errors (the count keeps all)
MAX_PATCH_CHIPS: int = 100000       # same limit as the "chips" field
MAX_LISTED_UNIVERSES: int = 10      # in the "universes not used" warning

@dataclass(frozen=True, slots=True)
class PatchResult:
    """Outcome of loading one patch CSV."""
    name: str                     # file name without folder (Path.name) -> meta.map_src
    sha256: str                   # hashlib.sha256(file bytes).hexdigest(); "" if unreadable
    layout: Layout | None         # None when there is at least one error
    errors: tuple[str, ...]       # the first MAX_PATCH_ERRORS errors, in file order
    error_count: int              # all errors found
    warnings: tuple[str, ...]
```
Build every result through one private helper `_result(name, sha, errors, warnings, layout=None)`
that cuts `errors` to MAX_PATCH_ERRORS, sets `error_count = len(errors)` and forces
`layout = None` when there are errors.

`parse_patch(data: bytes, name: str) -> PatchResult` — never raises. Steps; a step that
finds errors returns them and skips the later steps:
1. `sha = hashlib.sha256(data).hexdigest()`. Decode `utf-8-sig`; `UnicodeDecodeError` ->
   `"file is not UTF-8"`. No lines, or the first line is blank -> `"file is empty"`.
2. Delimiter: `";"` if the first line has more `;` than `,`, else `","`. Read all rows with
   `csv.reader(io.StringIO(text), delimiter=...)`. Row numbers are 1-based like in Excel
   (the header is row 1; empty rows still count).
3. Header: cells stripped; if the first six are not REQUIRED_COLUMNS (case-sensitive) ->
   `f"row 1: the first columns must be CHIP_ID, X, Y, Z, U, C (found: {found})"` where
   `found = ", ".join(the first six stripped header cells)`.
   Non-empty header cells after the sixth -> warning `f"ignored columns: {', '.join(cells)}"`.
   (Warnings found so far are kept in every later result, also with errors.)
4. Values, for every row after the header; a row whose cells are all blank is skipped:
   - fewer than 6 cells -> `f"row {n}: expected at least 6 columns, found {len(row)}"`
   - CHIP_ID, U, C (in this order) must be ASCII digits after strip, else
     `f"row {n}: {column} '{stripped text}' is not an integer"` (one message per bad cell)
   - all three are integers: `U > 32767` -> `f"row {n}: U {u} must be in 0..32767"`;
     else `C` not in 1..509 -> `f"row {n}: C {c} must be in 1..509"`.
   (C <= 509 means the 4 channels of a chip always fit into 512.)
   Then: no chip rows -> `"no chip rows"`; more than MAX_PATCH_CHIPS rows ->
   `f"more than {MAX_PATCH_CHIPS} chips"`.
5. Structure, walking the chip rows in file order with `prev_id = 0`, `prev_u = -1`,
   `prev_c = 0` (collect all errors of this step):
   - `chip_id != prev_id + 1` -> `f"row {n}: CHIP_ID {chip_id}, expected {prev_id + 1}"`
   - `u == prev_u`: `c != prev_c + 4` ->
     `f"row {n}: C {c}, expected {prev_c + 4} (4 channels per chip)"`; the chip counts in the
     current universe either way.
   - `u > prev_u`: a new universe entry `[u, c, 1]` starts.
   - `u < prev_u` -> `f"row {n}: U {u} after U {prev_u}, universes must go up"` (the row is
     not counted).
   - then `prev_id, prev_u, prev_c = chip_id, max(u, prev_u), c`.
   Because the comparison is with the previous row, one wrong row gives one or two messages,
   not one for every row after it.
6. No errors: universes between the first and the last used one that are missing ->
   warning `f"universes not used: {text}"` with `text = "U71, U122"` (at most
   MAX_LISTED_UNIVERSES names, then `f" and {k} more"`). Layout =
   `layout_from_struct([(u, c, count), ...], name, sha)`.

`read_patch(path: Path) -> PatchResult` — never raises: `path.read_bytes()`; `OSError` ->
result with `name = path.name`, `sha256 = ""`, error `f"cannot read file: {exc.strerror or exc}"`.
Otherwise `parse_patch(data, path.name)`.

Text helpers (pure):
```python
def patch_summary(layout: Layout) -> str
    # "1618 chips, 20 universes (U1-U20), 55-118 chips/universe"
    # one universe: "(U1)"; equal counts: "112 chips/universe"
def patch_tip(result: PatchResult) -> str
    # layout: patch_summary(layout) + (f" | {len(warnings)} warning(s), see log" if warnings)
    # errors: errors[0] + (f" (+{error_count - 1} more, see log)" if error_count > 1)
def patch_log_lines(result: PatchResult) -> list[str]
    # layout:  [f"patch {name}: {patch_summary(layout)}",
    #           then one line per slice: f"patch: U{u}: {n} chips, C{c}-C{c + n * 4 - 1}"]
    # errors:  [f"error: patch {name}: {error_count} error(s)",
    #           then f"error: patch: {e}" for each kept error,
    #           then, only if error_count > len(errors): f"error: patch: {error_count - len(errors)} more not shown"]
    # both end with f"warning: patch: {w}" for each warning
```
Example (U1: 101 chips from C1): `"patch: U1: 101 chips, C1-C404"`.

### 15.2 core/writer.py, core/fields.py, worker.py (R27)

writer.py: `DEFAULT_COMPRESSION: str = "lzma"` (was "deflate9"). Nothing else changes:
`DEFAULTS["compression"]`, the `RecordConfig.compression` default, the `PartWriter.finish`
default and the settings fallback all use this constant. A settings.json saved by 0.1.1
keeps its stored "deflate9" until the user picks another radio button.

fields.py:
- import `max_chips_per_universe` from `common.format`; import `PatchResult, patch_tip` from
  `recorder.core.patch_csv`.
- `DEFAULTS` gets a new LAST key `"patch_csv": ""` (the CSV path; "" = manual mapping).
  settings.py needs no change (the key is saved and loaded like any other string).
- new `is_patch_mode(values) -> bool`: `bool(values.get("patch_csv", "").strip())`.
- `validate_form(values, patch: PatchResult | None = None)`:
  - first: in patch mode, `patch is None` -> `errors["patch_csv"] = "patch CSV not loaded"`;
    `patch.layout is None` -> `errors["patch_csv"] = patch_tip(patch)`.
  - in patch mode the INT_RANGES loop skips the LAYOUT_KEYS, and the `make_layout` check is
    not done (the CSV layout was already checked).
  - manual mode: exactly as before. `patch` is ignored in manual mode.
- `parse_form(values, patch=None)`: `validate_form(values, patch)`; `layout = patch.layout`
  in patch mode, else `make_layout(...)` as before (private helper `_layout(values, patch)`).
- new `per_universe_text(values, layout) -> str`: manual mode -> the chips_per_universe field
  resolved (`"0"` -> `max_chips_per_universe(start_channel)`), so manual summaries do not
  change; patch mode -> `"112"` when all slices have the same count, else `"55-118"`.
- `summary_line(values, patch=None)`: "Check the highlighted fields" also when "patch_csv"
  has an error; the head uses `per_universe_text(values, layout)` instead of
  `layout.chips_per_universe`. Example (patch, crystal grid):
  `"55-118 chips/universe | 20 universes | stride 6472 | 600 frames | 1 slices"`.
- `tips.output_file_name` keeps calling `validate_form(values)` without a patch (it only
  looks at the name fields).

worker.py: `RECORDER_VERSION = "0.1.2"`. Nothing else: the worker already gets the layout in
`RecordConfig`, the assembler waits only for the universes of the layout, and the writer
puts `layout.source` / `source_sha` / slices into meta.json through `build_meta`.

### 15.3 core/tips.py, ui/status_view.py and ui/form.py (R28)

tips.py: `FIELD_TIPS["patch_csv"] = "Optional: the lighting patch fills the mapping"`
(new last key). `field_tip` does not change. (It is in R28, not R27, because the form test
expects one tip label for every FIELD_TIPS key.)

status_view.py:
```python
WARNING_COLOR: str = "#e65100"     # orange: ignored universes, log warnings (moved above LOG_COLORS)
LOG_COLORS: dict[str, str] = {"error": "#c62828", "success": "#2e7d32", "warning": WARNING_COLOR}
```
`log_kind`: after the "success" check, `line.startswith("warning:")` -> `"warning"`. The
existing loop over LOG_COLORS creates the tag. Docstring: error, success, warning or normal.

form.py — Input Mapping block, rows top to bottom:
0. label "Patch CSV" | read-only entry (`state="readonly"`, `textvariable=self.vars["patch_csv"]`,
   width ENTRY_WIDTH) kept in `self.entries["patch_csv"]` | tip label `tip_labels["patch_csv"]`
   (made with `_tip`, then `configure(wraplength=tip.winfo_reqwidth())` so a long text wraps
   inside the tip column instead of being cut)
1. column 1: a `ttk.Frame` (sticky "w", `pady=(0, 2)`) with two `ttk.Button`s packed
   `side="left", padx=(0, 6)`: "Browse..." (`_browse_patch`) and "Unlink" (`_unlink_patch`),
   `cursor=POINTER`, kept in `self._patch_buttons`
2. - 6. Chips Tag, Chips Count, Start Universe, Start Channel, Chips Per Universe (as before,
   two rows lower).

Constants:
```python
TIP_OK_STYLE: str = "TipOk.TLabel"     # tip background, foreground OK_COLOR
OK_COLOR: str = "#2e7d32"
MAPPING_TITLE: str = "Input Mapping"   # used in SECTIONS instead of the literal
PATCH_LABEL: str = "Patch CSV"
PATCH_FILETYPES: tuple[tuple[str, str], ...] = (("CSV files", "*.csv"),)
FROM_PATCH: str = "from CSV"           # shown in a mapping entry without a CSV value
FROM_PATCH_TIP: str = "From the patch CSV"
```

State and API (all new):
```python
self.patch: PatchResult | None            # the loaded patch, None in manual mode
self.on_patch: Callable[[PatchResult | None], None] | None   # FormPanel(..., on_patch=None), set after set_values like on_change
self._patch_path: str                     # the path self.patch was read from ("" = none)
self._patch_vars: dict[str, tk.StringVar] # one per LAYOUT_KEYS key, the texts shown in patch mode

def load_patch(self) -> None
    # path = vars["patch_csv"] stripped; _patch_path = path;
    # patch = read_patch(Path(path)) if path else None; _apply_mapping_mode(); on_patch(patch) if set
def reload_patch(self) -> bool
    # manual mode -> False. Read the file again; same sha256 as self.patch -> False (nothing changes).
    # Otherwise replace self.patch, _apply_mapping_mode(), refresh(), return True (on_patch NOT called:
    # the app logs it, see 15.4)
def _browse_patch(self) -> None    # filedialog.askopenfilename(parent=self, filetypes=PATCH_FILETYPES); chosen -> vars["patch_csv"].set(chosen)
def _unlink_patch(self) -> None    # vars["patch_csv"].set("")
def _apply_mapping_mode(self) -> None
```
- `_changed` (trace callback), right after the `_loading` check: if the stripped
  `vars["patch_csv"]` differs from `_patch_path` -> `load_patch()`. So Browse, Unlink and
  `set_values` (also the first one in `__init__`, before `on_patch` is set) load the patch.
- `_apply_mapping_mode`: patch mode = `_patch_path != ""`. The four LAYOUT_KEYS entries get
  `textvariable=self._patch_vars[key], state="disabled"` in patch mode, and
  `textvariable=self.vars[key]` with state "disabled" if locked else "normal" in manual
  mode. `self.vars` keep the manual values all the time, so `get_values()` and
  settings.json still hold them and Unlink brings them back. Texts in patch mode: with a
  layout, chips = `str(layout.chips)`, start_universe = first slice port-address,
  start_channel = first slice `dmx_offset + 1`, chips_per_universe = FROM_PATCH; without
  a layout (errors) all four FROM_PATCH.
- `refresh`: `validate_form(values, self.patch)` and `summary_line(values, self.patch)`.
  Tips, in this order: key in errors -> red error (as before, so a broken patch shows
  `capitalize(patch_tip(...))` in red); "patch_csv" in patch mode with a patch ->
  `patch_tip(self.patch)` in TIP_OK_STYLE; a LAYOUT_KEYS key in patch mode ->
  FROM_PATCH_TIP in TIP_STYLE; else `field_tip` as before (manual mode "patch_csv" shows the
  FIELD_TIPS text).
- `set_locked`: the patch entry gets "disabled" when locked and "readonly" when unlocked;
  `_patch_buttons` like the Browse button (state + cursor); at the end
  `_apply_mapping_mode()` so unlocking never enables the mapping entries in patch mode.

form.py ends at about 475 lines (369 now): keep it readable, report the count.

### 15.4 ui/app.py (R29)

- import `PatchResult, patch_log_lines` from `recorder.core.patch_csv`.
- `__init__`, right after the StatusView is packed: `self.form.on_patch = self._log_patch`;
  if `self.form.patch is not None`: `self._log_patch(self.form.patch)` (the CSV from
  settings.json was loaded before the log existed).
- new `_log_patch(patch: PatchResult | None) -> None`: None -> log
  `"patch CSV unlinked: manual mapping"`; else log every line of `patch_log_lines(patch)`.
- `start_server`, first lines: `if self.form.reload_patch():` log
  `"patch CSV changed on disk, reloaded"`, then `self._log_patch(self.form.patch)`. Then as
  before; `parse_form(values, self.form.patch)`.
  (The check is at Start server, not at Start record: the worker and its universe table are
  built from the layout when the server starts, and the form is locked while it runs.)
- `_update_buttons`: `validate_form(self.form.get_values(), self.form.patch)`; a broken or
  missing patch keeps the server button grey.

## 16. Release 0.1.3: Export MVR (R30 - R34)

Approved by the user on 2026-12-08. Section 16 wins over sections 6 - 15 where they differ.
16.5 - 16.6 (R32 - R33, approved 2026-12-09 after the first manual test) change 16.3 - 16.4:
X/Y/Z are read when the CSV is loaded, and Export MVR moves into its own "MVR" block
with a folder field instead of the save dialog.
16.7 (R34, user, 2026-12-09 after the R33 manual test) simplifies the MVR block: no folder
choice at all, the .mvr is always written next to the patch CSV.

Goal: the user patches the UE DMX Library by hand today (one Fixture Patch per chip,
fixture type `rgbw_chip`, mode "Mode", functions Red/Green/Blue/White). With a different
chip count per universe that is slow and error-prone. The recorder already reads the patch
CSV, so a button "Export MVR (1.5)" writes the same patch as an MVR file
(DIN SPEC 15801, "My Virtual Rig"). UE: drag the .mvr into the Content Browser -> a DMX
Library with one fixture type and one Fixture Patch per chip (address and position).

Checked by the user in UE 5.6 with a prototype on 2026-12-08:
- UE 5.6 reads MVR up to version 1.5 (a 1.6 file gives a "newer than supported" warning);
- the generated GDTF attributes ColorAdd_R/G/B/W are mapped by UE to Red/Green/Blue/White;
- patches land at U.C from the CSV (chip 1 = 1.1, chip 2 = 1.5, U2 starts at 2.1), uneven
  universes are fine; 15080 chips (Pragatti) import in about 26 s;
- every patch keeps its position in "Default Transform" (readable in Blueprint): UE takes
  MVR millimetres and converts to cm (CSV / 10) and flips Y (right-handed -> left-handed).
  The exporter writes X, Y, Z from the CSV 1:1; any scaling is done in UE.

`RECORDER_VERSION = "0.1.3"`.

### 16.1 MVR file content (exact)

An .mvr file is a zip (ZIP_DEFLATED) with exactly two entries, in this order:
1. `GeneralSceneDescription.xml` — the scene;
2. `rgbw_chip.gdtf` — a GDTF fixture type, itself a zip (ZIP_DEFLATED) with one entry
   `description.xml`.

Both XML documents: `xml.etree.ElementTree`, `ET.indent(root)`, then
`ET.tostring(root, encoding="UTF-8", xml_declaration=True)`. Attributes in the order given.

Scene (`GeneralSceneDescription.xml`):
```xml
<GeneralSceneDescription verMajor="1" verMinor="5" provider="ArtStreamRecorder" providerVersion="{recorder version}">
  <UserData />
  <Scene>
    <AUXData />
    <Layers>
      <Layer name="U{universe}" uuid="{make_uuid(stem, 'layer', universe)}">     one per universe, in CSV order
        <ChildList>
          <Fixture name="chip {chip_id}" uuid="{make_uuid(stem, 'fixture', universe, channel)}">   one per chip, in CSV order
            <Matrix>{1,0,0}{0,1,0}{0,0,1}{x:.3f,y:.3f,z:.3f}</Matrix>
            <GDTFSpec>rgbw_chip.gdtf</GDTFSpec>
            <GDTFMode>Mode</GDTFMode>
            <FixtureID>{chip_id}</FixtureID>
            <FixtureIDNumeric>{chip_id}</FixtureIDNumeric>
            <UnitNumber>0</UnitNumber>
            <Addresses>
              <Address break="0">{absolute_address(universe, channel)}</Address>
            </Addresses>
          </Fixture>
```
- `stem` = the CSV file name without extension (`Path.stem`); the UUIDs depend only on it
  and on the address, so the same CSV always gives the same file (byte for byte): every zip
  entry (also inside the GDTF) is a `zipfile.ZipInfo(name, date_time=ZIP_DATE_TIME)` with
  `compress_type = ZIP_DEFLATED`, `ZIP_DATE_TIME = (1980, 1, 1, 0, 0, 0)`; `writestr(name)`
  with a plain string would stamp the current time (review fix after R30).
- Matrix example: x=0.5, y=-2, z=3 -> `{1,0,0}{0,1,0}{0,0,1}{0.500,-2.000,3.000}`.
- FixtureID = CHIP_ID (the CSV check of 15.1 guarantees 1, 2, 3, ... in row order).

GDTF (`description.xml`), fixed content (no input):
```xml
<GDTF DataVersion="1.1">
  <FixtureType Name="rgbw_chip" ShortName="rgbw_chip" LongName="RGBW chip" Manufacturer="ArtStreamRecorder"
               Description="4ch RGBW chip" FixtureTypeID="{make_uuid('fixture type', 'rgbw_chip')}" RefFT="" Thumbnail="">
    <AttributeDefinitions>
      <ActivationGroups />
      <FeatureGroups>
        <FeatureGroup Name="Color" Pretty="Color"><Feature Name="RGB" /></FeatureGroup>
      </FeatureGroups>
      <Attributes>
        <Attribute Name="{attribute}" Pretty="{function}" Feature="Color.RGB" PhysicalUnit="ColorComponent" />   x4, CHANNELS order
      </Attributes>
    </AttributeDefinitions>
    <Wheels />
    <PhysicalDescriptions />
    <Models><Model Name="Body" Length="0.01" Width="0.01" Height="0.01" PrimitiveType="Cube" /></Models>
    <Geometries><Geometry Name="Body" Model="Body" Position="{1,0,0,0}{0,1,0,0}{0,0,1,0}{0,0,0,1}" /></Geometries>
    <DMXModes>
      <DMXMode Name="Mode" Geometry="Body">
        <DMXChannels>
          <DMXChannel DMXBreak="1" Offset="{1..4}" InitialFunction="Body_{attribute}.{attribute}.{function}" Highlight="None" Geometry="Body">   x4
            <LogicalChannel Attribute="{attribute}" Snap="No" Master="None" MibFade="0" DMXChangeTimeLimit="0">
              <ChannelFunction Name="{function}" Attribute="{attribute}" OriginalAttribute="" DMXFrom="0/1" Default="0/1"
                               PhysicalFrom="0" PhysicalTo="1" RealFade="0" RealAcceleration="0" />
            </LogicalChannel>
          </DMXChannel>
        </DMXChannels>
        <Relations />
        <FTMacros />
      </DMXMode>
    </DMXModes>
    <Revisions />
    <FTPresets />
    <Protocols />
  </FixtureType>
</GDTF>
```

### 16.2 core/patch_csv.py: csv_rows (R30)

New public function, placed above `parse_patch`; `parse_patch` step 2 uses it (same result):
```python
def csv_rows(text: str) -> list[list[str]]:
    """Split decoded CSV text into rows; delimiter ';' if the first line has more ';' than ','."""
```
First line = `text.splitlines()[0]`, or "" for empty text; then
`list(csv.reader(io.StringIO(text), delimiter=delimiter))`.

### 16.3 core/mvr_export.py (NEW, R30)

Pure logic plus one file read and one file write: no tkinter, no printing. Messages are
part of the API: write them exactly. Imports from recorder: only `core.patch_csv`.

```python
MVR_VERSION: tuple[int, int] = (1, 5)     # UE 5.6 reads MVR up to 1.5
MVR_VERSION_TEXT: str = f"{MVR_VERSION[0]}.{MVR_VERSION[1]}"   # "1.5", shown on the button and in the log
MVR_PROVIDER: str = "ArtStreamRecorder"
MVR_SCENE_FILE: str = "GeneralSceneDescription.xml"
GDTF_FILE: str = "rgbw_chip.gdtf"
GDTF_DESCRIPTION_FILE: str = "description.xml"
FIXTURE_TYPE: str = "rgbw_chip"
DMX_MODE: str = "Mode"
GEOMETRY: str = "Body"
CHANNELS: tuple[tuple[str, str], ...] = (   # (GDTF attribute, channel function name), DMX order
    ("ColorAdd_R", "Red"), ("ColorAdd_G", "Green"), ("ColorAdd_B", "Blue"), ("ColorAdd_W", "White"),
)
UUID_NAMESPACE: uuid.UUID = uuid.UUID("6f1c3a52-6b1e-4b6e-9a43-2b9d1d7f0a11")
IDENTITY_POSITION: str = "{1,0,0,0}{0,1,0,0}{0,0,1,0}{0,0,0,1}"
XYZ_COLUMNS: dict[str, int] = {"X": 1, "Y": 2, "Z": 3}   # column name -> index

@dataclass(frozen=True, slots=True)
class ChipPoint:
    chip_id: int
    x: float
    y: float
    z: float
    universe: int      # CSV U = Art-Net port-address = MVR universe
    channel: int       # CSV C, 1-based

@dataclass(frozen=True, slots=True)
class MvrResult:
    name: str                  # target file name (Path.name)
    chips: int                 # 0 on errors
    universes: int             # 0 on errors
    errors: tuple[str, ...]    # the first MAX_PATCH_ERRORS (from patch_csv) errors
    error_count: int           # all errors

def make_uuid(*parts: object) -> str
    # str(uuid.uuid5(UUID_NAMESPACE, "|".join(str(p) for p in parts))).upper()
def absolute_address(universe: int, channel: int) -> int
    # (universe - 1) * 512 + channel   (U1 C1 -> 1, U2 C1 -> 513)
def chip_points(data: bytes, name: str) -> tuple[list[ChipPoint], list[str]]
def gdtf_description() -> bytes                 # 16.1 GDTF
def scene_xml(points: list[ChipPoint], stem: str, provider_version: str) -> bytes   # 16.1 scene
def mvr_bytes(points: list[ChipPoint], stem: str, provider_version: str) -> bytes   # the zip
def export_mvr(csv_path: Path, target: Path, provider_version: str) -> MvrResult
def mvr_log_lines(result: MvrResult) -> list[str]
```

`chip_points` (never raises), returns `(points, [])` or `([], errors)` with all errors:
1. `patch = parse_patch(data, name)`; `patch.layout is None` -> `([], [f"patch: {e}" for e in patch.errors])`.
2. `rows = csv_rows(data.decode("utf-8-sig"))`; for every row after the header (row number
   from 2), skipping all-blank rows like parse_patch, in this order:
   - X, Y, Z: `float(cell.strip().replace(",", "."))`; a ValueError or a value that is not
     `math.isfinite` -> `f"row {n}: {column} '{stripped cell}' is not a number"`;
   - `U < 1` -> `f"row {n}: U {u}, MVR universes start at 1"` (CSV allows U 0, MVR does not);
   - the point: `ChipPoint(int(CHIP_ID), x, y, z, int(U), int(C))` (already checked by parse_patch).
3. Any error -> `([], errors)`.

`export_mvr` (never raises):
1. `csv_path.read_bytes()`; OSError -> error `f"cannot read file: {exc.strerror or exc}"`.
2. `chip_points(data, csv_path.name)`; errors -> failed result.
3. `content = mvr_bytes(points, csv_path.stem, provider_version)`; write to
   `target.with_name(target.name + ".tmp")`, then `os.replace(temp, target)`. OSError ->
   `temp.unlink(missing_ok=True)` and error `f"cannot write file: {exc.strerror or exc}"`.
   An existing target is replaced (the save dialog already asked the user).
4. Success: `MvrResult(target.name, len(points), number of distinct universes, (), 0)`.
A failed result: `MvrResult(target.name, 0, 0, tuple(errors[:MAX_PATCH_ERRORS]), len(errors))`;
no file is left behind.

`mvr_log_lines`:
- success -> `[f"saved: {name} (MVR {MVR_VERSION_TEXT}): {chips} chips, {universes} universes"]`
  (starts with "saved:", so the log shows it green);
- errors -> `f"error: mvr {name} not saved: {error_count} error(s)"`, then
  `f"error: mvr: {e}"` per kept error, then, if some were cut,
  `f"error: mvr: {error_count - len(errors)} more not shown"`.

The module ends at about 235 lines.

### 16.4 ui/form.py, ui/app.py, worker.py (R31)

worker.py: `RECORDER_VERSION = "0.1.3"` (it is also the MVR `providerVersion`).

form.py:
```python
from recorder.core.mvr_export import MVR_VERSION_TEXT
EXPORT_MVR_TEXT: str = f"Export MVR ({MVR_VERSION_TEXT})"      # "Export MVR (1.5)"
MVR_FILETYPES: tuple[tuple[str, str], ...] = (("MVR files", "*.mvr"),)

self.on_export: Callable[[Path], None] | None = None   # set by the app (in __init__ next to on_patch)
self.export_button: ttk.Button

@property
def patch_path(self) -> str          # self._patch_path ("" in manual mode)
def _export_mvr(self) -> None
def _apply_export_state(self) -> None
```
- Input Mapping block: Export MVR is a new row 2 (column 1, sticky "w", `pady=(0, 2)`)
  under the Browse/Unlink row, made in `_build_patch_rows` (`ttk.Button(block, ...)`). It is
  NOT in `_patch_buttons`. The mapping field rows move down by one (offset 3 instead of 2).
  (In the Browse/Unlink frame the three buttons are wider than the entry and push the tip
  column to the right.)
- `_export_mvr`: `source = Path(self._patch_path)`;
  `chosen = filedialog.asksaveasfilename(parent=self, defaultextension=".mvr",
  filetypes=MVR_FILETYPES, initialdir=str(source.parent), initialfile=source.stem + ".mvr")`;
  if chosen and `on_export` is set -> `self.on_export(Path(chosen))`.
- `_apply_export_state`: enabled (state "normal", cursor POINTER) only when not locked and
  `self.patch is not None and self.patch.layout is not None`; otherwise "disabled", cursor "".
  Called at the end of `refresh()` and at the end of `set_locked()`.

app.py:
- import `export_mvr, mvr_log_lines` from `recorder.core.mvr_export`.
- `__init__`, right after `self.form.on_patch = self._log_patch`: `self.form.on_export = self.export_mvr`.
- new public `export_mvr(self, target: Path) -> bool`: first, like `start_server`, if
  `self.form.reload_patch()`: log `"patch CSV changed on disk, reloaded"` and
  `self._log_patch(self.form.patch)`. Then
  `result = export_mvr(Path(self.form.patch_path), target, RECORDER_VERSION)`, log every line
  of `mvr_log_lines(result)`, return `not result.errors`. Runs in the UI thread (15080 chips
  take under 1 s).

### 16.5 X/Y/Z at load, export from the loaded patch (R32)

User decision (2026-12-09): X/Y/Z are checked as soon as the CSV is loaded, not only at
export. X/Y/Z do not matter for recording (15: "X, Y, Z are for UE only"), so their errors
never block Start server: the patch tip stays green, the log shows them as orange
warnings, and only Export MVR is blocked (its tip in the MVR block, 16.6).

core/patch_csv.py:
- `ChipPoint` (16.3) moves here, above `PatchResult`, unchanged. `XYZ_COLUMNS` moves here
  too (after MAX_LISTED_UNIVERSES). mvr_export imports `ChipPoint` from patch_csv, so
  `from recorder.core.mvr_export import ChipPoint` keeps working.
- `PatchResult` gets three new fields at the end, with defaults (every existing
  `PatchResult(...)`/`_result(...)` call stays as it is):
  ```python
  points: tuple[ChipPoint, ...] = ()   # all chips; () on errors or MVR errors
  mvr_errors: tuple[str, ...] = ()     # the first MAX_PATCH_ERRORS X/Y/Z/U errors (block MVR only)
  mvr_error_count: int = 0             # all X/Y/Z/U errors
  ```
- `chip_points` moves here from mvr_export (above `parse_patch`) and takes the rows:
  `def chip_points(rows: list[list[str]]) -> tuple[list[ChipPoint], list[str]]`. Same
  checks, messages and order as 16.3 step 2 (rows after the header, row number from 2,
  all-blank rows skipped; X, Y, Z then `U < 1`); `(points, [])` or `([], all errors)`.
  It assumes parse_patch already accepted the rows (CHIP_ID/U/C are integers).
- `parse_patch` new step 7, only when there is a layout (after building it):
  `points, mvr_errors = chip_points(rows)`; return the `_result(...)` of before, plus
  `points=tuple(points)`, `mvr_errors=tuple(mvr_errors[:MAX_PATCH_ERRORS])`,
  `mvr_error_count=len(mvr_errors)` (use `dataclasses.replace`). MVR errors never touch
  `layout`, `errors`, `error_count` or `warnings`.
- `patch_log_lines`: after the warning lines, if `mvr_error_count`:
  `f"warning: mvr export blocked: {mvr_error_count} error(s) in X/Y/Z/U"`, then
  `f"warning: mvr: {e}"` per kept error, then, if some were cut,
  `f"warning: mvr: {mvr_error_count - len(mvr_errors)} more not shown"`.
- `patch_tip` does not change (the MVR status has its own tip, 16.6).

core/mvr_export.py:
- delete `ChipPoint`, `XYZ_COLUMNS`, `chip_points` and the `math` import; import
  `ChipPoint, PatchResult` from `recorder.core.patch_csv` (MAX_PATCH_ERRORS is no longer needed here; removed in the review after R33).
- `MvrResult` new last field `replaced: bool = False` (an existing target was overwritten).
- `export_mvr(patch: PatchResult, target: Path, provider_version: str) -> MvrResult`
  (the CSV is no longer read here; the app reloads the patch first), never raises:
  1. `patch.layout is None` -> `MvrResult(target.name, 0, 0, tuple(f"patch: {e}" ...), patch.error_count)`;
  2. `patch.mvr_error_count` -> `MvrResult(target.name, 0, 0, patch.mvr_errors, patch.mvr_error_count)`;
  3. `replaced = target.exists()`; write `mvr_bytes(list(patch.points), Path(patch.name).stem,
     provider_version)` through the .tmp file as before; OSError -> one error
     `f"cannot write file: {exc.strerror or exc}"` (error_count 1), no file left;
  4. success: `MvrResult(target.name, chips, universes, (), 0, replaced)`.
- new pure helpers:
  ```python
  def mvr_target(mvr_dir: str, csv_path: str) -> Path | None
      # None if csv_path.strip() == ""; folder = Path(mvr_dir.strip()) if it is not "",
      # else the CSV's folder; returns folder / (csv stem + ".mvr")
  def mvr_file_text(mvr_dir: str, csv_path: str) -> str
      # "-" without a CSV; f"{name} (next to the patch CSV)" when mvr_dir is blank; else name
  def mvr_status(patch: PatchResult | None) -> tuple[str, str]   # (text, kind)
      # None              -> ("Link a patch CSV first", "normal")
      # layout is None    -> ("Fix the patch CSV errors first", "error")
      # mvr_error_count   -> (f"Blocked: {n} error(s) in X/Y/Z/U, see log", "error")
      # else              -> (f"Ready: {layout.chips} chips, {layout.universes} universes", "ok")
  ```
- `mvr_log_lines` success line with `replaced`:
  `"saved: out.mvr (MVR 1.5, replaced): 3 chips, 2 universes"` (still starts with "saved:",
  so it stays green). Error lines as before.

core/fields.py: `DEFAULTS["mvr_dir"] = ""` (new last key; the MVR folder, "" = next to the
patch CSV). Not validated: a bad folder shows up as "cannot write file" at export.
settings.py needs no change (it keeps every DEFAULTS key).

ui/app.py `export_mvr(target)`: after the reload, `if self.form.patch is None: return False`,
then `export_mvr(self.form.patch, target, RECORDER_VERSION)` (the rest as before).

### 16.6 MVR block in the form (R33)

form.py — a new LabelFrame "MVR" right after Input Mapping (blocks top to bottom:
Sequence (Show), Input Mapping, MVR, Network, Post-processing, Output). In `_build`, after
the Input Mapping block is built: `self._build_mvr_block()`.

Rows (like the Output block: Browse in column 2, no tip label in `tip_labels`):
0. label "MVR Folder" | `ttk.Entry(textvariable=self.vars["mvr_dir"], width=ENTRY_WIDTH)`
   kept in `self.entries["mvr_dir"]` (no typing filter) | "Browse..." button
   `self._mvr_browse_button` (column 2, sticky "w", `padx=(8, 0)`, cursor POINTER) ->
   `_browse_mvr`
1. label "MVR File" | `ttk.Label(textvariable=self.mvr_file_var)` (columnspan 2, sticky "w")
2. column 1: `self.export_button` (text EXPORT_MVR_TEXT, sticky "we", `pady=(4, 2)`) |
   column 2: `self.mvr_tip` = `ttk.Label(block, style=TIP_STYLE, anchor="w")`
   (sticky "we", `padx=(8, 0)`, `pady=(4, 2)`)

The Export MVR button leaves the Input Mapping block (row 2 there is gone, the mapping
field offset is 2 again, as in 15.3).

Constants: `MVR_TITLE: str = "MVR"`,
`TIP_STYLES: dict[str, str] = {"normal": TIP_STYLE, "error": TIP_ERROR_STYLE, "ok": TIP_OK_STYLE}`.
`MVR_FILETYPES` is deleted (no save dialog any more). `self.mvr_file_var = tk.StringVar(self, value="")`
(next to `output_name_var`).

- `_browse_mvr`: `filedialog.askdirectory(parent=self)`; chosen -> `vars["mvr_dir"].set(chosen)`.
- `_export_mvr`: `target = mvr_target(self.vars["mvr_dir"].get(), self._patch_path)`; if
  target is not None and `on_export` is set -> `self.on_export(target)`. No dialog: an
  existing file is overwritten (the log says "replaced").
- `refresh`, before `_apply_export_state()`:
  `mvr_file_var.set(mvr_file_text(values["mvr_dir"], self._patch_path))`;
  `text, kind = mvr_status(self.patch)`; `mvr_tip.configure(text=text, style=TIP_STYLES[kind])`.
- `_apply_export_state`: also requires `self.patch.mvr_error_count == 0`.
- `set_locked`: `_mvr_browse_button` is in the widget list with `_browse_button` (state +
  cursor); the `mvr_dir` entry is already handled by the entries loop.

### 16.7 MVR always next to the CSV (R34)

User decision (2026-12-09): the MVR folder choice goes away. The .mvr file is always
`<CSV folder>/<CSV stem>.mvr` (fixed). 16.7 wins over 16.5 - 16.6 where they differ.

core/mvr_export.py:
- `mvr_target(csv_path: str) -> Path | None` (the `mvr_dir` argument is gone): None if
  `csv_path.strip() == ""`; else `source = Path(csv_path.strip())`,
  `source.parent / (source.stem + ".mvr")`.
- `mvr_file_text(csv_path: str) -> str` (the `mvr_dir` argument is gone): "-" without a CSV;
  else `f".../{target.parent.name}/{target.name}"`, or `str(target)` when the parent has no
  name (e.g. a bare file name). Example: `"C:/ArtStream/csv_tests/crystal.csv"` ->
  `".../csv_tests/crystal.mvr"`.

core/fields.py: delete `DEFAULTS["mvr_dir"]` (`patch_csv` is the last key again;
load_settings ignores an old `mvr_dir` in settings.json, save_settings drops it).

ui/form.py — the MVR block has two rows (replaces the rows of 16.6):
0. label "Path" | `ttk.Label(block, textvariable=self.mvr_file_var, width=ENTRY_WIDTH)`
   (column 1, sticky "w") | `self.export_button` in column 2 (sticky "w", `padx=(8, 0)`,
   `pady=1`), where the Browse button was
1. `self.mvr_tip` in column 1, `columnspan=2`, sticky "we", `pady=(2, 2)`
- delete the "MVR Folder" entry (`entries["mvr_dir"]`), `_mvr_browse_button` (also from the
  `set_locked` widget list) and `_browse_mvr`.
- `_export_mvr`: `target = mvr_target(self._patch_path)` (the rest as before).
- `refresh`: `mvr_file_var.set(mvr_file_text(self._patch_path))`.

## 17. Release 0.1.4: honest lost packets (R35 - R37)

Proposed on 2026-12-12 (waiting for the user's approval). Section 17 wins over sections
6 - 16 where they differ. Common part: `modules/common/docs/ARCHITECTURE.md` section 6 (C05)
must be done first.

Why: the Art-Net spec says every universe has its own sequence counter (1..255, wraps
255 -> 1, 0 = disabled). Madrix and `send_test` do that. TouchDesigner (DMX Out POP) uses
ONE counter for the whole stream: with 36 universes every universe sees the counter jump
by about 36, and the old per-universe count added about 35 "lost" packets per packet
(user's test: 8506 lost for 245 packets, nothing really lost). The value also went into
meta.json as `lost_packets`.

Fix: count both ways at once and pick the one the sender really uses.
- For every **source** (sender IP address) keep its last sequence over all universes and
  count steps/gaps of that "shared" counter.
- For every **universe** keep its last sequence (as before) and count steps/gaps of that
  "universe" counter.
- A **step** is a packet whose counter went exactly +1 (`sequence_gap == 0` with both
  values non-zero). The counter with more steps is the one the source uses: TD gives
  shared steps on almost every packet and universe steps never; Madrix gives universe
  steps on every packet and a shared step only once per round. A tie (also: one universe
  only, where both counters are the same) is "universe".
- Lost packets = the gaps of the chosen counter. A source that only sends sequence 0 is
  "off": its loss cannot be counted (0 in the total, "n/a" in the UI).

`RECORDER_VERSION = "0.1.4"`. JSON format stays version 2 (`fr_v` "2"); 0.1.4 only adds the
optional debug key `seq_mode`.

### 17.1 core/assembler.py (R35)

Constants (module level, after `PPS_WINDOW`):
```python
SEQ_UNIVERSE: str = "universe"  # one counter per universe (Art-Net spec)
SEQ_SHARED: str = "shared"      # one counter over all universes (TouchDesigner)
SEQ_MIXED: str = "mixed"        # several sources in different modes
SEQ_OFF: str = "off"            # sequence 0 only: loss cannot be counted
```
The four strings are the same as `common.format.SEQ_MODES`.

New dataclass before `UniverseTrack`:
```python
@dataclass
class SourceTrack:
    sequence: int = 0        # sequence of the newest packet from this source
    numbered: bool = False   # True once a packet with sequence != 0 came in
    universe_steps: int = 0  # packets whose own universe counter went +1
    shared_steps: int = 0    # packets whose source counter went +1
    universe_lost: int = 0   # gaps counted per universe
    shared_lost: int = 0     # gaps counted over the source counter

    def mode(self) -> str        # SEQ_OFF if not numbered; SEQ_SHARED if shared_steps >
                                 # universe_steps; else SEQ_UNIVERSE
    def lost(self) -> int        # shared_lost / universe_lost by mode(); 0 for SEQ_OFF
```

`UniverseTrack`: new field `source: str = ""` (after `sequence`), sender of the newest packet.
`UniverseStatus.lost` becomes `int | None`: None when the universe's source is not in
SEQ_UNIVERSE mode (a shared counter cannot say which universe lost a packet).

`FrameAssembler`:
- `__init__`: `self._sources: dict[str, SourceTrack] = {}`.
- `on_packet(packet, now, source: str = "") -> bool`: `source` is the sender IP. The old
  gap block is replaced by `self._count_sequence(track, packet.sequence, source)`, then
  `track.sequence = packet.sequence` and `track.source = source`. The rest is unchanged.
- private `_count_sequence(track, sequence, source) -> None`, in this order:
  1. `src = self._sources.get(source)`; if None, create `SourceTrack()` and store it
     (the first packet of a source counts nothing in step 2);
     else if `src.sequence != 0 and sequence != 0`: `gap = sequence_gap(src.sequence,
     sequence)`; `gap == 0` -> `src.shared_steps += 1`; `gap > 0` -> `src.shared_lost += gap`.
  2. if `track.last_seen is not None and track.sequence != 0 and sequence != 0`:
     `gap = sequence_gap(track.sequence, sequence)`; `gap == 0` ->
     `src.universe_steps += 1`; `gap > 0` -> `track.lost += gap` and
     `src.universe_lost += gap`.
  3. `src.sequence = sequence`; if `sequence != 0`: `src.numbered = True`.
  (`gap == -1`, duplicate or backwards, counts nothing in both steps.)
- `lost_packets()`: `sum(src.lost() for src in self._sources.values())`.
- NEW `sequence_mode() -> str`: the set of `src.mode()` over all sources minus SEQ_OFF;
  empty -> SEQ_OFF; one mode -> that mode; more -> SEQ_MIXED.
- `universe_status`: `lost = track.lost` if `self._sources.get(track.source)` exists and its
  `mode() == SEQ_UNIVERSE`, else None.
- `reset_counters`: also sets `universe_lost = 0` and `shared_lost = 0` of every source
  (sequences, `numbered` and the step counts stay, so the mode is kept).

### 17.2 core/worker.py and core/writer.py (R36)

worker.py:
- `RECORDER_VERSION = "0.1.4"`.
- `WorkerStatus`: new last field `seq_mode: str = ""` (assembler.sequence_mode(); "" =
  unknown, the UI then shows the plain count).
- `_receive`: `raw, addr = sock.recvfrom(...)`; `self.assembler.on_packet(packet, now, addr[0])`.
- `_publish_status`: `seq_mode=self.assembler.sequence_mode()`.
- `_save`: `writer.finish(..., compression=..., seq_mode=self.assembler.sequence_mode())`.

writer.py: `finish(..., compression=DEFAULT_COMPRESSION, seq_mode: str = "")` passes it on:
`build_debug(counters, developer_notes, seq_mode)` (ValueError for an unknown value comes
from build_debug, before anything is written).

`session.py` does not change: `debug_counters()["lost_packets"]` already calls
`assembler.lost_packets()`, which is now counted per mode.

### 17.3 ui/status_view.py (R37)

- `LOST_NOTES: dict[str, str] = {"shared": " (shared seq)", "mixed": " (mixed seq)"}`.
- `universe_row`: the Lost cell is `"-"` when `u.lost is None`, else `str(u.lost)`.
- NEW `lost_text(s: WorkerStatus) -> str`:
  - `s.seq_mode == "off" and s.packets > 0` -> `"lost n/a (seq off)"`;
  - else `f"lost {lost}{LOST_NOTES.get(s.seq_mode, '')}"` with
    `lost = s.counters.get("lost_packets", 0)` (so "universe" and "" give `"lost 3"`).
- `status_line` uses `lost_text(s)` in place of `f"lost {lost}"`; the rest is unchanged.

Examples: TD stream, nothing lost -> table Lost column "-" and status line
`... | lost 0 (shared seq) | ...`; Madrix with 2 lost packets on U3 -> "2" in U3's row and
`lost 2`; send_test `--no-seq` -> "-" and `lost n/a (seq off)`.

### 17.4 Start on the first DMX change (R38)

User request (2026-12-12, manual test of 0.1.4): TouchDesigner with DMX Out Active=On but
the animation not running still sends packets (idle frames). Start Record began writing
them at once. The recording must start when the light animation starts.

Rule: with "Start on first DMX change" (default on) the session stays ARMED until a complete
source frame differs from the **idle frame** = `assembler.build_frame()` at the moment of
Start Record (the last data received before it; zeros when nothing came yet). Frames equal
to the idle frame are dropped; the first changed frame is recorded frame 1 (then Skip first
frames and Duration count from there, as before). If the animation is already running at
Start Record, the next frame differs and recording starts at once. A still, never-changing
picture is never recorded with the option on: turn it off for that.

Log line (user, 2026-12-12): right after the "record armed" message the worker says what
the idle frame is, so the user sees at once whether TD sends black while stopped:
`idle frame: black`, or `warning: idle frame is not black (N channels lit)` (orange, N =
non-zero bytes). Not black means: the recording skips the opening frames that equal it
(e.g. a TD timeline paused on a lit first frame) - send black while stopped, or turn the
option off.

core/session.py:
- NEW module function (before FrameClock) `idle_text(frame: bytes) -> str`:
  `lit = number of non-zero bytes`; 0 -> `"idle frame: black"`, else
  `f"warning: idle frame is not black ({lit} channels lit)"`.
- `RecordingSession.__init__(..., duration_frames=0, start_on_change: bool = False)`;
  attributes `self.start_on_change`, `self.changed: bool = not start_on_change`; after
  `assembler.reset_counters()`: `self.idle: bytes = assembler.build_frame()` (public).
- `on_source_frame`: first `if not self.changed:` -> return when `frame == self.idle`,
  else `self.changed = True`; then the old code (index, history).
- `_arm`, wait mode off: `return False` while `not self.changed` (before the packets check).
  Wait mode on needs no change: idle frames never reach the history.

core/fields.py: `DEFAULTS["start_on_change"] = "1"` (right after `wait_complete`);
`BOOL_KEYS` gets `"start_on_change"`; `RecordConfig.start_on_change: bool = True` (new LAST
field, after `compression`); `parse_form`: `start_on_change=values["start_on_change"] == "1"`.
An old settings.json without the key loads the default "1".

core/worker.py:
- `start_record` passes `self.config.start_on_change` as the 6th argument of
  RecordingSession. Message: with the option
  `"record armed: waiting for Art-Net (starts on the first DMX change)"`, without it the old
  `"record armed: waiting for Art-Net"` (the same prefix, the tests rely on it). With the
  option the next message is `idle_text(self._session.idle)`.
- `_record_step`: remember `armed = self._session.state == ARMED` before the tick loop;
  after the loop (inside the try) `if armed and self._session.state != ARMED:
  self._say("recording started")`.
- Class docstring: add the two messages.

ui/form.py, Network block: a second checkbox under "Wait for complete source frames":
`self._check(block, len(fields) + 1, "start_on_change", "Start on first DMX change (skip idle packets)")`;
`server_slot` moves to row `len(fields) + 2` (row 4).
