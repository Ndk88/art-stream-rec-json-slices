"""Art-Net sniffer CLI entry point (T04).

Implements docs/ARCHITECTURE.md section 4.6.
Wires together protocol, stats, render, terminal and receiver modules.
"""

import argparse
import shutil
import sys

from artnet.receiver import open_socket, run
from artnet.render import render_table
from artnet.stats import Stats
from artnet.terminal import HIDE_CURSOR, SHOW_CURSOR, enable_vt_mode, write_frame


def default_rows() -> int:
    """Return a sensible default number of table rows for this terminal."""
    return max(1, shutil.get_terminal_size().lines - 5)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parse command-line arguments (see ARCHITECTURE.md 4.6 for defaults)."""
    parser = argparse.ArgumentParser(description="Art-Net sniffer")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=6454)
    parser.add_argument("--refresh", type=float, default=10.0)
    parser.add_argument("--rows", type=int, default=default_rows())
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--reuse", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the sniffer; return 0 on success, 1 if the socket cannot be bound."""
    args = parse_args(argv)
    bind = f"{args.host}:{args.port}"
    try:
        sock = open_socket(args.host, args.port, reuse=args.reuse)
    except OSError as exc:
        print(
            f"error: cannot bind {bind}: {exc}. "
            "The port may be busy: close the other Art-Net app or use --reuse",
            file=sys.stderr,
        )
        return 1
    stats = Stats()
    enable_vt_mode()
    sys.stdout.write(HIDE_CURSOR)
    sys.stdout.flush()

    def on_frame(now: float) -> None:
        write_frame(render_table(stats, now, bind, args.rows), sys.stdout)

    try:
        run(sock, stats, on_frame, refresh_hz=args.refresh, duration=args.duration)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
        sys.stdout.write(SHOW_CURSOR + "\n")
        sys.stdout.flush()
        print(
            f"stopped: total {stats.total_packets}, "
            f"invalid {stats.invalid_packets}, "
            f"universes {len(stats.universes())}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())