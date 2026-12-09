# R31 — UI: Export MVR button, version 0.1.3

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 16.4 (R30 is done:
`recorder.core.mvr_export` exists). The form gets an "Export MVR (1.5)" button under
Browse.../Unlink, enabled only with a valid patch CSV; the app writes the file and logs the
result. Version 0.1.3. Use `replace_in_file`.

## Files
- modify `modules/recorder/core/worker.py` (RECORDER_VERSION only)
- modify `modules/recorder/ui/form.py`
- modify `modules/recorder/ui/app.py`
- modify `modules/recorder/tests/test_worker.py` (version 0.1.3)
- modify `modules/recorder/tests/test_form.py`
- modify `modules/recorder/tests/test_app.py` (title 0.1.3 + new tests)
- update `modules/recorder/docs/progress.md`

## Changed tests
- test_worker.py: `RECORDER_VERSION == "0.1.3"`.
- test_app.py: the window title is `"Art-Stream Recorder 0.1.3"`.
- The existing test_form tests (`test_tip_column_aligned` included) must keep passing.

## New tests — all required

test_form.py — new class `TestExportMvr(unittest.TestCase)`, setUp/tearDown like
`TestPatchRow` (temp `p.csv` with `OK` bytes, hidden root, `FormPanel(self.root, good())`,
`form.pack()`), plus `self.exports: list = []` and `self.form.on_export = self.exports.append`.
Helper `state()` = `(str(export_button.cget("state")), str(export_button.cget("cursor")))`.
Import `filedialog` from tkinter in the test file.
1. `test_text`: `EXPORT_MVR_TEXT == "Export MVR (1.5)"` and the button text is the same.
2. `test_state`: manual mode -> `("disabled", "")`; link `p.csv` (`vars["patch_csv"].set`) ->
   `form.patch_path == str(path)` and `("normal", POINTER)`; `set_locked(True)` ->
   `("disabled", "")`; `set_locked(False)` -> `("normal", POINTER)`; write `BAD` to the file
   and `reload_patch()` -> `("disabled", "")`; `_unlink_patch()` -> `patch_path == ""` and
   `("disabled", "")`.
3. `test_export_dialog`: link `p.csv`; replace `filedialog.asksaveasfilename` with a fake that
   records its keyword arguments and returns `str(dir / "x.mvr")` on the first call and `""`
   on the second (restore the original in `finally`); call `form._export_mvr()` twice ->
   `self.exports == [dir / "x.mvr"]` (the cancelled second call adds nothing); the first
   call's kwargs: `initialfile == "p.mvr"`, `initialdir == str(dir)`,
   `defaultextension == ".mvr"`, `filetypes == (("MVR files", "*.mvr"),)`.

test_app.py — two new methods in `PatchAppTests`:
4. `test_export_mvr`: `target = self.dir / "p.mvr"`; `app.export_mvr(target)` is True, the
   file exists, the last log line is `"saved: p.mvr (MVR 1.5): 3 chips, 2 universes"`.
5. `test_export_mvr_errors`: write `b"CHIP_ID,X,Y,Z,U,C\n1,a,0,0,1,1\n"` to the CSV;
   `app.export_mvr(target)` is False, the file does not exist; the log has
   `"patch CSV changed on disk, reloaded"` followed by
   `"patch p.csv: 1 chips, 1 universes (U1), 1 chips/universe"`; the last two log lines are
   `["error: mvr p.mvr not saved: 1 error(s)", "error: mvr: row 2: X 'a' is not a number"]`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder
  tests), 3 runs in a row.
- form.py ends at about 525 lines: keep it readable, report the count.
- `modules/recorder/docs/progress.md`: R31 = done, one note line.

## Manual check (the user, after R31)
1. No CSV linked: "Export MVR (1.5)" is grey.
2. Link a valid patch CSV: the button is active; click -> save dialog in the CSV folder with
   `<csv name>.mvr`; save -> green log line `saved: <name>.mvr (MVR 1.5): N chips, M universes`.
3. Start server: the button turns grey; Stop server: active again.
4. A CSV with a letter in X: export -> red log lines with the row number, no file.
5. UE 5.6: drag the .mvr into the Content Browser -> no version warning; DMX Library with
   `rgbw_chip` (Red/Green/Blue/White) and one patch per chip at the CSV addresses.
