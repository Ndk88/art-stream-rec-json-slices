# C03 — Format version 2: Layout from universe slices, map_struct in meta

## Goal
Implement `modules/common/docs/ARCHITECTURE.md` section 5.1 (format spec: `docs/JSON-SPEC.md`,
sections 3.1, 3.3 and 6). `Layout` becomes a tuple of `UniverseSlice`s plus the map source;
`make_layout` keeps its signature and builds slices; new `layout_from_struct`; `build_meta`
writes `map_u_c`, `map_src`, `map_src_sha`, `map_struct` instead of `map_s_u`, `map_s_c`,
`map_c_p_u`. Use `replace_in_file`.

`validate.py` is NOT part of this task (C04): after C03 some tests in `test_validate.py`
fail, that is expected. Run only `test_format.py` for acceptance.

## Files
- modify `modules/common/format.py`
- modify `modules/common/tests/test_format.py`
- update `modules/common/docs/progress.md`

## Changes in existing tests (test_format.py)
- `test_make_layout_slices`: delete the line `self.assertEqual(layout.chips_per_universe, 128)`;
  add `self.assertEqual(layout.chips, 300)`. Everything else stays.
- `test_build_meta`: unchanged (it compares `tuple(meta)` with the new META_KEYS).

## New tests — all required (test_format.py)
1. `test_layout_from_struct`: `layout_from_struct([(1, 1, 101), (2, 1, 82), (5, 9, 3)], "p.csv", "ab")`:
   `universe_slices() == [UniverseSlice(1, 0, 101, 0), UniverseSlice(2, 101, 82, 0), UniverseSlice(5, 183, 3, 8)]`,
   `chips == 186`, `universes == 3`, `stride == 744`, `source == "p.csv"`, `source_sha == "ab"`.
   `layout_from_struct([(0, 1, 128)])` has source and source_sha `MAP_SRC_MANUAL` (`"manual"`).
2. `test_layout_from_struct_errors`: each of these raises `ValueError`:
   `[]`, `[(-1, 1, 1)]`, `[(32768, 1, 1)]`, `[(1, 1, 1), (1, 1, 1)]`, `[(2, 1, 1), (1, 1, 1)]`,
   `[(0, 0, 1)]`, `[(0, 510, 1)]`, `[(0, 1, 0)]`, `[(0, 1, 129)]`, `[(0, 2, 128)]`.
   `[(0, 509, 1)]` and `[(32767, 1, 128)]` do not raise.
3. `test_make_layout_is_manual`: `make_layout(300, 0, 1, 0)` has `source == source_sha == "manual"`
   and equals `layout_from_struct([(0, 1, 128), (1, 1, 128), (2, 1, 44)])`.
4. `test_build_meta_map`: `build_meta` with `layout_from_struct([(1, 1, 101), (2, 1, 82)], "p.csv", "f" * 64)`,
   fps 60, `plan_parts(10, 10)`: `meta["fr_v"] == "2"`, `meta["chips_c"] == "183"`,
   `meta["seq_f_s"] == "732"`, `meta["map_c_p_c"] == "4"`, `meta["map_u_c"] == "2"`,
   `meta["map_src"] == "p.csv"`, `meta["map_src_sha"] == "f" * 64`,
   `meta["map_struct"] == [{"u": "1", "c": "1", "n": "101", "f": "0"}, {"u": "2", "c": "1", "n": "82", "f": "101"}]`;
   with `make_layout(300, 0, 1, 0)` instead: `map_src == map_src_sha == "manual"` and
   `map_struct[2] == {"u": "2", "c": "1", "n": "44", "f": "256"}`.
   Also: `"map_s_u" not in meta`, `"map_s_c" not in meta`, `"map_c_p_u" not in meta`.

## Acceptance
- `python -m unittest discover -s modules/common/tests -t modules -p test_format.py -v` passes
  (only test_format.py; test_validate.py is fixed in C04).
- `format.py` may end above 250 lines (about 330): keep it readable, report the count.
- `modules/common/docs/progress.md`: C03 = done, one note line.
