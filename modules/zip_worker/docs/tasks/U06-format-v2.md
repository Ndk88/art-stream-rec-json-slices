# U06 — Unpacker tests for format version 2

## Goal
Common C03/C04 changed the format to version 2: `build_meta` writes `fr_v` "2" and
`validate_meta` accepts only "2" (`docs/JSON-SPEC.md`). The unpacker code does NOT change
(it calls `common.validate`), but its tests still build and expect version 1. Only tests
change. Use `replace_in_file`.

## Files
- modify `modules/zip_worker/tests/test_runner.py`
- modify `modules/zip_worker/tests/test_publish.py`
- update `modules/zip_worker/docs/progress.md`

## Changes in existing tests
`test_runner.py`:
- `make_show_zip(path, value=1, fr_v="1")` -> default `fr_v: str = "2"`.
- The bad-version test (docstring "A zip with fr_v != '1' is rejected ...") now makes the zip with
  `fr_v="1"`, its docstring says `fr_v != '2'`, and the expected rejection text is
  `"meta: fr_v must be '2'\n"`.

`test_publish.py` (`test_validate_extracted_meta_problems`, case "bad fr_v"):
- `original.replace(b'"fr_v":"2"', b'"fr_v":"1"')` and the expected list
  `["meta: fr_v must be '2'"]`.

No new tests.

## Acceptance
- `python -m unittest discover -s modules/zip_worker/tests -t modules -v` passes (all zip_worker tests).
- `modules/zip_worker/docs/progress.md`: U06 = done, one note line.
