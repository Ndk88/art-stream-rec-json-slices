# C04 — Validation of format version 2

## Goal
Implement `modules/common/docs/ARCHITECTURE.md` sections 5.2 and 5.3 (C03 is done:
`META_KEYS`, `MAP_SRC_MANUAL`, `layout_from_struct`, the new `build_meta`). `validate_meta`
accepts only `fr_v` "2", checks `map_u_c`, `map_src`, `map_src_sha` and the new
`map_struct` list. Messages are part of the API: write them exactly. Use `replace_in_file`.

## Files
- modify `modules/common/validate.py`
- modify `modules/common/tests/test_validate.py`
- update `modules/common/docs/progress.md`

## Changes in existing tests (test_validate.py)
`good_doc()` stays (it uses `make_layout(300, 0, 1, 0)`, so its map_struct has 3 entries:
`{"u":"0","c":"1","n":"128","f":"0"}`, `{"u":"1","c":"1","n":"128","f":"128"}`,
`{"u":"2","c":"1","n":"44","f":"256"}`, and map_src / map_src_sha are "manual").

In `test_validate_meta_single_changes`:
- `("fr_v", "2", "meta: fr_v must be '1'")` becomes `("fr_v", "1", "meta: fr_v must be '2'")`.
- DELETE the three cases for `map_s_c`, `map_c_p_u` and `map_u_c` ("... must equal ceil(...)").
- ADD these cases (key, value, message):
  - `("map_u_c", "0", "meta: map_u_c must be >= 1")`
  - `("map_u_c", "2", "meta: map_struct has 3 universes, map_u_c is 2")`
  - `("map_src", "", "meta: map_src must not be empty")`
  - `("map_src_sha", "abc", "meta: map_src_sha must be 'manual' when map_src is 'manual'")`
  - `("map_src", "x.csv", "meta: map_src_sha must be 64 lowercase hex characters")`

## New tests — all required (test_validate.py)
1. `test_validate_meta_map_source`: with `map_src = "x.csv"` and `map_src_sha = "a" * 64` the doc
   is valid (`[]`); with `map_src_sha = "A" * 64` ->
   `["meta: map_src_sha must be 64 lowercase hex characters"]`; `map_src = 5` ->
   `["meta: 'map_src' must be a string"]`.
2. `test_validate_meta_struct`: each case changes `good_doc()` once and expects exactly this list:
   - `map_struct = []` -> `["meta: 'map_struct' must be a non-empty list"]`
   - `map_struct = "x"` -> the same message (a list key is not checked for "must be a string")
   - `map_struct[0]["u"] = 0` (int) -> `["meta: map_struct 0 must have string keys u, c, n, f"]`
   - `map_struct[0]["x"] = "1"` (extra key) -> the same message
   - `map_struct[0]["u"] = "32768"` -> `["meta: map_struct 0 u must be in 0..32767"]`
   - `map_struct[1]["u"] = "0"` -> `["meta: map_struct 1 u must be greater than 0"]`
   - `map_struct[0]["c"] = "510"` -> `["meta: map_struct 0 c must be in 1..509"]`
   - `map_struct[0]["n"] = "129"` -> `["meta: map_struct 0 n must be in 1..128"]`
   - `map_struct[0]["c"] = "2"` -> `["meta: map_struct 0 n must be in 1..127"]`
   - `map_struct[1]["f"] = "127"` -> `["meta: map_struct 1 f must be 128"]`
   - the last entry removed -> `["meta: map_struct has 2 universes, map_u_c is 3"]`
   - `map_struct[2]["n"] = "45"` -> `["meta: map_struct covers 301 chips, chips_c is 300"]`
   - `del meta["map_struct"]` -> `["meta: missing key 'map_struct'"]`
3. `test_validate_meta_patch_layout`: a doc built like `good_doc()` but with
   `layout_from_struct([(1, 1, 101), (2, 1, 82), (5, 9, 3)], "p.csv", "0" * 64)` and
   `plan_parts(9000, 3600)` is valid (`[]`), also after `json.loads(json.dumps(doc))`.

## Acceptance
- `python -m unittest discover -s modules/common/tests -t modules -v` passes (all common tests).
- `modules/common/docs/progress.md`: C04 = done, one note line.
