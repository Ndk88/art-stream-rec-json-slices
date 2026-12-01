"""JSON v1 show format: constants, layout, meta/debug builders, part encoding, names.

Pure logic only: no files, no sockets, no printing.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from common.protocol import CHANNELS_PER_CHIP, MAX_DMX_LENGTH

# --- constants -------------------------------------------------------------

FORMAT_NAME: str = "json"
FORMAT_VERSION: str = "1"
MAX_FPS: int = 60
MAX_PORT_ADDRESS: int = 32767
META_FILE: str = "meta.json"
PART_NAME_RE: re.Pattern[str] = re.compile(r"^seq_slice_\d{4}\.json$")
ZIP_SUFFIX: str = ".zip"
PARTIAL_SUFFIX: str = ".part"
MAX_NAME_LENGTH: int = 40
MAX_SHOW_NAME_LENGTH: int = 100  # whole base name: 40 + "_" + 40 + "_v9999" = 87 fits

META_KEYS: tuple[str, ...] = (
    "fl_f", "fr_v", "rec_at", "rec_v", "inst_n", "chips_t", "chips_c",
    "seq_n", "seq_id", "seq_v", "seq_d", "seq_fps", "seq_f", "seq_f_s",
    "map_s_u", "map_s_c", "map_c_p_c", "map_c_p_u", "map_u_c", "parts",
)

DEBUG_KEYS: tuple[str, ...] = (
    "post_skip_frames", "post_loop_blend_frames", "recorded_frames_raw",
    "missing_frames", "late_frames", "partial_source_frames", "lost_packets",
    "developer_notes", "short_packets", "first_frame_partial",
)


# --- dataclasses -----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UniverseSlice:
    """One universe's share of the chip layout."""

    port_address: int
    first_chip: int
    chip_count: int
    dmx_offset: int

    @property
    def byte_count(self) -> int:
        """DMX bytes used by this slice (chip_count * 4)."""
        return self.chip_count * CHANNELS_PER_CHIP


@dataclass(frozen=True, slots=True)
class Layout:
    """How chips are packed into Art-Net universes (always resolved, never 0)."""

    chips: int
    start_universe: int
    start_channel: int
    chips_per_universe: int

    @property
    def universes(self) -> int:
        """Number of universes needed: ceil(chips / chips_per_universe)."""
        return -(-self.chips // self.chips_per_universe)

    @property
    def stride(self) -> int:
        """Frame stride: chips * 4 values per frame."""
        return self.chips * CHANNELS_PER_CHIP

    def universe_slices(self) -> list[UniverseSlice]:
        """One slice per universe, in ascending port-address order."""
        slices: list[UniverseSlice] = []
        for k in range(self.universes):
            first = k * self.chips_per_universe
            count = min(self.chips, (k + 1) * self.chips_per_universe) - first
            slices.append(
                UniverseSlice(
                    port_address=self.start_universe + k,
                    first_chip=first,
                    chip_count=count,
                    dmx_offset=self.start_channel - 1,
                )
            )
        return slices


@dataclass(frozen=True, slots=True)
class PartInfo:
    """One part file: frames first_f .. first_f + frames - 1 (1-based)."""

    file: str
    first_f: int
    frames: int


@dataclass(frozen=True, slots=True)
class ShowInfo:
    """User-entered show information for meta.json."""

    installation_name: str
    chips_tag: str
    sequence_name: str
    sequence_version: int


# --- functions -------------------------------------------------------------


def max_chips_per_universe(start_channel: int) -> int:
    """Maximum chips that fit into one universe at a 1-based start channel."""
    return (MAX_DMX_LENGTH - (start_channel - 1)) // CHANNELS_PER_CHIP


def make_layout(
    chips: int, start_universe: int, start_channel: int, chips_per_universe: int = 0
) -> Layout:
    """Build a validated Layout; chips_per_universe 0 means auto (max per universe).

    Raises ValueError when chips < 1, start_channel not in 1..509,
    start_universe not in 0..32767, chips_per_universe out of range, or the
    layout would run past port-address 32767.
    """
    if chips < 1:
        raise ValueError("chips must be >= 1")
    if not 1 <= start_channel <= 509:
        raise ValueError("start_channel must be in 1..509")
    if not 0 <= start_universe <= MAX_PORT_ADDRESS:
        raise ValueError("start_universe must be in 0..32767")
    if chips_per_universe == 0:
        chips_per_universe = max_chips_per_universe(start_channel)
    if not 1 <= chips_per_universe <= max_chips_per_universe(start_channel):
        raise ValueError("chips_per_universe out of range")
    layout = Layout(chips, start_universe, start_channel, chips_per_universe)
    if start_universe + layout.universes - 1 > MAX_PORT_ADDRESS:
        raise ValueError("layout exceeds port-address 32767")
    return layout


def part_file_name(index: int) -> str:
    """File name of a 0-based part index, e.g. 0 -> 'seq_slice_0000.json'."""
    if not 0 <= index <= 9999:
        raise ValueError("part index must be in 0..9999")
    return f"seq_slice_{index:04d}.json"


def plan_parts(total_frames: int, frames_per_part: int) -> list[PartInfo]:
    """Split total_frames into consecutive parts; the last one may be shorter.

    Raises ValueError if total_frames < 1 or frames_per_part < 1.
    """
    if total_frames < 1:
        raise ValueError("total_frames must be >= 1")
    if frames_per_part < 1:
        raise ValueError("frames_per_part must be >= 1")
    parts: list[PartInfo] = []
    first = 1
    index = 0
    while first <= total_frames:
        count = min(frames_per_part, total_frames - first + 1)
        parts.append(PartInfo(part_file_name(index), first, count))
        first += count
        index += 1
    return parts


def build_meta(
    info: ShowInfo,
    layout: Layout,
    fps: int,
    parts: Sequence[PartInfo],
    seq_id: str,
    recorded_at: str,
    recorder_version: str,
) -> dict[str, object]:
    """Build the meta object; keys exactly META_KEYS, in that order.

    Raises ValueError if fps is not in 1..60 or parts is empty.
    """
    if not 1 <= fps <= MAX_FPS:
        raise ValueError("fps must be in 1..60")
    if not parts:
        raise ValueError("parts must not be empty")
    total = sum(p.frames for p in parts)
    return {
        "fl_f": FORMAT_NAME,
        "fr_v": FORMAT_VERSION,
        "rec_at": recorded_at,
        "rec_v": recorder_version,
        "inst_n": info.installation_name,
        "chips_t": info.chips_tag,
        "chips_c": str(layout.chips),
        "seq_n": info.sequence_name,
        "seq_id": seq_id,
        "seq_v": str(info.sequence_version),
        "seq_d": f"{total / fps:.3f}",
        "seq_fps": str(fps),
        "seq_f": str(total),
        "seq_f_s": str(layout.stride),
        "map_s_u": str(layout.start_universe),
        "map_s_c": str(layout.start_channel),
        "map_c_p_c": str(CHANNELS_PER_CHIP),
        "map_c_p_u": str(layout.chips_per_universe),
        "map_u_c": str(layout.universes),
        "parts": [
            {"file": p.file, "first_f": str(p.first_f), "frames": str(p.frames)}
            for p in parts
        ],
    }


def build_debug(counters: Mapping[str, int], developer_notes: str) -> dict[str, str]:
    """Build the debug object; keys exactly DEBUG_KEYS, in that order.

    developer_notes is stored as-is; every other key is
    str(int(counters.get(key, 0))). Raises ValueError if counters has a key
    not in DEBUG_KEYS, or the key 'developer_notes'.
    """
    for key in counters:
        if key == "developer_notes" or key not in DEBUG_KEYS:
            raise ValueError(f"unknown debug counter '{key}'")
    debug: dict[str, str] = {}
    for key in DEBUG_KEYS:
        if key == "developer_notes":
            debug[key] = developer_notes
        else:
            debug[key] = str(int(counters.get(key, 0)))
    return debug


def encode_part(
    frames: Sequence[bytes], stride: int
) -> dict[str, list[dict[str, list[int]]]]:
    """Encode frames to a part document; holds are written as {}.

    The first element is always a full frame. Raises ValueError if frames is
    empty or any frame length does not equal stride.
    """
    if not frames:
        raise ValueError("frames must not be empty")
    seq: list[dict[str, list[int]]] = []
    previous = b""
    for i, frame in enumerate(frames):
        if len(frame) != stride:
            raise ValueError("frame length does not match stride")
        if i > 0 and frame == previous:
            seq.append({})
        else:
            seq.append({"d": list(frame)})
            previous = frame
    return {"seq": seq}


def decode_part(part: Mapping[str, object]) -> list[bytes]:
    """Decode a part document back to frames; {} repeats the previous frame.

    No validation (see common.validate).
    """
    frames: list[bytes] = []
    previous = b""
    for element in part["seq"]:  # type: ignore[union-attr]
        if element:
            previous = bytes(element["d"])  # type: ignore[arg-type]
        frames.append(previous)
    return frames


def dumps_compact(obj: object) -> bytes:
    """Serialize compactly: no whitespace, UTF-8, non-ASCII kept as-is."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sanitize_name(text: str, max_length: int = MAX_NAME_LENGTH) -> str:
    """Sanitize a name for the zip base name (spec section 2, 6 steps; cut to max_length)."""
    name = re.sub(r"[^A-Za-z0-9_-]", "_", text)
    name = re.sub(r"_+", "_", name)
    name = name.strip("_-")
    name = name[:max_length]
    name = name.strip("_-")
    return name or "show"


def zip_base_name(installation_name: str, sequence_name: str, sequence_version: int) -> str:
    """Zip / show folder base name: '<installation>_<sequence>_v<version>' (spec section 2)."""
    return f"{sanitize_name(installation_name)}_{sanitize_name(sequence_name)}_v{sequence_version}"