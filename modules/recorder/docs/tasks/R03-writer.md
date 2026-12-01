# R03 — Part writer and zip

## Goal
Implement `recorder/core/writer.py` exactly as specified in
`modules/recorder/docs/ARCHITECTURE.md` section 6. Follow the pseudocode of `add_frame`
and the numbered steps of `finish` exactly. No printing, no time calls.

## Files
- create `modules/recorder/core/writer.py`
- create `modules/recorder/tests/test_writer.py`
- update `modules/recorder/docs/progress.md`

Do NOT modify `assembler.py` or `session.py`. Imports: `json`, `os`, `shutil`, `zipfile`,
`collections.abc.Mapping`, `pathlib.Path`, `typing.BinaryIO`, from `common.format`:
`META_FILE, PARTIAL_SUFFIX, ZIP_SUFFIX, Layout, PartInfo, ShowInfo, build_debug, build_meta,
dumps_compact, part_file_name, zip_base_name`; from `common.validate`: `validate_meta, validate_part`.

## Test helpers (put in test_writer.py exactly like this)
```python
INFO = ShowInfo("Inst", "tag", "Random Loop", 3)
SEQ_ID = "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b"


def frames_abc() -> list[bytes]:
    """7 frames of stride 8: a a b b b c a."""
    a, b, c = bytes([1] * 8), bytes([2] * 8), bytes(range(8))
    return [a, a, b, b, b, c, a]
```
In the test class: `setUp` makes a `tempfile.TemporaryDirectory()`, `self.temp = root / "rec_tmp"`,
`self.out = root / "out"`; `tearDown` cleans up; and this helper method:
```python
    def finish(self, w: PartWriter) -> Path:
        return w.finish(self.out, INFO, make_layout(2, 0, 1, 0), 10, {"missing_frames": 2},
                        "notes", SEQ_ID, "2026-11-30T14:32:10+03:00", "0.1.0")
```
Every test that leaves a part file open must call `w.abort()` at the end
(otherwise unittest prints a ResourceWarning about an unclosed file).

## Tests (modules/recorder/tests/test_writer.py) — all required
1. Init: `PartWriter(self.temp, 8, 3)` creates the folder; a second one on the same folder raises
   FileExistsError; stride 0 and frames_per_part 0 raise ValueError (use other folder names).
2. Streaming: `PartWriter(self.temp, 8, 3)`, add the 7 frames of `frames_abc()`:
   `w.parts == [PartInfo("seq_slice_0000.json", 1, 3), PartInfo("seq_slice_0001.json", 4, 3)]`,
   `w.frames_total == 7`; file seq_slice_0000.json bytes == `dumps_compact(encode_part(frames[0:3], 8))`,
   seq_slice_0001.json bytes == `dumps_compact(encode_part(frames[3:6], 8))` and also ==
   `b'{"seq":[{"d":[2,2,2,2,2,2,2,2]},{},{"d":[0,1,2,3,4,5,6,7]}]}'`. Then `w.abort()`.
3. `add_frame(bytes(7))` on stride 8 raises ValueError.
4. Finish: add the 7 frames, `z = self.finish(w)`:
   - `z == self.out / "Random_Loop_3f2a1b4c.zip"`; `out/` holds only that file (no .part);
     `self.temp` no longer exists; `w.parts[-1] == PartInfo("seq_slice_0002.json", 7, 1)`.
   - zip `namelist() == ["seq_slice_0000.json", "seq_slice_0001.json", "seq_slice_0002.json", "meta.json"]`,
     every entry `compress_type == zipfile.ZIP_DEFLATED`.
   - meta.json from the zip: `validate_meta(doc) == []`; meta seq_f "7", seq_d "0.700", seq_v "3";
     debug missing_frames "2", developer_notes "notes".
   - `decode_part` of the 3 parts concatenated == `frames_abc()`.
5. Exact boundary: only the first 6 frames, finish -> `len(w.parts) == 2`.
6. Finish errors: finish with no frames raises ValueError; a writer with stride 12
   (folder `root / "t2"`) with one frame `bytes(12)` -> finish raises ValueError
   (layout stride is 8); `out/Random_Loop_3f2a1b4c.zip` does not exist.
7. Abort: one frame added, `abort()` -> `self.temp` no longer exists.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (R01, R02 tests too), < 5 s,
  and prints no ResourceWarning.
- `modules/recorder/docs/progress.md`: R03 = done, one note line.
