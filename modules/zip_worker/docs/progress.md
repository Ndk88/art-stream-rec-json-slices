# Progress — zip_worker

| Task | Title                                      | Status |
|------|--------------------------------------------|--------|
| U01  | unpacker/pipeline.py + tests               | done   |
| U02  | unpacker/publish.py + tests                | done   |
| U03  | unpacker/runner.py + tests                 | done   |
| U04  | run_unpacker.py (CLI) + tests              | done   |
| U05  | pipeline: accept bzip2 and LZMA zips       | done   |
| U06  | unpacker tests for format version 2        | done   |

## Notes
<!-- One line per finished task: date, task, short note. Agent appends here. -->
2026-11-30, U01, pipeline.py implemented per ARCHITECTURE 5; 11 tests pass in 0.17 s.
2026-11-30, U02, publish.py implemented per ARCHITECTURE 6; 22 tests pass in 0.32 s.
2026-11-30, U03, runner.py implemented per ARCHITECTURE 7; 33 tests pass in 0.40 s.
2026-11-30, U04, run_unpacker.py implemented per ARCHITECTURE 8; 37 tests pass in 0.35 s.
2026-12-01 Review fix (reviewer): show_name uses a 100-char limit (long recorder names were cut to 40); test extended.
2026-12-01 Review change (user request): tests use seq_slice_NNNN.json names.
2026-12-07, U05, ALLOWED_METHODS and ZIP_ERRORS extended for bzip2/LZMA; 39 tests pass in 0.56 s.
2026-12-08, U06, test_runner.py and test_publish.py updated to format v2 (fr_v "2"); 39 tests pass in 0.55 s.
