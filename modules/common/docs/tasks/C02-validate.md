# C02 — JSON v1 validation module

## Goal
Implement `common/validate.py` exactly as specified in `modules/common/docs/ARCHITECTURE.md`
section 4. Functions return lists of error strings and never raise on bad data.
Error messages are part of the API: copy them character by character.

## Files
- create `modules/common/validate.py`
- create `modules/common/tests/test_validate.py`
- update `modules/common/docs/progress.md`

Do NOT modify `format.py` or `protocol.py`. Import what you need from `common.format`
(`META_KEYS`, `DEBUG_KEYS`, `PART_NAME_RE`, `META_FILE`, `max_chips_per_universe`,
`part_file_name`, ...) and `CHANNELS_PER_CHIP` from `common.protocol`.

## Implementation hints
- `validate_meta` runs in stages and returns early after a stage with errors (ARCHITECTURE 4.1).
  Write it as a short main function plus private helpers (`_to_int`, `_validate_parts`,
  `_check_frame`) so each stays small.
- `_check_frame(item, stride) -> str | None` returns the error text without the prefix.
- Value check: `try: bytes(d) except (TypeError, ValueError): ...`. Do not loop over values.
- Keep the file under 250 lines.

## Test helper (put in test_validate.py)
```python
def good_doc() -> dict:
    info = ShowInfo("Inst", "tag", "Show", 1)
    meta = build_meta(info, make_layout(300, 0, 1, 0), 60, plan_parts(9000, 3600),
                      "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b", "2026-11-30T14:32:10+03:00", "0.1.0")
    return {"meta": meta, "debug": build_debug({}, "")}
```
Each test builds a fresh `good_doc()` and changes one thing.

## Tests (modules/common/tests/test_validate.py) — all required
1. `validate_meta(good_doc()) == []`, also after `json.loads(json.dumps(good_doc()))`.
2. Shape (subTest): `None`, `[]`, `{"meta": {}}`, `{"debug": {}}`, `{"meta": [], "debug": {}}` ->
   exactly `["meta.json: must be an object with 'meta' and 'debug' objects"]`.
3. Delete meta "seq_fps", set meta "chips_c" to int 300, delete debug "lost_packets" ->
   exactly `["meta: 'chips_c' must be a string", "meta: missing key 'seq_fps'",
   "debug: missing key 'lost_packets'"]`.
4. Single changes (subTest), the message must be IN the result:
   | key | value | message |
   |---|---|---|
   | fl_f | "zip" | `meta: fl_f must be 'json'` |
   | fr_v | "2" | `meta: fr_v must be '1'` |
   | seq_v | "1.0" | `meta: 'seq_v' is not an integer` |
   | chips_c | "0300" | `meta: 'chips_c' is not an integer` |
   | seq_fps | " 60" | `meta: 'seq_fps' is not an integer` |
   | seq_fps | "61" | `meta: seq_fps must be in 1..60` |
   | map_c_p_c | "3" | `meta: map_c_p_c must be 4` |
   | seq_f_s | "1204" | `meta: seq_f_s must equal chips_c * 4` |
   | map_s_c | "510" | `meta: map_s_c must be in 1..509` |
   | map_c_p_u | "129" | `meta: map_c_p_u must be in 1..128` |
   | map_u_c | "2" | `meta: map_u_c must equal ceil(chips_c / map_c_p_u)` |
   | seq_d | "150.0" | `meta: seq_d must equal seq_f / seq_fps with 3 decimals` |
   | seq_f | "9001" | `meta: seq_d must equal seq_f / seq_fps with 3 decimals` |
5. Parts (subTest), replace `meta["parts"]`, result must EQUAL `[message]`:
   - `[]` -> `meta: 'parts' must be a non-empty list`
   - `[{"file": "seq_slice_0000.json", "first_f": 1, "frames": "9000"}]` ->
     `meta: part 1 must have string keys file, first_f, frames`
   - `[{"file": "seq_slice_0001.json", "first_f": "1", "frames": "9000"}]` ->
     `meta: part 1 file must be 'seq_slice_0000.json'`
   - parts (seq_0001, "1", "3600"), (seq_0002, "3602", "5400") -> `meta: part 2 first_f must be 3601`
   - `[{"file": "seq_slice_0000.json", "first_f": "1", "frames": "0"}]` -> `meta: part 1 frames must be >= 1`
   - `[{"file": "seq_slice_0000.json", "first_f": "1", "frames": "8999"}]` ->
     `meta: parts cover 8999 frames, seq_f is 9000`
6. Part fixture: `a = bytes([1,2,3,4] * 2)`, `b = bytes([255] * 8)`,
   `doc = encode_part([a, a, b, b, a], 8)`; `validate_part(doc, "seq_slice_0000.json", 8, 5) == []`
   (also after a JSON round trip).
7. Part shape (subTest): `None`, `{"seq": {}}`, `{"seq": [], "x": 1}`, `{"d": []}` ->
   `["seq_slice_0000.json: must be an object with only a 'seq' list"]`;
   good doc with frames=6 -> `["seq_slice_0000.json: has 5 frames, expected 6"]`.
8. Frame errors (subTest, deep copy of the fixture, replace one element, result EQUALS `[message]`):
   | index | element | message |
   |---|---|---|
   | 0 | `{}` | `seq_slice_0000.json: frame 1: first frame must be full` |
   | 1 | `{"d": [1]*8, "f": "2"}` | `seq_slice_0000.json: frame 2: must be {} or an object with only a 'd' list` |
   | 1 | `{"d": "AAAA"}` | same as above |
   | 2 | `{"d": [1]*7}` | `seq_slice_0000.json: frame 3: d has 7 values, expected 8` |
   | 3 | `{"d": [1]*7 + [256]}` | `seq_slice_0000.json: frame 4: values must be integers 0..255` |
   | 4 | `{"d": [1]*7 + [-1]}` | `seq_slice_0000.json: frame 5: values must be integers 0..255` |
   | 4 | `{"d": [1]*7 + [0.5]}` | same message as previous row |
   | 4 | `{"d": [1]*7 + ["1"]}` | same message as previous row |
9. Error cap: `doc = {"seq": [{"d": [1]*8}] + [{"d": [1]}] * 30}`,
   `validate_part(doc, "p", 8, 31)` has `MAX_ERRORS + 1` items, last is `"p: too many errors, stopped"`.
10. `validate_zip_listing([("meta.json", 10), ("seq_slice_0000.json", 100)], 10, 1000) == []`.
11. Zip errors (subTest, result EQUALS the list), arguments `(entries, max_files, max_total_bytes)`:
    - `[("seq_slice_0000.json", 1)], 10, 100` -> `["zip: missing meta.json"]`
    - `[("meta.json", 1)], 10, 100` -> `["zip: no part files"]`
    - `[("meta.json", 1), ("seq_slice_0000.json", 1), ("../x.json", 1)], 10, 100` ->
      `["zip: unexpected entry '../x.json'"]`
    - `[("meta.json", 1), ("shows/seq_slice_0000.json", 1)], 10, 100` ->
      `["zip: unexpected entry 'shows/seq_slice_0000.json'", "zip: no part files"]`
    - `[("meta.json", 1), ("seq_slice_0000.json", 1), ("seq_slice_0000.json", 1)], 10, 100` ->
      `["zip: duplicate entry names"]`
    - `[("meta.json", 1), ("seq_1.json", 1), ("seq_slice_0000.json", 1)], 10, 100` ->
      `["zip: unexpected entry 'seq_1.json'"]`
    - `[("meta.json", 60), ("seq_slice_0000.json", 50)], 10, 100` ->
      `["zip: uncompressed size 110 exceeds limit 100"]`
    - meta.json + `seq_slice_0000.json` .. `seq_slice_0009.json` (11 entries), 10, 100 ->
      `["zip: 11 entries, limit is 10"]`

## Acceptance
- `python -m unittest discover -s modules/common/tests -t modules -v` passes (all common tests),
  finishes in < 2 s.
- No loops over individual channel values in `validate.py`.
- `modules/common/docs/progress.md`: C02 = done, one note line.
