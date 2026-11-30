"""Terminal control for in-place frame redraw (T03).

Implements docs/ARCHITECTURE.md section 4.4.
Writes only through the ``stream`` argument; no printing.
"""

import ctypes
import sys
from typing import TextIO

HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"

_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004


def enable_vt_mode() -> None:
    """Enable ANSI/VT escape processing on the Windows console.

    No-op on other platforms and on any failure; must never raise.
    """
    if sys.platform != "win32":
        return
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | _ENABLE_VIRTUAL_TERMINAL_PROCESSING)
    except Exception:
        pass


def write_frame(frame: str, stream: TextIO) -> None:
    """Write ``frame`` to ``stream`` as one in-place terminal redraw, then flush."""
    out = "\x1b[H" + "".join(line + "\x1b[K\n" for line in frame.split("\n")) + "\x1b[J"
    stream.write(out)
    stream.flush()
