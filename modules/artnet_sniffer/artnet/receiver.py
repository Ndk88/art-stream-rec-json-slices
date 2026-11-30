"""UDP socket and receive loop (T04).

Implements docs/ARCHITECTURE.md section 4.5.
Single thread only; time comes from an injectable clock.
"""

import socket
import time
from typing import Callable

from artnet.protocol import ArtNetParseError, parse_packet
from artnet.stats import Stats

RECV_BUFSIZE = 2048
SOCKET_TIMEOUT = 0.02


def open_socket(
    host: str, port: int, reuse: bool = False, rcvbuf: int = 1 << 20
) -> socket.socket:
    """Create, configure and bind a UDP socket.

    If ``reuse`` is true, SO_REUSEADDR is set. The receive buffer is raised
    to ``rcvbuf`` (ignored on failure). On bind failure the socket is closed
    and the OSError is re-raised.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if reuse:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)
    except OSError:
        pass
    try:
        sock.bind((host, port))
    except OSError:
        sock.close()
        raise
    return sock


def run(
    sock: socket.socket,
    stats: Stats,
    on_frame: Callable[[float], None],
    refresh_hz: float = 10.0,
    duration: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    """Receive packets until ``duration`` seconds elapsed (or forever) and
    feed ``stats``, calling ``on_frame(now)`` at roughly ``refresh_hz`` Hz.

    KeyboardInterrupt propagates to the caller.
    """
    sock.settimeout(SOCKET_TIMEOUT)
    start = clock()
    next_frame = start
    while True:
        now = clock()
        if duration is not None and now - start >= duration:
            return
        try:
            raw, (ip, _port) = sock.recvfrom(RECV_BUFSIZE)
        except (TimeoutError, ConnectionResetError):
            raw = None
        if raw is not None:
            now = clock()
            try:
                stats.on_packet(parse_packet(raw), ip, now)
            except ArtNetParseError:
                stats.on_invalid(now)
        now = clock()
        if now >= next_frame:
            on_frame(now)
            next_frame = now + 1.0 / refresh_hz