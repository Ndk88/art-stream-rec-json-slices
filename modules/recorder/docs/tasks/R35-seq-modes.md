# R35 — Assembler: shared or per-universe sequence counter

## Goal
Implement `modules/recorder/docs/ARCHITECTURE.md` section 17.1. The assembler counts
Art-Net sequence steps and gaps both per universe and per source (sender IP) and reports
lost packets by the counter the source really uses. Pure logic, no sockets.
C05 must be done. Use `replace_in_file`.

## Files
- modify `modules/recorder/core/assembler.py`
- modify `modules/recorder/tests/test_assembler.py`
- update `modules/recorder/docs/progress.md` (add rows R35 - R37, R35 = done)

## Changed tests (test_assembler.py)
- `test_status`: packets there have sequence 0, so lost is None now:
  `status[0] == UniverseStatus(5, 2, None, 0.5, 12, 1.0)` and
  `status[1] == UniverseStatus(6, 0, None, None, 0, 0.0)`.
- `test_loss`, `test_first_packet_never_loss`, `test_reset_counters` stay as they are and
  must pass (one source "", the tie rule gives "universe").

## New tests — all required
New class `TestSequenceModes`. Import `SEQ_MIXED, SEQ_OFF, SEQ_SHARED, SEQ_UNIVERSE`.
Helpers in the test file:
- `shared_seq(n) = n % 255 + 1` (counter 1..255 that wraps 255 -> 1);
- `make()` -> `FrameAssembler(make_layout(36, 1, 1, 1))` (ports 1..36, one chip each);
- `feed_shared(asm, rounds, skip=(), source="10.0.0.5")`: `n = 0`; for each round, for
  port 1..36: unless `n in skip`, `asm.on_packet(pkt(port, bytes(4), shared_seq(n)), 1.0, source)`;
  `n += 1` (the counter also advances for a skipped packet = a lost packet);
- `feed_universe(asm, rounds, skip=(), source="10.0.0.6")`: for round r, port 1..36:
  unless `port == 3 and r in skip`, send `pkt(port, bytes(4), shared_seq(r))`.

1. `test_shared_no_loss`: `feed_shared(asm, 10)` -> `sequence_mode() == SEQ_SHARED`,
   `lost_packets() == 0`, every `universe_status(1.0)` lost is None.
2. `test_shared_real_loss`: `skip=(100, 200, 201)` -> SEQ_SHARED, `lost_packets() == 3`.
3. `test_universe_counters`: `feed_universe(asm, 10, skip=(4, 5))` -> SEQ_UNIVERSE,
   `lost_packets() == 2`, lost of U3 (index 2) is 2 and the sum over all rows is 2.
4. `test_single_universe`: `FrameAssembler(make_layout(1, 1, 1, 0))`, sequences
   1, 2, 3, 6, 7 on port 1 from "a" -> SEQ_UNIVERSE, `lost_packets() == 2`.
5. `test_off`: new assembler -> SEQ_OFF; 36 packets with sequence 0 from "a" -> SEQ_OFF,
   `lost_packets() == 0`, `universe_status(1.0)[0].lost is None`.
6. `test_mixed_sources`: `feed_shared(asm, 10, skip=(50,))` then
   `feed_universe(asm, 10, skip=(7,))` -> SEQ_MIXED, `lost_packets() == 2`.
7. `test_two_shared_sources`: `feed_shared(5, source="a")`, then `feed_shared(5, source="b")`
   -> SEQ_SHARED, `lost_packets() == 0`.
8. `test_reset_keeps_mode`: `feed_shared(asm, 3, skip=(40,))` -> lost 1;
   `reset_counters()` -> lost 0 and still SEQ_SHARED.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v`: test_assembler all
  pass; the rest of the suite passes too (status_view shows the int or None with str(),
  that is fixed in R37 but no existing test breaks).
- progress.md: R35 = done, one note line.
