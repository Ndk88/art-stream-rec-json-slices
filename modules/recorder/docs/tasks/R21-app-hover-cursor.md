# R21 — Window: clear on stop, hover color, hand cursor

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 13.3 in `ui/app.py` and `ui/form.py`
(R20 is done: `StatusView.clear()` exists). Small edits: use `replace_in_file`.

## Files
- modify `modules/recorder/ui/app.py`
- modify `modules/recorder/ui/form.py`
- modify `modules/recorder/tests/test_app.py`
- modify `modules/recorder/tests/test_form.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
`test_app.py`: import `POINTER` from `recorder.ui.app`.
- record flow test: right before `stop_server()` also
  `status_view.progress.text() == "Saved: App_Test_Run_v1.zip"`; right after `stop_server()`:
  `status_view.table.get_children() == ()`, `status_view.line_var.get() == "server stopped"`,
  `status_view.progress.text() == ""`.
- worker-dies test: at the end also no table rows and `line_var.get() == "server stopped"`.

## New tests — all required
`test_app.py`:
1. `test_hover`: the server button has `<Enter>` and `<Leave>` bindings (`bind(...) != ""`);
   background is `BUTTON_COLORS[READY][0]`; `app._hover(button, True)` -> `BUTTON_COLORS[READY][1]`;
   `app._update_buttons()` keeps `BUTTON_COLORS[READY][1]`; `app._hover(button, False)` ->
   `BUTTON_COLORS[READY][0]`; `app._hover(record_button, True)` keeps `BUTTON_COLORS[LOCKED][0]`.
   (Call `_hover` directly: `event_generate` does not work on a withdrawn window.)
2. `test_cursor`: `str(server_button.cget("cursor")) == POINTER`, record button cursor `""`;
   after `form.vars["sequence_name"].set("")` the server button cursor is `""`.

`test_form.py` (import `POINTER` from `recorder.ui.form`):
3. `test_pointer_cursor`: radios, checkboxes and the Browse button have cursor `POINTER`;
   the Loop blend checkbox has `""`; after `set_locked(True)` all of them have `""`;
   after `set_locked(False)` again `POINTER`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R21 = done, one note line.
- The user checks by hand: the hand cursor over buttons, radios, checkboxes; green and red
  buttons lighter under the mouse; Stop server empties the table; the bar moves while waiting,
  while recording with Duration 0 and while saving; "Saved: <file>" after a recording.
