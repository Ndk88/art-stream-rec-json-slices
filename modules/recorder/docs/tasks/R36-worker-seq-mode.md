# R36 — Worker and writer: sender IP, seq_mode, version 0.1.4

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 17.2: the worker passes the
sender IP to the assembler, publishes `seq_mode` in `WorkerStatus`, and the writer stores
it in meta.json. R35 must be done. Use `replace_in_file`.

## Files
- modify `modules/recorder/core/worker.py`
- modify `modules/recorder/core/writer.py`
- modify `modules/recorder/tests/test_worker.py`
- modify `modules/recorder/tests/test_writer.py`
- modify `modules/recorder/tests/test_app.py` (window title)
- update `modules/recorder/docs/progress.md`

## Changed tests
- test_worker.py `test_version`: `RECORDER_VERSION == "0.1.4"`.
- test_app.py `test_title`: `"Art-Stream Recorder 0.1.4"`.
- test_worker.py `test_duration_recording`: add
  `self.assertEqual(self.read_meta()["debug"]["seq_mode"], "off")` (the test Sender sends
  sequence 0).
- test_writer.py `test_finish`: add `self.assertNotIn("seq_mode", meta_doc["debug"])`.
- test_worker.py `Sender`: new argument `shared_seq: bool = False`; in `_run` keep a counter
  `n = 0` and send `build_artdmx(port, data, seq)` with `seq = n % 255 + 1 if
  self.shared_seq else 0`, `n += 1` after every packet (both universes share it).

## New tests — all required
1. test_writer.py `test_finish_seq_mode`: write `frames_abc()`, then
   `w.finish(self.out, INFO, make_layout(2, 0, 1, 0), 10, {"lost_packets": 4}, "", SEQ_ID,
   "2026-11-30T14:32:10+03:00", "0.1.4", seq_mode="shared")`; in the zip meta.json
   `list(debug)[-1] == "seq_mode"`, `debug["seq_mode"] == "shared"`,
   `debug["lost_packets"] == "4"`. A second writer (`self.root / "tmp2"`, one frame) with
   `seq_mode="nope"` raises ValueError.
2. test_worker.py `test_shared_sequence_recording`: `self.start(duration_frames=30, fps=30,
   part=15)`, `start_record()`, `Sender(w.address, 4.0, shared_seq=True)`; wait for
   "saved: "; meta.json debug `seq_mode == "shared"` and `lost_packets == "0"`;
   `w.status().seq_mode == "shared"`. Set `self.worker = None` at the end like the others.

## Acceptance
- full recorder suite passes, 3 runs in a row.
- progress.md: R36 = done, one note line.
