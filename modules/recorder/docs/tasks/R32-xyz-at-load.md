# R32 — Core: X/Y/Z at CSV load, export from the loaded patch, mvr_dir

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 16.5. X/Y/Z are read when the patch
CSV is loaded (`parse_patch` step 7): their errors block only the MVR export, never
recording. `export_mvr` takes the loaded `PatchResult` instead of reading the CSV, reports
an overwritten file, and gets the helpers for the MVR block of R33. New setting `mvr_dir`.
The form does not change in this task (R33). Use `replace_in_file`.

## Files
- modify `modules/recorder/core/patch_csv.py`
- modify `modules/recorder/core/mvr_export.py`
- modify `modules/recorder/core/fields.py` (DEFAULTS only)
- modify `modules/recorder/ui/app.py` (`export_mvr` only)
- modify `modules/recorder/tests/test_patch_csv.py`
- modify `modules/recorder/tests/test_mvr_export.py`
- modify `modules/recorder/tests/test_fields.py`
- modify `modules/recorder/tests/test_app.py`
- update `modules/recorder/docs/progress.md`

## Changed tests
- test_fields.py `test_compression`: `list(DEFAULTS)[-3] == "compression"` (was -2).
- test_fields.py `test_patch_key`: `list(DEFAULTS)[-2:] == ["patch_csv", "mvr_dir"]`,
  `DEFAULTS["patch_csv"] == ""`, `DEFAULTS["mvr_dir"] == ""` (rest of the test unchanged).
- test_mvr_export.py: delete the class `TestChipPoints` (its checks move to test_patch_csv);
  do not import `chip_points` any more; add `from recorder.core.patch_csv import parse_patch`
  and the helper `P(data: bytes)` = `parse_patch(data, "p.csv")`. The class `TestExport`
  is replaced by the tests 7 - 12 below (`test_missing_csv` is deleted: export no longer
  reads a file). TestHelpers and TestXml stay as they are.
- test_app.py `test_export_mvr_errors`: after the line `"patch CSV changed on disk, reloaded"`
  the log is exactly
  `["patch p.csv: 1 chips, 1 universes (U1), 1 chips/universe", "patch: U1: 1 chips, C1-C4",
  "warning: mvr export blocked: 1 error(s) in X/Y/Z/U", "warning: mvr: row 2: X 'a' is not a number",
  "error: mvr p.mvr not saved: 1 error(s)", "error: mvr: row 2: X 'a' is not a number"]`
  (compare `lines[index + 1:]`).

## New tests — all required

test_patch_csv.py — import `ChipPoint, chip_points` too; new class `TestChipPoints`
(uses the existing `P(text)` and `H` of the file):
1. `test_points`: `P(f"{H},Name\n1,4532,11284,4385,1,1,RGBW\n2,0.5,-2,3,1,5,RGBW\n3,1,2,3,2,1,RGBW\n")`:
   `points == (ChipPoint(1, 4532.0, 11284.0, 4385.0, 1, 1), ChipPoint(2, 0.5, -2.0, 3.0, 1, 5),
   ChipPoint(3, 1.0, 2.0, 3.0, 2, 1))`, `mvr_errors == ()`, `mvr_error_count == 0`.
2. `test_semicolon_decimal_comma`: `parse_patch(b"\xef\xbb\xbfCHIP_ID;X;Y;Z;U;C\r\n1;45,32;0;-1,5;1;1\r\n;;;;;\r\n", "p.csv").points
   == (ChipPoint(1, 45.32, 0.0, -1.5, 1, 1),)`.
3. `test_chip_points_errors`: `chip_points(csv_rows(f"{H}\n1,a,0,0,0,1\n2,0,,nan,0,5\n3,0,0,inf,1,1\n"))` ==
   `([], ["row 2: X 'a' is not a number", "row 2: U 0, MVR universes start at 1",
   "row 3: Y '' is not a number", "row 3: Z 'nan' is not a number",
   "row 3: U 0, MVR universes start at 1", "row 4: Z 'inf' is not a number"])`.
4. `test_mvr_errors_keep_layout`: `r = P(f"{H}\n1,a,0,0,1,1\n2,0,0,0,1,5\n")`: `r.layout.chips == 2`,
   `(r.errors, r.error_count) == ((), 0)`, `r.points == ()`,
   `(r.mvr_errors, r.mvr_error_count) == (("row 2: X 'a' is not a number",), 1)`,
   `patch_tip(r) == "2 chips, 1 universes (U1), 2 chips/universe"`, and the last two
   `patch_log_lines(r)` are `["warning: mvr export blocked: 1 error(s) in X/Y/Z/U",
   "warning: mvr: row 2: X 'a' is not a number"]`.
5. `test_mvr_error_cap`: H + rows `f"{i},a,0,0,1,{4 * i - 3}"` for i in 1..52:
   `(mvr_error_count, len(mvr_errors)) == (52, 50)`; the last log line is
   `"warning: mvr: 2 more not shown"`; 52 log lines start with `"warning: mvr"`.
6. `test_no_points_on_patch_errors`: `P(f"{H}\n2,a,0,0,1,1\n")`: layout is None,
   `(points, mvr_errors, mvr_error_count) == ((), (), 0)`.

test_mvr_export.py — `class TestExport` (each test in `tempfile.TemporaryDirectory()`):
7. `test_export_ok`: `export_mvr(P(OK), d / "out.mvr", "0.1.3")` ->
   `(name, chips, universes, errors, error_count, replaced) == ("out.mvr", 3, 2, (), 0, False)`;
   the file bytes equal `mvr_bytes(POINTS, "p", "0.1.3")`; the folder holds only `out.mvr`;
   `mvr_log_lines(result) == ["saved: out.mvr (MVR 1.5): 3 chips, 2 universes"]`.
8. `test_export_replaced`: write `b"old"` to the target first -> `replaced` is True, the file
   bytes equal `mvr_bytes(POINTS, "p", "0.1.3")`, log
   `["saved: out.mvr (MVR 1.5, replaced): 3 chips, 2 universes"]`.
9. `test_export_mvr_errors`: `P(f"{H}\n1,a,0,0,1,1\n2,0,0,b,1,5\n".encode())` ->
   `(chips, universes, error_count) == (0, 0, 2)`, no file, log
   `["error: mvr out.mvr not saved: 2 error(s)", "error: mvr: row 2: X 'a' is not a number",
   "error: mvr: row 3: Z 'b' is not a number"]`.
10. `test_export_patch_errors`: `P(f"{H}\n2,0,0,0,1,1\n".encode())` ->
    `errors == ("patch: row 2: CHIP_ID 2, expected 1",)`, `error_count == 1`, no file.
11. `test_error_cap`: H + rows `f"{i},a,0,0,1,{4 * i - 3}"` for i in 1..52 ->
    `error_count == 52`, `len(errors) == 50`, 52 log lines, the last
    `"error: mvr: 2 more not shown"`.
12. `test_cannot_write`: target `d / "no" / "out.mvr"` -> error_count 1,
    `errors[0].startswith("cannot write file: ")`, the folder stays empty.

test_mvr_export.py — new `class TestTargetAndStatus`:
13. `test_mvr_target`: `mvr_target("", "") is None`; `mvr_target("D:/mvr", "  ") is None`;
    `mvr_target("", "C:/shows/crystal.csv") == Path("C:/shows/crystal.mvr")`;
    `mvr_target(" D:/mvr ", "C:/shows/crystal.csv") == Path("D:/mvr/crystal.mvr")`.
14. `test_mvr_file_text`: `("", "") -> "-"`; `("", "C:/shows/crystal.csv") ->
    "crystal.mvr (next to the patch CSV)"`; `("D:/mvr", "C:/shows/crystal.csv") -> "crystal.mvr"`.
15. `test_mvr_status`: None -> `("Link a patch CSV first", "normal")`;
    `P(f"{H}\n2,0,0,0,1,1\n".encode())` -> `("Fix the patch CSV errors first", "error")`;
    `P(f"{H}\n1,a,0,0,1,1\n2,0,0,b,1,5\n".encode())` -> `("Blocked: 2 error(s) in X/Y/Z/U, see log", "error")`;
    `P(OK)` -> `("Ready: 3 chips, 2 universes", "ok")`.

test_app.py — two new methods in `PatchAppTests`:
16. `test_export_mvr_replaced`: `app.export_mvr(target)` twice is True both times; the last
    log line is `"saved: p.mvr (MVR 1.5, replaced): 3 chips, 2 universes"`.
17. `test_xyz_errors_do_not_block_recording`: write `b"CHIP_ID,X,Y,Z,U,C\n1,a,0,0,1,1\n"` to the
    CSV; `app.start_server()` is True; the log contains
    `"warning: mvr export blocked: 1 error(s) in X/Y/Z/U"`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder
  tests; the form still has the R31 button and dialog, R33 changes it).
- `modules/recorder/docs/progress.md`: R32 = done, one note line.
