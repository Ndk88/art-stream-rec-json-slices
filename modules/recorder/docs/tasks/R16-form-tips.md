# R16 — Form: tip column, output file name

## Goal
Rework `modules/recorder/ui/form.py` to `modules/recorder/docs/ARCHITECTURE.md` section 12.2
(R15 is done: `recorder.core.tips` exists). The layout part changes a lot: rewriting the
building methods (`_build` and the blocks) is fine; keep `get_values`, `set_values`,
`_changed`, `_apply_fps_custom_state`, `set_locked`, `_set_filter`, `_browse` as they are.
Keep `form.py` under ~250 lines.

## Files
- modify `modules/recorder/ui/form.py`
- modify `modules/recorder/tests/test_form.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
Imports: `from tkinter import ttk`, `from recorder.core.tips import FIELD_TIPS`,
`from recorder.ui.form import SUMMARY_WRAP, TIP_ERROR_STYLE, TIP_STYLE, FormPanel, capitalize`.

Rewrite `test_errors_and_summary` (`tips = self.form.tip_labels`):
1. `refresh() == {}`; summary `"128 chips/universe | 1 universes | stride 416 | 600 frames | 1 slices"`;
   `output_name_var.get() == "Installation_Sequence_v1.zip"`;
   `tips["start_universe"].cget("text") == "First universe: 0.0.0 (U0)"`.
2. Set sequence_name "" and start_universe "291": `tips["sequence_name"]` text `"Required"` and
   `str(cget("style")) == TIP_ERROR_STYLE`; `output_name_var.get() == "-"`;
   `tips["start_universe"]` text `"First universe: 1.2.3 (U291)"`.
3. `fps_choice.set("custom")`: `tips["fps"]` text `"Numbers only"`; summary
   `"Check the highlighted fields"`. Then fps_custom "44": `tips["fps"]` text
   `"Frames per second, 1..60"`.
4. sequence_name "Back": text `FIELD_TIPS["sequence_name"]`, style `TIP_STYLE`;
   `output_name_var.get() == "Installation_Back_v1.zip"`.

`test_summary_wraps` stays (SUMMARY_WRAP is now 700). All other tests stay unchanged.

## New tests — all required
1. `test_tip_column`: `set(tip_labels) == set(FIELD_TIPS)`; for every tip label (subTest):
   `int(grid_info()["column"]) == 2` and its text starts with an upper-case letter or a digit.
2. `test_labels`: collect `str(w.cget("text"))` of every `ttk.Label` that is a child of a
   child of the form; it contains "Duration (sec.)", "Slice Size (sec.)", "Start universe",
   "Chips per universe", "Output file name"; no text contains "(0=" or "port-address".
3. `test_fps_row`: radio texts (`form._radios`) are `["30", "60", "Custom"]`; the frame that
   holds the fps_custom entry (`entries["fps_custom"].master`) has "e" and "w" in
   `grid_info()["sticky"]`; `entries["fps_custom"].pack_info()["fill"] == "x"`.
4. `test_folder_error`: `folder_error.grid_info() == {}` at start; output_dir "" ->
   `grid_info() != {}` and text `"Choose an output folder"`, and `output_name_var` is still
   `"Installation_Sequence_v1.zip"`; output_dir `"D:\\shows"` -> `grid_info() == {}` again.
5. `test_capitalize`: `"must be 1..509"` -> `"Must be 1..509"`; `""` -> `""`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests).
- `modules/recorder/docs/progress.md`: R16 = done, one note line.
- The user checks the look by hand: a grey tip column, one vertical line in all blocks;
  a red message in the tip of a wrong field; "Output file name" under the folder path.
