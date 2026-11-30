# artnet-sniffer — Architecture

Read-only for the implementing agent. Changes are made by the user/reviewer only.

## 1. Goal

Console tool that receives Art-Net over UDP and shows a live table that is redrawn
in place (no scrolling). Any number of universes. Standard library only, Python 3.13,
Windows 11 PowerShell (Windows Terminal or classic console).

## 2. File layout

```
artnet-sniffer/
  sniffer.py              CLI entry point (argparse), wires everything together
  artnet/
    __init__.py           empty
    protocol.py           constants, packet dataclasses, parse/build functions
    stats.py              per-universe statistics: packets/s, sequence loss
    render.py             builds the table as a string (pure, no I/O)
    terminal.py           Windows VT mode, cursor control, frame output
    receiver.py           UDP socket + receive loop
  tools/
    __init__.py           empty (lets tests do `from tools import send_test`)
    send_test.py          Art-Net sender/emulator for testing without TouchDesigner
  tests/
    __init__.py           empty
    test_protocol.py
    test_stats.py
    test_render.py
    test_receiver.py      integration test over 127.0.0.1
    test_send_test.py
  docs/
    ARCHITECTURE.md       this file
    progress.md           task status, updated by the agent
    tasks/Txx-*.md        task descriptions
```

Dependency direction (no cycles): `protocol` <- `stats` <- `render`; `receiver` uses
`protocol` + `stats`; `sniffer.py` uses everything. `tools/send_test.py` uses only `protocol`.

## 3. Art-Net packet formats

All packets start with an 8-byte ID `b"Art-Net\x00"` followed by a 2-byte OpCode
in **little-endian**. Everything else multi-byte below is **big-endian** unless stated.

### 3.1 OpCodes

| Name         | Value  | Handling                                  |
|--------------|--------|-------------------------------------------|
| ArtPoll      | 0x2000 | counted only                              |
| ArtPollReply | 0x2100 | counted only                              |
| ArtDmx       | 0x5000 | fully parsed                              |
| ArtNzs       | 0x5100 | fully parsed (same layout, byte 13 = StartCode) |
| ArtSync      | 0x5200 | counted only                              |
| other        | any    | counted as "Unknown"                      |

### 3.2 ArtDmx / ArtNzs layout

| Offset | Size | Field       | Notes                                              |
|--------|------|-------------|----------------------------------------------------|
| 0      | 8    | ID          | `b"Art-Net\x00"`                                   |
| 8      | 2    | OpCode      | little-endian (`0x5000` -> bytes `00 50`)          |
| 10     | 2    | ProtVer     | big-endian, must be >= 14                          |
| 12     | 1    | Sequence    | 0 = sequencing disabled, else 1..255 wrapping      |
| 13     | 1    | Physical    | ArtDmx: informational. ArtNzs: StartCode           |
| 14     | 1    | SubUni      | low 8 bits of Port-Address                         |
| 15     | 1    | Net         | bits 0-6 = high 7 bits of Port-Address             |
| 16     | 2    | Length      | big-endian, 1..512 (spec says even; accept odd)    |
| 18     | N    | Data        | DMX channel values, N = Length                     |

Derived values:
- `port_address = ((net & 0x7F) << 8) | sub_uni` (0..32767)
- universe label `"N.S.U"` = `f"{net & 0x7F}.{sub_uni >> 4}.{sub_uni & 0x0F}"`

### 3.3 Validation rules (parse_packet)

Raise `ArtNetParseError` (subclass of `ValueError`) with a short message when:
- `len(raw) < 10` -> `"too short"`
- first 8 bytes != ID -> `"bad id"`
- ArtDmx/ArtNzs and `len(raw) < 18` -> `"truncated header"`
- ArtDmx/ArtNzs and ProtVer < 14 -> `"old protocol version"`
- ArtDmx/ArtNzs and Length == 0 or Length > 512 -> `"bad length"`
- ArtDmx/ArtNzs and `len(raw) < 18 + Length` -> `"truncated data"`

Extra bytes after `18 + Length` are ignored. `data` holds exactly `Length` bytes.

## 4. Module APIs

### 4.1 artnet/protocol.py

```python
ARTNET_ID: bytes = b"Art-Net\x00"
ARTNET_PORT: int = 6454
PROTOCOL_VERSION: int = 14
OP_POLL, OP_POLL_REPLY, OP_DMX, OP_NZS, OP_SYNC  # ints from table 3.1
OPCODE_NAMES: dict[int, str]  # {0x2000: "ArtPoll", ..., 0x5200: "ArtSync"}
MAX_DMX_LENGTH: int = 512
CHANNELS_PER_CHIP: int = 4    # R, G, B, W

class ArtNetParseError(ValueError): ...

@dataclass(frozen=True, slots=True)
class ArtNetPacket:            # any non-DMX packet
    opcode: int
    name: str                  # from OPCODE_NAMES, or "Unknown"

@dataclass(frozen=True, slots=True)
class ArtDmxPacket:            # ArtDmx and ArtNzs
    opcode: int
    protocol_version: int
    sequence: int
    physical: int              # StartCode for ArtNzs
    sub_uni: int
    net: int                   # already masked with 0x7F
    length: int
    data: bytes
    # properties:
    port_address: int          # see 3.2
    universe_label: str        # "N.S.U"
    name: str                  # "ArtDmx" or "ArtNzs"

def parse_packet(raw: bytes) -> ArtDmxPacket | ArtNetPacket
def build_artdmx(port_address: int, data: bytes, sequence: int = 0, physical: int = 0) -> bytes
def get_chip(data: bytes, index: int) -> tuple[int, int, int, int] | None
    # index is 0-based chip number; chip i uses data[i*4 : i*4+4] as (R, G, B, W).
    # Returns None if data has fewer than (index+1)*4 bytes.
```

`build_artdmx` raises `ValueError` if `port_address` not in 0..32767, `len(data)` not in
1..512, or `sequence` not in 0..255. It always writes ProtVer = 14.

### 4.2 artnet/stats.py

```python
def sequence_gap(prev: int, cur: int) -> int
```
Returns number of lost packets between two consecutive received sequence numbers.
Rules (sequence space is 1..255, 255 wraps to 1, 0 means "disabled"):
- if `prev == 0` or `cur == 0`: return 0
- `d = (cur - prev) % 255`
- `d == 1` -> return 0 (normal)
- `2 <= d <= 128` -> return `d - 1` (lost packets)
- otherwise (`d == 0` or `d > 128`) -> return -1 (duplicate or out-of-order)

| prev | cur | result |
|------|-----|--------|
| 10   | 11  | 0      |
| 255  | 1   | 0      |
| 10   | 13  | 2      |
| 254  | 2   | 2      |
| 10   | 10  | -1     |
| 13   | 10  | -1     |
| 0    | 50  | 0      |

```python
@dataclass
class UniverseState:
    port_address: int
    label: str
    source_ip: str
    last_packet: ArtDmxPacket
    packets_total: int = 0
    lost_total: int = 0
    reordered_total: int = 0
    last_seen: float = 0.0
    arrivals: collections.deque[float]   # timestamps inside the pps window

class Stats:
    def __init__(self, pps_window: float = 1.0, stale_after: float = 3.0) -> None
    def on_packet(self, packet: ArtDmxPacket | ArtNetPacket, source_ip: str, now: float) -> None
    def on_invalid(self, now: float) -> None
    def universes(self) -> list[UniverseState]           # sorted by port_address
    def universe_pps(self, port_address: int, now: float) -> float
    def is_stale(self, port_address: int, now: float) -> bool
    total_packets: int
    invalid_packets: int
    opcode_counts: dict[str, int]                         # key = packet.name
    started_at: float | None                              # time of first event
```
- Universes are keyed by `port_address` only (last `source_ip` wins; known limitation).
- `last_packet` is ALWAYS replaced by the newest packet (also after a gap or reorder);
  the next `sequence_gap` call uses `last_packet.sequence` as `prev`.
- `ArtNetPacket` (non-DMX) only updates `total_packets` and `opcode_counts`, no universe row.
- `total_packets` counts every valid packet (DMX and non-DMX); invalid ones only go to `invalid_packets`.
- `universe_pps` for an unknown port_address returns 0.0; `is_stale` for an unknown one returns True.
- `universe_pps` must also drop old timestamps (it can be called later than the last packet).
- pps = number of arrivals in `(now - pps_window, now]` divided by `pps_window`.
  Old timestamps are dropped from the left of the deque.
- `sequence_gap` result > 0 adds to `lost_total`; -1 increments `reordered_total`.
- Stale = no packet for this universe for more than `stale_after` seconds.

### 4.3 artnet/render.py (pure: returns strings, no printing)

```python
def display_rgb(r: int, g: int, b: int, w: int) -> tuple[int, int, int]
    # white is added to each color: min(255, c + w)
def color_swatch(r: int, g: int, b: int, w: int) -> str
    # two spaces on a 24-bit background: f"\x1b[48;2;{R};{G};{B}m  \x1b[0m" (R,G,B from display_rgb)
def format_chip(chip: tuple[int, int, int, int] | None) -> str
    # "<swatch> 255 128   0  10 | FF 80 00 0A"  (dec width 3 right-aligned, hex 2 upper)
    # None -> "-"
def strip_ansi(text: str) -> str
def render_table(stats: Stats, now: float, bind: str, max_rows: int) -> str
```
Module-level constants and private helpers (exact values):
```python
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")        # used by strip_ansi
OPCODE_ORDER = ("ArtDmx", "ArtNzs", "ArtPoll", "ArtPollReply", "ArtSync", "Unknown")
CHIP_WIDTH = 32                                         # visible width of one formatted chip
ROW_FMT = ("{univ:<9} {addr:>5}  {source:<15} {pps:>6} {seq:>5} {lost:>5} "
           "{ooo:>5} {length:>5}  {chip1}  {chip2}")
def _pad_visible(text: str, width: int) -> str          # pad with spaces to visible width (ignores ANSI)
def _format_uptime(seconds: float) -> str               # int seconds -> "HH:MM:SS" (hours may exceed 99)
```
`format_chip((255, 128, 0, 10))` returns exactly
`"\x1b[48;2;255;138;10m  \x1b[0m 255 128   0  10 | FF 80 00 0A"` (visible width 32).

`render_table` (lines joined with "\n", no trailing newline):
1. `f"Art-Net sniffer  bind {bind}  uptime {_format_uptime(up)}  total {stats.total_packets}  invalid {stats.invalid_packets}"`
   where `up = now - stats.started_at`, or 0 if `started_at` is None.
2. `" | ".join(f"{name} {count}")` over OPCODE_ORDER, missing names count as 0.
3. Column header: `ROW_FMT.format(univ="UNIV", addr="ADDR", source="SOURCE", pps="PPS", seq="SEQ",
   lost="LOST", ooo="OOO", length="LEN", chip1=_pad_visible("CHIP 1", CHIP_WIDTH), chip2="CHIP 2")`
4. No universes: one line `waiting for Art-Net packets...` and stop.
5. Else one row per universe from `stats.universes()`, at most `max_rows` rows:
   `univ=label, addr=port_address, source=source_ip, pps=f"{pps:.1f}" or "stale",
   seq=last_packet.sequence, lost=lost_total, ooo=reordered_total, length=last_packet.length,
   chip1=_pad_visible(format_chip(get_chip(data, 0)), CHIP_WIDTH), chip2=format_chip(get_chip(data, 1))`.
   Stale rows are wrapped: `"\x1b[2m" + row + "\x1b[0m"`.
6. If there are more universes than `max_rows`: last line `f"... {hidden} more universes"`.

Example (ANSI stripped, swatches show as two spaces):
```
Art-Net sniffer  bind 0.0.0.0:6454  uptime 00:00:01  total 5  invalid 0
ArtDmx 5 | ArtNzs 0 | ArtPoll 0 | ArtPollReply 0 | ArtSync 0 | Unknown 0
UNIV       ADDR  SOURCE             PPS   SEQ  LOST   OOO   LEN  CHIP 1                            CHIP 2
0.0.0         0  192.168.1.10       0.0     7     0     0   416     255 128   0  10 | FF 80 00 0A       1   2   3   4 | 01 02 03 04
0.0.10       10  10.0.0.3           1.0     0     0     0     8       0   0   0   0 | 00 00 00 00       0   0   0   0 | 00 00 00 00
... 3 more universes
```
(5 universes, `max_rows=2`.)

### 4.4 artnet/terminal.py

```python
def enable_vt_mode() -> None       # Windows: ctypes SetConsoleMode with ENABLE_VIRTUAL_TERMINAL_PROCESSING (0x0004); no-op elsewhere or on failure
HIDE_CURSOR = "\x1b[?25l"; SHOW_CURSOR = "\x1b[?25h"
def write_frame(frame: str, stream: TextIO) -> None
    # writes exactly: "\x1b[H" + "".join(line + "\x1b[K\n" for line in frame.split("\n")) + "\x1b[J"
    # as ONE stream.write call, then stream.flush()
```
`enable_vt_mode` on Windows: `kernel32 = ctypes.windll.kernel32`, `h = kernel32.GetStdHandle(-11)`,
read mode with `GetConsoleMode(h, ctypes.byref(mode))` (`mode = ctypes.c_uint32()`),
then `SetConsoleMode(h, mode.value | 0x0004)`. Wrap everything in `try/except Exception: pass`.
Check platform with `sys.platform == "win32"`. Must never raise.

### 4.5 artnet/receiver.py

```python
RECV_BUFSIZE = 2048
SOCKET_TIMEOUT = 0.02
def open_socket(host: str, port: int, reuse: bool = False, rcvbuf: int = 1 << 20) -> socket.socket
def run(sock: socket.socket, stats: Stats, on_frame: Callable[[float], None],
        refresh_hz: float = 10.0, duration: float | None = None,
        clock: Callable[[], float] = time.monotonic) -> None
```
`open_socket`: `socket.socket(AF_INET, SOCK_DGRAM)`; if `reuse`: `SO_REUSEADDR = 1`;
try `SO_RCVBUF = rcvbuf` (ignore `OSError`); `bind((host, port))`; return the socket.
On bind failure close the socket and re-raise the `OSError`.

`run` (single thread):
```
sock.settimeout(SOCKET_TIMEOUT)
start = clock(); next_frame = start
loop:
    now = clock()
    if duration is not None and now - start >= duration: return
    try: raw, (ip, _port) = sock.recvfrom(RECV_BUFSIZE)
    except (TimeoutError, ConnectionResetError): raw = None
    if raw is not None:
        now = clock()
        try: stats.on_packet(parse_packet(raw), ip, now)
        except ArtNetParseError: stats.on_invalid(now)
    now = clock()
    if now >= next_frame: on_frame(now); next_frame = now + 1.0 / refresh_hz
```
`ConnectionResetError` is ignored because Windows can raise it on UDP sockets.
`KeyboardInterrupt` is NOT caught here.

### 4.6 sniffer.py

```python
def parse_args(argv: list[str] | None) -> argparse.Namespace
def default_rows() -> int          # max(1, shutil.get_terminal_size().lines - 5)
def main(argv: list[str] | None = None) -> int
if __name__ == "__main__": sys.exit(main())
```
Arguments: `--host` (default `0.0.0.0`), `--port` (int, 6454), `--refresh` (float, 10.0),
`--rows` (int, default `default_rows()`), `--duration` (float, default None), `--reuse` (flag).

`main`:
1. Parse args. `bind = f"{host}:{port}"`.
2. `open_socket(...)`. On `OSError as exc`: print to **stderr**
   `f"error: cannot bind {bind}: {exc}. The port may be busy: close the other Art-Net app or use --reuse"`
   and return 1.
3. `stats = Stats()`, `enable_vt_mode()`, write `HIDE_CURSOR` to stdout.
4. `on_frame(now)` = `write_frame(render_table(stats, now, bind, rows), sys.stdout)`.
5. `run(...)` inside `try / except KeyboardInterrupt: pass / finally:` close socket,
   write `SHOW_CURSOR` + `"\n"`, then print
   `f"stopped: total {stats.total_packets}, invalid {stats.invalid_packets}, universes {len(stats.universes())}"`.
6. Return 0.

Always use `sys.stdout` / `sys.stderr` at call time (never store them in default arguments
or module globals), so tests can redirect them with `contextlib.redirect_stdout`.

### 4.7 tools/send_test.py

Art-Net sender for testing without TouchDesigner. Imports only `artnet.protocol` + stdlib.
Because it lives in `tools/`, it must put the project root on `sys.path` before importing:
`sys.path.insert(0, str(Path(__file__).resolve().parent.parent))`.

```python
MAX_CHIPS = 128                     # 128 * 4 = 512 channels
def make_frame(pattern: str, chips: int, frame_index: int) -> bytes   # len = chips * 4
def sequence_for(frame_index: int) -> int        # (frame_index % 255) + 1  -> 1..255
def should_drop(frame_index: int, drop_every: int) -> bool
    # drop_every <= 0 -> False; else (frame_index + 1) % drop_every == 0
def parse_args(argv: list[str] | None) -> argparse.Namespace
def main(argv: list[str] | None = None) -> int
```
Patterns (chip i = 0..chips-1, each chip is 4 bytes R, G, B, W):
- `static`: chip i = (255, 0, 0, 0) if i is even else (0, 0, 255, 0). Same for every frame.
- `chase`: chip `frame_index % chips` = (0, 0, 0, 255), all other chips (0, 0, 0, 0).
- `rainbow`: `hue = (i / chips + frame_index / 120) % 1.0`,
  `r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)`, chip = (round(r*255), round(g*255), round(b*255), 0).
`make_frame` raises `ValueError` for an unknown pattern or `chips` not in 1..MAX_CHIPS.

CLI arguments: `--host` (127.0.0.1), `--port` (6454), `--universes` (int, 1), `--start` (int, 0,
first port_address), `--chips` (int, 104), `--fps` (float, 44.0), `--duration` (float, 5.0;
0 = until Ctrl+C), `--pattern` (choices static/chase/rainbow, default rainbow),
`--drop-every` (int, 0), `--no-seq` (flag), `--broadcast` (flag).

`main`:
1. Parse args. If `chips` not in 1..MAX_CHIPS or `universes` < 1 or `start + universes - 1 > 32767`:
   print `error: ...` to stderr, return 2.
2. Create a UDP socket; if `--broadcast`: set `SO_BROADCAST = 1`.
3. Loop over `frame_index = 0, 1, 2, ...` with fixed timing:
   `target = start_time + frame_index / fps`; `time.sleep(max(0.0, target - time.monotonic()))`.
   Stop when `duration > 0` and `time.monotonic() - start_time >= duration`.
4. For each frame: `data = make_frame(...)`; `seq = 0 if no_seq else sequence_for(frame_index)`;
   for each port_address in `start .. start + universes - 1`:
   if not `should_drop(frame_index, drop_every)`: `sock.sendto(build_artdmx(addr, data, seq), (host, port))`.
   (A dropped frame is skipped for all universes but its sequence number is still consumed.)
5. `KeyboardInterrupt` ends the loop quietly. Always close the socket. At the end print one line:
   `f"sent {packets_sent} packets, {frames} frames, {universes} universe(s) to {host}:{port}"`. Return 0.

## 5. Known limitations (accepted for this experiment)

- One table row per Port-Address, regardless of how many sources send it.
- No ArtPollReply is sent (passive listener; TouchDesigner does not need it).
- Rows wider than the terminal are not truncated.
