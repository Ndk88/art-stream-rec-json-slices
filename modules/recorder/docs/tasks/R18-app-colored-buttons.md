# R18 — Window: colored buttons, state in the log, initial size

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 12.4 in `ui/app.py`
(section 11.4 is replaced: no symbols, no indicator dot, no state word).
Small edits: use `replace_in_file`.

## Files
- modify `modules/recorder/ui/app.py`
- modify `modules/recorder/tests/test_app.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
`test_app.py`:
- imports from `recorder.ui.app`: `BUTTON_COLORS, LOCKED, READY, RECORD_START_TEXT,
  RECORD_STOP_TEXT, SERVER_START_TEXT, SERVER_STOP_TEXT, STOP, TITLE, RecorderApp,
  initial_geometry` (no `BUTTON_STYLE`, `STATE_COLORS`, `indicator_color`).
- replace the `dot_color` helper by
  `def color(self, button: tk.Button) -> str: return str(button.cget("background"))`.
- DELETE `test_indicator_color` and `test_indicator_follows_server`.
- initial-state test: remove the style / state_var / dot checks; add
  `isinstance(server_button, tk.Button)`, `str(server_button.cget("image")) == ""`,
  `color(server_button) == BUTTON_COLORS[READY][0]`,
  `color(record_button) == BUTTON_COLORS[LOCKED][0]`, `not hasattr(app, "indicator")`,
  `log() == []` (keep the title, port, bold font and normal/disabled state checks).
- `test_invalid_form`: after sequence_name "" also `color(server_button) == BUTTON_COLORS[LOCKED][0]`;
  at the end set sequence_name "Run" -> `color(server_button) == BUTTON_COLORS[READY][0]`.
- `test_record_flow`:
  - after `start_server()`: `color(server_button) == BUTTON_COLORS[STOP][0]`; after the
    "listening on" pump: `"state: listening" in log()` and
    `color(record_button) == BUTTON_COLORS[READY][0]`;
  - after the "Stop record" pump: `color(server_button) == BUTTON_COLORS[LOCKED][0]` and
    `color(record_button) == BUTTON_COLORS[STOP][0]`;
  - the final `log()[-1] == "stopped"` becomes `log()[-2:] == ["stopped", "state: stopped"]`;
    then `states = [l for l in log() if l.startswith("state: ")]`: `states[0] ==
    "state: listening"`, `"state: recording" in states`, and no two neighbours in `states`
    are equal.

## New tests — all required
1. `test_initial_geometry`: `initial_geometry(1920, 1080) == "1600x950"`,
   `initial_geometry(1366, 768) == "1286x648"`, `initial_geometry(2560, 1440) == "1600x950"`.
2. `test_button_colors`: `set(BUTTON_COLORS) == {READY, STOP, LOCKED}` and the three
   background colors (index 0) are all different.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R18 = done, one note line.
- The user checks the look by hand: the window opens at 1600x950 (not maximized); text-only
  buttons: green "Start server" when the form is valid, grey when not; while the server runs
  "Stop server" red and "Start record" green; while recording "Stop server" grey and
  "Stop record" red; the log shows "[time] state: ..." lines, errors red, "saved:" green.
