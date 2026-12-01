# R11 — Ignored universes (core)

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 11.2 in `core/assembler.py` and
`core/worker.py`. Small edits: use `replace_in_file`. The UI part (status line text) is R12.

## Files
- modify `modules/recorder/core/assembler.py`
- modify `modules/recorder/core/worker.py`
- modify `modules/recorder/tests/test_assembler.py`
- modify `modules/recorder/tests/test_worker.py`
- update `modules/recorder/docs/progress.md`

## Tests — all required
`test_assembler.py`:
1. In the existing `test_ignored_packets` (packets to ports 4 and 8 plus an ArtNzs to port 5),
   add at the end: `asm.ignored_ports() == (4, 8)` (ArtNzs is not "ignored").
2. New `test_ignored_ports_sorted_unique_and_kept`: new assembler -> `ignored_ports() == ()`;
   packets (8 bytes each) to ports 300, 2, 300, 9 and to port 5 (in the layout) ->
   `ignored_ports() == (2, 9, 300)`; after `reset_counters()` still `(2, 9, 300)`.

`test_worker.py`, existing packet-counting test: after the `build_artdmx(0, ...)` datagram also send
`build_artdmx(7, bytes(512))`. Wait until `packets == 2 and invalid == 1` (was `packets == 1`),
assert `status().ignored == (7,)` and `status().packets == 2` (was 1). The other asserts stay.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  3 runs in a row.
- `modules/recorder/docs/progress.md`: R11 = done, one note line.
