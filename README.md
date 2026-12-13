# Art-Stream Recorder 0.1.4

Records light shows sent over **Art-Net** (TouchDesigner, Madrix and other DMX software)
into a compact **JSON** format for playback in **Unreal Engine** light installations.

A designer plays an animation in TouchDesigner, the recorder captures it frame by frame,
and the result is one `.zip` file. On the UE server a small unpacker puts every zip into
its own show folder, and UE reads the plain JSON files from there.

```
TouchDesigner / Madrix ──Art-Net (UDP 6454)──► Recorder ──► Show_Name_v1.zip
                                                                 │ copy / upload
                                                                 ▼
                                        UE server: incoming/ ──► Unpacker ──► shows/Show_Name_v1/
                                                                                   ├─ meta.json
                                                                                   ├─ seq_slice_0000.json
                                                                                   └─ ...
                                                                                   ▲
                                                                     Unreal Engine reads the folder
```

- Pure Python, **standard library only**: nothing to install except Python itself.
- Chips with 4 channels: **R, G, B, W**, values 0..255.
- Up to **60 fps**, any number of universes.
- The universe layout comes from the lighting engineer's **patch CSV** (any number of chips
  per universe), or from four fields filled in by hand.
- The same patch CSV can be exported as an **MVR** file: drag it into Unreal Engine and the
  DMX Library gets every chip patched (address and position), no manual patching.
- Windows 11 is the main platform; the code also runs on Linux and macOS.

---

## Contents

- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Recorder](#recorder)
- [Output format (JSON v2)](#output-format-json-v2)
- [Unpacker](#unpacker)
- [Test sender](#test-sender)
- [Repository layout](#repository-layout)
- [Development](#development)

---

## Requirements

- **Python 3.12 or newer** (developed on 3.13) with tkinter (included in the standard Windows installer from python.org).
- A network where the recorder computer can receive UDP port **6454** (the Art-Net port).
  On the first start Windows asks whether Python may use the network: allow it for
  private networks.

## Quick start

All commands run from the repository root.

```
python modules\recorder\run_recorder.py
```

1. Link the patch CSV (**Browse...** in *Input Mapping*) or fill in the mapping by hand, then the show name and the output folder.
2. Press **Start server**: the table shows every universe that arrives.
3. Start the animation in TouchDesigner (60 fps, Art-Net, Rate 60 in DMX Out).
4. Press **Start record**. The recording stops by itself after *Sequence Duration*, or press
   **Stop record** when *Sequence Duration* is 0.
5. The log shows `saved: ...\<Show_Name>_v1.zip` and a `compression: ...` line.
6. Optional, with a patch CSV: **Export MVR (1.5)** in the *MVR* block writes `<csv name>.mvr`
   next to the CSV for the UE DMX Library.

Unpack on the UE server:

```
python modules\zip_worker\run_unpacker.py --root D:\ArtStream\server
```

and copy the zip into `D:\ArtStream\server\incoming\`. The show appears in
`D:\ArtStream\server\shows\<Show_Name>_v1\`.

---

## Recorder

![Recorder window: 14 universes, a recording just saved](docs/images/recorder.png)

The window has the form on the left and the live status on the right. Every input has a
grey tip on its right; a wrong value turns the tip red and locks **Start server** until it
is fixed. **Start record** sits at the bottom of the *Sequence (Show)* block, **Start server**
at the bottom of the *Network* block. Text fields accept Latin letters only, number fields accept digits only.
The last values are kept in `modules/recorder/settings.json`.

### Form

**Sequence (Show)**

| Field | Meaning |
|---|---|
| Installation Name | name of the installation; part of the file name (up to 40 characters) |
| Sequence Name | name of the animation; part of the file name (up to 40 characters) |
| Sequence Version | 1..9999; part of the file name |
| Sequence Duration | seconds of the entire animation; **0 = manual stop** |
| Sequence Slice Length | seconds of animation per slice file |
| Sequence Fps | 30, 60 or a custom value 1..60 |
| Developer Notes | optional free text, stored in `meta.json` |

**Input Mapping**

| Field | Meaning |
|---|---|
| Patch CSV | the lighting patch of the installation (**Browse...** / **Unlink**); see [Patch CSV](#patch-csv) |
| Chips Tag | tag of the chip actors in UE |
| Chips Count | total chips of the installation |
| Start Universe | first universe of the installation; the tip shows it as `0.0.1 (U1)` |
| Start Channel | first DMX channel of the first chip, the same in every universe (1..509) |
| Chips Per Universe | **0 = auto**: as many as fit (128 with Start Channel 1) |

With a patch CSV linked, the last four fields are grey and show the values from the CSV
(*Chips Per Universe* says "from CSV", because it can differ from universe to universe).
Without a CSV they work by hand ("manual" mapping); **Unlink** brings the manual values back.

**MVR**: *Path* shows where **Export MVR (1.5)** writes the file (always next to the patch
CSV), the tip under it says whether the export is ready; see [MVR export](#mvr-export-unreal-engine-dmx-library).

**Network**

| Field | Meaning |
|---|---|
| Listen IP | `0.0.0.0` listens on all network cards; `127.0.0.1` for a sender on the same PC |
| UDP Port | 6454 for Art-Net |
| Wait for complete source frames | a frame is taken only when every expected universe has arrived |
| Start on first DMX change | on by default: idle packets are not recorded, the recording starts with the first frame that differs from the data at *Start record* (see below) |

**Post-processing**: *Skip first frames* drops N frames at the start.
*Loop blend* is shown but not available yet.

**Output**: *Folder* is where the zip is written; it is created if it does not exist.
*Output file name* shows the final name, for example `Milano_2026_Installation_Random_Snakes_v1.zip`.
Recording the same name again **replaces** the old file; a new version number gives a new file.
*Compression Method* chooses how the zip is packed:

| Method | Notes |
|---|---|
| LZMA | **default**; by far the smallest on real recordings and fast; Windows Explorer may not open it, 7-Zip and the unpacker do |
| deflate9 | opens everywhere, including Windows Explorer |
| bzip2 | smaller than deflate9, slowest to pack |

After saving, the log shows one line to compare the methods, for example
`compression: LZMA, 40.24 MB -> 0.21 MB (195.3x), 7.8 s` (unpacked size, zip size, ratio,
time of the whole save including the self-check). The unpacker accepts all three methods.

The line under the form shows the layout: chips per universe, universes, values per frame,
frames and the number of slices.

### Universes

Art-Net addresses a universe as **Net.SubNet.Universe** (`N.S.U`). The recorder shows both
forms: `0.0.1 (U1)` means N.S.U `0.0.1`, plain number 1. After `0.0.15 (U15)` comes
`0.1.0 (U16)`. Designers can think in plain numbers, the `N.S.U` part matches what DMX
software shows.

With a patch CSV every universe holds exactly the chips the CSV gives it. In manual mode the
chips are laid out from *Start Universe* upwards: 4 channels per chip, *Chips Per Universe*
chips in every universe, the last universe holds the rest.

### Patch CSV

![Recorder with a linked patch CSV: 20 universes with 55-118 chips each, server listening](docs/images/recorder-patch-csv.png)

The patch CSV of the lighting engineer is the master file of an installation: UE is built
from it, and the recorder takes the universe layout from it. Rules (agreed with the lighting
engineer):

```
CHIP_ID,X,Y,Z,U,C,anything else...
1,102,64,0,1,1,RGBW
2,102,64,0,1,5,RGBW
...
```

- The first six columns are exactly **`CHIP_ID, X, Y, Z, U, C`** in this order. More columns
  may follow; they are ignored (the log lists them in orange).
- `CHIP_ID`: chip number 1, 2, 3, ... in row order. Chip 1 is the first R, G, B, W of a frame.
- `U`: universe, the plain number (`1` = `0.0.1 (U1)`).
- `C`: start channel of the chip in its universe. 4 channels per chip, so inside a universe
  C grows by 4 (1, 5, 9, ...). A new universe may start at any channel.
- `X, Y, Z`: position of the chip (millimetres, as from Rhino/Grasshopper), used only by the
  [MVR export](#mvr-export-unreal-engine-dmx-library). Numbers, a decimal comma is fine. A wrong value
  never blocks recording: it is logged in orange and only the MVR export is blocked.
- Only `.csv`, UTF-8, separated by `,` or `;` (Excel with Russian settings saves `;`).
- Universes that are skipped (for example U71 in a U1..U243 installation) are allowed;
  the log shows them in orange.

After loading, the tip shows a summary, for example
`1618 chips, 20 universes (U1-U20), 55-118 chips/universe`, and the log lists every universe
(`patch: U1: 101 chips, C1-C404`), which helps to compare with the patch in UE. A broken file
shows the first problem in red with its row number as in Excel, for example
`Row 82: CHIP_ID 1, expected 81 (+7 more, see log)`; the log lists up to 50 problems and
**Start server** stays grey. The CSV is read again when **Start server** is pressed; if the
file changed, the log says `patch CSV changed on disk, reloaded`.

### MVR export (Unreal Engine DMX Library)

![MVR block: the path of the .mvr next to the patch CSV, Export MVR (1.5), Ready tip](docs/images/recorder-mvr.png)

Instead of patching every chip in the UE DMX Library by hand, the recorder writes the linked
patch CSV as an **MVR** file (My Virtual Rig, DIN SPEC 15801). It contains one fixture type
`rgbw_chip` (mode `Mode`, 4 channels Red, Green, Blue, White) and one fixture per chip.

- **Export MVR (1.5)** is active when a patch CSV is linked, has no errors and every
  X, Y, Z is a number (and U is 1 or more). The tip under it says `Ready: 1618 chips,
  20 universes`, or why the export is blocked (the log lists the rows).
- The file is always written **next to the patch CSV**, with the same name:
  `.../csv_tests/crystal.csv` -> `.../csv_tests/crystal.mvr`. An existing file is replaced;
  the log says `saved: crystal.mvr (MVR 1.5, replaced): 1618 chips, 20 universes`.
- The same CSV always gives the same file, byte for byte.
- MVR version **1.5**: Unreal Engine 5.6 reads MVR up to 1.5.

In Unreal Engine (tested with 5.6):

1. Drag the `.mvr` into the Content Browser: a new **DMX Library** is created with the
   fixture type `rgbw_chip` (attributes Red, Green, Blue, White) and one Fixture Patch per
   chip, named `chip 1`, `chip 2`, ... with FID = CHIP_ID.
2. Every patch sits at the CSV address: `U.C`, for example chip 1 = `1.1`, chip 2 = `1.5`,
   the first chip of U2 = `2.1`. Universes with different chip counts are fine.
3. Every patch keeps its position in **MVR > Default Transform**, readable in Blueprint
   (*Get Default Transform* of a DMX Fixture Patch). UE converts the MVR millimetres to
   centimetres and flips Y: CSV `4532 / 11284 / 4385` becomes `453.2 / -1128.4 / 438.5`.
4. 15080 chips (241 universes) import in about 26 seconds.

### Buttons and states

| Button color | Meaning |
|---|---|
| green | can be started |
| red | running, press to stop |
| grey | not available now |

The recorder goes through these states, each change is written to the log as `state: ...`:

| State | Progress bar |
|---|---|
| server stopped | empty |
| server listening | empty, "Ready to record" |
| record armed | amber block moving: waiting for Art-Net |
| recording | green fill with seconds and percent; with Duration 0 a green moving block |
| saving | blue moving block |
| saved | full light-green bar with the file name (light red if the recording failed) |

The recording starts on its own once the source is stable (5 complete frames), and the
recorder takes frames on its own clock at the chosen fps.

With *Start on first DMX change* on, *Start record* remembers the frame that is arriving
right now (the idle frame: TouchDesigner with DMX Out active but the animation stopped)
and waits. The log says `idle frame: black`, or in orange
`warning: idle frame is not black (N channels lit)`. The first frame that differs is
recorded frame 1 (log: `recording started`); *Skip first frames* and *Duration* count from
there. After that every frame is recorded, static parts of the animation too. If the
animation is already playing, the recording starts at once. If TouchDesigner holds a lit
first frame while stopped, the opening frames equal to it are skipped: send black while
stopped, or turn the option off (it is also needed to record a picture that never changes). If the source sends slower than
the recording fps, the same frame is written again (as a cheap "hold").

### Status panel

- **Status line**: state, recorded frames and seconds, missing frames, lost packets, packets
  received, invalid packets. Lost packets are counted by the Art-Net sequence counter the
  sender really uses: `lost 2` (one counter per universe, Madrix, `send_test`),
  `lost 0 (shared seq)` (one counter for all universes, TouchDesigner), `lost n/a (seq off)`
  (the sender sends sequence 0, loss cannot be counted).
- **Ignored universes** (orange): universes that arrive but are not part of the layout.
  Usually the start universe in the recorder and in TouchDesigner do not match. Fix it
  before recording.
- **Table**, one row per expected universe: packets, packets per second (should be about
  60), lost packets (`-` when the counter is shared or off: a lost packet cannot be tied to a
  universe), time since the last packet, DMX length. Stopping the server clears it.
- **Log** with time stamps: errors in red, warnings in orange, saved files in green.

---

## Output format (JSON v2)

Full specification: [docs/JSON-SPEC.md](docs/JSON-SPEC.md).

```
Show_Name_v1.zip
  meta.json               show description, parts list, debug counters
  seq_slice_0000.json     frames 1 .. N
  seq_slice_0001.json     frames N+1 .. ...
  ...
```

- `meta.json` holds `{"meta": {...}, "debug": {...}}`. All values are strings, for
  example `seq_fps` = `"60"`, `seq_f` (frames) = `"3288"`, `map_u_c` (universes) = `"14"`.
  `meta.parts` lists every slice file with its first frame and frame count.
- `meta.map_struct` describes the universes, one entry per universe:
  `{"u": "2", "c": "1", "n": "82", "f": "101"}` = universe 2 (`0.0.2`), first chip at channel 1,
  82 chips, its first chip is chip 101 of the frame (counted from 0), so its values start at
  `d[101 * 4]`. `meta.map_src` is the patch CSV file name and `meta.map_src_sha` its SHA-256,
  or both are `"manual"` for a recording without a CSV.
- Format version 2 (`fr_v` = `"2"`) since recorder 0.1.2. Version 1 had one
  "chips per universe" number instead of `map_struct`.
- A slice file is `{"seq": [frame, frame, ...]}`. A frame is either `{"d": [R, G, B, W, R, G, B, W, ...]}`
  with `chips × 4` integers 0..255, or `{}` = same as the previous frame.
- The first frame of every slice is always full, so each slice can be loaded on its own.
- Frame number = position in the sequence (from 1); time = (frame − 1) / fps.
- In UE: `value / 255` gives the 0..1 color.

The `debug` block tells how clean a recording is. For a good recording from TouchDesigner
`missing_frames`, `partial_source_frames` and `lost_packets` are `"0"` and
`recorded_frames_raw` is about `seq_f`. Since 0.1.4 the optional `seq_mode` key says how
`lost_packets` was counted: `universe`, `shared` (TouchDesigner), `mixed` or `off`
(sequence 0, `lost_packets` is then `"0"` without meaning). Shows without it stay valid.

---

## Unpacker

A console program for the UE server. It watches `incoming/`, checks every zip and
publishes it as a show folder that UE can read.

```
python modules\zip_worker\run_unpacker.py --root <folder> [--poll 1.0] [--once]
```

| Option | Meaning |
|---|---|
| `--root` | working folder; the subfolders are created on the first start |
| `--poll` | seconds between scans (default 1.0) |
| `--once` | process what is there and exit |
| `--max-zip-mb`, `--max-files`, `--max-total-mb` | safety limits (200 MB, 1000 files, 4096 MB unpacked) |

Folders under `--root`:

| Folder | Content |
|---|---|
| `incoming/` | put zips here (copy, upload, network share) |
| `work/` | temporary unpacking; cleaned on start |
| `shows/<name>/` | **published shows**: `meta.json` + all `seq_slice_NNNN.json`; UE reads these |
| `processed/` | zips that were published |
| `rejected/` | zips that failed the check |
| `status/<name>.json` | `{"name", "state", "error", "updated"}`; state is `processing`, `published` or `rejected` |
| `unpacker.log` | one line per event |

How it works:
- A zip is taken only when its size has stopped changing, so a half-copied file is never read.
- Every zip is checked fully (format, frame sizes, value ranges) before anything is published.
- A show with the same name is **replaced as a whole**; `meta.json` is written last, so UE
  never sees a half-written show.
- Zips packed with deflate, bzip2, LZMA (or stored) are accepted.
- Only format version 2 is accepted (recorder 0.1.2 and newer); an older zip goes to
  `rejected/` with `meta: fr_v must be '2'`.
- Only one unpacker can run on a root folder at a time.
- Stop it with Ctrl+C.

On the server it is meant to be started from the same `.bat` that starts the UE application.

---

## Test sender

To try the recorder without TouchDesigner:

```
python modules\artnet_sniffer\tools\send_test.py --universes 3 --chips 128 --fps 60 --duration 15
```

Useful options: `--start 16` (first universe), `--pattern rainbow`, `--drop-every 30`
(simulates lost packets), `--port`. See `--help`.

The repository also contains the Art-Net sniffer (`modules/artnet_sniffer/sniffer.py`),
a console table of incoming universes. It is the first project of this repository and is kept
as it was.

---

## Repository layout

```
docs/JSON-SPEC.md          the file format (source of truth)
modules/
  common/                     Art-Net parsing, JSON writing and validation (shared)
  recorder/                   the recorder: core/ (logic), ui/ (tkinter), run_recorder.py
  zip_worker/                 the unpacker: unpacker/, run_unpacker.py, working_zips_area/
  artnet_sniffer/             Art-Net sniffer and the test sender (tools/send_test.py)
```

Each module has `docs/ARCHITECTURE.md` (design), `docs/progress.md` (history) and
`docs/tasks/` (the tasks it was built from), plus `tests/`.

## Development

Run the tests from the repository root:

```
python -m unittest discover -s modules/common/tests -t modules
python -m unittest discover -s modules/recorder/tests -t modules
python -m unittest discover -s modules/zip_worker/tests -t modules
```

The project is built in two roles: architecture, task writing and review in Claude chats;
the code itself by a local model (Qwen3.8-27B in Cline), one task file at a time. The rules for
the local model are in `.clinerules/`. A task is started in Cline with:

```
Execute task modules/<module>/docs/tasks/<ID>.md
```

## Versions

**0.1.4** (2026-12-13)
- Lost packets are no longer a false alarm with TouchDesigner: the recorder detects whether
  the sender uses one Art-Net sequence counter per universe or one shared counter, counts
  loss by that counter, shows `-` in the table and `(shared seq)` / `n/a (seq off)` in the
  status line; meta.json gets the optional `debug.seq_mode` (format stays version 2).
- *Start on first DMX change* (on by default): idle packets before the animation starts are
  not recorded; log lines `idle frame: ...` and `recording started`.

**0.1.3** (2026-12-09)
- *Export MVR (1.5)*: the patch CSV becomes an MVR file for the UE DMX Library (one patch
  per chip, address and position), always written next to the CSV; new *MVR* block.
- X, Y, Z of the patch CSV are checked when it is loaded; wrong values block only the MVR
  export, never recording (orange log lines).

**0.1.2** (2026-12-08)
- *Patch CSV*: the universe layout is read from the lighting patch (`CHIP_ID, X, Y, Z, U, C`),
  checked row by row, any number of chips per universe, skipped universes allowed.
- Output format version 2: `meta.map_struct` (one entry per universe), `map_src`,
  `map_src_sha`; the unpacker accepts only version 2.
- LZMA is the default compression method.
- Log warnings in orange.

**0.1.1** (2026-12-07)
- Form regrouped: *Sequence (Show)* block with renamed fields, Chips Tag and Chips Count moved
  to *Input Mapping*, the buttons moved into their blocks, *Output folder* renamed *Output*.
- Compression choice: deflate9 (default), bzip2, LZMA, with a `compression: ...` log line.
- The unpacker accepts bzip2 and LZMA zips.
- First real comparison (TouchDesigner, 14 universes, 60 fps, 30 s): deflate9 38.81 MB -> 12.31 MB
  (3.2x), bzip2 40.42 MB -> 4.82 MB (8.4x), LZMA 40.24 MB -> 0.21 MB (195.3x).

**0.1.0** (2026-12-02): first working version, tested with real recordings from TouchDesigner
(14 universes, 60 fps, no lost frames).

Planned next: playback in Unreal Engine (parsing the show folders), loop blend.
