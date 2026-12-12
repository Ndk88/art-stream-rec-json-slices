# Progress — common

| Task | Title                              | Status |
|------|------------------------------------|--------|
| —    | protocol.py copied from sniffer    | done   |
| C01  | format.py + tests                  | done   |
| C02  | validate.py + tests                | done   |
| C03  | format v2: Layout slices, map_struct | done   |
| C04  | validate v2: fr_v 2, map_struct      | done   |
| C05  | optional debug key seq_mode          | done   |

## Notes
<!-- One line per finished task: date, task, short note. Agent appends here. -->
2026-11-30 protocol.py + test_protocol.py copied from artnet_sniffer by reviewer; 22 tests pass.

2026-11-30 C01: format.py + test_format.py; 37 tests pass. format.py 289 lines (over soft limit, accepted by reviewer).

2026-11-30 C02: validate.py + test_validate.py; 48 tests pass. validate.py 252 lines (slightly over soft limit, kept readable).
2026-11-30 Review fix (reviewer): validate_meta reports missing 'parts' key; +1 test (49 pass).
2026-11-30 Review fix (reviewer): zip_base_name -> <inst_n>_<seq_n>_v<seq_v> (spec 2 updated); test updated.
2026-12-01 Review fix (reviewer): sanitize_name(max_length), MAX_SHOW_NAME_LENGTH = 100; +1 test.
2026-12-01 Review change (user request): parts are seq_slice_NNNN.json numbered from 0; part_file_name/plan_parts/validate updated; tests updated.
2026-12-08 C03: format.py v2 (Layout = slices + source, layout_from_struct, meta map_struct); 20 test_format tests pass. format.py 326 lines (over soft limit, expected by task). test_validate.py now fails until C04.
2026-12-08 C04: validate.py v2 (fr_v '2', LIST_KEYS, map_src/map_src_sha, _validate_struct); 57 common tests pass. validate.py 298 lines (over soft limit, kept readable).
2026-12-12 C05: optional debug key seq_mode (SEQ_MODE_KEY/SEQ_MODES, build_debug seq_mode param, _check_keys check); 59 common tests pass.
