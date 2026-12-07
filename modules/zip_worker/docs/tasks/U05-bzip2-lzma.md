# U05 — Unpacker: accept bzip2 and LZMA zips

## Goal
Recorder 0.1.1 can pack shows with bzip2 or LZMA. Update the constants of
`unpacker/pipeline.py` to `modules/zip_worker/docs/ARCHITECTURE.md` section 5.1:
`ALLOWED_METHODS` gets `zipfile.ZIP_BZIP2` and `zipfile.ZIP_LZMA`, `ZIP_ERRORS` gets
`lzma.LZMAError` (add `import lzma`). Nothing else changes. Use `replace_in_file`.

## Files
- modify `modules/zip_worker/unpacker/pipeline.py`
- modify `modules/zip_worker/tests/test_pipeline.py`
- update `modules/zip_worker/docs/progress.md`

## New tests — all required (test_pipeline.py)
1. Extend the test that checks `good_deflate.zip` / `good_stored.zip`: also
   `make_zip(..., GOOD, zipfile.ZIP_BZIP2)` and `make_zip(..., GOOD, zipfile.ZIP_LZMA)` give
   `check_archive(...) == []`, and `extract_archive` of the LZMA zip into a new folder gives
   files with exactly the bytes of `GOOD`.
2. `test_check_archive_corrupt_lzma`: make an LZMA zip with
   `{"meta.json": b"{}", "seq_slice_0000.json": random.Random(1).randbytes(50_000)}` (random data
   does not compress, so the middle of the file is inside that entry); overwrite 64 bytes in the
   middle of the file (`mid = len(raw) // 2`, `raw[mid:mid + 64] = b"\xff" * 64`);
   `check_archive(...) == ["zip: corrupt entry 'seq_slice_0000.json'"]` and it does NOT raise.
   (Without `lzma.LZMAError` in `ZIP_ERRORS` this test crashes: that is the point of the test.)
3. Same as 2 for bzip2: `test_check_archive_corrupt_bzip2`.

## Acceptance
- `python -m unittest discover -s modules/zip_worker/tests -t modules -v` passes (all zip_worker tests).
- `modules/zip_worker/docs/progress.md`: U05 = done, one note line.
