# R37 — Status panel: "-" and lost text with the sequence mode

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 17.3: the Lost column shows "-"
when loss is not countable per universe, the status line says how loss was counted.
R36 must be done. Use `replace_in_file`.

## Files
- modify `modules/recorder/ui/status_view.py`
- modify `modules/recorder/tests/test_status_view.py` (import `lost_text`)
- update `modules/recorder/docs/progress.md`

## New tests — all required
1. `test_lost_not_countable` (class with the universe_row tests):
   `universe_row(UniverseStatus(1, 5, None, 0.01, 4, 60.0))[3] == "-"`.
2. `test_lost_modes` (class with the status_line tests): `counters = {"lost_packets": 3}`;
   rows (seq_mode, packets, text):
   `("", 10, "lost 3")`, `("universe", 10, "lost 3")`, `("shared", 10, "lost 3 (shared seq)")`,
   `("mixed", 10, "lost 3 (mixed seq)")`, `("off", 10, "lost n/a (seq off)")`,
   `("off", 0, "lost 3")`. For each: `s = WorkerStatus("recording", 0, 0, 60, counters, (),
   packets, 0, seq_mode=mode)`; `lost_text(s) == text` and `f" | {text} | "` is in
   `status_line(s)`.
Existing status_line tests stay unchanged (they build WorkerStatus without seq_mode).

## Acceptance
- full recorder suite passes, 3 runs in a row.
- progress.md: R37 = done, one note line.

## Manual check (the user, after R37)
1. TouchDesigner stream (36 universes, shared counter): Lost column "-" in every row,
   status line while recording `lost 0 (shared seq)`; meta.json debug
   `"lost_packets":"0"`, `"seq_mode":"shared"`.
2. `send_test` (own counter per universe): Lost column numbers, status line `lost 0`;
   with `--drop-every 10` the lost packets appear in the rows; meta `"seq_mode":"universe"`.
3. `send_test --no-seq`: Lost "-", status line `lost n/a (seq off)`; meta `"seq_mode":"off"`.
4. The unpacker accepts the new zip, and an old 0.1.3 zip (no seq_mode) too.
