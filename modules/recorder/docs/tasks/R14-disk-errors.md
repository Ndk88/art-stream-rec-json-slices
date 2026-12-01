# R14 — Output folder check and disk errors

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 11.5 in `core/worker.py` and
`ui/app.py`. Small edits: use `replace_in_file`. Do this task after R13.

## Files
- modify `modules/recorder/core/worker.py`
- modify `modules/recorder/ui/app.py`
- modify `modules/recorder/tests/test_worker.py`
- modify `modules/recorder/tests/test_app.py`
- update `modules/recorder/docs/progress.md`

`worker.py` needs `from pathlib import Path`. `app.py` imports `prepare_output_dir` from
`recorder.core.worker`. Tests use `from unittest import mock` and
`from recorder.core.writer import PartWriter`.

## New tests — all required
`test_worker.py` (WorkerTests class):
1. `test_disk_error_while_recording`: `self.start(duration_frames=0)`, `start_record()`,
   `with Sender(w.address, 5.0):` wait until `status().frames >= 3`; then
   `with mock.patch.object(PartWriter, "add_frame", side_effect=OSError("disk full")):` wait (3 s)
   for a message starting with `"error: recording lost: disk full"`. After the patch block, still
   inside the Sender block: `w.is_alive()` is True; state becomes STATE_LISTENING within 2 s;
   no folder starting with TEMP_PREFIX is left in `self.out`; `start_record()` again -> the message
   "record armed: waiting for Art-Net" appears a second time within 2 s.

New class `PrepareOutputDirTests` in `test_worker.py`:
2. In a temp dir: `prepare_output_dir(tmp / "a" / "b")` creates the nested folder and leaves no
   `WRITE_PROBE` file; calling it again does not fail; for a FILE path and for `file / "sub"`
   it raises OSError.

`test_app.py` (AppTests class):
3. `test_output_folder_is_a_file`: write a file `self.dir / "not_a_folder"`, set
   `form.vars["output_dir"]` to its path -> `start_server()` False, the last log line starts with
   `"error: output folder: "`, `worker` is None, form not locked.
4. `test_missing_output_folder_is_created`: `self.out` does not exist yet -> `start_server()` True
   and `self.out.is_dir()`.
5. `test_worker_dies`: `start_server()` True; call `self.app.worker.stop()` directly (the thread ends
   while the app still holds the worker); pump (3 s) until `app.worker is None`; the log contains
   "server stopped unexpectedly"; form not locked; server button text is SERVER_START_TEXT.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R14 = done, one note line.
