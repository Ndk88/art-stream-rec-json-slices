"""Tests for recorder.core.patch_csv (task R26)."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from common.format import UniverseSlice, layout_from_struct
from recorder.core.patch_csv import (
    PatchResult,
    csv_rows,
    parse_patch,
    patch_log_lines,
    patch_summary,
    patch_tip,
    read_patch,
)

H = "CHIP_ID,X,Y,Z,U,C"


def P(text: str) -> PatchResult:
    """Parse the text as p.csv (bytes are passed as they are)."""
    return parse_patch(text.encode("utf-8"), "p.csv")


class TestParsePatch(unittest.TestCase):
    def test_good_patch(self):
        data = f"{H},Name\n1,0,0,0,1,1,RGBW\n2,0,0,0,1,5,RGBW\n3,0,0,0,2,1,RGBW\n"
        raw = data.encode("utf-8")
        r = parse_patch(raw, "p.csv")
        layout = r.layout
        self.assertIsNotNone(layout)
        self.assertEqual(
            layout.universe_slices(),
            [UniverseSlice(1, 0, 2, 0), UniverseSlice(2, 2, 1, 0)],
        )
        self.assertEqual(r.name, "p.csv")
        self.assertEqual(r.sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual(layout.source, "p.csv")
        self.assertEqual(layout.source_sha, r.sha256)
        self.assertEqual(r.errors, ())
        self.assertEqual(r.error_count, 0)
        self.assertEqual(r.warnings, ("ignored columns: Name",))

    def test_semicolon_bom_crlf(self):
        raw = (
            b"\xef\xbb\xbfCHIP_ID;X;Y;Z;U;C\r\n"
            b"1;45,32;0;0;1;1\r\n"
            b"2;0;0;0;1;5\r\n"
            b"3;0;0;0;2;1\r\n"
            b";;;;;\r\n"
        )
        r = parse_patch(raw, "p.csv")
        layout = r.layout
        self.assertIsNotNone(layout)
        self.assertEqual(
            layout.universe_slices(),
            [UniverseSlice(1, 0, 2, 0), UniverseSlice(2, 2, 1, 0)],
        )
        self.assertEqual(r.warnings, ())

    def test_header_errors(self):
        r = P("chip_id,X,Y,Z,U,C\n1,0,0,0,1,1\n")
        self.assertEqual(
            r.errors,
            (
                "row 1: the first columns must be CHIP_ID, X, Y, Z, U, C "
                "(found: chip_id, X, Y, Z, U, C)",
            ),
        )
        self.assertIsNone(r.layout)
        r2 = P("CHIP_ID,X,Y,U,C\n")
        self.assertEqual(
            r2.errors,
            (
                "row 1: the first columns must be CHIP_ID, X, Y, Z, U, C "
                "(found: CHIP_ID, X, Y, U, C)",
            ),
        )

    def test_file_errors(self):
        self.assertEqual(parse_patch(b"", "p.csv").errors, ("file is empty",))
        self.assertEqual(parse_patch(b"\n", "p.csv").errors, ("file is empty",))
        self.assertEqual(parse_patch(b"\xff", "p.csv").errors, ("file is not UTF-8",))

    def test_value_errors(self):
        r = P(
            f"{H}\n"
            "1,0,0,0,1,1\n"
            "x,0,0,0,1,5\n"
            "3,0,0,0,1\n"
            "4,0,0,0,40000,1\n"
            "5,0,0,0,1,510\n"
            "6,0,0,0,-1,1.5\n"
        )
        self.assertEqual(
            r.errors,
            (
                "row 3: CHIP_ID 'x' is not an integer",
                "row 4: expected at least 6 columns, found 5",
                "row 5: U 40000 must be in 0..32767",
                "row 6: C 510 must be in 1..509",
                "row 7: U '-1' is not an integer",
                "row 7: C '1.5' is not an integer",
            ),
        )
        self.assertEqual(r.error_count, 6)

    def test_structure_errors(self):
        r = P(
            f"{H}\n"
            "1,0,0,0,1,1\n"
            "2,0,0,0,1,5\n"
            "4,0,0,0,1,9\n"
            "5,0,0,0,1,17\n"
            "6,0,0,0,2,1\n"
            "7,0,0,0,1,1\n"
        )
        self.assertEqual(
            r.errors,
            (
                "row 4: CHIP_ID 4, expected 3",
                "row 5: C 17, expected 13 (4 channels per chip)",
                "row 7: U 1 after U 2, universes must go up",
            ),
        )
        self.assertIsNone(r.layout)

    def test_no_rows(self):
        self.assertEqual(P(f"{H}\n").errors, ("no chip rows",))
        self.assertEqual(P(f"{H}\n\n,,,,,\n").errors, ("no chip rows",))

    def test_error_cap(self):
        r = P(H + "\n" + "x,0,0,0,1,1\n" * 60)
        self.assertEqual(r.error_count, 60)
        self.assertEqual(len(r.errors), 50)

    def test_unused_universes(self):
        r = P(f"{H}\n1,0,0,0,1,1\n2,0,0,0,3,1\n3,0,0,0,5,1\n")
        self.assertEqual(r.warnings, ("universes not used: U2, U4",))
        self.assertIsNotNone(r.layout)
        r2 = P(f"{H}\n1,0,0,0,1,1\n2,0,0,0,13,1\n")
        self.assertEqual(
            r2.warnings,
            (
                "universes not used: U2, U3, U4, U5, U6, U7, U8, U9, U10, "
                "U11 and 1 more",
            ),
        )

    def test_read_patch(self):
        data = (
            f"{H},Name\n1,0,0,0,1,1,RGBW\n2,0,0,0,1,5,RGBW\n3,0,0,0,2,1,RGBW\n"
        ).encode("utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.csv"
            path.write_bytes(data)
            self.assertEqual(read_patch(path), parse_patch(data, "p.csv"))
            missing = read_patch(Path(tmp) / "missing.csv")
            self.assertEqual(missing.name, "missing.csv")
            self.assertEqual(missing.sha256, "")
            self.assertIsNone(missing.layout)
            self.assertTrue(missing.errors[0].startswith("cannot read file: "))


class TestCsvRows(unittest.TestCase):
    def test_csv_rows(self):
        self.assertEqual(
            csv_rows("a;b;c,d\n1;2;3\n"), [["a", "b", "c,d"], ["1", "2", "3"]]
        )
        self.assertEqual(csv_rows("a,b;c\r\n1,2\r\n"), [["a", "b;c"], ["1", "2"]])
        self.assertEqual(csv_rows(""), [])


class TestTextHelpers(unittest.TestCase):
    def test_summary(self):
        self.assertEqual(
            patch_summary(layout_from_struct([(1, 1, 101), (2, 1, 82)])),
            "183 chips, 2 universes (U1-U2), 82-101 chips/universe",
        )
        self.assertEqual(
            patch_summary(layout_from_struct([(1, 1, 112)])),
            "112 chips, 1 universes (U1), 112 chips/universe",
        )

    def test_tip_and_log_ok(self):
        r = P(f"{H},Name\n1,0,0,0,1,1,RGBW\n2,0,0,0,1,5,RGBW\n3,0,0,0,3,9,RGBW\n")
        self.assertEqual(
            patch_tip(r),
            "3 chips, 2 universes (U1-U3), 1-2 chips/universe | 2 warning(s), see log",
        )
        self.assertEqual(
            patch_log_lines(r),
            [
                "patch p.csv: 3 chips, 2 universes (U1-U3), 1-2 chips/universe",
                "patch: U1: 2 chips, C1-C8",
                "patch: U3: 1 chips, C9-C12",
                "warning: patch: ignored columns: Name",
                "warning: patch: universes not used: U2",
            ],
        )

    def test_tip_and_log_errors(self):
        r = P(f"{H}\n1,0,0,0,1,1\n3,0,0,0,1,9\n")
        self.assertEqual(patch_tip(r), "row 3: CHIP_ID 3, expected 2 (+1 more, see log)")
        self.assertEqual(
            patch_log_lines(r),
            [
                "error: patch p.csv: 2 error(s)",
                "error: patch: row 3: CHIP_ID 3, expected 2",
                "error: patch: row 3: C 9, expected 5 (4 channels per chip)",
            ],
        )
        r2 = P(H + "\n" + "x,0,0,0,1,1\n" * 52)
        self.assertTrue(patch_tip(r2).endswith(" (+51 more, see log)"))
        lines = patch_log_lines(r2)
        self.assertEqual(len(lines), 52)
        self.assertEqual(lines[-1], "error: patch: 2 more not shown")


if __name__ == "__main__":
    unittest.main()
