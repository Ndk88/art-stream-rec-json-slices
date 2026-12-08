# R28 — UI: Patch CSV row in the form, warning colour in the log

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 15.3 (R26 and R27 are done:
`core/patch_csv.py`, `validate_form/summary_line(values, patch)`, `is_patch_mode`,
`DEFAULTS["patch_csv"]`). The Input Mapping block gets the "Patch CSV" row (read-only path,
tip, Browse.../Unlink); with a linked CSV the four mapping entries show the CSV values and
are disabled; the log gets an orange "warning" colour. Use `replace_in_file`.

## Files
- modify `modules/recorder/core/tips.py`
- modify `modules/recorder/ui/status_view.py`
- modify `modules/recorder/ui/form.py`
- modify `modules/recorder/tests/test_status_view.py`
- modify `modules/recorder/tests/test_form.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
- `test_form.py` `test_input_mapping_rows`: the expected labels start with "Patch CSV":
  `["Patch CSV", "Chips Tag", "Chips Count", "Start Universe", "Start Channel", "Chips Per Universe"]`.
- `test_tips_column` needs no edit: FIELD_TIPS now has "patch_csv", the form has a tip label
  for it, and in manual mode it shows the FIELD_TIPS text in TIP_STYLE.
- `test_tip_column_aligned` must still pass (the patch tip is in column 2 like all tips).

## New tests — all required
`test_status_view.py`:
1. `test_warning_kind`: `log_kind("warning: patch: x") == "warning"`,
   `LOG_COLORS["warning"] == WARNING_COLOR == "#e65100"`; after `view.log("warning: a")` the
   text of that line has the tag `("warning",)` (same way as `test_log_colors`).

`test_form.py` — new class `TestPatchRow` with its own setUp: a `tempfile.TemporaryDirectory()`
with `p.csv` = `OK` bytes, a withdrawn `tk.Tk()`, `self.patches = []` and
`FormPanel(root, good(), None, self.patches.append)`; tearDown destroys the root, `gc.collect()`,
cleans the temp folder. Bytes:
`OK = b"CHIP_ID,X,Y,Z,U,C\n1,0,0,0,1,1\n2,0,0,0,1,5\n3,0,0,0,2,1\n"`,
`SAME = b"CHIP_ID,X,Y,Z,U,C\n1,0,0,0,1,1\n2,0,0,0,2,1\n"`, `BAD = b"CHIP_ID,X,Y,Z,U,C\n2,0,0,0,1,1\n"`,
`MAP = ("chips", "start_universe", "start_channel", "chips_per_universe")`.
2. `test_manual`: patch tip text == `FIELD_TIPS["patch_csv"]`, style TIP_STYLE; the patch entry
   state is "readonly"; `form.patch is None`; `_patch_buttons` texts are `["Browse...", "Unlink"]`.
3. `test_loaded`: `form.vars["patch_csv"].set(str(path))` ->
   `form.patch.layout.chips == 3`; patch tip text `"3 chips, 2 universes (U1-U2), 1-2 chips/universe"`,
   style TIP_OK_STYLE; `[entries[k].get() for k in MAP] == ["3", "1", "1", "from CSV"]`; each of
   them has state "disabled" and the tip `"From the patch CSV"`; `summary_var` ==
   `"1-2 chips/universe | 2 universes | stride 12 | 600 frames | 1 slices"`;
   `get_values()["chips"] == "104"` (the manual value is kept); `self.patches == [form.patch]`.
4. `test_errors`: the file holds BAD, then link it: patch tip `"Row 2: CHIP_ID 2, expected 1"`
   in TIP_ERROR_STYLE; the four entries show `"from CSV"`; summary `"Check the highlighted fields"`.
5. `test_unlink`: link OK, then `form._unlink_patch()`: `form.patch is None`, chips entry shows
   `"104"` with state "normal", `self.patches[-1] is None`.
6. `test_reload`: link OK; `reload_patch()` is False; write SAME to the file; `reload_patch()`
   is True, `form.patch.layout.chips == 2`, chips entry shows `"2"`, `len(self.patches) == 1`
   (reload does not call on_patch); after `vars["patch_csv"].set("")`, `reload_patch()` is False.
7. `test_lock`: link OK; `set_locked(True)`: patch entry "disabled", both patch buttons
   "disabled" with cursor ""; `set_locked(False)`: patch entry "readonly", chips entry still
   "disabled", both buttons "normal" with cursor POINTER.
8. `test_from_settings`: `FormPanel(root, good() with patch_csv=str(path), None, calls.append)`
   has `patch.layout.chips == 3` right after construction and `calls == []`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `form.py` ends at about 475 lines: keep it readable, report the count.
- `modules/recorder/docs/progress.md`: R28 = done, one note line.
