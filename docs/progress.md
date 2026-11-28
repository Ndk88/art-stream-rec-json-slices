# Progress

| Task | Title                        | Status  |
|------|------------------------------|---------|
| T01  | protocol.py + tests          | done    |
| T02  | stats.py + tests             | done    |
| T03  | render.py + terminal.py      | done    |
| T04  | receiver.py + sniffer.py     | done    |
| T05  | tools/send_test.py           | done    |
| T06  | README + manual check with TD | todo    |

## Notes
<!-- One line per finished task: date, task, short note. Agent appends here. -->
2026-11-28 T01: protocol.py implemented per ARCHITECTURE.md 3/4.1; 22 tests pass.
2026-11-28 T02: stats.py per ARCHITECTURE.md 4.2 (sequence_gap, UniverseState, Stats); 39 tests pass.
2026-11-28 T03: render.py + terminal.py per ARCHITECTURE.md 4.3/4.4 (pure table builder, VT mode, write_frame); 53 tests pass.
2026-11-28 T04: receiver.py (open_socket, run loop) + sniffer.py (argparse CLI) per ARCHITECTURE.md 4.5/4.6; 60 tests pass.
2026-11-28 T05: tools/send_test.py (static/chase/rainbow patterns, drop-every, seq wrap, CLI) per ARCHITECTURE.md 4.7; 73 tests pass.
