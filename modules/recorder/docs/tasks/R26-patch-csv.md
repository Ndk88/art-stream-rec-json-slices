# R26 — Core: patch CSV reader (new core/patch_csv.py)

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 15.1: a new pure module that
reads the lighting patch CSV, checks it and builds a per-universe `Layout`, plus the text
helpers for the tip and the log. Common C03/C04 are done (`layout_from_struct`,
`UniverseSlice`, `Layout.source`/`source_sha` exist in `common.format`).
Nothing else uses the module yet (R27-R29). New files: use `write_to_file`.

## Files
- create `modules/recorder/core/patch_csv.py`
- create `modules/recorder/tests/test_patch_csv.py`
- update `modules/recorder/docs/progress.md`

## New tests — all required (test_patch_csv.py)
Helper in the test file: `P(text) = parse_patch(text.encode("utf-8"), "p.csv")` (bytes are
passed as they are). `H = "CHIP_ID,X,Y,Z,U,C"`.

1. `test_good_patch`: `data = f"{H},Name\n1,0,0,0,1,1,RGBW\n2,0,0,0,1,5,RGBW\n3,0,0,0,2,1,RGBW\n"`:
   `layout.universe_slices() == [UniverseSlice(1, 0, 2, 0), UniverseSlice(2, 2, 1, 0)]`,
   `name == "p.csv"`, `sha256 == hashlib.sha256(data).hexdigest()`, `layout.source == "p.csv"`,
   `layout.source_sha == sha256`, `errors == ()`, `error_count == 0`,
   `warnings == ("ignored columns: Name",)`.
2. `test_semicolon_bom_crlf`: bytes `b"\xef\xbb\xbfCHIP_ID;X;Y;Z;U;C\r\n1;45,32;0;0;1;1\r\n2;0;0;0;1;5\r\n3;0;0;0;2;1\r\n;;;;;\r\n"`
   give the same slices as test 1 and `warnings == ()` (decimal comma in X is fine, the
   all-blank last row is skipped).
3. `test_header_errors`: `"chip_id,X,Y,Z,U,C\n1,0,0,0,1,1\n"` ->
   `errors == ("row 1: the first columns must be CHIP_ID, X, Y, Z, U, C (found: chip_id, X, Y, Z, U, C)",)`
   and `layout is None`; `"CHIP_ID,X,Y,U,C\n"` -> `(found: CHIP_ID, X, Y, U, C)`.
4. `test_file_errors`: `b""` -> `("file is empty",)`; `b"\n"` -> `("file is empty",)`;
   `b"\xff"` -> `("file is not UTF-8",)`.
5. `test_value_errors`: `f"{H}\n1,0,0,0,1,1\nx,0,0,0,1,5\n3,0,0,0,1\n4,0,0,0,40000,1\n5,0,0,0,1,510\n6,0,0,0,-1,1.5\n"` ->
   `errors == ("row 3: CHIP_ID 'x' is not an integer", "row 4: expected at least 6 columns, found 5",
   "row 5: U 40000 must be in 0..32767", "row 6: C 510 must be in 1..509",
   "row 7: U '-1' is not an integer", "row 7: C '1.5' is not an integer")`, `error_count == 6`.
6. `test_structure_errors`: `f"{H}\n1,0,0,0,1,1\n2,0,0,0,1,5\n4,0,0,0,1,9\n5,0,0,0,1,17\n6,0,0,0,2,1\n7,0,0,0,1,1\n"` ->
   `errors == ("row 4: CHIP_ID 4, expected 3", "row 5: C 17, expected 13 (4 channels per chip)",
   "row 7: U 1 after U 2, universes must go up")`, `layout is None`.
7. `test_no_rows`: `f"{H}\n"` and `f"{H}\n\n,,,,,\n"` -> `("no chip rows",)`.
8. `test_error_cap`: header + 60 rows `"x,0,0,0,1,1"` -> `error_count == 60`, `len(errors) == 50`.
9. `test_unused_universes`: universes 1, 3, 5 (one chip each, C1, CHIP_ID 1..3) ->
   `warnings == ("universes not used: U2, U4",)` and the layout exists; universes 1 and 13 ->
   `("universes not used: U2, U3, U4, U5, U6, U7, U8, U9, U10, U11 and 1 more",)`.
10. `test_read_patch`: inside `tempfile.TemporaryDirectory()`, write the bytes of test 1 to
    `p.csv`: `read_patch(path)` equals `parse_patch(data, "p.csv")`. A missing `missing.csv`:
    `name == "missing.csv"`, `sha256 == ""`, `layout is None`, `errors[0].startswith("cannot read file: ")`.
11. `test_summary`: `patch_summary(layout_from_struct([(1, 1, 101), (2, 1, 82)]))` ==
    `"183 chips, 2 universes (U1-U2), 82-101 chips/universe"`;
    `patch_summary(layout_from_struct([(1, 1, 112)]))` == `"112 chips, 1 universes (U1), 112 chips/universe"`.
12. `test_tip_and_log_ok`: `P(f"{H},Name\n1,0,0,0,1,1,RGBW\n2,0,0,0,1,5,RGBW\n3,0,0,0,3,9,RGBW\n")`:
    `patch_tip(r) == "3 chips, 2 universes (U1-U3), 1-2 chips/universe | 2 warning(s), see log"`;
    `patch_log_lines(r) == ["patch p.csv: 3 chips, 2 universes (U1-U3), 1-2 chips/universe",
    "patch: U1: 2 chips, C1-C8", "patch: U3: 1 chips, C9-C12",
    "warning: patch: ignored columns: Name", "warning: patch: universes not used: U2"]`.
13. `test_tip_and_log_errors`: `P(f"{H}\n1,0,0,0,1,1\n3,0,0,0,1,9\n")`:
    `patch_tip(r) == "row 3: CHIP_ID 3, expected 2 (+1 more, see log)"`;
    `patch_log_lines(r) == ["error: patch p.csv: 2 error(s)", "error: patch: row 3: CHIP_ID 3, expected 2",
    "error: patch: row 3: C 9, expected 5 (4 channels per chip)"]`.
    Header + 52 rows `"x,0,0,0,1,1"`: `patch_tip` ends with `" (+51 more, see log)"`,
    `len(patch_log_lines(r)) == 52` and its last line is `"error: patch: 2 more not shown"`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -p test_patch_csv.py -v` passes.
- Do NOT try to fix other recorder tests: after C03 the old `summary_line` uses the removed
  `Layout.chips_per_universe`, so test_fields / test_form / test_app fail until R27. That is
  expected and is R27's job.
- `modules/recorder/docs/progress.md`: R26 = done, one note line.
