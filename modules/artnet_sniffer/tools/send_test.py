"""Art-Net sender/emulator for testing without TouchDesigner (T05).

Implements docs/ARCHITECTURE.md section 4.7.
Sends ArtDmx datagrams for any number of universes with one of three
color patterns and optional simulated packet loss.
"""

import argparse
import colorsys
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from artnet.protocol import build_artdmx

MAX_CHIPS = 128  # 128 * 4 = 512 channels


def _chip_rgbw(pattern: str, i: int, chips: int, frame_index: int) -> tuple[int, int, int, int]:
    """Return the (R, G, B, W) values of one chip in a pattern frame."""
    if pattern == "static":
        return (255, 0, 0, 0) if i % 2 == 0 else (0, 0, 255, 0)
    if pattern == "chase":
        return (0, 0, 0, 255) if i == frame_index % chips else (0, 0, 0, 0)
    hue = (i / chips + frame_index / 120) % 1.0
    r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
    return (round(r * 255), round(g * 255), round(b * 255), 0)


def make_frame(pattern: str, chips: int, frame_index: int) -> bytes:
    """Build one DMX frame of ``chips`` RGBW chips for ``pattern``.

    Returns ``chips * 4`` bytes (R, G, B, W per chip). Raises ValueError
    for an unknown pattern or ``chips`` not in 1..MAX_CHIPS.
    """
    if pattern not in ("static", "chase", "rainbow"):
        raise ValueError(f"unknown pattern: {pattern!r}")
    if not 1 <= chips <= MAX_CHIPS:
        raise ValueError(f"chips must be in 1..{MAX_CHIPS}")
    frame = bytearray()
    for i in range(chips):
        frame.extend(_chip_rgbw(pattern, i, chips, frame_index))
    return bytes(frame)


def sequence_for(frame_index: int) -> int:
    """Return the 1..255 Art-Net sequence number for a frame index."""
    return (frame_index % 255) + 1


def should_drop(frame_index: int, drop_every: int) -> bool:
    """Return True if this frame should be simulated as lost.

    drop_every <= 0 disables dropping.
    """
    if drop_every <= 0:
        return False
    return (frame_index + 1) % drop_every == 0


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parse command-line arguments (see ARCHITECTURE.md 4.7 for defaults)."""
    parser = argparse.ArgumentParser(description="Art-Net test sender")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=6454)
    parser.add_argument("--universes", type=int, default=1)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--chips", type=int, default=104)
    parser.add_argument("--fps", type=float, default=44.0)
    parser.add_argument("--duration", type=float, default=5.0)
    parser.add_argument(
        "--pattern", choices=("static", "chase", "rainbow"), default="rainbow"
    )
    parser.add_argument("--drop-every", type=int, default=0)
    parser.add_argument("--no-seq", action="store_true")
    parser.add_argument("--broadcast", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Send ArtDmx frames at a fixed rate; return 0 on success, 2 on invalid arguments."""
    args = parse_args(argv)
    if (
        not 1 <= args.chips <= MAX_CHIPS
        or args.universes < 1
        or args.start + args.universes - 1 > 32767
    ):
        print(
            f"error: chips must be in 1..{MAX_CHIPS}, universes must be >= 1 "
            "and the last port_address must be <= 32767",
            file=sys.stderr,
        )
        return 2
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if args.broadcast:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        start_time = time.monotonic()
        frame_index = 0
        packets_sent = 0
        try:
            while True:
                if args.duration > 0 and time.monotonic() - start_time >= args.duration:
                    break
                target = start_time + frame_index / args.fps
                time.sleep(max(0.0, target - time.monotonic()))
                data = make_frame(args.pattern, args.chips, frame_index)
                seq = 0 if args.no_seq else sequence_for(frame_index)
                if not should_drop(frame_index, args.drop_every):
                    for addr in range(args.start, args.start + args.universes):
                        sock.sendto(build_artdmx(addr, data, seq), (args.host, args.port))
                        packets_sent += 1
                frame_index += 1
        except KeyboardInterrupt:
            pass
    finally:
        sock.close()
    print(
        f"sent {packets_sent} packets, {frame_index} frames, "
        f"{args.universes} universe(s) to {args.host}:{args.port}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
