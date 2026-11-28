# T02 — Statistics module

## Goal
Implement `sequence_gap`, `UniverseState` and `Stats` exactly as specified in
`docs/ARCHITECTURE.md` section 4.2 (read the bullet list under the API carefully).
Pure logic: no sockets, no printing, no `time` calls — time always comes in as `now`.

## Files
- create `artnet/stats.py`
- create `tests/test_stats.py`
- update `docs/progress.md`

Do NOT modify `artnet/protocol.py`. Build test packets with `build_artdmx` + `parse_packet`
from `artnet.protocol`.

## Implementation hints
- `arrivals` field: `field(default_factory=collections.deque)`.
- Write a private helper `_prune(arrivals, now)` that pops timestamps `<= now - pps_window`
  from the left. Call it from both `on_packet` and `universe_pps`.
- `started_at` is set once, on the first `on_packet` or `on_invalid` call.
- Keep the file under 150 lines.

## Tests (tests/test_stats.py) — all required
1. `sequence_gap`: every row of the table in ARCHITECTURE.md 4.2 (use `subTest`).
2. First DMX packet creates a universe: `packets_total == 1`, `lost_total == 0`,
   correct `label`, `source_ip`, `last_seen`.
3. Loss: sequences 1, 2, 5 on one universe -> `lost_total == 2`.
4. Wrap: sequences 254, 255, 1, 2 -> `lost_total == 0`, `reordered_total == 0`.
5. Reorder: sequences 10, 9 -> `reordered_total == 1`, `lost_total == 0`.
6. Recovery after reorder: sequences 10, 9, 10 -> `reordered_total == 1`, `lost_total == 0`
   (proves `last_packet` is always replaced).
7. Sequence disabled: sequences 0, 0, 0 -> `lost_total == 0`, `reordered_total == 0`.
8. pps: 44 packets at `now = 100.0 + i / 44` (i = 0..43) -> `universe_pps(addr, 100.0 + 43/44)`
   is 44.0 (assertAlmostEqual, delta 1.0); `universe_pps(addr, 105.0)` == 0.0.
9. Sorting: send to port_address 5, then 1, then 3 -> `universes()` order is 1, 3, 5.
10. Counters: one ArtPoll + two ArtDmx + one `on_invalid` -> `total_packets == 3`,
    `invalid_packets == 1`, `opcode_counts == {"ArtPoll": 1, "ArtDmx": 2}`,
    no universe created by the ArtPoll.
11. `started_at` equals the `now` of the very first event and does not change afterwards.
12. Stale: `stale_after=3.0`, packet at 10.0 -> `is_stale(addr, 12.9)` False,
    `is_stale(addr, 13.1)` True; unknown port_address -> True; `universe_pps` of unknown -> 0.0.
13. Source IP: same universe from "10.0.0.1" then "10.0.0.2" -> `source_ip == "10.0.0.2"`.

Tip: to make an ArtPoll packet use `parse_packet(ARTNET_ID + (0x2000).to_bytes(2, "little"))`.

## Acceptance
- `python -m unittest discover -s tests -v` passes (T01 tests too), finishes in < 2 s.
- No `time.sleep`, no `time.time()` / `time.monotonic()` in `stats.py` or its tests.
- `docs/progress.md`: T02 = done, one note line.
