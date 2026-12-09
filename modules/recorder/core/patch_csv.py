"""Lighting patch CSV: read, check and build a per-universe Layout.

Pure logic plus one file read (like settings.py): no tkinter, no printing.
Messages are part of the API (lower case; the form capitalizes the first letter).
"""

import csv
import hashlib
import io
import math
from dataclasses import dataclass, replace
from pathlib import Path

from common.format import Layout, layout_from_struct

# --- constants -------------------------------------------------------------

REQUIRED_COLUMNS: tuple[str, ...] = ("CHIP_ID", "X", "Y", "Z", "U", "C")
INT_COLUMNS: dict[str, int] = {"CHIP_ID": 0, "U": 4, "C": 5}  # column name -> index
MAX_PATCH_ERRORS: int = 50  # errors kept in PatchResult.errors (the count keeps all)
MAX_PATCH_CHIPS: int = 100000  # same limit as the "chips" field
MAX_LISTED_UNIVERSES: int = 10  # in the "universes not used" warning
XYZ_COLUMNS: dict[str, int] = {"X": 1, "Y": 2, "Z": 3}  # column name -> index


@dataclass(frozen=True, slots=True)
class ChipPoint:
    """One chip of the patch CSV with its 3D position and DMX address."""

    chip_id: int
    x: float
    y: float
    z: float
    universe: int  # CSV U = Art-Net port-address = MVR universe
    channel: int  # CSV C, 1-based


@dataclass(frozen=True, slots=True)
class PatchResult:
    """Outcome of loading one patch CSV."""

    name: str  # file name without folder (Path.name) -> meta.map_src
    sha256: str  # hashlib.sha256(file bytes).hexdigest(); "" if unreadable
    layout: Layout | None  # None when there is at least one error
    errors: tuple[str, ...]  # the first MAX_PATCH_ERRORS errors, in file order
    error_count: int  # all errors found
    warnings: tuple[str, ...]
    points: tuple[ChipPoint, ...] = ()  # all chips; () on errors or MVR errors
    mvr_errors: tuple[str, ...] = ()  # the first MAX_PATCH_ERRORS X/Y/Z/U errors (block MVR only)
    mvr_error_count: int = 0  # all X/Y/Z/U errors


def _result(
    name: str,
    sha: str,
    errors: list[str],
    warnings: list[str],
    layout: Layout | None = None,
) -> PatchResult:
    """Build a PatchResult: cut errors, count all of them, drop the layout on errors."""
    if errors:
        layout = None
    return PatchResult(
        name, sha, layout, tuple(errors[:MAX_PATCH_ERRORS]), len(errors), tuple(warnings)
    )


def csv_rows(text: str) -> list[list[str]]:
    """Split decoded CSV text into rows; delimiter ';' if the first line has more ';' than ','."""
    lines = text.splitlines()
    first = lines[0] if lines else ""
    delimiter = ";" if first.count(";") > first.count(",") else ","
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


def chip_points(rows: list[list[str]]) -> tuple[list[ChipPoint], list[str]]:
    """X/Y/Z and universe checks of the chip rows (for the MVR export); never raises.

    Assumes parse_patch already accepted the rows (CHIP_ID/U/C are integers).
    Returns (points, []) or ([], errors) with all errors.
    """
    points: list[ChipPoint] = []
    errors: list[str] = []
    for row_number, row in enumerate(rows[1:], start=2):
        if all(cell.strip() == "" for cell in row):
            continue
        xyz: dict[str, float | None] = {}
        for column, position in XYZ_COLUMNS.items():
            stripped = row[position].strip()
            try:
                value = float(stripped.replace(",", "."))
            except ValueError:
                value = float("nan")
            if not math.isfinite(value):
                value = None
                errors.append(f"row {row_number}: {column} '{stripped}' is not a number")
            xyz[column] = value
        u = int(row[4].strip())
        if u < 1:
            errors.append(f"row {row_number}: U {u}, MVR universes start at 1")
        if None not in xyz.values() and u >= 1:
            points.append(
                ChipPoint(int(row[0].strip()), xyz["X"], xyz["Y"], xyz["Z"], u, int(row[5].strip()))
            )
    if errors:
        return [], errors
    return points, []


def parse_patch(data: bytes, name: str) -> PatchResult:
    """Parse and check a patch CSV; never raises.

    Steps 1-6 of ARCHITECTURE 15.1; a step that finds errors returns them
    and skips the later steps. Warnings found so far are kept in every
    later result, also with errors.
    """
    sha = hashlib.sha256(data).hexdigest()
    # 1. decode
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return _result(name, sha, ["file is not UTF-8"], [])
    lines = text.splitlines()
    if not lines or not lines[0].strip():
        return _result(name, sha, ["file is empty"], [])
    # 2. delimiter from the first line, then all rows
    rows = csv_rows(text)
    # 3. header
    header = [cell.strip() for cell in rows[0]]
    warnings: list[str] = []
    if header[:6] != list(REQUIRED_COLUMNS):
        found = ", ".join(header[:6])
        message = (
            "row 1: the first columns must be CHIP_ID, X, Y, Z, U, C (found: "
            f"{found})"
        )
        return _result(name, sha, [message], warnings)
    extra = [cell for cell in header[6:] if cell]
    if extra:
        warnings.append(f"ignored columns: {', '.join(extra)}")
    # 4. values, for every row after the header (row numbers are 1-based)
    errors: list[str] = []
    chips: list[tuple[int, int, int, int]] = []  # (row, chip_id, u, c)
    for row_number, row in enumerate(rows[1:], start=2):
        if all(cell.strip() == "" for cell in row):
            continue
        if len(row) < 6:
            errors.append(
                f"row {row_number}: expected at least 6 columns, found {len(row)}"
            )
            continue
        values: dict[str, int | None] = {}
        for column, position in INT_COLUMNS.items():
            stripped = row[position].strip()
            if stripped.isascii() and stripped.isdigit():
                values[column] = int(stripped)
            else:
                values[column] = None
                errors.append(
                    f"row {row_number}: {column} '{stripped}' is not an integer"
                )
        if None not in values.values():
            u, c = values["U"], values["C"]
            if u > 32767:
                errors.append(f"row {row_number}: U {u} must be in 0..32767")
            elif not 1 <= c <= 509:
                errors.append(f"row {row_number}: C {c} must be in 1..509")
            else:
                chips.append((row_number, values["CHIP_ID"], u, c))
    if errors:
        return _result(name, sha, errors, warnings)
    if not chips:
        return _result(name, sha, ["no chip rows"], warnings)
    if len(chips) > MAX_PATCH_CHIPS:
        return _result(name, sha, [f"more than {MAX_PATCH_CHIPS} chips"], warnings)
    # 5. structure, walking the chip rows in file order
    struct: list[list[int]] = []  # [u, c, count] per universe, in order
    prev_id, prev_u, prev_c = 0, -1, 0
    for row_number, chip_id, u, c in chips:
        if chip_id != prev_id + 1:
            errors.append(f"row {row_number}: CHIP_ID {chip_id}, expected {prev_id + 1}")
        if u == prev_u:
            if c != prev_c + 4:
                errors.append(
                    f"row {row_number}: C {c}, expected {prev_c + 4} "
                    "(4 channels per chip)"
                )
            struct[-1][2] += 1
        elif u > prev_u:
            struct.append([u, c, 1])
        else:
            errors.append(
                f"row {row_number}: U {u} after U {prev_u}, universes must go up"
            )
        prev_id, prev_u, prev_c = chip_id, max(u, prev_u), c
    if errors:
        return _result(name, sha, errors, warnings)
    # 6. unused universes between the first and the last used one
    used = {entry[0] for entry in struct}
    missing = [u for u in range(struct[0][0], struct[-1][0] + 1) if u not in used]
    if missing:
        names = [f"U{u}" for u in missing]
        if len(names) > MAX_LISTED_UNIVERSES:
            text = (
                ", ".join(names[:MAX_LISTED_UNIVERSES])
                + f" and {len(names) - MAX_LISTED_UNIVERSES} more"
            )
        else:
            text = ", ".join(names)
        warnings.append(f"universes not used: {text}")
    layout = layout_from_struct([(u, c, count) for u, c, count in struct], name, sha)
    # 7. X/Y/Z for the MVR export (block the export only, never the layout)
    points, mvr_errors = chip_points(rows)
    return replace(
        _result(name, sha, [], warnings, layout),
        points=tuple(points),
        mvr_errors=tuple(mvr_errors[:MAX_PATCH_ERRORS]),
        mvr_error_count=len(mvr_errors),
    )


def read_patch(path: Path) -> PatchResult:
    """Read and parse a patch CSV file; never raises."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        return _result(path.name, "", [f"cannot read file: {exc.strerror or exc}"], [])
    return parse_patch(data, path.name)


# --- text helpers (pure) ----------------------------------------------------


def patch_summary(layout: Layout) -> str:
    """One-line summary, e.g. '183 chips, 2 universes (U1-U2), 82-101 chips/universe'."""
    slices = layout.slices
    if len(slices) == 1:
        span = f"U{slices[0].port_address}"
    else:
        span = f"U{slices[0].port_address}-U{slices[-1].port_address}"
    counts = [s.chip_count for s in slices]
    if min(counts) == max(counts):
        per = f"{counts[0]} chips/universe"
    else:
        per = f"{min(counts)}-{max(counts)} chips/universe"
    return f"{layout.chips} chips, {layout.universes} universes ({span}), {per}"


def patch_tip(result: PatchResult) -> str:
    """Short tip text next to the patch CSV field in the form."""
    if result.layout is not None:
        tip = patch_summary(result.layout)
        if result.warnings:
            tip += f" | {len(result.warnings)} warning(s), see log"
        return tip
    tip = result.errors[0]
    if result.error_count > 1:
        tip += f" (+{result.error_count - 1} more, see log)"
    return tip


def patch_log_lines(result: PatchResult) -> list[str]:
    """Full log lines for the status view (summary or errors, then warnings)."""
    lines: list[str] = []
    if result.layout is not None:
        lines.append(f"patch {result.name}: {patch_summary(result.layout)}")
        for s in result.layout.slices:
            c = s.dmx_offset + 1
            lines.append(
                f"patch: U{s.port_address}: {s.chip_count} chips, "
                f"C{c}-C{c + s.chip_count * 4 - 1}"
            )
    else:
        lines.append(f"error: patch {result.name}: {result.error_count} error(s)")
        lines.extend(f"error: patch: {e}" for e in result.errors)
        if result.error_count > len(result.errors):
            lines.append(
                f"error: patch: {result.error_count - len(result.errors)} more not shown"
            )
    lines.extend(f"warning: patch: {w}" for w in result.warnings)
    if result.mvr_error_count:
        lines.append(
            f"warning: mvr export blocked: {result.mvr_error_count} error(s) in X/Y/Z/U"
        )
        lines.extend(f"warning: mvr: {e}" for e in result.mvr_errors)
        if result.mvr_error_count > len(result.mvr_errors):
            lines.append(
                f"warning: mvr: {result.mvr_error_count - len(result.mvr_errors)} more not shown"
            )
    return lines
