# C05 — Optional debug key seq_mode

## Goal
Implement `modules/common/docs/ARCHITECTURE.md` section 6: `build_debug` can add the
optional key `seq_mode`, `validate_meta` checks it when present. Old shows without the key
stay valid. Use `replace_in_file`.

## Files
- modify `modules/common/format.py`
- modify `modules/common/validate.py` (import `SEQ_MODE_KEY`, `SEQ_MODES`)
- modify `modules/common/tests/test_format.py`
- modify `modules/common/tests/test_validate.py`
- update `modules/common/docs/progress.md` (add row C05)

## New tests — all required
test_format.py (import `SEQ_MODE_KEY`, `SEQ_MODES`):
1. `test_build_debug_seq_mode`: `SEQ_MODE_KEY not in build_debug({}, "")`; for every mode in
   SEQ_MODES: `build_debug({"lost_packets": 3}, "", mode)` has keys
   `DEBUG_KEYS + ("seq_mode",)` in that order, `["seq_mode"] == mode`,
   `["lost_packets"] == "3"`; `build_debug({}, "", "nope")` raises ValueError.

test_validate.py:
2. `test_validate_meta_seq_mode`: `good_doc()` with `debug["seq_mode"]` set to each of
   "universe", "shared", "mixed", "off" -> `[]`; set to "", "Shared" or 1 ->
   exactly `["debug: seq_mode must be one of universe, shared, mixed, off"]`.

Existing tests do not change (`test_build_debug` stays: without seq_mode the keys are
exactly DEBUG_KEYS).

## Acceptance
- `python -m unittest discover -s modules/common/tests -t modules -v` passes.
- `python -m unittest discover -s modules/zip_worker/tests -t modules -v` passes (unchanged).
- progress.md: C05 = done, one note line.
