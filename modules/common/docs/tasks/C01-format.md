# C01 — JSON v1 format module

## Goal
Implement `common/format.py` exactly as specified in `modules/common/docs/ARCHITECTURE.md`
section 3, following `docs/JSON-V1-SPEC.md`. Pure logic: no files, no sockets, no printing.

## Files
- create `modules/common/format.py`
- create `modules/common/tests/test_format.py`
- update `modules/common/docs/progress.md`

Do NOT modify `modules/common/protocol.py` or its tests. Import from it:
`from common.protocol import CHANNELS_PER_CHIP, MAX_DMX_LENGTH`.

## Implementation hints
- `universes`, `stride`, `byte_count` are `@property` methods.
- `make_layout`: resolve auto (`0`) first, then range-check, then build the Layout and check
  the last port-address using `layout.universes`.
- `build_meta`: build the dict literal in META_KEYS order (dict keeps insertion order).
- `sanitize_name`: `re.sub(r"[^A-Za-z0-9_-]", "_", text)`, then `re.sub(r"_+", "_", ...)`,
  then `.strip("_-")`, cut `[:MAX_NAME_LENGTH]`, `.strip("_-")` again, `or "show"`.
- Keep the file under 250 lines.

## Tests (modules/common/tests/test_format.py) — all required
1. `max_chips_per_universe`: 1 -> 128, 2 -> 127, 5 -> 127, 9 -> 126, 509 -> 1 (subTest).
2. `make_layout(300, 0, 1, 0)`: chips_per_universe 128, universes 3, stride 1200;
   `universe_slices()` == `[UniverseSlice(0, 0, 128, 0), UniverseSlice(1, 128, 128, 0),
   UniverseSlice(2, 256, 44, 0)]`; last slice `byte_count` == 176.
3. `make_layout(104, 0, 1, 0)`: universes 1, stride 416.
4. `make_layout(10, 5, 9, 4)`: universes 3; last slice == `UniverseSlice(7, 8, 2, 8)`.
5. ValueError for each (subTest): `(0,0,1,0)`, `(1,0,0,0)`, `(1,0,510,0)`, `(1,-1,1,0)`,
   `(1,32768,1,0)`, `(1,0,1,129)`, `(1,0,2,128)`, `(1,0,1,-1)`, `(300,32766,1,0)`.
   And `make_layout(256, 32766, 1, 0)` does NOT raise.
6. `part_file_name`: 1 -> "seq_slice_0000.json", 9999 -> "seq_slice_9998.json"; 0 and 10000 raise ValueError.
7. `plan_parts(9000, 3600)` == `[PartInfo("seq_slice_0000.json", 1, 3600), PartInfo("seq_slice_0001.json", 3601, 3600),
   PartInfo("seq_slice_0002.json", 7201, 1800)]`; `plan_parts(3600, 3600)` -> one part of 3600;
   `plan_parts(1, 3600)` -> `[PartInfo("seq_slice_0000.json", 1, 1)]`; `plan_parts(0, 10)` raises.
8. `build_meta(ShowInfo("Crystal Links Model 1", "crystal_links_model_1_chip", "Random Loop", 2),
   make_layout(104, 0, 1, 0), 60, plan_parts(360, 3600), "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b",
   "2026-11-30T14:32:10+03:00", "0.1.0")`:
   `tuple(meta) == META_KEYS`; seq_d "6.000", seq_f "360", seq_f_s "416", seq_v "2",
   map_c_p_u "128", map_u_c "1", parts == `[{"file": "seq_slice_0000.json", "first_f": "1", "frames": "360"}]`.
9. Same info/layout with fps 44 and `plan_parts(100, 44)`: seq_d "2.273", 3 parts.
   fps 0 and 61 raise ValueError; empty parts list raises ValueError.
10. `build_debug({"missing_frames": 7, "lost_packets": 2}, "notes")`: `tuple(dbg) == DEBUG_KEYS`,
    missing_frames "7", late_frames "0", developer_notes "notes".
    `{"nope": 1}` and `{"developer_notes": 1}` raise ValueError.
11. `encode_part([a, a, a, b, b, a], 4)` with `a = bytes([1,2,3,4])`, `b = bytes([5,6,7,8])` ==
    `{"seq": [{"d": [1,2,3,4]}, {}, {}, {"d": [5,6,7,8]}, {}, {"d": [1,2,3,4]}]}`;
    `encode_part([a], 4)` == `{"seq": [{"d": [1,2,3,4]}]}`; empty list raises;
    a frame of wrong length raises.
12. Round trip: `frames = [bytes([i % 3] * 8) for i in range(10)] + [bytes(8)] * 5`;
    `decode_part(encode_part(frames, 8)) == frames`.
13. `dumps_compact({"seq": [{"d": [1, 2]}, {}]}) == b'{"seq":[{"d":[1,2]},{}]}'`;
    `dumps_compact({"n": "Тест"}) == '{"n":"Тест"}'.encode("utf-8")`.
14. `sanitize_name` (subTest): "Random Colored Loop" -> "Random_Colored_Loop"; "  a--b  " -> "a--b";
    "Тест" -> "show"; "" -> "show"; "a//b..c" -> "a_b_c"; "_-x-_" -> "x"; "x"*50 -> "x"*40;
    "a"*39 + " b" -> "a"*39.
15. `zip_base_name("Random Colored Loop", "3F2A1B4C-9d0e-4f61-8a2b-0c1d2e3f4a5b")` ==
    "Random_Colored_Loop_3f2a1b4c".

## Acceptance
- `python -m unittest discover -s modules/common/tests -t modules -v` passes (protocol tests too),
  finishes in < 2 s.
- No imports outside the standard library and `common.protocol`.
- `modules/common/docs/progress.md`: C01 = done, one note line.
