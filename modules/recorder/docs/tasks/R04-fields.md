# R04 — Form field rules

## Goal
Implement `recorder/core/fields.py` exactly as specified in
`modules/recorder/docs/ARCHITECTURE.md` section 7. Pure logic: no tkinter, no files, no printing.
Error messages are part of the API: copy them character by character.

## Files
- create `modules/recorder/core/fields.py`
- create `modules/recorder/tests/test_fields.py`
- update `modules/recorder/docs/progress.md`

Imports: `math`, `collections.abc.Mapping`, `dataclasses.dataclass`, `pathlib.Path`,
`from common.format import Layout, ShowInfo, make_layout`.

## Test helper (put in test_fields.py exactly like this)
```python
def good() -> dict[str, str]:
    values = dict(DEFAULTS)
    values["output_dir"] = "C:\\Users\\Андрей\\shows"
    return values
```

## Tests (modules/recorder/tests/test_fields.py) — all required
1. Text (subTest, `is_latin_text` and `allow_text_input` give the same result):
   "Crystal Links 1" True, "" True, "a-b_c.(1)!~" True, "Радуга" False, "ё" False,
   "tab\there" False, "é" False.
2. `allow_digits_input` (subTest): "" True, "0" True, "6454" True, "-1" False, "1.5" False,
   " 1" False, "1e3" False, "١٢" False (Arabic digits).
3. `allow_ip_input`: "" True, "192.168." True, "0.0.0.0" True, "1.2.3.4a" False,
   "255.255.255.2555" False. `is_ipv4`: "0.0.0.0", "127.0.0.1", "255.255.255.255" True;
   "256.0.0.1", "1.2.3", "1..2.3", "", "1.2.3.4.5" False.
4. `universe_hint`: "0" -> "0.0.0", "1" -> "0.0.1", "291" -> "1.2.3", "32767" -> "127.15.15",
   "32768" -> "", "" -> "", "x" -> "".
5. `validate_form(good()) == {}`; `validate_form(DEFAULTS) == {"output_dir": "choose an output folder"}`.
6. Single changes on `good()` (subTest), result EQUALS the expected dict:
   | key | value | expected |
   |---|---|---|
   | installation_name | "" | `{"installation_name": "required"}` |
   | sequence_name | "   " | `{"sequence_name": "required"}` |
   | chips_tag | "чип" | `{"chips_tag": "Latin letters only"}` |
   | developer_notes | "заметка" | `{"developer_notes": "Latin letters only"}` |
   | chips | "" | `{"chips": "numbers only"}` |
   | chips | "1.5" | `{"chips": "numbers only"}` |
   | chips | "0" | `{"chips": "must be 1..100000"}` |
   | fps | "61" | `{"fps": "must be 1..60"}` |
   | port | "70000" | `{"port": "must be 1..65535"}` |
   | start_channel | "510" | `{"start_channel": "must be 1..509"}` |
   | wait_complete | "yes" | `{"wait_complete": "must be 0 or 1"}` |
   | ip | "300.1.1.1" | `{"ip": "invalid IPv4 address"}` |
   | output_dir | " " | `{"output_dir": "choose an output folder"}` |
   | start_channel | "5" | `{}` |
   | chips_per_universe | "128" | `{}` |
7. Layout: start_channel "5" + chips_per_universe "128" ->
   `{"chips_per_universe": "layout does not fit Art-Net"}`; start_universe "32767" + chips "200" -> same.
8. duration_s "10000" + part_seconds "1" -> `{"part_seconds": "more than 9999 parts"}`.
9. Missing key: `del values["fps"]` -> `{"fps": "numbers only"}`.
10. Parse: `good()` updated with installation_name " Crystal Links Model 1 ", sequence_name "Random Loop",
    sequence_version "2", chips "300", fps "30", duration_s "6", part_seconds "2", skip_enabled "1",
    skip_frames "5", wait_complete "0", developer_notes " note ", ip "127.0.0.1", port "6455" ->
    `parse_form(values) == RecordConfig(info=ShowInfo("Crystal Links Model 1", "chip", "Random Loop", 2),
    layout=make_layout(300, 0, 1, 0), fps=30, duration_frames=180, frames_per_part=60, skip_frames=5,
    wait_complete=False, developer_notes=" note ", ip="127.0.0.1", port=6455,
    output_dir=Path("C:\\Users\\Андрей\\shows"))`.
11. skip_frames "7" with skip_enabled "0" -> `parse_form(...).skip_frames == 0`.
12. fps "0" and chips "x" -> `parse_form` raises ValueError with text exactly `"chips: numbers only"`.
13. Summary:
    - `good()` -> `"128 chips/universe | 1 universes | stride 416 | 600 frames | 1 parts"`
    - chips "300", duration_s "150", part_seconds "60" ->
      `"128 chips/universe | 3 universes | stride 1200 | 9000 frames | 3 parts"`
    - then duration_s "0" -> `"128 chips/universe | 3 universes | stride 1200 | manual stop | 3600 frames per part"`
    - then fps "" -> `"check the highlighted fields"`
    - `good()` with sequence_name "" -> still starts with "128 chips/universe" (text errors do not hide the line).

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests), < 5 s.
- No tkinter import in `fields.py`.
- `modules/recorder/docs/progress.md`: R04 = done, one note line.
