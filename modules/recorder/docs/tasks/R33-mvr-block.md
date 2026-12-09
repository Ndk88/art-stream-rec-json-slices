# R33 — UI: MVR block (folder, file name, Export MVR, status tip)

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 16.6 (R32 is done: `mvr_target`,
`mvr_file_text`, `mvr_status`, `PatchResult.mvr_error_count`, `DEFAULTS["mvr_dir"]` exist).
Export MVR moves from the Input Mapping block into a new "MVR" block with a folder field,
the file name and a status tip; the save dialog is gone. Use `replace_in_file`.

## Files
- modify `modules/recorder/ui/form.py`
- modify `modules/recorder/tests/test_form.py`
- update `modules/recorder/docs/progress.md`

## Changed tests (test_form.py)
- `test_block_titles`: `["Sequence (Show)", "Input Mapping", "MVR", "Network", "Post-processing", "Output"]`.
- New bytes constant after `BAD`: `XYZ_BAD = b"CHIP_ID,X,Y,Z,U,C\n1,a,0,0,1,1\n"`.
- `TestExportMvr`: keep setUp/tearDown/`state()`/`test_text`; delete `test_export_dialog`;
  `test_state` is replaced by test 1 below. New helper `tip()` =
  `(str(form.mvr_tip.cget("text")), str(form.mvr_tip.cget("style")))`.
- All other form tests (`test_tip_column_aligned`, the patch row tests) keep passing.

## New tests — all required (TestExportMvr)
1. `test_state`: manual -> `state() == ("disabled", "")`, `tip() == ("Link a patch CSV first", TIP_STYLE)`;
   link `p.csv` -> `patch_path == str(path)`, `("normal", POINTER)`,
   `tip() == ("Ready: 3 chips, 2 universes", TIP_OK_STYLE)`; `set_locked(True)` -> disabled;
   `set_locked(False)` -> normal; write `XYZ_BAD`, `reload_patch()` is True -> disabled,
   `tip() == ("Blocked: 1 error(s) in X/Y/Z/U, see log", TIP_ERROR_STYLE)` and the patch_csv
   tip label style is still `TIP_OK_STYLE` (recording works); write `BAD`, `reload_patch()`
   is True -> disabled, `tip() == ("Fix the patch CSV errors first", TIP_ERROR_STYLE)`;
   `_unlink_patch()` -> `patch_path == ""`, disabled.
2. `test_mvr_block`: the column-0 labels of the "MVR" block (use the `block()` helper, sort by
   grid row) are `["MVR Folder", "MVR File"]`; `mvr_file_var.get() == "-"`; link `p.csv` ->
   `"p.mvr (next to the patch CSV)"`; `vars["mvr_dir"].set("D:/mvr")` -> `"p.mvr"` and
   `get_values()["mvr_dir"] == "D:/mvr"`; `set_locked(True)` -> the `mvr_dir` entry and
   `_mvr_browse_button` have state "disabled".
3. `test_export_target`: link `p.csv`; `_export_mvr()`; set `mvr_dir` to `str(tmp / "out")`;
   `_export_mvr()` -> `self.exports == [path.parent / "p.mvr", tmp / "out" / "p.mvr"]`.
4. `test_browse_mvr`: replace `filedialog.askdirectory` with a fake returning `"D:/mvr"`, then
   `""` (restore in `finally`); `_browse_mvr()` twice -> `vars["mvr_dir"].get() == "D:/mvr"`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder
  tests), 3 runs in a row.
- form.py ends at about 550 lines: keep it readable, report the count.
- `modules/recorder/docs/progress.md`: R33 = done, one note line.

## Manual check (the user, after R33)
1. No CSV: the MVR block shows "MVR File -", the tip "Link a patch CSV first", the button grey.
2. Link a valid CSV, empty MVR Folder: "<name>.mvr (next to the patch CSV)", green
   "Ready: N chips, M universes"; Export -> the file next to the CSV, green log line.
   Export again -> "(MVR 1.5, replaced)".
3. Browse... an MVR folder -> the file goes there; restart the recorder: the folder is remembered.
4. A CSV with a letter in X: the patch tip stays green and Start server works; the MVR tip is
   red "Blocked: 1 error(s) in X/Y/Z/U, see log", orange warning lines in the log, button grey.
5. Start server: the MVR folder, Browse and Export are grey; Stop server: active again.
