"""MVR export: turn the patch CSV into an MVR 1.5 file (scene + generated GDTF).

Pure logic plus one file read and one file write: no tkinter, no printing.
Messages are part of the API: write them exactly.
"""

import io
import math
import os
import uuid
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

from recorder.core.patch_csv import MAX_PATCH_ERRORS, csv_rows, parse_patch

# --- constants -------------------------------------------------------------

MVR_VERSION: tuple[int, int] = (1, 5)  # UE 5.6 reads MVR up to 1.5
MVR_VERSION_TEXT: str = f"{MVR_VERSION[0]}.{MVR_VERSION[1]}"  # shown on the button and in the log
MVR_PROVIDER: str = "ArtStreamRecorder"
MVR_SCENE_FILE: str = "GeneralSceneDescription.xml"
GDTF_FILE: str = "rgbw_chip.gdtf"
GDTF_DESCRIPTION_FILE: str = "description.xml"
FIXTURE_TYPE: str = "rgbw_chip"
DMX_MODE: str = "Mode"
GEOMETRY: str = "Body"
CHANNELS: tuple[tuple[str, str], ...] = (  # (GDTF attribute, channel function name), DMX order
    ("ColorAdd_R", "Red"),
    ("ColorAdd_G", "Green"),
    ("ColorAdd_B", "Blue"),
    ("ColorAdd_W", "White"),
)
UUID_NAMESPACE: uuid.UUID = uuid.UUID("6f1c3a52-6b1e-4b6e-9a43-2b9d1d7f0a11")
IDENTITY_POSITION: str = "{1,0,0,0}{0,1,0,0}{0,0,1,0}{0,0,0,1}"
XYZ_COLUMNS: dict[str, int] = {"X": 1, "Y": 2, "Z": 3}  # column name -> index
ZIP_DATE_TIME: tuple[int, ...] = (1980, 1, 1, 0, 0, 0)  # fixed entry time: same CSV, same bytes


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
class MvrResult:
    """Outcome of one MVR export."""

    name: str  # target file name (Path.name)
    chips: int  # 0 on errors
    universes: int  # 0 on errors
    errors: tuple[str, ...]  # the first MAX_PATCH_ERRORS (from patch_csv) errors
    error_count: int  # all errors


# --- helpers (pure) ---------------------------------------------------------


def make_uuid(*parts: object) -> str:
    """Deterministic upper-case UUID 5 of the given parts (same parts, same UUID)."""
    return str(uuid.uuid5(UUID_NAMESPACE, "|".join(str(p) for p in parts))).upper()


def absolute_address(universe: int, channel: int) -> int:
    """MVR absolute address: (universe - 1) * 512 + channel (U1 C1 -> 1, U2 C1 -> 513)."""
    return (universe - 1) * 512 + channel


def chip_points(data: bytes, name: str) -> tuple[list[ChipPoint], list[str]]:
    """Read the chip points of a patch CSV; never raises.

    Returns (points, []) or ([], errors) with all errors: the patch errors of
    parse_patch (prefixed 'patch: ') or the X/Y/Z and universe errors of the rows.
    """
    patch = parse_patch(data, name)
    if patch.layout is None:
        return [], [f"patch: {e}" for e in patch.errors]
    rows = csv_rows(data.decode("utf-8-sig"))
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


# --- XML and zip builders (pure) --------------------------------------------


def _xml_bytes(root: ET.Element) -> bytes:
    """Serialize an ElementTree root with indentation, UTF-8 and XML declaration."""
    ET.indent(root)
    return ET.tostring(root, encoding="UTF-8", xml_declaration=True)


def gdtf_description() -> bytes:
    """The fixed GDTF description.xml of the rgbw_chip fixture type (ARCHITECTURE 16.1)."""
    root = ET.Element("GDTF", {"DataVersion": "1.1"})
    fixture_type = ET.SubElement(
        root,
        "FixtureType",
        {
            "Name": FIXTURE_TYPE,
            "ShortName": FIXTURE_TYPE,
            "LongName": "RGBW chip",
            "Manufacturer": MVR_PROVIDER,
            "Description": "4ch RGBW chip",
            "FixtureTypeID": make_uuid("fixture type", "rgbw_chip"),
            "RefFT": "",
            "Thumbnail": "",
        },
    )
    definitions = ET.SubElement(fixture_type, "AttributeDefinitions")
    ET.SubElement(definitions, "ActivationGroups")
    feature_groups = ET.SubElement(definitions, "FeatureGroups")
    feature_group = ET.SubElement(
        feature_groups, "FeatureGroup", {"Name": "Color", "Pretty": "Color"}
    )
    ET.SubElement(feature_group, "Feature", {"Name": "RGB"})
    attributes = ET.SubElement(definitions, "Attributes")
    for attribute, function in CHANNELS:
        ET.SubElement(
            attributes,
            "Attribute",
            {
                "Name": attribute,
                "Pretty": function,
                "Feature": "Color.RGB",
                "PhysicalUnit": "ColorComponent",
            },
        )
    ET.SubElement(fixture_type, "Wheels")
    ET.SubElement(fixture_type, "PhysicalDescriptions")
    models = ET.SubElement(fixture_type, "Models")
    ET.SubElement(
        models,
        "Model",
        {
            "Name": GEOMETRY,
            "Length": "0.01",
            "Width": "0.01",
            "Height": "0.01",
            "PrimitiveType": "Cube",
        },
    )
    geometries = ET.SubElement(fixture_type, "Geometries")
    ET.SubElement(
        geometries,
        "Geometry",
        {"Name": GEOMETRY, "Model": GEOMETRY, "Position": IDENTITY_POSITION},
    )
    dmx_modes = ET.SubElement(fixture_type, "DMXModes")
    dmx_mode = ET.SubElement(dmx_modes, "DMXMode", {"Name": DMX_MODE, "Geometry": GEOMETRY})
    dmx_channels = ET.SubElement(dmx_mode, "DMXChannels")
    for offset, (attribute, function) in enumerate(CHANNELS, start=1):
        dmx_channel = ET.SubElement(
            dmx_channels,
            "DMXChannel",
            {
                "DMXBreak": "1",
                "Offset": str(offset),
                "InitialFunction": f"Body_{attribute}.{attribute}.{function}",
                "Highlight": "None",
                "Geometry": GEOMETRY,
            },
        )
        logical = ET.SubElement(
            dmx_channel,
            "LogicalChannel",
            {
                "Attribute": attribute,
                "Snap": "No",
                "Master": "None",
                "MibFade": "0",
                "DMXChangeTimeLimit": "0",
            },
        )
        ET.SubElement(
            logical,
            "ChannelFunction",
            {
                "Name": function,
                "Attribute": attribute,
                "OriginalAttribute": "",
                "DMXFrom": "0/1",
                "Default": "0/1",
                "PhysicalFrom": "0",
                "PhysicalTo": "1",
                "RealFade": "0",
                "RealAcceleration": "0",
            },
        )
    ET.SubElement(dmx_mode, "Relations")
    ET.SubElement(dmx_mode, "FTMacros")
    ET.SubElement(fixture_type, "Revisions")
    ET.SubElement(fixture_type, "FTPresets")
    ET.SubElement(fixture_type, "Protocols")
    return _xml_bytes(root)


def scene_xml(points: list[ChipPoint], stem: str, provider_version: str) -> bytes:
    """The GeneralSceneDescription.xml of the MVR file (ARCHITECTURE 16.1)."""
    root = ET.Element(
        "GeneralSceneDescription",
        {
            "verMajor": str(MVR_VERSION[0]),
            "verMinor": str(MVR_VERSION[1]),
            "provider": MVR_PROVIDER,
            "providerVersion": provider_version,
        },
    )
    ET.SubElement(root, "UserData")
    scene = ET.SubElement(root, "Scene")
    ET.SubElement(scene, "AUXData")
    layers = ET.SubElement(scene, "Layers")
    by_universe: dict[int, list[ChipPoint]] = {}
    for point in points:
        by_universe.setdefault(point.universe, []).append(point)
    for universe, universe_points in by_universe.items():
        layer = ET.SubElement(
            layers,
            "Layer",
            {"name": f"U{universe}", "uuid": make_uuid(stem, "layer", universe)},
        )
        child_list = ET.SubElement(layer, "ChildList")
        for point in universe_points:
            fixture = ET.SubElement(
                child_list,
                "Fixture",
                {
                    "name": f"chip {point.chip_id}",
                    "uuid": make_uuid(stem, "fixture", point.universe, point.channel),
                },
            )
            ET.SubElement(fixture, "Matrix").text = (
                "{1,0,0}{0,1,0}{0,0,1}"
                f"{{{point.x:.3f},{point.y:.3f},{point.z:.3f}}}"
            )
            ET.SubElement(fixture, "GDTFSpec").text = GDTF_FILE
            ET.SubElement(fixture, "GDTFMode").text = DMX_MODE
            ET.SubElement(fixture, "FixtureID").text = str(point.chip_id)
            ET.SubElement(fixture, "FixtureIDNumeric").text = str(point.chip_id)
            ET.SubElement(fixture, "UnitNumber").text = "0"
            addresses = ET.SubElement(fixture, "Addresses")
            ET.SubElement(addresses, "Address", {"break": "0"}).text = str(
                absolute_address(point.universe, point.channel)
            )
    return _xml_bytes(root)


def _zip_entry(name: str) -> zipfile.ZipInfo:
    """A deflated zip entry with the fixed ZIP_DATE_TIME (writestr(str) would use 'now')."""
    info = zipfile.ZipInfo(name, date_time=ZIP_DATE_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def mvr_bytes(points: list[ChipPoint], stem: str, provider_version: str) -> bytes:
    """The whole .mvr zip: scene first, then the GDTF zip with description.xml."""
    gdtf_zip = io.BytesIO()
    with zipfile.ZipFile(gdtf_zip, "w", zipfile.ZIP_DEFLATED) as inner:
        inner.writestr(_zip_entry(GDTF_DESCRIPTION_FILE), gdtf_description())
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as mvr:
        mvr.writestr(_zip_entry(MVR_SCENE_FILE), scene_xml(points, stem, provider_version))
        mvr.writestr(_zip_entry(GDTF_FILE), gdtf_zip.getvalue())
    return out.getvalue()


# --- file export -------------------------------------------------------------


def export_mvr(csv_path: Path, target: Path, provider_version: str) -> MvrResult:
    """Write the patch CSV as an MVR file; never raises.

    The target is written atomically (name + '.tmp', then os.replace); an
    existing target is replaced. No file is left behind on errors.
    """

    def failed(errors: list[str]) -> MvrResult:
        return MvrResult(target.name, 0, 0, tuple(errors[:MAX_PATCH_ERRORS]), len(errors))

    try:
        data = csv_path.read_bytes()
    except OSError as exc:
        return failed([f"cannot read file: {exc.strerror or exc}"])
    points, errors = chip_points(data, csv_path.name)
    if errors:
        return failed(errors)
    temp = target.with_name(target.name + ".tmp")
    try:
        temp.write_bytes(mvr_bytes(points, csv_path.stem, provider_version))
        os.replace(temp, target)
    except OSError as exc:
        temp.unlink(missing_ok=True)
        return failed([f"cannot write file: {exc.strerror or exc}"])
    universes = len({point.universe for point in points})
    return MvrResult(target.name, len(points), universes, (), 0)


def mvr_log_lines(result: MvrResult) -> list[str]:
    """Full log lines for the status view (saved line, or errors)."""
    if not result.errors:
        return [
            f"saved: {result.name} (MVR {MVR_VERSION_TEXT}): "
            f"{result.chips} chips, {result.universes} universes"
        ]
    lines = [f"error: mvr {result.name} not saved: {result.error_count} error(s)"]
    lines.extend(f"error: mvr: {e}" for e in result.errors)
    if result.error_count > len(result.errors):
        lines.append(f"error: mvr: {result.error_count - len(result.errors)} more not shown")
    return lines
