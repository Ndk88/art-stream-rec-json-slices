# R08 — Status panel

## Goal
Implement `recorder/ui/status_view.py` exactly as specified in
`modules/recorder/docs/ARCHITECTURE.md` section 10.2. The three module functions are pure
(no tkinter) and hold all text formatting; the widget only displays their results.

## Files
- create `modules/recorder/ui/status_view.py`
- create `modules/recorder/tests/test_status_view.py`
- update `modules/recorder/docs/progress.md`

Imports: `tkinter as tk`, `from tkinter import ttk`,
`from recorder.core.assembler import UniverseStatus`, `from recorder.core.worker import WorkerStatus`.

## Test helper (put in test_status_view.py exactly like this)
```python
def status(frames: int = 120, target: int = 600, universes: tuple = ()) -> WorkerStatus:
    return WorkerStatus("recording", frames, target, 60, {"missing_frames": 2, "lost_packets": 3},
                        universes, 1000, 4)
```
Widget tests: `setUp` -> `root = tk.Tk(); root.withdraw(); view = StatusView(root); view.pack()`;
`tearDown` -> `root.destroy(); del self.root; gc.collect()`.

## Tests (modules/recorder/tests/test_status_view.py) — all required
1. `universe_row(UniverseStatus(291, 10, 1, 0.0123, 416)) == ("1.2.3", "291", "10", "1", "12 ms", "416")`;
   age None -> column 4 "never"; age 3.4 -> "stale 3 s"; age 1.0 -> "1000 ms".
2. `status_line(status()) ==
   "recording | frames 120/600 (2.0 s) | missing 2 | lost 3 | packets 1000 | invalid 4"`;
   `WorkerStatus("listening", 0, 0, 60, {}, (), 5, 0)` ->
   "listening | frames 0 (0.0 s) | missing 0 | lost 0 | packets 5 | invalid 0".
3. `progress_percent`: (120, 600) -> 20.0; (700, 600) -> 100.0; (120, 0) -> 0.0.
4. show: universes `(UniverseStatus(0, 1, 0, 0.01, 512), UniverseStatus(1, 2, 0, None, 0))` ->
   2 table items, second item's first value "0.0.1", `line_var` == `status_line(...)` of the same status,
   `float(progress.cget("value")) == 20.0`. Show again with both universes at packets 9 ->
   the item ids are unchanged (`get_children()` equal) and the first item's packets value is "9"
   (compare as `str(...)`: Tk may return numbers). Show with only the first universe -> 1 item.
5. log: "first", "second" -> `log_lines() == ["first", "second"]`; then MAX_LOG_LINES + 20 more lines
   `f"line {i}"` -> exactly MAX_LOG_LINES lines, the last is `f"line {MAX_LOG_LINES + 19}"`,
   `log_text` state is "disabled".

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  < 10 s, 3 runs in a row.
- `modules/recorder/docs/progress.md`: R08 = done, one note line.
