# R20 — Status view: new bar, orange ignored line, clear()

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 13.2 in `ui/status_view.py`
(R19 is done: `recorder.ui.progress_bar` exists). Small edits: use `replace_in_file`.

## Files
- modify `modules/recorder/ui/status_view.py`
- modify `modules/recorder/tests/test_status_view.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
Imports: add `from recorder.ui.progress_bar import OUTCOME_FAILED, OUTCOME_SAVED, bar_view`;
from status_view also `WARNING_COLOR` and `saved_name`; remove `progress_percent`.
- DELETE the `progress_percent` test class.
- `ignored_text`: `(7,)` -> `"Ignored universes (not in the layout): 0.0.7 (U7)"`; the six-port case ->
  `"Ignored universes (not in the layout): 0.0.1 (U1), 0.0.2 (U2), 0.0.3 (U3), 0.0.4 (U4) (+2 more)"`.
- `status_line` of the listening status now starts with `"server listening | "`:
  `"server listening | frames 0 (0.0 s) | missing 0 | lost 0 | packets 5 | invalid 0"`.
- the old "ignored in the status line" test becomes: the line of a listening status with
  ignored `(16,)` does NOT contain `"gnored"`.
- the show test: instead of the old progress `value` check:
  `view.progress.view == bar_view(status(), None)` and
  `view.progress.text() == "Recording 2.0 / 10.0 s  (20%)"`.
- the layout test also checks `line_var.get() == "server stopped"` and
  `ignored_label.winfo_manager() == ""` at start.

## New tests — all required
1. state words (subTest): armed -> line starts `"record armed | "`, saving -> `"saving | "`,
   recording -> `"recording | "`.
2. `saved_name("saved: C:\\ArtStream\\out\\A_B_v1.zip") == "A_B_v1.zip"`,
   `saved_name("saved: /tmp/out/A_B_v2.zip") == "A_B_v2.zip"`.
3. ignored line (widget): show a listening status with ignored `(7,)`: `ignored_label.winfo_manager() == "pack"`,
   `ignored_var.get() == ignored_text((7,))`, `str(ignored_label.cget("foreground")) == WARNING_COLOR`,
   `ignored_font.actual("weight") == "bold"`, and in `pack_slaves()` it is right after `line_label`;
   show ignored `(7, 9)`: it is packed only once; show `()`: `winfo_manager() == ""`.
4. outcome: show "saving"; `log("saved: C:/out/A_B_v1.zip")` -> `outcome == (OUTCOME_SAVED, "A_B_v1.zip")`;
   show "listening" -> `progress.text() == "Saved: A_B_v1.zip"`; show "armed" -> `outcome is None`;
   `log("error: recording lost: disk full")` -> `outcome == (OUTCOME_FAILED, "see the log")`.
5. after showing "listening", `log("error: something")` leaves `outcome is None`.
6. `clear()`: after showing a recording status with one universe and ignored `(7,)` and logging
   `"saved: x.zip"`: no table rows, `line_var.get() == "server stopped"`, ignored line hidden,
   `outcome is None`, `progress.view.mode == "empty"`, `progress.text() == ""`,
   `messages() == ["saved: x.zip"]` (the log stays).

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R20 = done, one note line.
