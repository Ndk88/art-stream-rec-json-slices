# Art-Stream JSON v1 — Recording Format Specification

Read-only for the implementing agent. Changes are made by the user/reviewer only.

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
| Compression | chosen in the recorder: `ZIP_DEFLATED` level 9 (default), `ZIP_BZIP2` level 9 or `ZIP_LZMA`; the unpacker also accepts `ZIP_STORED` |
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
| `fr_v` | format version | `"1"` | fixed |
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
| `map_s_u` | first universe (Art-Net port-address) | `"0"` | int 0..32767, 0-based |
| `map_s_c` | start channel inside every universe | `"1"` | int 1..509, 1-based |
| `map_c_p_c` | channels per chip | `"4"` | fixed 4 (R, G, B, W) |
| `map_c_p_u` | chips per universe | `"128"` | int 1..max (see 6) |
| `map_u_c` | universes count | `"1"` | `ceil(chips_c / map_c_p_u)` |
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

### 3.3 debug

All values are strings. Keys are written in this order.

| Key | Meaning |
|---|---|
| `post_skip_frames` | frames dropped at the start ("Skip first frames") |
| `post_loop_blend_frames` | reserved, always `"0"` in v1 |
| `recorded_frames_raw` | complete source frames received while recording |
| `missing_frames` | recorder ticks that found no new complete source frame (written as hold) |
| `late_frames` | reserved, always `"0"` in v1 |
| `partial_source_frames` | recorded frames where at least one universe had stale data |
| `lost_packets` | sum of Art-Net sequence gaps over all universes |
| `developer_notes` | free text from the UI |
| `short_packets` | reserved, always `"0"` in v1 |
| `first_frame_partial` | `"1"` if the first recorded frame was partial, else `"0"` |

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

- Chips are packed into universes in order. Chips never cross a universe boundary.
- Every universe uses the same start channel `map_s_c`.
- `max_chips_per_universe = (512 - (map_s_c - 1)) // 4`  (start channel 1 -> 128).
- `map_c_p_u = 0` in the UI means "auto" = `max_chips_per_universe`. The file always stores
  the resolved number (never `"0"`).
- Universe k (0-based) has port-address `map_s_u + k` and holds chips
  `k * map_c_p_u .. min(chips_c, (k + 1) * map_c_p_u) - 1`.
- Chip j inside universe k uses DMX bytes
  `(map_s_c - 1) + (j - k * map_c_p_u) * 4 .. + 3` of that universe's data (0-based).

Example: `chips_c = 300`, `map_s_u = 0`, `map_s_c = 1`, `map_c_p_u = 128` ->
3 universes: port-address 0 (chips 0-127), 1 (chips 128-255), 2 (chips 256-299).

## 7. Delivery and consumers (context, not implemented in `common`)

```
recorder -> <base>.zip -> incoming/ -> unpacker -> shows/<base>/ -> UE scans shows/
```

- The unpacker publishes a folder in `shows/` only after full validation; UE trusts it.
- A show with the same base name replaces the old one completely.
- Details: `modules/zip_worker/docs/ARCHITECTURE.md`, `modules/recorder/docs/ARCHITECTURE.md`.
