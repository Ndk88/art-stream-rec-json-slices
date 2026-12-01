# R17 — Status panel: "(U1)" labels, P/Sec column, log time and colors

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 12.3 in `ui/status_view.py`.
Small edits: use `replace_in_file`.

## Files
- modify `modules/recorder/ui/status_view.py`
- modify `modules/recorder/tests/test_status_view.py`
- modify `modules/recorder/tests/test_app.py` (only the `log` helper, see below)
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
`test_status_view.py` (imports add `log_kind, log_stamp` and `from datetime import datetime`):
- every `"N.S.U & P"` becomes `"N.S.U (UP)"`: `universe_label` cases `(0, "0.0.0 (U0)")`,
  `(10, "0.0.10 (U10)")`, `(15, "0.0.15 (U15)")`, `(16, "0.1.0 (U16)")`, `(256, "1.0.0 (U256)")`,
  `(32767, "127.15.15 (U32767)")`; ignored texts `" | ignored universes: 0.0.7 (U7)"`,
  `"... 0.0.1 (U1), 0.0.2 (U2), 0.0.3 (U3), 0.0.4 (U4) (+2 more)"`, `"... 0.1.0 (U16)"`;
  the table value in the show test `"0.0.1 (U1)"`.
- `test_row_values`: `universe_row(UniverseStatus(291, 10, 1, 0.0123, 416, 59.6)) ==
  ("1.2.3 (U291)", "10", "60", "1", "12 ms", "416")`.
- the age tests now read index `[4]` (was `[3]`).
- `test_layout`: instead of the old heading check:
  `table.cget("columns") == ("universe", "packets", "pps", "lost", "age", "length")`,
  headings `[table.heading(c, "text") for c in columns] == ["Universe", "Packets", "P/Sec",
  "Lost", "Last packet", "Length"]`, centered anchor for "universe", "packets", "pps", "age";
  plus `str(log_text.cget("font")) == "TkDefaultFont"` and
  `view.line_label.bind("<Configure>") != ""`.
- `test_log_and_truncation`: compare `view.messages()` instead of `log_lines()`; also every
  `log_lines()` line matches the regex `r"^\[\d\d:\d\d:\d\d:\d\d\d\] "`.

`test_app.py`: the `log` helper returns `self.app.status_view.messages()` (log lines now
start with a time stamp). Nothing else in that file.

## New tests — all required
1. `test_pps_default`: `universe_row(UniverseStatus(0, 0, 0, None, 0))[2] == "0"`.
2. `test_stamp`: `log_stamp(datetime(2026, 12, 1, 14, 3, 7, 42_999)) == "[14:03:07:042]"`,
   `log_stamp(datetime(2026, 12, 1, 9, 0, 0, 0)) == "[09:00:00:000]"`.
3. `test_kind` (subTest each): "error: disk full", "error: output folder: gone",
   "cannot save settings: denied", "server stopped unexpectedly", "recording aborted" ->
   "error"; "saved: C:/shows/a_b_v1.zip" -> "success"; "listening on 0.0.0.0:6454",
   "state: recording", "saving" -> "normal".
4. `test_log_colors` (widget): log "saved: a.zip", "error: boom", "saving"; then
   `log_text.tag_names("1.20") == ("success",)`, `tag_names("2.20") == ("error",)`,
   `tag_names("3.16") == ()`; `str(log_text.tag_cget("error", "foreground")) == "#c62828"`,
   `str(log_text.tag_cget("success", "foreground")) == "#2e7d32"`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R17 = done, one note line.
