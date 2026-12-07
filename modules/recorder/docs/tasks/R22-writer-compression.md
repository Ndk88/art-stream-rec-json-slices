# R22 — Writer: compression methods and the compression log line

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 14.1 in `core/writer.py`.
Small edits: use `replace_in_file`.

## Files
- modify `modules/recorder/core/writer.py`
- modify `modules/recorder/tests/test_writer.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
None. Old `finish(...)` calls without `compression` must keep working (default "deflate9");
`test_finish` still expects `ZIP_DEFLATED` entries.

## New tests — all required (test_writer.py)
Import `zipfile.ZIP_BZIP2, ZIP_LZMA` via `zipfile`, and from `recorder.core.writer`:
`COMPRESSION_METHODS, DEFAULT_COMPRESSION, MIB, ZIP_METHODS, compression_line`.

1. `test_constants`: `COMPRESSION_METHODS == ("deflate9", "bzip2", "lzma")`;
   `DEFAULT_COMPRESSION == "deflate9"`; `ZIP_METHODS["deflate9"] == (zipfile.ZIP_DEFLATED, 9)`;
   `ZIP_METHODS["bzip2"] == (zipfile.ZIP_BZIP2, 9)`; `ZIP_METHODS["lzma"] == (zipfile.ZIP_LZMA, None)`.
2. `test_finish_methods`: for each `(name, method)` in
   `(("deflate9", ZIP_DEFLATED), ("bzip2", ZIP_BZIP2), ("lzma", ZIP_LZMA))` (subTest; a fresh
   temp folder and out folder per method, e.g. `self.root / name / "tmp"` and `/ "out"`):
   write `frames_abc()` with `PartWriter(temp, 8, 3)`, call `finish` like the `finish` helper
   plus `compression=name`; every `infolist()` entry has `compress_type == method`; decoding all
   parts gives `frames_abc()` again; `w.raw_bytes` equals the sum of `file_size` of all entries
   and is > 0.
3. `test_unknown_compression`: after adding `frames_abc()`, `finish(..., compression="zstd")`
   raises ValueError with text `"unknown compression 'zstd'"`; the temp folder still exists;
   the out folder has no zip.
4. `test_compression_line`: the three examples of ARCHITECTURE 14.1, exact strings:
   - `compression_line("lzma", 16_520_012, 13_070, 1.284)` ->
     `"compression: LZMA, 15.75 MB -> 0.01 MB (1264.0x), 1.3 s"`
   - `compression_line("deflate9", 2 * MIB, MIB, 0.04)` ->
     `"compression: deflate9, 2.00 MB -> 1.00 MB (2.0x), 0.0 s"`
   - `compression_line("bzip2", 10, 0, 0.0)` ->
     `"compression: bzip2, 0.00 MB -> 0.00 MB (0.0x), 0.0 s"`

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests).
- `ZIP_LEVEL` no longer exists in `writer.py` (`grep -r ZIP_LEVEL modules/recorder` finds nothing
  outside docs).
- `modules/recorder/docs/progress.md`: R22 = done, one note line.
