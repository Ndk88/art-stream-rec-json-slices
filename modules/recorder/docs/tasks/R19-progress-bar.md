# R19 — New canvas progress bar (progress_bar.py)

## Goal
Create `modules/recorder/ui/progress_bar.py` exactly as `modules/recorder/docs/ARCHITECTURE.md`
section 13.1 describes. Nothing uses it yet (R20 puts it into the status view), so no
existing file changes.

## Files
- create `modules/recorder/ui/progress_bar.py`
- create `modules/recorder/tests/test_progress_bar.py`
- update `modules/recorder/docs/progress.md`

## Tests — all required
Helper `st(state, frames=0, target=0)` = `WorkerStatus(state, frames, target, 60, {}, (), 0, 0)`.

`bar_view` (no window needed):
1. `bar_view(None, None) == EMPTY` and `bar_view(None, (OUTCOME_SAVED, "a.zip")) == EMPTY`.
2. listening, no outcome: `BarView("empty", text="Ready to record")`.
3. armed (frames 0, target 600): `BarView("pulse", color=BAR_COLORS["armed"], text="Waiting for Art-Net...")`.
4. recording 150 / 600: `BarView("fill", 0.25, BAR_COLORS["recording"], "Recording 2.5 / 10.0 s  (25%)")`;
   recording 700 / 600 has `fraction == 1.0`.
5. recording 1422 / 0: `BarView("pulse", color=BAR_COLORS["recording"], text="Recording 23.7 s  (manual stop)")`.
6. saving with target 0 and with target 600 (subTest): `BarView("pulse", color=BAR_COLORS["saving"], text="Saving...")`.
7. listening + `(OUTCOME_SAVED, "A_B_v1.zip")` -> `BarView("fill", 1.0, BAR_COLORS["saved"], "Saved: A_B_v1.zip")`;
   listening + `(OUTCOME_FAILED, "see the log")` -> `BarView("fill", 1.0, BAR_COLORS["failed"], "Not saved: see the log")`.
8. armed + a saved outcome -> mode "pulse" (the outcome is shown only while listening).

`pulse_span`:
9. width 500: t 0.0 -> (0, 100), 0.4 -> (200, 300), 0.8 -> (400, 500), 1.6 -> (0, 100).
10. for `t = i * 0.05`, `i in range(40)`, width 333: `0 <= x0 < x1 <= 333`.

Widget (`root = tk.Tk(); root.withdraw()`, bar packed `fill="x"`, `root.geometry("500x40")`,
`root.update_idletasks()`; tearDown `root.destroy(); del self.root; gc.collect()`):
11. initial: `int(cget("height")) == BAR_HEIGHT`, `view == EMPTY`, `text() == ""`.
12. `set_view(BarView("fill", 0.5, "#123456", "half"))`, `update_idletasks()`: block coords
    x0 == 0 and x1 about `bar_width() / 2` (delta 1); block fill `"#123456"`; `text() == "half"`;
    `_after_id is None`.
13. `set_view(BarView("pulse", color="#ffca28", text="wait"))`: `_after_id` is not None;
    remember the block coords; 5 times `root.after(ANIMATION_MS * 2)` + `root.update()`;
    the coords changed. Then `set_view(EMPTY)`: `_after_id is None` and block x1 == 0.
14. `set_view` of an EQUAL pulse view a second time keeps the same `_after_id`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R19 = done, one note line.
