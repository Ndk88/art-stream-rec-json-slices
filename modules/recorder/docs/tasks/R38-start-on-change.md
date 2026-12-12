# R38 — Start recording on the first DMX change

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 17.4: idle frames (the same data
as before Start Record) are not recorded; the recording starts with the first changed
frame. New checkbox "Start on first DMX change (skip idle packets)", default on. A log line
tells whether the idle frame is black.
R35 - R37 are done. Use `replace_in_file`.

## Files
- modify `modules/recorder/core/session.py`
- modify `modules/recorder/core/fields.py`
- modify `modules/recorder/core/worker.py`
- modify `modules/recorder/ui/form.py`
- modify `modules/recorder/tests/test_session.py`
- modify `modules/recorder/tests/test_fields.py`
- modify `modules/recorder/tests/test_form.py`
- modify `modules/recorder/tests/test_worker.py`
- update `modules/recorder/docs/progress.md` (add row R38)

## Changed tests
- test_form.py `test_server_slot`: row 4 (was 3).
- test_fields.py `test_defaults_and_good` cases: add
  `("start_on_change", "2"): {"start_on_change": "must be 0 or 1"}`.
- test_fields.py parse_form test (values with `wait_complete="0"`): add
  `start_on_change="0"` to the values and `start_on_change=False` to the expected
  RecordConfig (last argument).
- test_worker.py `test_duration_recording`: add
  `self.assertTrue(self.has("record armed: waiting for Art-Net (starts on the first DMX change)"))`
  and `self.assertLess(self.messages.index("recording started"), self.messages.index(saved))`
  and the idle line right after the armed message:
  `armed = self.messages.index("record armed: waiting for Art-Net (starts on the first DMX change)")`,
  `self.messages[armed + 1].startswith(("idle frame: black", "warning: idle frame"))`
  (make_config keeps the default `start_on_change=True`; the test Sender changes the data
  every frame).

## New tests — all required
test_session.py (helpers `new_session`, `send`, `values` exist):
1. `test_start_on_change_zeros`: `new_session(start_on_change=True)`; `changed` is False;
   10 frames of value 0 at t = i/10 -> `tick(1.0) == []`, state ARMED; then values 1..5 at
   t = 1.0 + i/10 -> `changed` True, `values(tick(1.45)) == [1, 2, 3, 4, 5]`, state RECORDING.
2. `test_start_on_change_idle_value`: assembler `make_layout(1, 0, 1, 0)` gets one packet
   of value 7 at t=0 BEFORE `RecordingSession(asm, 10, start_on_change=True)`; 6 frames of 7
   at t = 0.1 + i/10 -> `tick(1.0) == []`; values 8..12 at t = 1.0 + i/10 ->
   `values(tick(1.45)) == [8, 9, 10, 11, 12]`.
3. `test_start_on_change_wait_off`: `new_session(wait_complete=False, start_on_change=True)`;
   value 0 at 0.0 -> `tick(0.5) == []`, ARMED; value 3 at 0.6 -> `tick(0.6) == []`,
   RECORDING; `values(tick(0.65)) == [3]`.
4. `test_start_on_change_off_by_default`: `new_session()` -> `changed` True; 5 frames of 0
   at t = i/10 -> `values(tick(0.45)) == [0, 0, 0, 0, 0]`.

5. `test_idle_text` (import `idle_text`): `idle_text(bytes(8)) == "idle frame: black"`;
   `idle_text(bytes([0, 5, 0, 255])) == "warning: idle frame is not black (2 channels lit)"`;
   `new_session(start_on_change=True).idle == bytes(4)`.

test_form.py:
6. `test_start_on_change_check`: a checkbox with text
   "Start on first DMX change (skip idle packets)" is in `form._checkboxes`, its master is the
   "Network" block, grid row 3; `get_values()["start_on_change"] == "1"`.

## Acceptance
- full recorder suite passes, 3 runs in a row.
- progress.md: R38 = done, one note line.

## Manual check (the user, after R38)
1. TD with DMX Out Active=On, animation stopped: Start Record -> log
   "record armed: waiting for Art-Net (starts on the first DMX change)" and
   "idle frame: black" (orange "not black" line = TD holds a lit frame while stopped),
   bar stays amber, no frames. Start the animation -> log "recording started", frames count.
2. The checkbox off -> the old behaviour (records idle frames at once).
3. Animation already running at Start Record -> starts within a frame.
