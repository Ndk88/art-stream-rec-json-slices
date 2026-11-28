"""Render the Art-Net statistics table as a string (T03).

Implements docs/ARCHITECTURE.md section 4.3.
Pure logic only: builds strings, no printing, no I/O.
"""

import re

from artnet.protocol import get_chip
from artnet.stats import Stats

# --- constants --------------------------------------------------------------

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
OPCODE_ORDER = ("ArtDmx", "ArtNzs", "ArtPoll", "ArtPollReply", "ArtSync", "Unknown")
CHIP_WIDTH = 32  # visible width of one formatted chip
ROW_FMT = (
    "{univ:<9} {addr:>5}  {source:<15} {pps:>6} {seq:>5} {lost:>5} "
    "{ooo:>5} {length:>5}  {chip1}  {chip2}"
)


def display_rgb(r: int, g: int, b: int, w: int) -> tuple[int, int, int]:
    """Return (R, G, B) with white added to each channel, clipped at 255."""
    return (min(255, r + w), min(255, g + w), min(255, b + w))


def color_swatch(r: int, g: int, b: int, w: int) -> str:
    """Return two spaces on a 24-bit true-color background derived from the chip."""
    dr, dg, db = display_rgb(r, g, b, w)
    return f"\x1b[48;2;{dr};{dg};{db}m  \x1b[0m"


def format_chip(chip: tuple[int, int, int, int] | None) -> str:
    """Format one RGBW chip as swatch + decimal + hex, or '-' for None."""
    if chip is None:
        return "-"
    r, g, b, w = chip
    return (
        f"{color_swatch(r, g, b, w)} {r:3d} {g:3d} {b:3d} {w:3d} "
        f"| {r:02X} {g:02X} {b:02X} {w:02X}"
    )


def strip_ansi(text: str) -> str:
    """Return text without any ANSI escape sequences."""
    return ANSI_RE.sub("", text)


def _pad_visible(text: str, width: int) -> str:
    """Pad text with trailing spaces to a visible width, ignoring ANSI codes."""
    visible = len(strip_ansi(text))
    if visible < width:
        return text + " " * (width - visible)
    return text


def _format_uptime(seconds: float) -> str:
    """Format seconds as 'HH:MM:SS' (hours may exceed 99)."""
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def render_table(stats: Stats, now: float, bind: str, max_rows: int) -> str:
    """Build the full table frame as one string (lines joined with '\\n')."""
    uptime = now - stats.started_at if stats.started_at is not None else 0.0
    lines = [
        (
            f"Art-Net sniffer  bind {bind}  uptime {_format_uptime(uptime)}  "
            f"total {stats.total_packets}  invalid {stats.invalid_packets}"
        ),
        " | ".join(f"{name} {stats.opcode_counts.get(name, 0)}" for name in OPCODE_ORDER),
        ROW_FMT.format(
            univ="UNIV",
            addr="ADDR",
            source="SOURCE",
            pps="PPS",
            seq="SEQ",
            lost="LOST",
            ooo="OOO",
            length="LEN",
            chip1=_pad_visible("CHIP 1", CHIP_WIDTH),
            chip2="CHIP 2",
        ),
    ]
    universes = stats.universes()
    if not universes:
        lines.append("waiting for Art-Net packets...")
        return "\n".join(lines)
    for state in universes[:max_rows]:
        stale = stats.is_stale(state.port_address, now)
        pps = "stale" if stale else f"{stats.universe_pps(state.port_address, now):.1f}"
        packet = state.last_packet
        row = ROW_FMT.format(
            univ=state.label,
            addr=state.port_address,
            source=state.source_ip,
            pps=pps,
            seq=packet.sequence,
            lost=state.lost_total,
            ooo=state.reordered_total,
            length=packet.length,
            chip1=_pad_visible(format_chip(get_chip(packet.data, 0)), CHIP_WIDTH),
            chip2=format_chip(get_chip(packet.data, 1)),
        )
        if stale:
            row = "\x1b[2m" + row + "\x1b[0m"
        lines.append(row)
    hidden = len(universes) - max_rows
    if hidden > 0:
        lines.append(f"... {hidden} more universes")
    return "\n".join(lines)
