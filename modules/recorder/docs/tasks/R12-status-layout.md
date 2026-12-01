# R12 — Status panel layout

## Goal
Rework `recorder/ui/status_view.py` exactly as specified in
`modules/recorder/docs/ARCHITECTURE.md` section 11.3 (it replaces section 10.2).
Needs R11 (`WorkerStatus.ignored`).

## Files
- modify `modules/recorder/ui/status_view.py` (you may rewrite this file with `write_to_file`:
  most of it changes)
- modify `modules/recorder/tests/test_status_view.py`
- update `modules/recorder/docs/progress.md`

## Changes in existing tests
`universe_row` now returns 5 values (no separate "port" column), so indexes shift by one:
1. `test_row_values`: expected `("1.2.3 & 291", "10", "1", "12 ms", "416")`.
2. The three age tests read index `[3]` (was `[4]`).
3. Widget `show` test: second item's first value is `"0.0.1 & 1"`; the packets value of the
   first item is index `[1]` (was `[2]`): `str(table.item(first, "values")[1]) == "9"`.
4. Import also `ignored_text` and `universe_label`.

## New tests — all required
5. `test_universe_label` (subTest): 0 -> "0.0.0 & 0", 10 -> "0.0.10 & 10", 15 -> "0.0.15 & 15",
   16 -> "0.1.0 & 16", 256 -> "1.0.0 & 256", 32767 -> "127.15.15 & 32767".
6. `ignored_text`: `()` -> `""`; `(7,)` -> `" | ignored universes: 0.0.7 & 7"`;
   `(1, 2, 3, 4, 5, 6)` -> `" | ignored universes: 0.0.1 & 1, 0.0.2 & 2, 0.0.3 & 3, 0.0.4 & 4 (+2 more)"`.
7. `status_line(WorkerStatus("listening", 0, 0, 60, {}, (), 5, 0, (16,)))` ==
   `"listening | frames 0 (0.0 s) | missing 0 | lost 0 | packets 5 | invalid 0 | ignored universes: 0.1.0 & 16"`.
8. `test_layout` (widget): `view.pack_slaves()[0] is view.progress`, `view.pack_slaves()[-1] is view.paned`,
   `len(view.paned.panes()) == 2`, `table.heading("universe", "text") == "Universe (N.S.U & Number)"`,
   for columns "universe", "packets", "age": `str(table.column(c, "anchor")) == "center"`
   (Tk returns a Tcl object: compare with `str(...)`), and `str(table.cget("yscrollcommand"))`
   and `str(log_text.cget("yscrollcommand"))` are not empty.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R12 = done, one note line.
- The user checks the look by hand (you cannot see the window).
