# R13 — Big buttons and state indicator

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 11.4 in `ui/app.py`.
Small edits: use `replace_in_file`.

## Files
- modify `modules/recorder/ui/app.py`
- modify `modules/recorder/tests/test_app.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
Button texts now carry symbols. In `test_app.py` import from `recorder.ui.app`:
`BUTTON_STYLE, RECORD_START_TEXT, RECORD_STOP_TEXT, SERVER_START_TEXT, SERVER_STOP_TEXT,
STATE_COLORS, TITLE, RecorderApp, indicator_color`, and replace every literal button text:
`"Start server"` -> `SERVER_START_TEXT`, `"Stop server"` -> `SERVER_STOP_TEXT`,
`"Start record"` -> `RECORD_START_TEXT`, `"Stop record"` -> `RECORD_STOP_TEXT`.

## New tests — all required
Add a helper method to the test class:
```python
    def dot_color(self) -> str:
        return str(self.app.indicator.itemcget(self.app._dot, "fill"))
```
1. In the initial-state test add: server button `str(cget("style")) == BUTTON_STYLE`;
   `app.button_font.actual("weight") == "bold"`; `app.state_var.get() == "stopped"`;
   `dot_color() == STATE_COLORS["stopped"]`.
2. `test_indicator_color`: `indicator_color(s) == STATE_COLORS[s]` for the 5 states;
   `indicator_color("weird") == STATE_COLORS["stopped"]`; the 5 colors are all different.
3. `test_indicator_follows_server`: `start_server()` True; pump (3 s) until
   `state_var.get() == "listening"`; `dot_color() == STATE_COLORS["listening"]`; `stop_server()` ->
   `state_var` "stopped" and `dot_color() == STATE_COLORS["stopped"]`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R13 = done, one note line.
- The user checks the look by hand: big buttons with ▶ / ■ / ● symbols, a colored dot and the
  state word next to them; grey when the server is off, green listening, amber armed,
  red recording, blue saving.
