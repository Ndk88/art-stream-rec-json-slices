# R34 — MVR always next to the patch CSV (no folder choice)

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 16.7. The MVR folder field, its
Browse button and the `mvr_dir` setting go away: the .mvr is always written next to the
patch CSV. The MVR block becomes two rows: "Path" with the short path and Export MVR on the
right, then the status tip under them. Also drop the unused `MAX_PATCH_ERRORS` import in
mvr_export.py. Use `replace_in_file`.

## Files
- modify `modules/recorder/core/mvr_export.py`
- modify `modules/recorder/core/fields.py` (delete the `mvr_dir` DEFAULTS key)
- modify `modules/recorder/ui/form.py`
- modify `modules/recorder/tests/test_mvr_export.py`
- modify `modules/recorder/tests/test_fields.py`
- modify `modules/recorder/tests/test_form.py`
- update `modules/recorder/docs/progress.md`

## Changed tests
test_fields.py:
- `test_compression`: `list(DEFAULTS)[-2] == "compression"` (back to -2).
- `test_patch_key`: `list(DEFAULTS)[-1] == "patch_csv"`, `DEFAULTS["patch_csv"] == ""`
  (no `mvr_dir` lines).

test_mvr_export.py (`TestTargetAndStatus`):
1. `test_mvr_target`: `mvr_target("") is None`; `mvr_target("  ") is None`;
   `mvr_target("C:/shows/crystal.csv") == Path("C:/shows/crystal.mvr")`;
   `mvr_target(" C:/shows/crystal.csv ") == Path("C:/shows/crystal.mvr")`.
2. `test_mvr_file_text`: `mvr_file_text("") == "-"`;
   `mvr_file_text("C:/ArtStream/csv_tests/crystal.csv") == ".../csv_tests/crystal.mvr"`;
   `mvr_file_text("crystal.csv") == "crystal.mvr"`.

test_form.py (`TestExportMvr`): delete `test_browse_mvr`; replace two tests:
3. `test_mvr_block`: the column-0 labels of the "MVR" block are `["Path"]`;
   `mvr_file_var.get() == "-"`; link `p.csv` -> `f".../{path.parent.name}/p.mvr"`;
   `export_button.grid_info()` row 0, column 2; `mvr_tip.grid_info()` row 1, column 1,
   columnspan 2 (compare as ints); `"mvr_dir" not in form.get_values()`.
4. `test_export_target`: `_export_mvr()` without a CSV adds nothing; link `p.csv`,
   `_export_mvr()` -> `self.exports == [path.parent / "p.mvr"]`.
`test_state` and `test_text` stay as they are.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder
  tests), 3 runs in a row.
- `modules/recorder/docs/progress.md`: R34 = done, one note line.

## Manual check (the user, after R34)
1. The MVR block: "Path  .../<csv folder>/<name>.mvr  [Export MVR (1.5)]", the tip under it.
2. Export -> the .mvr appears next to the CSV, green log line; again -> "(MVR 1.5, replaced)".
3. An old settings.json with "mvr_dir" still loads (the key is ignored and dropped on save).
