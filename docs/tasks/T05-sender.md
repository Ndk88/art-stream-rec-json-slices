# T05 — Test sender (Art-Net emulator)

## Goal
Implement `tools/send_test.py` exactly as specified in `docs/ARCHITECTURE.md` section 4.7.
It lets the user test the sniffer without TouchDesigner: any number of universes,
three color patterns, optional simulated packet loss.

## Files
- create `tools/__init__.py` (empty)
- create `tools/send_test.py`
- create `tests/test_send_test.py`
- update `docs/progress.md`

Do NOT modify anything in `artnet/` or `sniffer.py`.

## Order of work (one file per step, run tests after each)
1. `tools/__init__.py`, `tools/send_test.py`
2. `tests/test_send_test.py`

## Tests (tests/test_send_test.py) — all required
Import with `from tools import send_test`. Redirect stdout/stderr of `main` with
`contextlib.redirect_stdout(io.StringIO())` / `redirect_stderr`. Close every socket.

1. `make_frame("static", 3, 0) == bytes([255,0,0,0, 0,0,255,0, 255,0,0,0])`, and the same for frame 99.
2. `make_frame("chase", 4, 0)` has W=255 only on chip 0; `make_frame("chase", 4, 5)` only on chip 1.
3. `make_frame("rainbow", 2, 0) == bytes([255,0,0,0, 0,255,255,0])`;
   first chip of `make_frame("rainbow", 2, 30)` == `(128, 255, 0, 0)`.
4. `len(make_frame("rainbow", 104, 7)) == 416`; `len(make_frame("static", 128, 0)) == 512`.
5. `make_frame` raises ValueError for pattern `"bogus"`, chips 0 and chips 129.
6. `sequence_for`: 0 -> 1, 254 -> 255, 255 -> 1, 509 -> 255.
7. `should_drop`: drop_every 0 -> always False; drop_every 3 -> frames 2 and 5 True, frames 0, 1, 3 False.
8. Integration: receiver `open_socket("127.0.0.1", 0)` from `artnet.receiver`;
   `send_test.main(["--port", str(port), "--universes", "3", "--fps", "50",
   "--duration", "0.3", "--chips", "8"])` returns 0; then drain the receiver with
   `run(sock, stats, lambda now: None, duration=0.1)`.
   Assert: 3 universes with port_address 0, 1, 2; `total_packets` is a multiple of 3 and
   between 36 and 54; every universe has `lost_total == 0`.
9. Loss: same setup with `["--fps", "100", "--duration", "0.2", "--drop-every", "3", "--chips", "4"]`
   -> one universe with `lost_total > 0` and `reordered_total == 0`.
10. `--no-seq`: received `last_packet.sequence == 0`.
11. `main(["--chips", "200", "--duration", "0.1"])` returns 2 and stderr starts with `"error:"`.

## Do NOT
- Do not run `python tools/send_test.py` yourself without `--duration` (max 2).
- Do not use threads.

## Acceptance
- `python -m unittest discover -s tests -v` passes (all earlier tests too), < 4 s.
- `docs/progress.md`: T05 = done, one note line.
