# R15 — Core: tips, "slices" wording, packets per second

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 12.1:
small changes in `core/fields.py` and `core/assembler.py`, and a NEW file `core/tips.py`.
The UI is NOT changed in this task (R16-R18 do that).
Small edits: use `replace_in_file`.

## Files
- modify `modules/recorder/core/fields.py`
- create `modules/recorder/core/tips.py`
- modify `modules/recorder/core/assembler.py`
- modify `modules/recorder/tests/test_fields.py`
- create `modules/recorder/tests/test_tips.py`
- modify `modules/recorder/tests/test_assembler.py`
- modify `modules/recorder/tests/test_form.py` (only the 2 strings below)
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
`test_fields.py`:
- the too-many-parts test expects `{"part_seconds": "more than 9999 slices"}`;
- `TestSummaryLine.test_summary` expects (no " | file: ..." part any more):
  `"128 chips/universe | 1 universes | stride 416 | 600 frames | 1 slices"`,
  `"128 chips/universe | 3 universes | stride 1200 | 9000 frames | 3 slices"`,
  `"128 chips/universe | 3 universes | stride 1200 | manual stop | 3600 frames per slice"`,
  and `"Check the highlighted fields"` (capital C);
- DELETE `test_summary_file_name` (its checks move to `test_tips.py`).
  `test_text_error_keeps_summary` stays as it is.

`test_assembler.py`, `test_status`: the expected values get the pps as the last argument:
`UniverseStatus(5, 2, 0, 0.5, 12, 1.0)` and `UniverseStatus(6, 0, 0, None, 0, 0.0)`.
(At 3.5 s only the packet from 3.0 s is inside the last second.)

`test_form.py`, `test_errors_and_summary` (the form itself is unchanged): the first expected
summary becomes `"128 chips/universe | 1 universes | stride 416 | 600 frames | 1 slices"` and
`"check the highlighted fields"` becomes `"Check the highlighted fields"`. Nothing else there.

## New tests — all required
`test_assembler.py`, new `test_pps`: one universe-5 packet at each `10.0 + i / 60` for
`i in range(60)`; then `universe_status(10.99)[0].pps == 60.0`,
`universe_status(11.505)[0].pps == 29.0`, `universe_status(12.0)[0].pps == 0.0` and
`universe_status(12.0)[0].packets == 60`.

`test_tips.py` (helper `good()` = `dict(DEFAULTS)` with `output_dir = "C:\\shows"`):
1. `output_file_name`: installation "Crystal Links Model 1", sequence "Random Loop!", version
   "12" -> `"Crystal_Links_Model_1_Random_Loop_v12.zip"`; `good()` -> `"Installation_Sequence_v1.zip"`.
2. `output_file_name` is `""` (subTest each) for sequence_version "0", sequence_name "",
   installation_name `"x" * 41`.
3. Other errors do not matter: start_channel "700" and output_dir "" -> still
   `"Installation_Sequence_v1.zip"`.
4. Every `FIELD_TIPS` value starts with an upper-case letter or a digit;
   `"output_dir" not in FIELD_TIPS` and `field_tip("output_dir", good()) == ""`.
5. `field_tip("duration_s", good()) == "0 = manual stop"`,
   `field_tip("port", good()) == "Art-Net uses 6454"`.
6. start_universe (subTest each): "0" -> `"First universe: 0.0.0 (U0)"`,
   "16" -> `"First universe: 0.1.0 (U16)"`, "" -> `"First universe"`.
7. chips_per_universe: `good()` -> `"0 = auto (now 128)"`; start_channel "300" ->
   `"0 = auto (now 53)"`; start_channel "700" -> `"0 = auto"`; start_channel "1" with
   chips_per_universe "50" -> `"0 = auto"`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests).
- `modules/recorder/docs/progress.md`: R15 = done, one note line.
