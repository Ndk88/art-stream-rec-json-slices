# common — Architecture

Read-only for the implementing agent. Changes are made by the user/reviewer only.

## 1. Goal

Shared pure logic used by `recorder` and `zip_worker`: Art-Net packet parsing, the JSON v1
format (`docs/JSON-V1-SPEC.md`) and its validation. No sockets, no files, no printing,
no tkinter, no `time` calls. Standard library only.

## 2. File layout

```
modules/common/
  __init__.py            empty
  protocol.py            Art-Net parse/build. DONE (copied unchanged from artnet_sniffer)
  format.py              C01: constants, layout, meta/debug builders, part encoding, names
  validate.py            C02: meta / part / zip-listing validation
  tests/
    __init__.py          empty
    test_protocol.py     DONE
    test_format.py       C01
    test_validate.py     C02
  docs/
    ARCHITECTURE.md      this file
    progress.md
    tasks/
```

Dependency direction: `protocol` <- `format` <- `validate`.
Imports always start from the import root: `from common.protocol import CHANNELS_PER_CHIP`.

`protocol.py` API (already implemented, do not change): `CHANNELS_PER_CHIP = 4`,
`MAX_DMX_LENGTH = 512`, `parse_packet`, `build_artdmx`, `ArtDmxPacket`, `ArtNetPacket`,
`ArtNetParseError`, opcode constants. Same as `modules/artnet_sniffer/docs/ARCHITECTURE.md` 4.1.

## 3. format.py

### 3.1 Constants (exact values)

```python
FORMAT_NAME: str = "json"
FORMAT_VERSION: str = "1"
MAX_FPS: int = 60
MAX_PORT_ADDRESS: int = 32767
META_FILE: str = "meta.json"
PART_NAME_RE: re.Pattern[str] = re.compile(r"^seq_slice_\d{4}\.json$")
ZIP_SUFFIX: str = ".zip"
PARTIAL_SUFFIX: str = ".part"
MAX_NAME_LENGTH: int = 40
MAX_SHOW_NAME_LENGTH: int = 100
META_KEYS: tuple[str, ...]    # the 20 meta keys in spec 3.1 order, last one is "parts"
DEBUG_KEYS: tuple[str, ...]   # the 10 debug keys in spec 3.3 order
```

### 3.2 Dataclasses (all `@dataclass(frozen=True, slots=True)`)

```python
class UniverseSlice:
    port_address: int     # Art-Net port-address of this universe
    first_chip: int       # global index of the first chip in this universe
    chip_count: int
    dmx_offset: int       # 0-based byte offset of the first chip in the DMX data = start_channel - 1
    byte_count: int       # @property: chip_count * 4

class Layout:
    chips: int
    start_universe: int       # port-address, 0-based
    start_channel: int        # 1-based
    chips_per_universe: int   # always resolved (never 0)
    universes: int            # @property: ceil(chips / chips_per_universe)
    stride: int               # @property: chips * 4
    def universe_slices(self) -> list[UniverseSlice]   # one per universe, ascending port-address

class PartInfo:
    file: str        # "seq_slice_0000.json"
    first_f: int     # 1-based first frame
    frames: int

class ShowInfo:
    installation_name: str   # -> meta.inst_n
    chips_tag: str           # -> meta.chips_t
    sequence_name: str       # -> meta.seq_n
    sequence_version: int    # -> meta.seq_v
```

### 3.3 Functions

```python
def max_chips_per_universe(start_channel: int) -> int
    # (512 - (start_channel - 1)) // 4.  1 -> 128, 2 -> 127, 9 -> 126, 509 -> 1

def make_layout(chips: int, start_universe: int, start_channel: int,
                chips_per_universe: int = 0) -> Layout
    # chips_per_universe == 0 -> auto = max_chips_per_universe(start_channel).
    # Raises ValueError (any message) when:
    #   chips < 1; start_channel not in 1..509; start_universe not in 0..32767;
    #   chips_per_universe not 0 and not in 1..max_chips_per_universe(start_channel);
    #   start_universe + universes - 1 > 32767.

def part_file_name(index: int) -> str
    # 0-based: 0 -> "seq_slice_0000.json", 9999 -> "seq_slice_9999.json". ValueError if not in 0..9999.

def plan_parts(total_frames: int, frames_per_part: int) -> list[PartInfo]
    # Consecutive parts of frames_per_part frames, last one may be shorter.
    # ValueError if total_frames < 1 or frames_per_part < 1.

def build_meta(info: ShowInfo, layout: Layout, fps: int, parts: Sequence[PartInfo],
               seq_id: str, recorded_at: str, recorder_version: str) -> dict[str, object]
    # Returns dict with keys exactly META_KEYS in that order, values per spec 3.1.
    # seq_f = sum(p.frames for p in parts); seq_d = f"{seq_f / fps:.3f}";
    # parts -> [{"file": ..., "first_f": str(...), "frames": str(...)}, ...].
    # ValueError if fps not in 1..60 or parts is empty.

def build_debug(counters: Mapping[str, int], developer_notes: str) -> dict[str, str]
    # Keys exactly DEBUG_KEYS in order. developer_notes -> "developer_notes" value as is.
    # Every other key -> str(int(counters.get(key, 0))).
    # ValueError if counters has a key not in DEBUG_KEYS, or the key "developer_notes".

def encode_part(frames: Sequence[bytes], stride: int) -> dict[str, list[dict[str, list[int]]]]
    # {"seq": [...]}: element = {} if frame == previous frame (byte-identical), else {"d": list(frame)}.
    # The first element is always {"d": ...}.
    # ValueError if frames is empty or any frame length != stride.

def decode_part(part: Mapping[str, object]) -> list[bytes]
    # Inverse of encode_part: {} repeats the previous frame. No validation (use validate.py).

def dumps_compact(obj: object) -> bytes
    # json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def sanitize_name(text: str, max_length: int = MAX_NAME_LENGTH) -> str
    # Exactly the 6 steps of spec section 2 ("Sanitizing" row).

def zip_base_name(installation_name: str, sequence_name: str, sequence_version: int) -> str
    # f"{sanitize_name(installation_name)}_{sanitize_name(sequence_name)}_v{sequence_version}"
```

## 4. validate.py

All functions return `list[str]` of error messages; empty list = valid. They never raise on
bad input data. Messages are part of the API (tests compare them exactly).

```python
MAX_ERRORS: int = 20
INT_KEYS: tuple[str, ...] = ("chips_c", "seq_v", "seq_fps", "seq_f", "seq_f_s",
                             "map_s_u", "map_s_c", "map_c_p_c", "map_c_p_u", "map_u_c")
```

Private helper `_to_int(text: str) -> int | None`: returns the int for a canonical decimal
string (`"0"`, or ASCII digits not starting with `0`), else None. `"060"`, `"+1"`, `" 1"`,
`"1.0"`, `""` -> None.

### 4.1 validate_meta(doc: object) -> list[str]

`doc` is the parsed `meta.json` (`{"meta": {...}, "debug": {...}}`). Stages run in order;
**if a stage produces errors, return them and skip the later stages.**

1. Shape: `doc` is a dict whose `"meta"` and `"debug"` values are dicts, else return exactly
   `["meta.json: must be an object with 'meta' and 'debug' objects"]`.
2. Keys and types, in META_KEYS order then DEBUG_KEYS order:
   - missing -> `meta: missing key '<k>'` / `debug: missing key '<k>'`
   - present but not `str` (all keys except `"parts"`) -> `meta: '<k>' must be a string` /
     `debug: '<k>' must be a string`
3. Fixed values: `fl_f` != "json" -> `meta: fl_f must be 'json'`;
   `fr_v` != "1" -> `meta: fr_v must be '1'`.
   Integers: every INT_KEYS key (in that order) with `_to_int(...) is None` ->
   `meta: '<k>' is not an integer`.
4. Ranges, in this order (`meta: ` prefix):
   `chips_c must be >= 1`, `seq_v must be >= 1`, `seq_fps must be in 1..60`, `seq_f must be >= 1`,
   `map_c_p_c must be 4`, `seq_f_s must equal chips_c * 4`, `map_s_u must be in 0..32767`,
   `map_s_c must be in 1..509`.
5. Derived (collect all of these):
   - `map_c_p_u` not in `1..max_chips_per_universe(map_s_c)` -> `meta: map_c_p_u must be in 1..<max>`;
     otherwise if `map_u_c != ceil(chips_c / map_c_p_u)` -> `meta: map_u_c must equal ceil(chips_c / map_c_p_u)`
   - `seq_d != f"{seq_f / seq_fps:.3f}"` -> `meta: seq_d must equal seq_f / seq_fps with 3 decimals`
   - parts check (4.2), its errors appended.

### 4.2 parts check (private `_validate_parts(parts, total_frames) -> list[str]`)

Returns **at most one** error, the first found:
- not a non-empty list -> `meta: 'parts' must be a non-empty list`
- for part i = 0, 1, 2, ... (0-based, the same number as in its file name):
  - not a dict with exactly the keys file, first_f, frames, all str values ->
    `meta: part <i> must have string keys file, first_f, frames`
  - `file != f"seq_slice_{i:04d}.json"` -> `meta: part <i> file must be '<expected>'`
    (do not call `part_file_name` here: it raises above 9999, validation must never raise)
  - `_to_int(first_f)` != expected first (1 for part 0, then previous first + previous frames) ->
    `meta: part <i> first_f must be <expected>`
  - `_to_int(frames)` is None or < 1 -> `meta: part <i> frames must be >= 1`
- sum of frames != total_frames -> `meta: parts cover <sum> frames, seq_f is <total_frames>`

### 4.3 validate_part(doc: object, name: str, stride: int, frames: int) -> list[str]

`name` is the file name used as message prefix.
1. `doc` is not a dict with exactly one key `"seq"` holding a list ->
   return `["<name>: must be an object with only a 'seq' list"]`.
2. `len(seq) != frames` -> return `["<name>: has <len> frames, expected <frames>"]`.
3. For each element i (1-based) the first matching error:
   - `{}` is valid, except for i == 1 -> `first frame must be full`
   - not a dict with exactly one key `"d"` holding a list ->
     `must be {} or an object with only a 'd' list`
   - `len(d) != stride` -> `d has <len> values, expected <stride>`
   - `bytes(d)` raises TypeError or ValueError -> `values must be integers 0..255`
   Message: `<name>: frame <i>: <error>`.
   After MAX_ERRORS frame errors, append `<name>: too many errors, stopped` and stop.

Use `bytes(d)` for the value check: it runs in C and is ~100x faster than a Python loop
(a 12-universe part has 22 million values).

### 4.4 validate_zip_listing(entries, max_files, max_total_bytes) -> list[str]

`entries: Sequence[tuple[str, int]]` = (name, uncompressed size) of every zip entry.
1. `len(entries) > max_files` -> return `["zip: <len> entries, limit is <max_files>"]`.
2. Otherwise collect in this order:
   - duplicate names -> `zip: duplicate entry names` (once)
   - no `meta.json` -> `zip: missing meta.json`
   - every name that is not `meta.json` and does not fullmatch PART_NAME_RE, in entry order ->
     `zip: unexpected entry '<name>'`
   - no name matches PART_NAME_RE -> `zip: no part files`
   - sum of sizes > max_total_bytes -> `zip: uncompressed size <sum> exceeds limit <max>`

This blocks path traversal (`../x`, absolute paths, folders) because only exact names pass.
