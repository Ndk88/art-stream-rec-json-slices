# common — Architecture

Read-only for the implementing agent. Changes are made by the user/reviewer only.

## 1. Goal

Shared pure logic used by `recorder` and `zip_worker`: Art-Net packet parsing, the JSON v1
format (`docs/JSON-SPEC.md`) and its validation. No sockets, no files, no printing,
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
DEBUG_KEYS: tuple[str, ...]   # the 10 debug keys in spec 3.4 order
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

## 5. Format version 2: per-universe layout (C03, C04)

Approved by the user on 2026-12-08 for recorder 0.1.2. Section 5 wins over sections 3 and 4
where they differ. Format: `docs/JSON-SPEC.md` (version 2), sections 3.1, 3.3 and 6.

Why: a light installation can have a different number of chips in every universe (the
lighting patch CSV decides). One "chips per universe" number cannot describe that, so the
layout becomes a list of universe slices. The manual 4-number layout still exists: it is
just turned into slices.

### 5.1 format.py (C03)

Constants:
```python
FORMAT_VERSION: str = "2"
MAP_SRC_MANUAL: str = "manual"   # map_src / map_src_sha of a layout without a patch CSV
META_KEYS: tuple[str, ...] = (
    "fl_f", "fr_v", "rec_at", "rec_v", "inst_n", "chips_t", "chips_c",
    "seq_n", "seq_id", "seq_v", "seq_d", "seq_fps", "seq_f", "seq_f_s",
    "map_c_p_c", "map_u_c", "map_src", "map_src_sha", "map_struct", "parts",
)
```
(`map_s_u`, `map_s_c`, `map_c_p_u` are gone; still 20 keys, "parts" is still the last.)
Module docstring: "JSON show format (version 2): ...".

`UniverseSlice` does not change. `Layout` is REPLACED:
```python
@dataclass(frozen=True, slots=True)
class Layout:
    """How chips are packed into Art-Net universes: one slice per universe."""

    slices: tuple[UniverseSlice, ...]
    source: str = MAP_SRC_MANUAL        # -> meta.map_src (patch CSV file name or "manual")
    source_sha: str = MAP_SRC_MANUAL    # -> meta.map_src_sha (sha256 hex or "manual")

    @property
    def chips(self) -> int:             # sum of slice.chip_count
    @property
    def universes(self) -> int:         # len(self.slices)
    @property
    def stride(self) -> int:            # self.chips * CHANNELS_PER_CHIP
    def universe_slices(self) -> list[UniverseSlice]:   # list(self.slices)
```
`start_universe`, `start_channel`, `chips_per_universe` attributes no longer exist.

New function (put it right after `make_layout`):
```python
def layout_from_struct(
    struct: Sequence[tuple[int, int, int]],
    source: str = MAP_SRC_MANUAL,
    source_sha: str = MAP_SRC_MANUAL,
) -> Layout:
    """Build a Layout from (universe, start_channel, chip_count) triples, in order."""
```
- Walk the triples in order with `first = 0`, `previous = -1`. For each
  `(universe, start_channel, count)`, raise `ValueError` (messages exactly as written) when:
  `not 0 <= universe <= MAX_PORT_ADDRESS` -> "universe must be in 0..32767";
  `universe <= previous` -> "universes must go up";
  `not 1 <= start_channel <= 509` -> "start_channel must be in 1..509";
  `not 1 <= count <= max_chips_per_universe(start_channel)` -> "chip count out of range".
  Then append `UniverseSlice(universe, first, count, start_channel - 1)`,
  `first += count`, `previous = universe`.
- Empty struct -> `ValueError("struct must not be empty")` (checked first).
- Return `Layout(tuple(slices), source, source_sha)`.

`make_layout(chips, start_universe, start_channel, chips_per_universe=0)` keeps its
signature, its checks and its error messages (in the same order). After the checks it
computes `universes = -(-chips // chips_per_universe)` (with the resolved chips_per_universe),
keeps the "layout exceeds port-address 32767" check on that number, and returns
`layout_from_struct(struct)` where entry k (k = 0 .. universes-1) is
`(start_universe + k, start_channel, min(chips, (k + 1) * chips_per_universe) - k * chips_per_universe)`.
So `make_layout(300, 0, 1, 0).universe_slices()` is still
`[UniverseSlice(0, 0, 128, 0), UniverseSlice(1, 128, 128, 0), UniverseSlice(2, 256, 44, 0)]`
and its source / source_sha are "manual".

`build_meta`: the three `map_*` lines that used the removed attributes are replaced; the map
part of the returned dict, in this order, is:
```python
"map_c_p_c": str(CHANNELS_PER_CHIP),
"map_u_c": str(layout.universes),
"map_src": layout.source,
"map_src_sha": layout.source_sha,
"map_struct": [
    {"u": str(s.port_address), "c": str(s.dmx_offset + 1),
     "n": str(s.chip_count), "f": str(s.first_chip)}
    for s in layout.slices
],
```
`chips_c` and `seq_f_s` are unchanged (`layout.chips`, `layout.stride`).

### 5.2 validate.py (C04)

```python
INT_KEYS: tuple[str, ...] = (
    "chips_c", "seq_v", "seq_fps", "seq_f", "seq_f_s", "map_c_p_c", "map_u_c",
)
LIST_KEYS: tuple[str, ...] = ("map_struct", "parts")    # the meta keys that are not strings
SHA256_RE: re.Pattern[str] = re.compile(r"^[0-9a-f]{64}$")
```
Import `MAP_SRC_MANUAL` from `common.format`. `math` is no longer needed (remove the import).

Changes to the stages of 4.1:
2. Keys and types: "must be a string" is checked for every META_KEYS key not in LIST_KEYS.
3. `fr_v` != "2" -> `meta: fr_v must be '2'`.
4. Ranges: the two `map_s_u` / `map_s_c` checks are DELETED. After `seq_f_s must equal chips_c * 4`,
   in this order:
   - `map_u_c` < 1 -> `meta: map_u_c must be >= 1`
   - map source (only the first that applies):
     `map_src == ""` -> `meta: map_src must not be empty`;
     `map_src == "manual"` and `map_src_sha != "manual"` -> `meta: map_src_sha must be 'manual' when map_src is 'manual'`;
     `map_src != "manual"` and `map_src_sha` does not fullmatch SHA256_RE ->
     `meta: map_src_sha must be 64 lowercase hex characters`.
5. Derived: the `map_c_p_u` / `map_u_c` check is REPLACED by the struct check (5.3) when
   `chips_c` and `map_u_c` are integers; its errors are appended first. The seq_d check and
   the parts check follow unchanged.

### 5.3 struct check (private `_validate_struct(struct, chips, universes) -> list[str]`)

Put it right before `_validate_parts`. Returns **at most one** error, the first found:
- not a non-empty list -> `meta: 'map_struct' must be a non-empty list`
- for entry i = 0, 1, 2, ... (0-based), with `expected_first = 0`, `previous = -1`:
  - not a dict with exactly the keys u, c, n, f, all str values ->
    `meta: map_struct <i> must have string keys u, c, n, f`
  - `u = _to_int(u)` is None or > 32767 -> `meta: map_struct <i> u must be in 0..32767`
  - `u <= previous` -> `meta: map_struct <i> u must be greater than <previous>`
  - `c` is None or not in 1..509 -> `meta: map_struct <i> c must be in 1..509`
  - `n` is None or not in 1..max_chips_per_universe(c) -> `meta: map_struct <i> n must be in 1..<max>`
  - `f != expected_first` (None counts as different) -> `meta: map_struct <i> f must be <expected_first>`
  - then `expected_first += n`, `previous = u`
- `len(struct) != universes` -> `meta: map_struct has <len> universes, map_u_c is <universes>`
- `expected_first != chips` -> `meta: map_struct covers <expected_first> chips, chips_c is <chips>`

## 6. Optional debug key seq_mode (C05)

Proposed on 2026-12-12 for recorder 0.1.4. Format stays version 2 (`fr_v` "2"): the key is
optional, so shows written by 0.1.2 / 0.1.3 stay valid, and readers (unpacker, UE) must not
require it. Meaning: how `lost_packets` was counted (recorder ARCHITECTURE section 17).

### 6.1 format.py

After `DEBUG_KEYS`:
```python
SEQ_MODE_KEY: str = "seq_mode"
SEQ_MODES: tuple[str, ...] = ("universe", "shared", "mixed", "off")
```
`build_debug(counters, developer_notes, seq_mode: str = "") -> dict[str, str]`: as before,
then, when `seq_mode != ""`, adds `debug["seq_mode"] = seq_mode` as the LAST key. Raises
ValueError(`f"unknown seq_mode '{seq_mode}'"`) when `seq_mode` is not "" and not in
SEQ_MODES (checked first).

### 6.2 validate.py

In `_check_keys`, after the DEBUG_KEYS loop: if `"seq_mode"` is in debug and its value is
not one of SEQ_MODES (any non-string too) -> `debug: seq_mode must be one of universe, shared, mixed, off`
(text built as `f"debug: {SEQ_MODE_KEY} must be one of {', '.join(SEQ_MODES)}"`).
A missing `seq_mode` is fine.
