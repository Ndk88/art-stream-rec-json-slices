"""JSON v2 validation: meta.json, part files and zip listings (tasks C02, C04).

Every public function returns a list of error messages (empty = valid) and
never raises on bad input data. The messages are part of the API: other
modules and the tests compare them exactly.
"""

import re
from collections.abc import Sequence

from common.format import (
    DEBUG_KEYS,
    FORMAT_VERSION,
    MAP_SRC_MANUAL,
    META_FILE,
    META_KEYS,
    MAX_FPS,
    MAX_PORT_ADDRESS,
    PART_NAME_RE,
    SEQ_MODE_KEY,
    SEQ_MODES,
    max_chips_per_universe,
)
from common.protocol import CHANNELS_PER_CHIP

MAX_ERRORS: int = 20
INT_KEYS: tuple[str, ...] = (
    "chips_c", "seq_v", "seq_fps", "seq_f", "seq_f_s", "map_c_p_c", "map_u_c",
)
LIST_KEYS: tuple[str, ...] = ("map_struct", "parts")  # meta keys that are not strings
SHA256_RE: re.Pattern[str] = re.compile(r"^[0-9a-f]{64}$")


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
        elif key not in LIST_KEYS and not isinstance(meta[key], str):
            errors.append(f"meta: '{key}' must be a string")
    for key in DEBUG_KEYS:
        if key not in debug:
            errors.append(f"debug: missing key '{key}'")
        elif not isinstance(debug[key], str):
            errors.append(f"debug: '{key}' must be a string")
    if SEQ_MODE_KEY in debug and debug[SEQ_MODE_KEY] not in SEQ_MODES:
        errors.append(f"debug: {SEQ_MODE_KEY} must be one of {', '.join(SEQ_MODES)}")
    return errors


def _check_fixed(meta: dict[str, object]) -> list[str]:
    """Stage 3: fixed values fl_f/fr_v and integer strings from INT_KEYS."""
    errors: list[str] = []
    if meta.get("fl_f") != "json":
        errors.append("meta: fl_f must be 'json'")
    if meta.get("fr_v") != FORMAT_VERSION:
        errors.append(f"meta: fr_v must be '{FORMAT_VERSION}'")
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
    if values["map_u_c"] is not None and values["map_u_c"] < 1:
        errors.append("meta: map_u_c must be >= 1")
    errors.extend(_check_map_source(meta))
    return errors


def _check_map_source(meta: dict[str, object]) -> list[str]:
    """Stage 4: map_src / map_src_sha, only the first problem that applies."""
    src = meta.get("map_src")
    sha = meta.get("map_src_sha")
    if not isinstance(src, str) or not isinstance(sha, str):
        return []
    if src == "":
        return ["meta: map_src must not be empty"]
    if src == MAP_SRC_MANUAL:
        if sha != MAP_SRC_MANUAL:
            return ["meta: map_src_sha must be 'manual' when map_src is 'manual'"]
        return []
    if SHA256_RE.fullmatch(sha) is None:
        return ["meta: map_src_sha must be 64 lowercase hex characters"]
    return []


def _check_derived(meta: dict[str, object]) -> list[str]:
    """Stage 5: the map_struct list, seq_d and the parts list (collect all)."""
    errors: list[str] = []
    chips = _to_int(str(meta["chips_c"]))
    fps = _to_int(str(meta["seq_fps"]))
    total = _to_int(str(meta["seq_f"]))
    u_c = _to_int(str(meta["map_u_c"]))
    if chips is not None and u_c is not None:
        errors.extend(_validate_struct(meta.get("map_struct"), chips, u_c))
    if total is None or fps is None or fps < 1:
        return errors
    if meta["seq_d"] != f"{total / fps:.3f}":
        errors.append("meta: seq_d must equal seq_f / seq_fps with 3 decimals")
    errors.extend(_validate_parts(meta.get("parts"), total))
    return errors


def _validate_struct(struct: object, chips: int, universes: int) -> list[str]:
    """Validate meta.map_struct; returns at most one error, the first found."""
    if not isinstance(struct, list) or not struct:
        return ["meta: 'map_struct' must be a non-empty list"]
    expected_first = 0
    previous = -1
    for i, entry in enumerate(struct):  # i = 0-based universe index
        if not (
            isinstance(entry, dict)
            and set(entry) == {"u", "c", "n", "f"}
            and all(isinstance(entry[key], str) for key in ("u", "c", "n", "f"))
        ):
            return [f"meta: map_struct {i} must have string keys u, c, n, f"]
        u = _to_int(entry["u"])
        if u is None or u > MAX_PORT_ADDRESS:
            return [f"meta: map_struct {i} u must be in 0..{MAX_PORT_ADDRESS}"]
        if u <= previous:
            return [f"meta: map_struct {i} u must be greater than {previous}"]
        c = _to_int(entry["c"])
        if c is None or not 1 <= c <= 509:
            return [f"meta: map_struct {i} c must be in 1..509"]
        n = _to_int(entry["n"])
        if n is None or not 1 <= n <= max_chips_per_universe(c):
            return [f"meta: map_struct {i} n must be in 1..{max_chips_per_universe(c)}"]
        f = _to_int(entry["f"])
        if f != expected_first:
            return [f"meta: map_struct {i} f must be {expected_first}"]
        expected_first += n
        previous = u
    if len(struct) != universes:
        return [f"meta: map_struct has {len(struct)} universes, map_u_c is {universes}"]
    if expected_first != chips:
        return [f"meta: map_struct covers {expected_first} chips, chips_c is {chips}"]
    return []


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