# R23 — Core: compression field, settings fallback, Duration tip, version 0.1.1

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 14.2 (R22 is done:
`COMPRESSION_METHODS`, `DEFAULT_COMPRESSION`, `compression_line` exist in `core/writer.py`).
Small edits: use `replace_in_file`.

## Files
- modify `modules/recorder/core/fields.py`
- modify `modules/recorder/core/settings.py`
- modify `modules/recorder/core/tips.py`
- modify `modules/recorder/core/worker.py`
- modify `modules/recorder/tests/test_fields.py`
- modify `modules/recorder/tests/test_settings.py`
- modify `modules/recorder/tests/test_tips.py`
- modify `modules/recorder/tests/test_worker.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
- `test_tips.py` `test_static_tips`: `field_tip("duration_s", good())` ==
  `"Seconds of the entire animation, 0 = manual stop"`.
- `test_parse` in `test_fields.py` stays unchanged (good() has compression "deflate9", the
  RecordConfig default is "deflate9").
- Any test that checks the exact list of DEFAULTS keys: add "compression" as the last key.

## New tests — all required
`test_fields.py`:
1. `test_compression`: `list(DEFAULTS)[-1] == "compression"`, `DEFAULTS["compression"] == "deflate9"`;
   for "deflate9", "bzip2", "lzma": `"compression" not in validate_form(values)` and
   `parse_form(values).compression == value`; for "", "LZMA", "zip": `validate_form(values)["compression"]
   == "unknown compression method"`; a dict without the "compression" key gives the same error.

`test_settings.py`:
2. `test_compression_fallback`: a settings file with `"compression": "lzma"` loads "lzma";
   with `"compression": "zstd"` loads "deflate9"; the other keys of that file still load.

`test_worker.py`:
3. `test_duration_recording` (extend the existing test): right after the `saved: ` message
   there is a message that starts with `"compression: deflate9, "` and ends with `" s"`.
4. `test_compression_recording`: like `test_duration_recording`, but the config is built with
   `dataclasses.replace(config, compression="lzma")`; the saved zip's entries all have
   `compress_type == zipfile.ZIP_LZMA`; a message starts with `"compression: LZMA, "`.
5. `test_version`: `RECORDER_VERSION == "0.1.1"`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R23 = done, one note line.
