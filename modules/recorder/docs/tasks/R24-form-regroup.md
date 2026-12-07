# R24 — Form: Sequence (Show) block, button slots, Output block, compression radios

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 14.3 in `ui/form.py`
(R23 is done: DEFAULTS has "compression"). Keep `get_values`, `set_values`, `_changed`,
`_apply_fps_custom_state`, `_set_filter`, `_browse`, `refresh` unchanged.
The app (R25) will put its buttons into the slots; in this task the slots stay empty.

## Files
- modify `modules/recorder/ui/form.py`
- modify `modules/recorder/tests/test_form.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
- `test_labels`: expected texts are now "Sequence Duration", "Sequence Slice Length",
  "Sequence Fps", "Start Universe", "Chips Per Universe", "Output file name",
  "Compression Method" (instead of "Duration (sec.)" and "Slice Size (sec.)").
- `test_fps_row`: unchanged (`_radios` is still only the FPS radios).
- `test_round_trip` / `test_set_values_fills_defaults`: if they compare the whole dict, the
  "compression" key is included automatically; set it to "bzip2" in `test_round_trip`.
- `test_tip_column_aligned`, `test_tip_column`: unchanged, must still pass.

## New tests — all required (test_form.py)
Helper: `def block(form, title)`: the child of the form that is a `ttk.LabelFrame` with
`cget("text") == title`.
1. `test_block_titles`: the LabelFrame titles in pack order are
   `["Sequence (Show)", "Input Mapping", "Network", "Post-processing", "Output"]`.
2. `test_sequence_rows`: in the "Sequence (Show)" block, the label texts of column 0 ordered
   by `grid_info()["row"]` are `["Installation Name", "Sequence Name", "Sequence Version",
   "Sequence Duration", "Sequence Slice Length", "Sequence Fps", "Developer Notes"]`;
   `form.record_slot.master` is that block; `form.record_slot.grid_info()` has row 7,
   column 0, columnspan 3 and "e" and "w" in sticky.
3. `test_input_mapping_rows`: label texts of the "Input Mapping" block by row:
   `["Chips Tag", "Chips Count", "Start Universe", "Start Channel", "Chips Per Universe"]`.
4. `test_server_slot`: `form.server_slot.master` is the "Network" block; grid row 3,
   columnspan 3, "e" and "w" in sticky.
5. `test_compression_radios`: texts of `form._compression_radios` are
   `["deflate9", "bzip2", "LZMA"]`; their values are `["deflate9", "bzip2", "lzma"]`
   (`str(r.cget("value"))`); default `get_values()["compression"] == "deflate9"`;
   `form.vars["compression"].set("lzma")` -> `get_values()["compression"] == "lzma"`;
   all have cursor `POINTER`; after `set_locked(True)` state "disabled" and cursor `""`;
   after `set_locked(False)` state "normal" and cursor `POINTER`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests).
- Keep `form.py` readable; if it grows past ~250 lines report the count (do not compress).
- `modules/recorder/docs/progress.md`: R24 = done, one note line.
