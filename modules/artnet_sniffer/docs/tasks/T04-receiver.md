# T04 — UDP receiver and CLI entry point

## Goal
Implement `artnet/receiver.py` and `sniffer.py` exactly as specified in
`docs/ARCHITECTURE.md` sections 4.5 and 4.6 (the pseudo-code for `run` and the numbered
steps for `main` are exact). After this task the sniffer works end to end.

## Files
- create `artnet/receiver.py`
- create `sniffer.py` (project root)
- create `tests/test_receiver.py` (covers both)
- update `docs/progress.md`

Do NOT modify `protocol.py`, `stats.py`, `render.py`, `terminal.py`.

## Order of work (one file per step, run tests after each)
1. `artnet/receiver.py`
2. `sniffer.py`
3. `tests/test_receiver.py`

## Tests (tests/test_receiver.py) — all required
All sockets bind to `127.0.0.1` with port 0; read the real port with `sock.getsockname()[1]`.
Close every socket (use `addCleanup(sock.close)`). Total test time must stay under 3 s.

1. `open_socket("127.0.0.1", 0)` returns a bound UDP socket with port > 0.
2. Binding a port that is already taken (another plain socket bound to it, no reuse)
   raises `OSError`.
3. Integration: open receiver; from a second socket send 10 ArtDmx packets
   (`build_artdmx(3, bytes(8), sequence=i + 1)`, i = 0..9) and one `b"garbage"` packet
   BEFORE calling `run`; then `run(sock, stats, frames.append, refresh_hz=20, duration=0.3)`.
   Assert: `total_packets == 10`, `invalid_packets == 1`, one universe with
   `source_ip == "127.0.0.1"`, `lost_total == 0`, and `3 <= len(frames) <= 8`.
4. `run` returns within 0.5 s when `duration=0.2` and no packets arrive.
5. `sniffer.main(["--host", "127.0.0.1", "--port", "0", "--duration", "0.2", "--rows", "5"])`
   with stdout redirected (`contextlib.redirect_stdout(io.StringIO())`) returns 0;
   output contains `"Art-Net sniffer"`, `"\x1b[?25l"`, `"\x1b[?25h"` and `"stopped: total 0"`.
6. `sniffer.main` on a port that is already taken returns 1 and stderr
   (`contextlib.redirect_stderr`) contains `"error: cannot bind"` and `"--reuse"`.
7. `parse_args([])` defaults: host `"0.0.0.0"`, port 6454, refresh 10.0, duration None,
   reuse False, rows >= 1.

To import `sniffer.py` from tests: the project root is on `sys.path` when tests are run with
`python -m unittest discover -s tests` from the root, so a plain `import sniffer` works.

## Do NOT
- Do not run `python sniffer.py` yourself. The user will test it manually with TouchDesigner.
- Do not use threads anywhere.

## Acceptance
- `python -m unittest discover -s tests -v` passes (all earlier tests too), < 3 s.
- `docs/progress.md`: T04 = done, one note line.
