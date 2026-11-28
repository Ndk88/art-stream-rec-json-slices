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
`render_table` layout (lines joined with "\n", no trailing newline):
```
Art-Net sniffer  bind 0.0.0.0:6454  uptime 00:01:23  total 12345  invalid 0
ArtDmx 12000 | ArtNzs 0 | ArtPoll 3 | ArtPollReply 0 | ArtSync 0 | Unknown 0
UNIV      ADDR   SOURCE           PPS    SEQ  LOST  OOO   LEN  CHIP 1                           CHIP 2
0.0.0        0   192.168.1.10    44.0    123     0    0   416  <chip>                           <chip>
... 7 more universes
```
- Column widths are fixed; use f-string alignment.
- At most `max_rows` universe rows; if more, last line is `... N more universes`.
- Stale universes: the whole row wrapped in dim style `\x1b[2m ... \x1b[0m`, PPS shows `stale`.
- No universes yet: a single line `waiting for Art-Net packets...` after the header lines.

### 4.4 artnet/terminal.py

```python
def enable_vt_mode() -> None       # Windows: ctypes SetConsoleMode with ENABLE_VIRTUAL_TERMINAL_PROCESSING (0x0004); no-op elsewhere or on failure
HIDE_CURSOR = "\x1b[?25l"; SHOW_CURSOR = "\x1b[?25h"
def write_frame(frame: str, stream: TextIO) -> None
    # writes "\x1b[H" + each line + "\x1b[K" + "\n" ... + "\x1b[J", then flush
```

### 4.5 artnet/receiver.py

```python
def open_socket(host: str, port: int, reuse: bool = False, rcvbuf: int = 1 << 20) -> socket.socket
def run(sock: socket.socket, stats: Stats, on_frame: Callable[[float], None],
        refresh_hz: float = 10.0, duration: float | None = None,
        clock: Callable[[], float] = time.monotonic) -> None
```
Single thread. `sock.settimeout(0.02)`; loop: `recvfrom(2048)` (ignore `TimeoutError`),
parse -> `stats.on_packet` or `stats.on_invalid`; call `on_frame(now)` at most
`refresh_hz` times per second; return when `duration` elapsed. `KeyboardInterrupt`
is NOT caught here.

### 4.6 sniffer.py

Arguments: `--host` (default `0.0.0.0`), `--port` (6454), `--refresh` (10.0),
`--rows` (default: terminal height minus 5, minimum 1), `--duration` (seconds, default none),
`--reuse` (flag). On start: `enable_vt_mode`, hide cursor. On exit (normal, Ctrl+C or error):
show cursor, print one summary line. `OSError` on bind -> clear message
(`port 6454 is busy, close the other Art-Net app or use --reuse`), exit code 1.

### 4.7 tools/send_test.py

```python
def make_frame(pattern: str, chips: int, frame_index: int) -> bytes   # len = chips*4, max 512
```
Patterns: `static` (chip i = (255, 0, 0, 0) if i even else (0, 0, 255, 0)),
`chase` (one chip at a time white (0,0,0,255) moving 1 chip per frame, others 0),
`rainbow` (hue shifts per chip and per frame, W = 0; use `colorsys.hsv_to_rgb`).
CLI: `--host 127.0.0.1 --port 6454 --universes 1 --start 0 --chips 104 --fps 44
--duration 5 --pattern rainbow --drop-every 0 --no-seq --broadcast`.
`--drop-every N` skips sending every Nth packet but still advances sequence (to test loss).
`--duration 0` = run until Ctrl+C.

## 5. Known limitations (accepted for this experiment)

- One table row per Port-Address, regardless of how many sources send it.
- No ArtPollReply is sent (passive listener; TouchDesigner does not need it).
- Rows wider than the terminal are not truncated.
