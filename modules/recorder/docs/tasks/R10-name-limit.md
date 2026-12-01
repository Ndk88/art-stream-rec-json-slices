# R10 — Name length limit + file name in the summary

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 11.1 in `core/fields.py` and
`ui/form.py`. Small edits to existing files: use `replace_in_file`, do not rewrite files.

## Files
- modify `modules/recorder/core/fields.py`
- modify `modules/recorder/ui/form.py`
- modify `modules/recorder/tests/test_fields.py`
- modify `modules/recorder/tests/test_form.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests (required: the old expectations become wrong)
The summary line now ends with the file name. With the test values of `good()`
(installation "Installation", sequence "Sequence", version "1") the suffix is
`" | file: Installation_Sequence_v1.zip"`.
1. `test_fields.py`, `test_summary`: append that suffix to the three expected lines
   (600 frames / 9000 frames / manual stop). The `"check the highlighted fields"` case is unchanged.
2. `test_fields.py`, `test_text_error_keeps_summary`: add
   `self.assertNotIn("file:", summary_line(values))` (sequence_name is "" there).
3. `test_form.py`, `test_errors_and_summary`: the first expected summary gets the same suffix.
4. Add `allow_name_input` to the imports of `test_fields.py`; add `SUMMARY_WRAP` to the import
   from `recorder.ui.form` in `test_form.py`.

## New tests — all required
In `test_fields.py`:
5. `test_name_length`: `allow_name_input` (subTest): `"x" * 40` True, `"x" * 41` False, `""` True,
   `"Радуга"` False. `good()` with installation_name `"x" * 41` and sequence_name `"y" * 40` ->
   `validate_form == {"installation_name": "max 40 characters"}`; then also chips_tag `"z" * 60` ->
   the same dict (chips_tag has no length limit).
6. `test_summary_file_name`: `good()` with installation_name "Crystal Links Model 1",
   sequence_name "Random Loop!", sequence_version "12" -> summary ends with
   `" | file: Crystal_Links_Model_1_Random_Loop_v12.zip"`; then sequence_version "0" ->
   no "file:" in the summary.

In `test_form.py`:
7. `test_name_length_limit`: for installation_name and sequence_name (subTest): clear the entry,
   insert `"x" * 40`, then insert `"y"` -> `entry.get() == "x" * 40`. For chips_tag: insert
   `"z" * 50` at the end -> length is `4 + 50` (default "chip" + 50: no limit).
8. `test_summary_wraps`: `int(str(form.summary_label.cget("wraplength"))) == SUMMARY_WRAP`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R10 = done, one note line.
