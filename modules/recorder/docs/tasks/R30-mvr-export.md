# R30 — Core: MVR export (new core/mvr_export.py) + csv_rows

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` sections 16.1 - 16.3: a new pure module that
turns the patch CSV into an MVR file (scene + one generated GDTF), plus the small
`csv_rows` helper in `patch_csv.py`. Nothing uses the module yet (R31). New files: use
`write_to_file`; `patch_csv.py` and `test_patch_csv.py`: `replace_in_file`.

## Files
- modify `modules/recorder/core/patch_csv.py` (add `csv_rows`, use it in `parse_patch` step 2)
- modify `modules/recorder/tests/test_patch_csv.py`
- create `modules/recorder/core/mvr_export.py`
- create `modules/recorder/tests/test_mvr_export.py`
- update `modules/recorder/docs/progress.md`

## New tests — all required

test_patch_csv.py — new class `TestCsvRows`:
1. `test_csv_rows`: `csv_rows("a;b;c,d\n1;2;3\n") == [["a", "b", "c,d"], ["1", "2", "3"]]`;
   `csv_rows("a,b;c\r\n1,2\r\n") == [["a", "b;c"], ["1", "2"]]`; `csv_rows("") == []`.

test_mvr_export.py — constants at the top of the file:
```python
H = "CHIP_ID,X,Y,Z,U,C"
OK = f"{H},Name\n1,4532,11284,4385,1,1,RGBW\n2,0.5,-2,3,1,5,RGBW\n3,1,2,3,2,1,RGBW\n".encode()
POINTS = [ChipPoint(1, 4532.0, 11284.0, 4385.0, 1, 1), ChipPoint(2, 0.5, -2.0, 3.0, 1, 5),
          ChipPoint(3, 1.0, 2.0, 3.0, 2, 1)]
```
Parse XML in tests with `xml.etree.ElementTree.fromstring`, zips with `zipfile.ZipFile(io.BytesIO(...))`.

2. `test_version`: `MVR_VERSION_TEXT == "1.5"`.
3. `test_absolute_address`: (1,1) -> 1, (1,5) -> 5, (2,1) -> 513, (20,301) -> 10029.
4. `test_make_uuid`: `make_uuid("crystal", "fixture", 1, 1)` is equal for two calls, differs
   from `make_uuid("crystal", "fixture", 1, 5)`, is upper case and 36 characters long.
5. `test_chip_points_ok`: `chip_points(OK, "p.csv") == (POINTS, [])`.
6. `test_semicolon_decimal_comma`: bytes
   `b"\xef\xbb\xbfCHIP_ID;X;Y;Z;U;C\r\n1;45,32;0;-1,5;1;1\r\n;;;;;\r\n"` ->
   `([ChipPoint(1, 45.32, 0.0, -1.5, 1, 1)], [])`.
7. `test_patch_errors`: `f"{H}\n2,0,0,0,1,1\n"` -> `([], ["patch: row 2: CHIP_ID 2, expected 1"])`.
8. `test_xyz_errors`: `f"{H}\n1,a,0,0,0,1\n2,0,,nan,0,5\n3,0,0,inf,1,1\n"` ->
   `([], ["row 2: X 'a' is not a number", "row 2: U 0, MVR universes start at 1",
   "row 3: Y '' is not a number", "row 3: Z 'nan' is not a number",
   "row 3: U 0, MVR universes start at 1", "row 4: Z 'inf' is not a number"])`.
9. `test_scene`: `root = fromstring(scene_xml(POINTS, "p", "0.1.3"))`:
   `root.tag == "GeneralSceneDescription"`; `root.attrib == {"verMajor": "1", "verMinor": "5",
   "provider": "ArtStreamRecorder", "providerVersion": "0.1.3"}`;
   layers `root.findall("Scene/Layers/Layer")` have names `["U1", "U2"]`, the first one has
   uuid `make_uuid("p", "layer", 1)` and 2 `ChildList/Fixture`s;
   fixtures `list(root.iter("Fixture"))`: names `["chip 1", "chip 2", "chip 3"]`; the third
   uuid is `make_uuid("p", "fixture", 2, 1)`; Matrix texts of the first two:
   `"{1,0,0}{0,1,0}{0,0,1}{4532.000,11284.000,4385.000}"` and
   `"{1,0,0}{0,1,0}{0,0,1}{0.500,-2.000,3.000}"`; `Addresses/Address` texts `["1", "5", "513"]`,
   the first has `break="0"`; every fixture has GDTFSpec `"rgbw_chip.gdtf"`, GDTFMode `"Mode"`,
   UnitNumber `"0"`; FixtureID and FixtureIDNumeric texts are `["1", "2", "3"]`.
10. `test_gdtf`: `root = fromstring(gdtf_description())`: `DataVersion == "1.1"`; FixtureType
    Name `"rgbw_chip"`; `DMXModes/DMXMode` Name `"Mode"`; its `DMXChannels/DMXChannel` Offsets
    `["1", "2", "3", "4"]`, their `LogicalChannel` Attributes
    `["ColorAdd_R", "ColorAdd_G", "ColorAdd_B", "ColorAdd_W"]`, their
    `LogicalChannel/ChannelFunction` Names `["Red", "Green", "Blue", "White"]`;
    `AttributeDefinitions/Attributes/Attribute` Names = the four ColorAdd names.
11. `test_mvr_zip`: `data = mvr_bytes(POINTS, "p", "0.1.3")`: namelist
    `[MVR_SCENE_FILE, GDTF_FILE]`; the scene entry equals `scene_xml(POINTS, "p", "0.1.3")`;
    the GDTF entry is a zip with namelist `["description.xml"]` equal to `gdtf_description()`;
    a second `mvr_bytes(...)` call gives the same bytes.
12. `test_export_ok` (in `tempfile.TemporaryDirectory()`, CSV `p.csv` = OK, target `out.mvr`):
    `export_mvr(csv, target, "0.1.3")` -> `(name, chips, universes, errors, error_count) ==
    ("out.mvr", 3, 2, (), 0)`; the target bytes equal `mvr_bytes(POINTS, "p", "0.1.3")`; the
    folder holds only `out.mvr` and `p.csv`; `mvr_log_lines(result) ==
    ["saved: out.mvr (MVR 1.5): 3 chips, 2 universes"]`.
13. `test_export_errors`: CSV `f"{H}\n1,a,0,0,1,1\n2,0,0,b,1,5\n"` -> chips 0, universes 0,
    error_count 2, the target does not exist; `mvr_log_lines(result) ==
    ["error: mvr out.mvr not saved: 2 error(s)", "error: mvr: row 2: X 'a' is not a number",
    "error: mvr: row 3: Z 'b' is not a number"]`.
14. `test_error_cap`: CSV = H + rows `f"{i},a,0,0,1,{4 * i - 3}"` for i in 1..52 ->
    `error_count == 52`, `len(errors) == 50`; `mvr_log_lines` has 52 lines, the last is
    `"error: mvr: 2 more not shown"`.
15. `test_missing_csv`: `export_mvr(dir / "missing.csv", target, "0.1.3")` -> error_count 1,
    `errors[0].startswith("cannot read file: ")`.
16. `test_cannot_write`: CSV = OK, target `dir / "no" / "out.mvr"` (folder does not exist) ->
    error_count 1, `errors[0].startswith("cannot write file: ")`, the folder holds only `p.csv`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder
  tests, the old patch_csv tests included).
- `modules/recorder/docs/progress.md`: R30 = done, one note line.
