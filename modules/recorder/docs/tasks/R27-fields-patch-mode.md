# R27 — Core: patch mode in fields.py, LZMA by default, version 0.1.2

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 15.2 (R26 is done:
`core/patch_csv.py` with `PatchResult`, `parse_patch`, `patch_tip`). The form values get the
`patch_csv` key; `validate_form`, `parse_form` and `summary_line` take an optional patch;
the summary no longer uses the removed `Layout.chips_per_universe`; `DEFAULT_COMPRESSION`
becomes "lzma". After this task the
whole recorder suite is green again. Use `replace_in_file`.

## Files
- modify `modules/recorder/core/writer.py` (only `DEFAULT_COMPRESSION`)
- modify `modules/recorder/core/fields.py`
- modify `modules/recorder/core/worker.py`
- modify `modules/recorder/tests/test_fields.py`
- modify `modules/recorder/tests/test_worker.py`
- modify `modules/recorder/tests/test_writer.py`
- modify `modules/recorder/tests/test_form.py` (only `test_compression_radios`)
- modify `modules/recorder/tests/test_app.py` (only the version text in `test_title`)
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
- `test_fields.py` `test_compression`: `list(DEFAULTS)[-1] == "compression"` becomes
  `list(DEFAULTS)[-2] == "compression"` (the new last key is "patch_csv"), and
  `DEFAULTS["compression"] == "lzma"`.
- `test_writer.py`: `test_constants` expects `DEFAULT_COMPRESSION == "lzma"`; `test_finish`
  (finish without a compression argument) expects every entry `compress_type == zipfile.ZIP_LZMA`.
- `test_worker.py`: `test_duration_recording` waits for and checks `"compression: LZMA, "`
  instead of `"compression: deflate9, "` (both places); `test_compression_recording` now
  replaces the config with `compression="deflate9"` and expects `zipfile.ZIP_DEFLATED` and a
  message `"compression: deflate9, "` (so the non-default path stays tested).
- `test_form.py` `test_compression_radios`: the form starts with `"lzma"`; then set
  `"deflate9"` and expect `"deflate9"` (instead of the other way round).
- `test_worker.py` `test_version`: `RECORDER_VERSION == "0.1.2"`.
- `test_app.py` `test_title`: the expected title is `"Art-Stream Recorder 0.1.2"`.
- All manual-mode summary texts stay the same (e.g. "128 chips/universe | 1 universes | ...").

## New tests — all required (test_fields.py)
Fixtures in the test file (bytes, file name "p.csv"):
`OK = parse_patch(b"CHIP_ID,X,Y,Z,U,C\n1,0,0,0,1,1\n2,0,0,0,1,5\n3,0,0,0,2,1\n", "p.csv")`,
`SAME = parse_patch(b"CHIP_ID,X,Y,Z,U,C\n1,0,0,0,1,1\n2,0,0,0,2,1\n", "p.csv")`,
`BAD = parse_patch(b"CHIP_ID,X,Y,Z,U,C\n2,0,0,0,1,1\n", "p.csv")`, and
`patched() = good()` with `patch_csv="p.csv"`, `chips="abc"`, `chips_per_universe="999"`.

1. `test_patch_key`: `list(DEFAULTS)[-1] == "patch_csv"`, `DEFAULTS["patch_csv"] == ""`;
   `is_patch_mode` is False for `{}`, `{"patch_csv": ""}`, `{"patch_csv": "  "}` and True for
   `{"patch_csv": "a.csv"}`.
2. `test_patch_mode_validation`: `validate_form(patched(), OK) == {}`;
   `validate_form(patched()) == {"patch_csv": "patch CSV not loaded"}`;
   `validate_form(patched(), BAD) == {"patch_csv": "row 2: CHIP_ID 2, expected 1"}`;
   manual mode ignores a patch: `validate_form(good() with chips="abc", OK) == {"chips": "numbers only"}`.
3. `test_parse_form_patch`: `parse_form(patched(), OK).layout is OK.layout`;
   `parse_form(good(), OK).layout == make_layout(104, 0, 1, 0)`;
   `parse_form(patched())` raises `ValueError` with the text `"patch_csv: patch CSV not loaded"`.
4. `test_summary_patch`: `summary_line(patched(), OK) == "1-2 chips/universe | 2 universes | stride 12 | 600 frames | 1 slices"`;
   `summary_line(patched(), SAME) == "1 chips/universe | 2 universes | stride 8 | 600 frames | 1 slices"`;
   `summary_line(patched(), BAD) == "Check the highlighted fields"`.
5. `test_per_universe_text`: `per_universe_text(good(), make_layout(104, 0, 1, 0)) == "128"`;
   with `chips_per_universe="50"`: `per_universe_text(values, make_layout(104, 0, 1, 50)) == "50"`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `fields.py` may end above 250 lines (about 285): keep it readable, report the count.
- `modules/recorder/docs/progress.md`: R27 = done, one note line.
