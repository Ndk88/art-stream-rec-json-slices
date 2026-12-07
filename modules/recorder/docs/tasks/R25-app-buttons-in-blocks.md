# R25 — App: server and record buttons inside the form blocks

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 14.4 in `ui/app.py`
(R24 is done: `form.record_slot` and `form.server_slot` exist). Small edits: `replace_in_file`.

## Files
- modify `modules/recorder/ui/app.py`
- modify `modules/recorder/tests/test_app.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
None expected: all button tests use `app.server_button` / `app.record_button`, which keep
their names, texts, colors, hover and cursor.

## New tests — all required (test_app.py)
1. `test_buttons_in_blocks`: `app.record_button.master is app.form.record_slot`;
   `app.server_button.master is app.form.server_slot`; for both buttons
   `pack_info()["fill"] == "x"`; `int(str(button.cget("pady"))) == 6`.
2. `test_right_column`: the master of `app.status_view` has exactly one child widget,
   `app.status_view` itself (the old button row is gone).
3. `test_title`: `app.root.title() == "Art-Stream Recorder 0.1.1"`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R25 = done, one note line.
- The user checks by hand: the record button at the bottom of "Sequence (Show)", the server
  button at the bottom of "Network", both as wide as the block and as high as before; colors,
  hover and hand cursor as before; the Compression Method radios lock while the server runs;
  after a recording the log has the "compression: ..." line.
