# Art-Stream JSON — Recording Format Specification (version 2)

Read-only for the implementing agent. Changes are made by the user/reviewer only.

Current format version: **2** (`fr_v = "2"`, recorder 0.1.2). Version 2 replaced the
single-number universe layout of version 1 (`map_s_u`, `map_s_c`, `map_c_p_u`) with a
per-universe list `map_struct`, so a universe can hold any number of chips (the lighting
patch CSV decides). Version 1 files are no longer accepted by the unpacker.

## 1. Overview

A recording ("show") is a light sequence captured from Art-Net (TouchDesigner, Madrix, ...).
It is stored as plain JSON files packed into one `.zip` for delivery:

```
<base_name>.zip
  meta.json        metadata + debug counters + list of parts
  seq_slice_0000.json    frames 1 .. N1
  seq_slice_0001.json    frames N1+1 .. N2
  ...
```

Key decisions:
- Channel values are **integers 0..255** (raw DMX bytes). UE divides by 255.
- JSON is written **compact**: `separators=(",", ":")`, no indentation, UTF-8, `ensure_ascii=False`.
- Frames carry **no frame number and no timestamp**. Frame number = position in the
  sequence; time = (frame - 1) / fps.
- A frame identical to the previous one is written as `{}` (hold).
- The **first frame of every part is always full** (never `{}`), so each part is self-contained.
- All values in `meta` and `debug` are **strings** (except `meta.parts`, a list of objects).
  Integer strings are canonical decimal: `"0"`, `"60"`; never `"060"`, `"+1"`, `" 1"`, `"1.0"`.
- Highest supported frame rate is **60 fps**.

## 2. Zip container

| Rule | Value |
|---|---|
| Compression | chosen in the recorder: `ZIP_LZMA` (default since recorder 0.1.2), `ZIP_DEFLATED` level 9 or `ZIP_BZIP2` level 9; the unpacker also accepts `ZIP_STORED` |
| Entries | exactly one `meta.json` + one or more `seq_slice_NNNN.json`, no folders |
| Part names | `seq_slice_0000.json`, `seq_slice_0001.json`, ... (4 digits, **0-based**, no gaps) |
| Base name | `<sanitized inst_n>_<sanitized seq_n>_v<seq_v>` (each part cut to 40, whole name at most 87) |
| Show folder | the unpacker names the folder after the zip file name without `.zip`, sanitized with a 100-character limit (so a recorder name is never cut) |
| Sanitizing | 1) every char not in `A-Z a-z 0-9 _ -` becomes `_`; 2) runs of `_` collapse to one; 3) strip `_` and `-` from both ends; 4) cut to 40 chars; 5) strip `_` and `-` from both ends again; 6) empty result -> `show` |
| Atomic write | write `<base_name>.zip.part`, then rename to `<base_name>.zip` when complete |

Example: `inst_n = "Crystal Links Model 1"`, `seq_n = "Random Colored Loop"`, `seq_v = "2"` ->
`Crystal_Links_Model_1_Random_Colored_Loop_v2.zip`.

The same base name means the same show: recording the same installation + sequence + version
again replaces the old show on the server (and the old zip in the recorder's output folder).
A new version number gives a new show next to the old one.

## 3. meta.json

```json
{"meta": {...}, "debug": {...}}
```

### 3.1 meta

Keys are written in this order.

| Key | Meaning | Example | Rule |
|---|---|---|---|
| `fl_f` | file format | `"json"` | fixed |
| `fr_v` | format version | `"2"` | fixed |
| `rec_at` | recording start time | `"2026-11-30T14:32:10+03:00"` | ISO 8601, seconds, local offset |
| `rec_v` | recorder version | `"0.1.0"` | semver |
| `inst_n` | installation name | `"Crystal Links Model 1"` | free text |
| `chips_t` | chips tag | `"crystal_links_model_1_chip"` | free text |
| `chips_c` | chips count | `"104"` | int >= 1 |
| `seq_n` | sequence name | `"Random Colored Loop"` | free text |
| `seq_id` | sequence UUID | `"3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b"` | new uuid4 for every recording |
| `seq_v` | sequence version | `"1"` | int >= 1 |
| `seq_d` | duration, seconds | `"6.000"` | `seq_f / seq_fps`, 3 decimals |
| `seq_fps` | frame rate | `"60"` | int 1..60 |
| `seq_f` | total frames | `"360"` | int >= 1 |
| `seq_f_s` | frame stride (values per frame) | `"416"` | `chips_c * 4` |
| `map_c_p_c` | channels per chip | `"4"` | fixed 4 (R, G, B, W) |
| `map_u_c` | universes count | `"20"` | int >= 1, number of `map_struct` entries |
| `map_src` | where the mapping comes from | `"22-MAP-023-Crystal-Grid.csv"` | patch CSV file name (no folder), or `"manual"` |
| `map_src_sha` | SHA-256 of the patch CSV bytes | `"71208630b78d...61d2c"` | 64 lowercase hex chars, or `"manual"` when `map_src` is `"manual"` |
| `map_struct` | universe layout | see 3.3 | not a string |
| `parts` | list of parts | see 3.2 | not a string |

### 3.2 meta.parts

```json
"parts": [
  {"file": "seq_slice_0000.json", "first_f": "1",    "frames": "3600"},
  {"file": "seq_slice_0001.json", "first_f": "3601", "frames": "1200"}
]
```

- `file` names follow section 2, in order, starting at `seq_slice_0000.json`.
  Part files are numbered from 0; frames (`first_f`) are numbered from 1.
- `first_f` of part 1 is `"1"`; each next `first_f` = previous `first_f` + previous `frames`.
- Sum of `frames` = `seq_f`.
- Every part except the last has the same length: `part_seconds * seq_fps` frames.

### 3.3 meta.map_struct

```json
"map_struct": [
  {"u": "1", "c": "1", "n": "101", "f": "0"},
  {"u": "2", "c": "1", "n": "82",  "f": "101"},
  {"u": "3", "c": "1", "n": "79",  "f": "183"}
]
```

One object per universe, in ascending universe order. All values are strings.

| Key | Meaning | Rule |
|---|---|---|
| `u` | universe = Art-Net port-address (`"1"` is 0.0.1, the "U1" of the patch CSV) | int 0..32767, greater than the previous `u` (gaps allowed) |
| `c` | start channel of the first chip of this universe, 1-based | int 1..509 |
| `n` | chips in this universe | int 1..`(512 - (c - 1)) // 4` |
| `f` | index of the first chip of this universe in the frame, 0-based | 0 for the first entry, then previous `f` + previous `n` |

- Number of entries = `map_u_c`; sum of all `n` = `chips_c`.
- Recorded without a patch CSV (manual mapping in the recorder): `map_src` and `map_src_sha`
  are `"manual"`, and the recorder builds `map_struct` from its four mapping fields
  (see section 6).

### 3.4 debug

All values are strings. Keys are written in this order.

| Key | Meaning |
|---|---|
| `post_skip_frames` | frames dropped at the start ("Skip first frames") |
| `post_loop_blend_frames` | reserved, always `"0"` in v1 |
| `recorded_frames_raw` | complete source frames received while recording |
| `missing_frames` | recorder ticks that found no new complete source frame (written as hold) |
| `late_frames` | reserved, always `"0"` in v1 |
| `partial_source_frames` | recorded frames where at least one universe had stale data |
| `lost_packets` | Art-Net packets lost while recording, counted by the sequence counter the sender really uses (see `seq_mode`); `"0"` when the sender sends sequence 0 |
| `developer_notes` | free text from the UI |
| `short_packets` | reserved, always `"0"` in v1 |
| `first_frame_partial` | `"1"` if the first recorded frame was partial, else `"0"` |
| `seq_mode` | OPTIONAL (recorder 0.1.4+), last key: how `lost_packets` was counted. `"universe"` = one counter per universe (Art-Net spec, Madrix); `"shared"` = one counter over all universes (TouchDesigner); `"mixed"` = several senders in different modes; `"off"` = sequence 0, loss not countable. Readers must not require it. |

Note: with a 30 fps source recorded at 60 fps, `missing_frames` is about half of `seq_f`.
This is expected, not an error.

## 4. Part files (`seq_slice_NNNN.json`)

```json
{"seq":[{"d":[255,0,0,0,0,0,255,0]},{},{},{"d":[0,0,0,255,0,0,0,0]}]}
```

- `seq` is a list with exactly `frames` elements (from meta.parts).
- Each element is either `{"d": [...]}` (full frame) or `{}` (same as previous frame).
- The first element is always `{"d": [...]}`.
- `d` has exactly `seq_f_s` integers, each 0..255.
- Channel order: `[chip0_R, chip0_G, chip0_B, chip0_W, chip1_R, ...]`.
- The encoder writes `{}` only when the frame is byte-identical to the previous frame
  of the same part.

## 5. Formulas

```
frame_stride   = chips_c * 4
duration       = seq_f / seq_fps
time_of_frame  = (f - 1) / seq_fps          (f is 1-based)
value_index    = chip * 4 + channel          (channel 0=R 1=G 2=B 3=W)
float_value    = d[value_index] / 255
```

## 6. Universe layout

- Chips are packed into universes in `map_struct` order. Chips never cross a universe boundary.
- Universe entry k holds chips `f .. f + n - 1` (0-based chip index in the frame).
- Chip i of that entry (`i = 0 .. n - 1`) uses DMX bytes `(c - 1) + i * 4 .. + 3` of that
  universe's Art-Net data (0-based), and frame values `d[(f + i) * 4 .. + 3]`.
- `max_chips_per_universe = (512 - (c - 1)) // 4`  (start channel 1 -> 128).

Example (patch CSV): `map_struct` above -> chip 0..100 in universe 1, chip 101..182 in
universe 2 (chip 101 = `d[404..407]`, DMX bytes 0..3 of universe 2), chip 183.. in universe 3.

Manual mapping in the recorder (no patch CSV): fields start universe `S`, start channel `C`,
chips per universe `P` (0 = auto = `max_chips_per_universe(C)`), chips count `N` ->
`ceil(N / P)` entries, entry k: `u = S + k`, `c = C`, `n = min(N, (k + 1) * P) - k * P`,
`f = k * P`. Example: `N = 300, S = 0, C = 1, P = 0` -> 3 entries:
`{"u":"0","c":"1","n":"128","f":"0"}`, `{"u":"1","c":"1","n":"128","f":"128"}`,
`{"u":"2","c":"1","n":"44","f":"256"}`.

## 7. Delivery and consumers (context, not implemented in `common`)

```
recorder -> <base>.zip -> incoming/ -> unpacker -> shows/<base>/ -> UE scans shows/
```

- The unpacker publishes a folder in `shows/` only after full validation; UE trusts it.
- A show with the same base name replaces the old one completely.
- Details: `modules/zip_worker/docs/ARCHITECTURE.md`, `modules/recorder/docs/ARCHITECTURE.md`.
