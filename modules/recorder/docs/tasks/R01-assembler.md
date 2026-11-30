# R01 — Frame assembler

## Goal
Implement `recorder/core/assembler.py` exactly as specified in
`modules/recorder/docs/ARCHITECTURE.md` section 4. Pure logic: no sockets, no time calls,
no printing. Time always comes in as `now`.

## Files
- create `modules/recorder/__init__.py` (empty)
- create `modules/recorder/core/__init__.py` (empty)
- create `modules/recorder/core/assembler.py`
- create `modules/recorder/tests/__init__.py` (empty)
- create `modules/recorder/tests/test_assembler.py`
- update `modules/recorder/docs/progress.md`

Imports: `from common.format import Layout`, `from common.protocol import OP_DMX, ArtDmxPacket`.
Tests also use `make_layout`, `build_artdmx`, `parse_packet`, `OP_NZS`.

## Test helper (put in test_assembler.py)
```python
def pkt(port: int, data: bytes, seq: int = 0) -> ArtDmxPacket:
    return parse_packet(build_artdmx(port, data, seq))
```
Main fixture: `layout = make_layout(5, 5, 3, 2)` -> 3 universes, ports 5, 6, 7;
2 chips per universe (last one 1 chip); start channel 3 -> `dmx_offset` 2; stride 20.

## Tests (modules/recorder/tests/test_assembler.py) — all required
1. `sequence_gap`: every row of the table in ARCHITECTURE 4 (subTest).
2. New assembler: `build_frame() == bytes(20)`, `latest_complete() is None`, `complete_count == 0`.
3. Completion. `u5 = bytes([9, 9]) + bytes(range(1, 9))`, `u6 = bytes([9, 9]) + bytes(range(11, 19))`,
   `u7 = bytes([9, 9]) + bytes(range(21, 25)) + bytes([77] * 4)`.
   `on_packet` results in order: u5 -> False, u6 -> False, u5 again -> False, u7 -> True.
   `latest_complete() == bytes(range(1, 9)) + bytes(range(11, 19)) + bytes(range(21, 25))`,
   `complete_count == 1`. Then u7 again -> False and `complete_count` stays 1.
4. Short data: one packet to port 5 with `bytes([0, 0, 1, 2, 3])` ->
   `build_frame() == bytes([1, 2, 3]) + bytes(17)`.
5. Ignored: packets to ports 4 and 8 return False; an ArtNzs packet to port 5
   (build an ArtDmx, then replace bytes 8..10 with `OP_NZS.to_bytes(2, "little")` and parse)
   returns False; afterwards `build_frame() == bytes(20)` and all `packets` in
   `universe_status(1.0)` are 0.
6. Loss: port 5 sequences 1, 2, 5; port 6 sequences 254, 255, 1; port 7 sequences 10, 9, 10 ->
   `lost_packets() == 2`; per-universe `lost` == [2, 0, 0].
7. First packet never counts as loss: one packet with sequence 200 -> `lost_packets() == 0`.
8. Snapshot: new assembler -> `snapshot() == (bytes(20), 3)`; after one packet to port 6 with
   `bytes([0, 0]) + bytes([1] * 8)` -> `snapshot() == (bytes(8) + bytes([1] * 8) + bytes(4), 2)`;
   next `snapshot()[1] == 3`; `complete_count` is still 0.
9. Status: packets to port 5 at now=2.0 (10 bytes) and now=3.0 (12 bytes);
   `universe_status(3.5)[0] == UniverseStatus(5, 2, 0, 0.5, 12)`,
   `[1] == UniverseStatus(6, 0, 0, None, 0)`, ports in order [5, 6, 7].
10. Reset: send `bytes([0, 0]) + bytes([3] * 8)` with sequence 1 to ports 5, 6, 7, then port 5
    with sequence 4 (2 lost). `reset_counters()` -> `complete_count == 0`, `lost_packets() == 0`,
    `latest_complete() is None`, `build_frame() == bytes([3] * 20)` (data kept), all `packets` 0.
    Then port 5 with sequence 5 returns False and `lost_packets()` stays 0.
11. 12 universes: `make_layout(1536, 0, 1, 0)`; for p in 0..11 send `bytes([p]) * 512` to port p:
    results are 11 x False then True; `latest_complete()` has length 6144 and its last 512 bytes
    are `bytes([11]) * 512`.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes, < 2 s.
- No `time` import, no sockets, no prints in `assembler.py`.
- `modules/recorder/docs/progress.md`: R01 = done, one note line.
