"""JSON v1 validation: meta.json, part files and zip listings (task C02).

Every public function returns a list of error messages (empty = valid) and
never raises on bad input data. The messages are part of the API: other
modules and the tests compare them exactly.
"""

import math
from collections.abc import Sequence

from common.format import (
    DEBUG_KEYS,
    META_FILE,
    META_KEYS,
    MAX_FPS,
    MAX_PORT_ADDRESS,
    PART_NAME_RE,
    max_chips_per_universe,
)
from common.protocol import CHANNELS_PER_CHIP

MAX_ERRORS: int = 20
INT_KEYS: tuple[str, ...] = (
    "chips_c", "seq_v", "seq_fps", "seq_f", "seq_f_s",
    "map_s_u", "map_s_c", "map_c_p_c", "map_c_p_u", "map_u_c",
)


def _to_int(text: str) -> int | None:
    """Return the int for a canonical decimal string ("0" or digits, no leading 0)."""
    if not text or not text.isascii() or not text.isdigit():
        return None
    if text != "0" and text.startswith("0"):
        return None
    return int(text)


def _expected_name(index: int) -> str:
    """File name a part must have at its 0-based position, without an index limit."""
    return f"seq_slice_{index:04d}.json"


def _is_meta_shape(doc: object) -> bool:
    """True if doc is an object holding 'meta' and 'debug' objects."""
    return (
        isinstance(doc, dict)
        and isinstance(doc.get("meta"), dict)
        and isinstance(doc.get("debug"), dict)
    )


def _check_keys(meta: dict[str, object], debug: dict[str, object]) -> list[str]:
    """Stage 2: report missing keys and values that are not strings."""
    errors: list[str] = []
    for key in META_KEYS:
        if key not in meta:
            errors.append(f"meta: missing key '{key}'")
        elif key != "parts" and not isinstance(meta[key], str):
            errors.append(f"meta: '{key}' must be a string")
    for key in DEBUG_KEYS:
        if key not in debug:
            errors.append(f"debug: missing key '{key}'")
        elif not isinstance(debug[key], str):
            errors.append(f"debug: '{key}' must be a string")
    return errors


def _check_fixed(meta: dict[str, object]) -> list[str]:
    """Stage 3: fixed values fl_f/fr_v and integer strings from INT_KEYS."""
    errors: list[str] = []
    if meta.get("fl_f") != "json":
        errors.append("meta: fl_f must be 'json'")
    if meta.get("fr_v") != "1":
        errors.append("meta: fr_v must be '1'")
    for key in INT_KEYS:
        value = meta[key]
        if isinstance(value, str) and _to_int(value) is None:
            errors.append(f"meta: '{key}' is not an integer")
    return errors


def _check_ranges(meta: dict[str, object]) -> list[str]:
    """Stage 4: value ranges, in the fixed order of ARCHITECTURE 4.1."""
    errors: list[str] = []
    values = {key: _to_int(str(meta[key])) for key in INT_KEYS}
    if values["chips_c"] is not None and values["chips_c"] < 1:
        errors.append("meta: chips_c must be >= 1")
    if values["seq_v"] is not None and values["seq_v"] < 1:
        errors.append("meta: seq_v must be >= 1")
    fps = values["seq_fps"]
    if fps is not None and not 1 <= fps <= MAX_FPS:
        errors.append("meta: seq_fps must be in 1..60")
    if values["seq_f"] is not None and values["seq_f"] < 1:
        errors.append("meta: seq_f must be >= 1")
    if values["map_c_p_c"] is not None and values["map_c_p_c"] != CHANNELS_PER_CHIP:
        errors.append("meta: map_c_p_c must be 4")
    chips, stride = values["chips_c"], values["seq_f_s"]
    if chips is not None and stride is not None and stride != chips * CHANNELS_PER_CHIP:
        errors.append("meta: seq_f_s must equal chips_c * 4")
    if values["map_s_u"] is not None and not 0 <= values["map_s_u"] <= MAX_PORT_ADDRESS:
        errors.append("meta: map_s_u must be in 0..32767")
    if values["map_s_c"] is not None and not 1 <= values["map_s_c"] <= 509:
        errors.append("meta: map_s_c must be in 1..509")
    return errors


def _check_derived(meta: dict[str, object]) -> list[str]:
    """Stage 5: universe mapping, seq_d and the parts list (collect all)."""
    errors: list[str] = []
    chips = _to_int(str(meta["chips_c"]))
    fps = _to_int(str(meta["seq_fps"]))
    total = _to_int(str(meta["seq_f"]))
    c_p_u = _to_int(str(meta["map_c_p_u"]))
    u_c = _to_int(str(meta["map_u_c"]))
    start_channel = _to_int(str(meta["map_s_c"]))
    if c_p_u is None or start_channel is None:
        return errors
    max_c_p_u = max_chips_per_universe(start_channel)
    if not 1 <= c_p_u <= max_c_p_u:
        errors.append(f"meta: map_c_p_u must be in 1..{max_c_p_u}")
    elif chips is not None and u_c is not None and u_c != math.ceil(chips / c_p_u):
        errors.append("meta: map_u_c must equal ceil(chips_c / map_c_p_u)")
    if total is None or fps is None or fps < 1:
        return errors
    if meta["seq_d"] != f"{total / fps:.3f}":
        errors.append("meta: seq_d must equal seq_f / seq_fps with 3 decimals")
    errors.extend(_validate_parts(meta.get("parts"), total))
    return errors


def _validate_parts(parts: object, total_frames: int) -> list[str]:
    """Validate meta.parts; returns at most one error, the first found."""
    if not isinstance(parts, list) or not parts:
        return ["meta: 'parts' must be a non-empty list"]
    expected_first = 1
    sum_frames = 0
    for i, part in enumerate(parts):  # i = 0-based part index, same as in the file name
        if not (
            isinstance(part, dict)
            and set(part) == {"file", "first_f", "frames"}
            and all(isinstance(part[key], str) for key in ("file", "first_f", "frames"))
        ):
            return [f"meta: part {i} must have string keys file, first_f, frames"]
        if part["file"] != _expected_name(i):
            return [f"meta: part {i} file must be '{_expected_name(i)}'"]
        first = _to_int(str(part["first_f"]))
        if first != expected_first:
            return [f"meta: part {i} first_f must be {expected_first}"]
        frames = _to_int(str(part["frames"]))
        if frames is None or frames < 1:
            return [f"meta: part {i} frames must be >= 1"]
        expected_first += frames
        sum_frames += frames
    if sum_frames != total_frames:
        return [f"meta: parts cover {sum_frames} frames, seq_f is {total_frames}"]
    return []


def validate_meta(doc: object) -> list[str]:
    """Validate a parsed meta.json document; empty list means valid.

    Stages run in order and the first stage with errors is returned alone
    (ARCHITECTURE 4.1).
    """
    if not _is_meta_shape(doc):
        return ["meta.json: must be an object with 'meta' and 'debug' objects"]
    meta: dict[str, object] = doc["meta"]  # type: ignore[assignment]
    debug: dict[str, object] = doc["debug"]  # type: ignore[assignment]
    errors = _check_keys(meta, debug)
    if errors:
        return errors
    errors = _check_fixed(meta)
    if errors:
        return errors
    errors = _check_ranges(meta)
    if errors:
        return errors
    return _check_derived(meta)


def _check_frame(element: object, index: int, stride: int) -> str | None:
    """Return the first frame error text without the message prefix, or None."""
    if element == {}:
        return "first frame must be full" if index == 1 else None
    if not (
        isinstance(element, dict)
        and set(element) == {"d"}
        and isinstance(element["d"], list)
    ):
        return "must be {} or an object with only a 'd' list"
    values: list[object] = element["d"]
    if len(values) != stride:
        return f"d has {len(values)} values, expected {stride}"
    try:
        bytes(values)
    except (TypeError, ValueError):
        return "values must be integers 0..255"
    return None


def validate_part(doc: object, name: str, stride: int, frames: int) -> list[str]:
    """Validate one part file document; name is used as the message prefix.

    Frame errors are capped: after MAX_ERRORS of them a final
    "<name>: too many errors, stopped" message is appended.
    """
    if not (
        isinstance(doc, dict) and set(doc) == {"seq"} and isinstance(doc["seq"], list)
    ):
        return [f"{name}: must be an object with only a 'seq' list"]
    seq: list[object] = doc["seq"]
    if len(seq) != frames:
        return [f"{name}: has {len(seq)} frames, expected {frames}"]
    errors: list[str] = []
    for i, element in enumerate(seq, 1):
        problem = _check_frame(element, i, stride)
        if problem is None:
            continue
        errors.append(f"{name}: frame {i}: {problem}")
        if len(errors) >= MAX_ERRORS:
            errors.append(f"{name}: too many errors, stopped")
            break
    return errors


def validate_zip_listing(
    entries: Sequence[tuple[str, int]], max_files: int, max_total_bytes: int
) -> list[str]:
    """Validate a zip's entry listing of (name, uncompressed size) pairs.

    Only exact names (meta.json or seq_slice_NNNN.json) pass, which blocks path
    traversal and folders.
    """
    if len(entries) > max_files:
        return [f"zip: {len(entries)} entries, limit is {max_files}"]
    errors: list[str] = []
    names = [name for name, _ in entries]
    if len(names) != len(set(names)):
        errors.append("zip: duplicate entry names")
    if META_FILE not in names:
        errors.append("zip: missing meta.json")
    for name in names:
        if name != META_FILE and PART_NAME_RE.fullmatch(name) is None:
            errors.append(f"zip: unexpected entry '{name}'")
    if not any(name != META_FILE and PART_NAME_RE.fullmatch(name) for name in names):
        errors.append("zip: no part files")
    total = sum(size for _, size in entries)
    if total > max_total_bytes:
        errors.append(f"zip: uncompressed size {total} exceeds limit {max_total_bytes}")
    return errors