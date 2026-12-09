"""Tests for recorder.core.mvr_export (task R30)."""

import io
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from recorder.core.mvr_export import (
    GDTF_FILE,
    MVR_SCENE_FILE,
    MVR_VERSION_TEXT,
    ChipPoint,
    absolute_address,
    chip_points,
    export_mvr,
    gdtf_description,
    make_uuid,
    mvr_bytes,
    mvr_log_lines,
    scene_xml,
)

H = "CHIP_ID,X,Y,Z,U,C"
OK = f"{H},Name\n1,4532,11284,4385,1,1,RGBW\n2,0.5,-2,3,1,5,RGBW\n3,1,2,3,2,1,RGBW\n".encode()
POINTS = [
    ChipPoint(1, 4532.0, 11284.0, 4385.0, 1, 1),
    ChipPoint(2, 0.5, -2.0, 3.0, 1, 5),
    ChipPoint(3, 1.0, 2.0, 3.0, 2, 1),
]


class TestHelpers(unittest.TestCase):
    def test_version(self):
        self.assertEqual(MVR_VERSION_TEXT, "1.5")

    def test_absolute_address(self):
        self.assertEqual(absolute_address(1, 1), 1)
        self.assertEqual(absolute_address(1, 5), 5)
        self.assertEqual(absolute_address(2, 1), 513)
        self.assertEqual(absolute_address(20, 301), 10029)

    def test_make_uuid(self):
        a = make_uuid("crystal", "fixture", 1, 1)
        self.assertEqual(a, make_uuid("crystal", "fixture", 1, 1))
        self.assertNotEqual(a, make_uuid("crystal", "fixture", 1, 5))
        self.assertEqual(a, a.upper())
        self.assertEqual(len(a), 36)


class TestChipPoints(unittest.TestCase):
    def test_chip_points_ok(self):
        self.assertEqual(chip_points(OK, "p.csv"), (POINTS, []))

    def test_semicolon_decimal_comma(self):
        raw = b"\xef\xbb\xbfCHIP_ID;X;Y;Z;U;C\r\n1;45,32;0;-1,5;1;1\r\n;;;;;\r\n"
        self.assertEqual(
            chip_points(raw, "p.csv"), ([ChipPoint(1, 45.32, 0.0, -1.5, 1, 1)], [])
        )

    def test_patch_errors(self):
        self.assertEqual(
            chip_points(f"{H}\n2,0,0,0,1,1\n".encode(), "p.csv"),
            ([], ["patch: row 2: CHIP_ID 2, expected 1"]),
        )

    def test_xyz_errors(self):
        raw = f"{H}\n1,a,0,0,0,1\n2,0,,nan,0,5\n3,0,0,inf,1,1\n".encode()
        self.assertEqual(
            chip_points(raw, "p.csv"),
            (
                [],
                [
                    "row 2: X 'a' is not a number",
                    "row 2: U 0, MVR universes start at 1",
                    "row 3: Y '' is not a number",
                    "row 3: Z 'nan' is not a number",
                    "row 3: U 0, MVR universes start at 1",
                    "row 4: Z 'inf' is not a number",
                ],
            ),
        )


class TestXml(unittest.TestCase):
    def test_scene(self):
        root = ET.fromstring(scene_xml(POINTS, "p", "0.1.3"))
        self.assertEqual(root.tag, "GeneralSceneDescription")
        self.assertEqual(
            root.attrib,
            {
                "verMajor": "1",
                "verMinor": "5",
                "provider": "ArtStreamRecorder",
                "providerVersion": "0.1.3",
            },
        )
        layers = root.findall("Scene/Layers/Layer")
        self.assertEqual([layer.attrib["name"] for layer in layers], ["U1", "U2"])
        self.assertEqual(layers[0].attrib["uuid"], make_uuid("p", "layer", 1))
        self.assertEqual(len(layers[0].findall("ChildList/Fixture")), 2)
        fixtures = list(root.iter("Fixture"))
        self.assertEqual([f.attrib["name"] for f in fixtures], ["chip 1", "chip 2", "chip 3"])
        self.assertEqual(fixtures[2].attrib["uuid"], make_uuid("p", "fixture", 2, 1))
        self.assertEqual(
            fixtures[0].find("Matrix").text,
            "{1,0,0}{0,1,0}{0,0,1}{4532.000,11284.000,4385.000}",
        )
        self.assertEqual(
            fixtures[1].find("Matrix").text,
            "{1,0,0}{0,1,0}{0,0,1}{0.500,-2.000,3.000}",
        )
        addresses = [f.find("Addresses/Address") for f in fixtures]
        self.assertEqual([a.text for a in addresses], ["1", "5", "513"])
        self.assertEqual(addresses[0].attrib["break"], "0")
        for fixture in fixtures:
            self.assertEqual(fixture.find("GDTFSpec").text, "rgbw_chip.gdtf")
            self.assertEqual(fixture.find("GDTFMode").text, "Mode")
            self.assertEqual(fixture.find("UnitNumber").text, "0")
        self.assertEqual([f.find("FixtureID").text for f in fixtures], ["1", "2", "3"])
        self.assertEqual([f.find("FixtureIDNumeric").text for f in fixtures], ["1", "2", "3"])

    def test_gdtf(self):
        root = ET.fromstring(gdtf_description())
        self.assertEqual(root.attrib["DataVersion"], "1.1")
        self.assertEqual(root.find("FixtureType").attrib["Name"], "rgbw_chip")
        mode = root.find("FixtureType/DMXModes/DMXMode")
        self.assertEqual(mode.attrib["Name"], "Mode")
        channels = mode.findall("DMXChannels/DMXChannel")
        self.assertEqual([c.attrib["Offset"] for c in channels], ["1", "2", "3", "4"])
        self.assertEqual(
            [c.find("LogicalChannel").attrib["Attribute"] for c in channels],
            ["ColorAdd_R", "ColorAdd_G", "ColorAdd_B", "ColorAdd_W"],
        )
        self.assertEqual(
            [c.find("LogicalChannel/ChannelFunction").attrib["Name"] for c in channels],
            ["Red", "Green", "Blue", "White"],
        )
        attributes = root.findall("FixtureType/AttributeDefinitions/Attributes/Attribute")
        self.assertEqual(
            [a.attrib["Name"] for a in attributes],
            ["ColorAdd_R", "ColorAdd_G", "ColorAdd_B", "ColorAdd_W"],
        )


class TestMvrZip(unittest.TestCase):
    def test_mvr_zip(self):
        data = mvr_bytes(POINTS, "p", "0.1.3")
        with zipfile.ZipFile(io.BytesIO(data)) as mvr:
            self.assertEqual(mvr.namelist(), [MVR_SCENE_FILE, GDTF_FILE])
            self.assertEqual(mvr.read(MVR_SCENE_FILE), scene_xml(POINTS, "p", "0.1.3"))
            gdtf = mvr.read(GDTF_FILE)
        with zipfile.ZipFile(io.BytesIO(gdtf)) as inner:
            self.assertEqual(inner.namelist(), ["description.xml"])
            self.assertEqual(inner.read("description.xml"), gdtf_description())
        self.assertEqual(mvr_bytes(POINTS, "p", "0.1.3"), data)

    def test_zip_date_time(self):
        """Review fix: fixed entry time, so the bytes do not depend on the clock."""
        with zipfile.ZipFile(io.BytesIO(mvr_bytes(POINTS, "p", "0.1.3"))) as mvr:
            infos = mvr.infolist()
            gdtf = mvr.read(GDTF_FILE)
        with zipfile.ZipFile(io.BytesIO(gdtf)) as inner:
            infos += inner.infolist()
        for info in infos:
            self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
            self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)


class TestExport(unittest.TestCase):
    def test_export_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            csv = d / "p.csv"
            csv.write_bytes(OK)
            target = d / "out.mvr"
            result = export_mvr(csv, target, "0.1.3")
            self.assertEqual(
                (result.name, result.chips, result.universes, result.errors, result.error_count),
                ("out.mvr", 3, 2, (), 0),
            )
            self.assertEqual(target.read_bytes(), mvr_bytes(POINTS, "p", "0.1.3"))
            self.assertEqual(sorted(p.name for p in d.iterdir()), ["out.mvr", "p.csv"])
            self.assertEqual(
                mvr_log_lines(result),
                ["saved: out.mvr (MVR 1.5): 3 chips, 2 universes"],
            )

    def test_export_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            csv = d / "p.csv"
            csv.write_bytes(f"{H}\n1,a,0,0,1,1\n2,0,0,b,1,5\n".encode())
            target = d / "out.mvr"
            result = export_mvr(csv, target, "0.1.3")
            self.assertEqual(result.chips, 0)
            self.assertEqual(result.universes, 0)
            self.assertEqual(result.error_count, 2)
            self.assertFalse(target.exists())
            self.assertEqual(
                mvr_log_lines(result),
                [
                    "error: mvr out.mvr not saved: 2 error(s)",
                    "error: mvr: row 2: X 'a' is not a number",
                    "error: mvr: row 3: Z 'b' is not a number",
                ],
            )

    def test_error_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            csv = d / "p.csv"
            rows = "".join(f"{i},a,0,0,1,{4 * i - 3}\n" for i in range(1, 53))
            csv.write_bytes((H + "\n" + rows).encode())
            result = export_mvr(csv, d / "out.mvr", "0.1.3")
            self.assertEqual(result.error_count, 52)
            self.assertEqual(len(result.errors), 50)
            lines = mvr_log_lines(result)
            self.assertEqual(len(lines), 52)
            self.assertEqual(lines[-1], "error: mvr: 2 more not shown")

    def test_missing_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            result = export_mvr(d / "missing.csv", d / "out.mvr", "0.1.3")
            self.assertEqual(result.error_count, 1)
            self.assertTrue(result.errors[0].startswith("cannot read file: "))

    def test_cannot_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            csv = d / "p.csv"
            csv.write_bytes(OK)
            result = export_mvr(csv, d / "no" / "out.mvr", "0.1.3")
            self.assertEqual(result.error_count, 1)
            self.assertTrue(result.errors[0].startswith("cannot write file: "))
            self.assertEqual(sorted(p.name for p in d.iterdir()), ["p.csv"])


if __name__ == "__main__":
    unittest.main()
