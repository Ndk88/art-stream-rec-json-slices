# R09 — Main window and entry point

## Goal
Implement `recorder/ui/app.py` and `recorder/run_recorder.py` exactly as specified in
`modules/recorder/docs/ARCHITECTURE.md` section 10.3. Follow the pseudocode line by line.
After this task the recorder is a complete program.

## Files
- create `modules/recorder/ui/app.py`
- create `modules/recorder/run_recorder.py`
- create `modules/recorder/tests/test_app.py`
- update `modules/recorder/docs/progress.md`

Imports for app.py: `tkinter as tk`, `pathlib.Path`, `from tkinter import ttk`,
`from recorder.core.fields import parse_form, validate_form`,
`from recorder.core.settings import load_settings, save_settings`,
`from recorder.core.worker import RECORDER_VERSION, STATE_ARMED, STATE_RECORDING, STATE_SAVING, Worker`,
`from recorder.ui.form import FormPanel`, `from recorder.ui.status_view import StatusView`.

NEVER start `run_recorder.py` from the terminal: it opens a window and waits forever.
The tests open a hidden window through `RecorderApp` directly; that is allowed.

## Test setup (put in test_app.py exactly like this)
Use `from recorder.tests.test_worker import Sender`.
```python
def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class AppTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.settings = self.dir / SETTINGS_FILE
        self.out = self.dir / "out"
        self.port = free_port()
        values = dict(DEFAULTS)
        values.update({"installation_name": "App Test", "sequence_name": "Run", "chips": "256",
                       "fps": "30", "duration_s": "1", "part_seconds": "1", "ip": "127.0.0.1",
                       "port": str(self.port), "output_dir": str(self.out)})
        self.settings.write_text(json.dumps(values), encoding="utf-8")
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = RecorderApp(self.root, self.settings)

    def tearDown(self) -> None:
        if self.app.worker is not None:
            self.app.worker.stop()
        try:
            self.root.after_cancel(self.app._poll_id)
            self.root.destroy()
        except tk.TclError:
            pass
        del self.app, self.root
        gc.collect()  # free Tk variables in the main thread (worker threads must never do it)
        self._tmp.cleanup()

    def pump(self, predicate: Callable[[], bool], timeout: float = 8.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.root.update()
            if predicate():
                return True
            time.sleep(0.02)
        return False

    def log(self) -> list[str]:
        return self.app.status_view.log_lines()
```

## Tests (modules/recorder/tests/test_app.py) — all required
1. Initial: `root.title() == TITLE`; form port == `str(self.port)`; server button text
   "Start server", state "normal"; record button state "disabled" (compare `str(cget("state"))`).
2. Invalid form: `vars["sequence_name"].set("")` -> server button "disabled";
   `start_server()` is False; `log() == ["fix the highlighted fields first"]`; `worker` is None.
3. Port busy: bind a UDP socket to ("127.0.0.1", self.port) inside `with`, call `start_server()`
   -> False; the last log line starts with `f"error: cannot listen on 127.0.0.1:{self.port}: "`;
   `form.locked` is False.
4. Record flow: `start_server()` True; `form.locked` True; server button text "Stop server";
   pump until a log line starts with "listening on". `toggle_record()`; pump (3 s) until record
   button text is "Stop record"; server button state "disabled".
   `with Sender(self.app.worker.address, 5.0):` pump until a log line starts with "saved: ".
   Then: `self.out / "App_Test_Run_v1.zip"` is a file; pump (3 s) until record button text is
   "Start record" AND server button state is "normal" (both in one predicate: during "saving"
   the text is already "Start record"); the table has 2 rows. `stop_server()` ->
   `worker` None, `form.locked` False, last log line "stopped".
5. `form.vars["chips"].set("300")`, `close()` -> settings.json has chips "300".
6. `start_server()` True, keep `worker = app.worker`, `close()` -> `app.worker` is None and
   `worker.status().state == "stopped"`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  < 15 s, 3 runs in a row.
- `modules/recorder/docs/progress.md`: R09 = done, one note line.

## Manual check (the USER does this after the task, not the agent)
1. `python modules/recorder/run_recorder.py` -> the window opens; fields come from settings.json
   (first start: defaults, output folder empty, "Start server" disabled).
2. Type Cyrillic into "Sequence name" -> nothing appears. Type letters into "Chips count" -> nothing
   appears. Clear "Chips count" -> red "numbers only", the calculated line says
   "check the highlighted fields", "Start server" is disabled.
3. Choose an output folder with Browse, set Listen IP 127.0.0.1 -> "Start server" enabled.
4. Start server -> fields grey, log "listening on 127.0.0.1:6454".
5. Set "Chips count" to 384 (3 universes x 128 chips) BEFORE Start server.
   In a second terminal (from the repo root):
   `python modules/artnet_sniffer/tools/send_test.py --universes 3 --chips 128 --fps 60 --duration 30`
   -> the table shows universes 0.0.0, 0.0.1, 0.0.2 with growing packet counts.
6. Duration 10 s: Start record -> "armed", then "recording", progress bar fills, after 10 s
   "saving" and "saved: <path>". The zip is in the output folder.
7. Duration 0: Start record, wait, Stop record -> saved. Start record without the sender running,
   then Stop record -> "error: no frames recorded", no zip, no `_recording_` folder.
8. Copy a zip to the unpacker's incoming folder -> published.
9. Close the window, start it again -> all fields are as you left them. Ctrl+C in the
   terminal must close the window the same way (no traceback, settings saved).
10. Same with TouchDesigner at 60 fps instead of send_test.py: `missing` should stay 0 or near 0.
