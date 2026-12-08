# R29 — UI: app logs the patch, re-reads it at Start server

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 15.4 (R26 - R28 are done:
`patch_log_lines`, `FormPanel.patch`, `on_patch`, `reload_patch`, `validate_form(values, patch)`).
The app logs the loaded patch (summary, one line per universe, warnings, or the errors),
logs an unlink, re-reads the CSV at Start server and passes the patch to validation and
`parse_form`. Use `replace_in_file`.

## Files
- modify `modules/recorder/ui/app.py`
- modify `modules/recorder/tests/test_app.py`
- update `modules/recorder/docs/progress.md`

## New tests — all required (test_app.py)
New class `PatchAppTests(unittest.TestCase)` (do NOT subclass AppTests: its tests expect an
empty log). Its setUp is AppTests.setUp with two additions before `RecorderApp(...)` is
created: write `self.dir / "p.csv"` with `OK` bytes and put `"patch_csv": str(that path)`
into the settings values. tearDown and the `log()` helper are the same as in AppTests.
Bytes: `OK`, `SAME`, `BAD` exactly as in R28 (`test_form.py`).
1. `test_patch_logged_at_start`: the first three log lines are
   `["patch p.csv: 3 chips, 2 universes (U1-U2), 1-2 chips/universe", "patch: U1: 2 chips, C1-C8",
   "patch: U2: 1 chips, C1-C4"]`; `server_button.kind == READY`.
2. `test_unlink_logged`: `app.form._unlink_patch()` -> the last log line is
   `"patch CSV unlinked: manual mapping"`.
3. `test_unchanged_on_start`: `start_server()` is True and the log has no line
   `"patch CSV changed on disk, reloaded"`.
4. `test_changed_on_start`: write SAME to the file; `start_server()` is True; the log has
   `"patch CSV changed on disk, reloaded"` and the next line is
   `"patch p.csv: 2 chips, 2 universes (U1-U2), 1 chips/universe"`;
   `app.worker.config.layout.chips == 2` and `app.worker.config.layout.source == "p.csv"`.
5. `test_bad_on_start`: write BAD to the file; `start_server()` is False; the log contains
   `"error: patch: row 2: CHIP_ID 2, expected 1"` and its last line is
   `"fix the highlighted fields first"`; after `app._update_buttons()` the server button kind
   is LOCKED.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R29 = done, one note line.

## Manual check (the user, after R29)
1. Start the recorder with no CSV: the form looks like 0.1.1 plus the "Patch CSV" row.
2. Browse... -> a valid patch CSV: green tip, Chips Count / Start Universe / Start Channel grey
   with CSV values, Chips Per Universe "from CSV"; the log lists every universe.
3. A CSV with a wrong row: red tip with the row number, log lists the errors, Start server grey.
4. Unlink: the old manual values come back.
5. Record with a CSV from TouchDesigner/send_test, unpack: meta.json has `"fr_v":"2"`,
   `map_src` = the CSV name, `map_src_sha`, `map_struct` with one entry per universe.
