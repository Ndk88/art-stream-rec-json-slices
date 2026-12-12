"""Form field rules for the recorder (R04).

Pure logic: no tkinter, no files, no printing. All form values travel as
``dict[str, str]`` (tkinter variables as text; checkboxes "0"/"1").
Error messages are part of the API: do not rephrase them.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from common.format import (
    MAX_NAME_LENGTH,
    Layout,
    ShowInfo,
    make_layout,
    max_chips_per_universe,
)
from recorder.core.patch_csv import PatchResult, patch_tip
from recorder.core.writer import COMPRESSION_METHODS, DEFAULT_COMPRESSION

# --- constants -------------------------------------------------------------

MAX_PARTS: int = 9999
DEFAULTS: dict[str, str] = {
    "installation_name": "Installation",
    "chips_tag": "chip",
    "chips": "104",
    "sequence_name": "Sequence",
    "sequence_version": "1",
    "duration_s": "10",
    "fps": "60",
    "part_seconds": "60",
    "developer_notes": "",
    "start_universe": "0",
    "start_channel": "1",
    "chips_per_universe": "0",
    "skip_enabled": "0",
    "skip_frames": "0",
    "wait_complete": "1",
    "start_on_change": "1",
    "ip": "0.0.0.0",
    "port": "6454",
    "output_dir": "",
    "compression": DEFAULT_COMPRESSION,
    "patch_csv": "",   # patch CSV path; "" = manual mapping
}
REQUIRED_TEXT_KEYS: tuple[str, ...] = ("installation_name", "chips_tag", "sequence_name")
TEXT_KEYS: tuple[str, ...] = REQUIRED_TEXT_KEYS + ("developer_notes",)
NAME_KEYS: tuple[str, ...] = ("installation_name", "sequence_name")   # parts of the zip name
INT_RANGES: dict[str, tuple[int, int]] = {
    "chips": (1, 100000),
    "sequence_version": (1, 9999),
    "duration_s": (0, 86400),
    "fps": (1, 60),
    "part_seconds": (1, 3600),
    "start_universe": (0, 32767),
    "start_channel": (1, 509),
    "chips_per_universe": (0, 128),
    "skip_frames": (0, 100000),
    "port": (1, 65535),
}
BOOL_KEYS: tuple[str, ...] = ("skip_enabled", "wait_complete", "start_on_change")
LAYOUT_KEYS: tuple[str, ...] = ("chips", "start_universe", "start_channel", "chips_per_universe")


# --- dataclass ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RecordConfig:
    """Validated form values ready to build the worker."""

    info: ShowInfo
    layout: Layout
    fps: int
    duration_frames: int
    frames_per_part: int
    skip_frames: int
    wait_complete: bool
    developer_notes: str
    ip: str
    port: int
    output_dir: Path
    compression: str = DEFAULT_COMPRESSION
    start_on_change: bool = True


# --- input filters -----------------------------------------------------------


def is_latin_text(text: str) -> bool:
    """True if text is empty or contains only printable ASCII (32..126)."""
    return all(32 <= ord(ch) <= 126 for ch in text)


def allow_text_input(proposed: str) -> bool:
    """Tk validatecommand for text fields: Latin only."""
    return is_latin_text(proposed)


def allow_name_input(proposed: str) -> bool:
    """Tk validatecommand for name fields: Latin only, at most MAX_NAME_LENGTH chars."""
    return is_latin_text(proposed) and len(proposed) <= MAX_NAME_LENGTH


def allow_digits_input(proposed: str) -> bool:
    """Tk validatecommand for number fields: empty or ASCII digits only."""
    return proposed == "" or (proposed.isascii() and proposed.isdigit())


def allow_ip_input(proposed: str) -> bool:
    """Tk validatecommand for the IP field: up to 15 chars of 0-9 and '.'."""
    return len(proposed) <= 15 and all(ch in "0123456789." for ch in proposed)


def is_ipv4(text: str) -> bool:
    """True if text is a dotted IPv4 address, each part at most 3 digits, value <= 255."""
    parts = text.split(".")
    if len(parts) != 4:
        return False
    for part in parts:
        if not part or not part.isascii() or not part.isdigit() or len(part) > 3:
            return False
        if int(part) > 255:
            return False
    return True


def universe_hint(text: str) -> str:
    """'N.S.U' hint for a 0..32767 port-address, e.g. 291 -> '1.2.3'; '' otherwise."""
    if not allow_digits_input(text) or text == "" or int(text) > 32767:
        return ""
    port = int(text)
    return f"{port >> 8}.{(port >> 4) & 0x0F}.{port & 0x0F}"


# --- validation ---------------------------------------------------------------


def _is_digits(text: str) -> bool:
    """True if text is non-empty ASCII digits only."""
    return bool(text) and text.isascii() and text.isdigit()


def is_patch_mode(values: Mapping[str, str]) -> bool:
    """True when a patch CSV file name is set ("" = manual mapping)."""
    return bool(values.get("patch_csv", "").strip())


def validate_form(
    values: Mapping[str, str], patch: PatchResult | None = None
) -> dict[str, str]:
    """Validate the form; returns {key: message}, empty when valid.

    A missing key counts as "". Each key gets at most one message.
    In patch mode the mapping fields (LAYOUT_KEYS) are not checked: the
    layout comes from the patch CSV. patch is ignored in manual mode.
    """
    errors: dict[str, str] = {}
    patch_mode = is_patch_mode(values)

    if patch_mode:
        if patch is None:
            errors["patch_csv"] = "patch CSV not loaded"
        elif patch.layout is None:
            errors["patch_csv"] = patch_tip(patch)

    for key in TEXT_KEYS:
        text = values.get(key, "")
        if not is_latin_text(text):
            errors[key] = "Latin letters only"
        elif key in REQUIRED_TEXT_KEYS and not text.strip():
            errors[key] = "required"
        elif key in NAME_KEYS and len(text) > MAX_NAME_LENGTH:
            errors[key] = f"max {MAX_NAME_LENGTH} characters"

    for key, (low, high) in INT_RANGES.items():
        if patch_mode and key in LAYOUT_KEYS:
            continue
        text = values.get(key, "")
        if not _is_digits(text):
            errors[key] = "numbers only"
        elif not low <= int(text) <= high:
            errors[key] = f"must be {low}..{high}"

    for key in BOOL_KEYS:
        if values.get(key, "") not in ("0", "1"):
            errors[key] = "must be 0 or 1"

    if not is_ipv4(values.get("ip", "")):
        errors["ip"] = "invalid IPv4 address"

    if not values.get("output_dir", "").strip():
        errors["output_dir"] = "choose an output folder"

    if values.get("compression", "") not in COMPRESSION_METHODS:
        errors["compression"] = "unknown compression method"

    if not patch_mode and all(key not in errors for key in LAYOUT_KEYS):
        try:
            make_layout(
                int(values["chips"]),
                int(values["start_universe"]),
                int(values["start_channel"]),
                int(values["chips_per_universe"]),
            )
        except ValueError:
            errors["chips_per_universe"] = "layout does not fit Art-Net"

    if "duration_s" not in errors and "part_seconds" not in errors:
        duration_s = int(values["duration_s"])
        part_seconds = int(values["part_seconds"])
        if math.ceil(duration_s / part_seconds) > MAX_PARTS:
            errors["part_seconds"] = "more than 9999 slices"

    return errors


def _layout(values: Mapping[str, str], patch: PatchResult | None) -> Layout:
    """Layout for valid values: the patch layout in patch mode, manual otherwise."""
    if is_patch_mode(values):
        return patch.layout  # type: ignore[union-attr]
    return make_layout(
        int(values["chips"]),
        int(values["start_universe"]),
        int(values["start_channel"]),
        int(values["chips_per_universe"]),
    )


def parse_form(
    values: Mapping[str, str], patch: PatchResult | None = None
) -> RecordConfig:
    """Turn valid form values into a RecordConfig.

    Raises ValueError('key: message') for the alphabetically first error
    when the form is invalid.
    """
    errors = validate_form(values, patch)
    if errors:
        key = sorted(errors)[0]
        raise ValueError(f"{key}: {errors[key]}")

    return RecordConfig(
        info=ShowInfo(
            installation_name=values["installation_name"].strip(),
            chips_tag=values["chips_tag"].strip(),
            sequence_name=values["sequence_name"].strip(),
            sequence_version=int(values["sequence_version"]),
        ),
        layout=_layout(values, patch),
        fps=int(values["fps"]),
        duration_frames=int(values["duration_s"]) * int(values["fps"]),
        frames_per_part=int(values["part_seconds"]) * int(values["fps"]),
        skip_frames=int(values["skip_frames"]) if values["skip_enabled"] == "1" else 0,
        wait_complete=values["wait_complete"] == "1",
        developer_notes=values["developer_notes"],
        ip=values["ip"],
        port=int(values["port"]),
        output_dir=Path(values["output_dir"]),
        compression=values["compression"],
        start_on_change=values["start_on_change"] == "1",
    )


def per_universe_text(values: Mapping[str, str], layout: Layout) -> str:
    """The chips/universe part of the summary head.

    Manual mode: the chips_per_universe field resolved ("0" -> the maximum
    for the start channel). Patch mode: the slice count, a range when the
    universes differ, e.g. "55-118".
    """
    if not is_patch_mode(values):
        text = values.get("chips_per_universe", "")
        if text == "0":
            return str(max_chips_per_universe(int(values["start_channel"])))
        return text
    counts = [s.chip_count for s in layout.slices]
    if min(counts) == max(counts):
        return str(counts[0])
    return f"{min(counts)}-{max(counts)}"


def summary_line(
    values: Mapping[str, str], patch: PatchResult | None = None
) -> str:
    """One-line calculated summary for the form (or a hint to fix errors)."""
    errors = validate_form(values, patch)
    if any(
        key in errors
        for key in (*LAYOUT_KEYS, "patch_csv", "fps", "duration_s", "part_seconds")
    ):
        return "Check the highlighted fields"

    layout = _layout(values, patch)
    fps = int(values["fps"])
    per_slice = int(values["part_seconds"]) * fps
    head = (
        f"{per_universe_text(values, layout)} chips/universe | "
        f"{layout.universes} universes | stride {layout.stride}"
    )
    duration_s = int(values["duration_s"])
    if duration_s == 0:
        return f"{head} | manual stop | {per_slice} frames per slice"
    frames = duration_s * fps
    return f"{head} | {frames} frames | {math.ceil(frames / per_slice)} slices"

