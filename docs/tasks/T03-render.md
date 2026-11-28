# T03 — Table rendering and terminal output

## Goal
Implement `artnet/render.py` and `artnet/terminal.py` exactly as specified in
`docs/ARCHITECTURE.md` sections 4.3 and 4.4. Constants, format strings and the example
output there are exact — copy them, do not redesign the layout.

## Files
- create `artnet/render.py`
- create `artnet/terminal.py`
- create `tests/test_render.py` (covers both modules)
- update `docs/progress.md`

Do NOT modify `artnet/protocol.py` or `artnet/stats.py`.

## Order of work (one file per step, run tests after each)
1. `artnet/render.py`
2. `artnet/terminal.py`
3. `tests/test_render.py`

## Tests (tests/test_render.py) — all required
Build stats with `Stats()` + `parse_packet(build_artdmx(...))`, never sleep.

1. `display_rgb(250, 0, 100, 10) == (255, 10, 110)`.
2. `color_swatch(255, 128, 0, 10) == "\x1b[48;2;255;138;10m  \x1b[0m"`.
3. `format_chip((255, 128, 0, 10))` equals the exact string from ARCHITECTURE.md 4.3,
   and `len(strip_ansi(...)) == 32`. `format_chip(None) == "-"`.
4. `strip_ansi("\x1b[2mab\x1b[0mc\x1b[?25l") == "abc"`.
5. Empty stats: `strip_ansi(render_table(Stats(), 0.0, "0.0.0.0:6454", 5))` has 4 lines;
   line 1 == `"Art-Net sniffer  bind 0.0.0.0:6454  uptime 00:00:00  total 0  invalid 0"`,
   line 2 == `"ArtDmx 0 | ArtNzs 0 | ArtPoll 0 | ArtPollReply 0 | ArtSync 0 | Unknown 0"`,
   line 4 == `"waiting for Art-Net packets..."`.
6. Reproduce the example from ARCHITECTURE.md 4.3 and compare all 6 stripped lines exactly:
   - port 0, data = `bytes([255, 128, 0, 10, 1, 2, 3, 4]) + bytes(408)`, sequence 7,
     source "192.168.1.10", now 100.0
   - port 0x123, data = `bytes([1, 2, 3])`, source "10.0.0.2", now 100.5
   - ports 10, 11, 12, data = `bytes(8)`, source "10.0.0.3", now 100.9 each
   - `render_table(stats, 101.0, "0.0.0.0:6454", 2)`
7. Stale: same universe set, `render_table(stats, 110.0, ..., 10)` -> the raw (not stripped)
   row for port 0 starts with `"\x1b[2m"` and ends with `"\x1b[0m"`, and its stripped
   PPS column shows `stale`.
8. Short data: port 0 with `bytes([1, 2, 3])` -> CHIP 1 and CHIP 2 both show `-`.
9. `_format_uptime(3725.9) == "01:02:05"`, `_format_uptime(360000) == "100:00:00"`.
10. `write_frame("a\nb", stream)` with `io.StringIO` -> `stream.getvalue() ==
    "\x1b[Ha\x1b[K\nb\x1b[K\n\x1b[J"`.
11. `enable_vt_mode()` runs without raising (any platform).

## Acceptance
- `python -m unittest discover -s tests -v` passes (all earlier tests too), < 2 s.
- `render.py` contains no `print`; `terminal.py` writes only via the `stream` argument.
- `docs/progress.md`: T03 = done, one note line.
