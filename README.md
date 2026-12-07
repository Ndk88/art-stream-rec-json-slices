# Art-Stream Recorder 0.1.1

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
- Windows 11 is the main platform; the code also runs on Linux and macOS.

---

## Contents

- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Recorder](#recorder)
- [Output format (JSON v1)](#output-format-json-v1)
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

The repository root also has `.bat` launchers that can be started by double click:
`run_recorder.bat`, `run_unpacker.bat` and `run_send_test.bat`. Every parameter of the script
is listed in the comments at the top of its `.bat` and set there as a variable
(an empty value means the script's default).

```
python modules\recorder\run_recorder.py
```

1. Fill in the show name, the chips count and the output folder.
2. Press **Start server**: the table shows every universe that arrives.
3. Start the animation in TouchDesigner (60 fps, Art-Net, Rate 60 in DMX Out).
4. Press **Start record**. The recording stops by itself after *Sequence Duration*, or press
   **Stop record** when *Sequence Duration* is 0.
5. The log shows `saved: ...\<Show_Name>_v1.zip` and a `compression: ...` line.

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
| Chips Tag | tag of the chip actors in UE |
| Chips Count | total chips of the installation |
| Start Universe | first universe of the installation; the tip shows it as `0.0.1 (U1)` |
| Start Channel | first DMX channel of the first chip, the same in every universe (1..509) |
| Chips Per Universe | **0 = auto**: as many as fit (128 with Start Channel 1) |

**Network**

| Field | Meaning |
|---|---|
| Listen IP | `0.0.0.0` listens on all network cards; `127.0.0.1` for a sender on the same PC |
| UDP Port | 6454 for Art-Net |
| Wait for complete source frames | a frame is taken only when every expected universe has arrived |

**Post-processing**: *Skip first frames* drops N frames at the start.
*Loop blend* is shown but not available yet.

**Output**: *Folder* is where the zip is written; it is created if it does not exist.
*Output file name* shows the final name, for example `Milano_2026_Installation_Random_Snakes_v1.zip`.
Recording the same name again **replaces** the old file; a new version number gives a new file.
*Compression Method* chooses how the zip is packed:

| Method | Notes |
|---|---|
| deflate9 | default; opens everywhere, including Windows Explorer |
| bzip2 | smaller than deflate9, slowest to pack |
| LZMA | by far the smallest on real recordings; Windows Explorer may not open it, 7-Zip and the unpacker do |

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

The chips are laid out from *Start Universe* upwards: 4 channels per chip, *Chips Per
Universe* chips in every universe, the last universe holds the rest.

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
recorder takes frames on its own clock at the chosen fps. If the source sends slower than
the recording fps, the same frame is written again (as a cheap "hold").

### Status panel

- **Status line**: state, recorded frames and seconds, missing frames, lost packets, packets
  received, invalid packets.
- **Ignored universes** (orange): universes that arrive but are not part of the layout.
  Usually the start universe in the recorder and in TouchDesigner do not match. Fix it
  before recording.
- **Table**, one row per expected universe: packets, packets per second (should be about
  60), lost packets, time since the last packet, DMX length. Stopping the server clears it.
- **Log** with time stamps: errors in red, saved files in green.

---

## Output format (JSON v1)

Full specification: [docs/JSON-V1-SPEC.md](docs/JSON-V1-SPEC.md).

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
- A slice file is `{"seq": [frame, frame, ...]}`. A frame is either `{"d": [R, G, B, W, R, G, B, W, ...]}`
  with `chips × 4` integers 0..255, or `{}` = same as the previous frame.
- The first frame of every slice is always full, so each slice can be loaded on its own.
- Frame number = position in the sequence (from 1); time = (frame − 1) / fps.
- In UE: `value / 255` gives the 0..1 color.

The `debug` block tells how clean a recording is. For a good recording from TouchDesigner
`missing_frames`, `partial_source_frames` and `lost_packets` are `"0"` and
`recorded_frames_raw` is about `seq_f`.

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
docs/JSON-V1-SPEC.md          the file format (source of truth)
modules/
  common/                     Art-Net parsing, JSON v1 writing and validation (shared)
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
