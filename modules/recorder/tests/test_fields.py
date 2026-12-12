"""Tests for recorder.core.fields (R04)."""

import unittest
from pathlib import Path

from common.format import ShowInfo, make_layout
from recorder.core.fields import (
    DEFAULTS,
    RecordConfig,
    allow_digits_input,
    allow_ip_input,
    allow_name_input,
    allow_text_input,
    is_ipv4,
    is_latin_text,
    is_patch_mode,
    parse_form,
    per_universe_text,
    summary_line,
    universe_hint,
    validate_form,
)
from recorder.core.patch_csv import parse_patch

OK = parse_patch(b"CHIP_ID,X,Y,Z,U,C\n1,0,0,0,1,1\n2,0,0,0,1,5\n3,0,0,0,2,1\n", "p.csv")
SAME = parse_patch(b"CHIP_ID,X,Y,Z,U,C\n1,0,0,0,1,1\n2,0,0,0,2,1\n", "p.csv")
BAD = parse_patch(b"CHIP_ID,X,Y,Z,U,C\n2,0,0,0,1,1\n", "p.csv")


def good() -> dict[str, str]:
    values = dict(DEFAULTS)
    values["output_dir"] = "C:\\Users\\Андрей\\shows"
    return values


def patched() -> dict[str, str]:
    """good() in patch mode; the manual mapping fields are broken on purpose."""
    values = good()
    values.update(patch_csv="p.csv", chips="abc", chips_per_universe="999")
    return values


class TestInputFilters(unittest.TestCase):
    def test_latin_text(self):
        """is_latin_text and allow_text_input give the same result."""
        cases = {
            "Crystal Links 1": True,
            "": True,
            "a-b_c.(1)!~": True,
            "Радуга": False,
            "ё": False,
            "tab\there": False,
            "é": False,
        }
        for text, expected in cases.items():
            with self.subTest(text=repr(text)):
                self.assertEqual(is_latin_text(text), expected)
                self.assertEqual(allow_text_input(text), expected)

    def test_digits(self):
        cases = {
            "": True,
            "0": True,
            "6454": True,
            "-1": False,
            "1.5": False,
            " 1": False,
            "1e3": False,
            "١٢": False,
        }
        for text, expected in cases.items():
            with self.subTest(text=repr(text)):
                self.assertEqual(allow_digits_input(text), expected)

    def test_ip_input(self):
        for text, expected in {
            "": True,
            "192.168.": True,
            "0.0.0.0": True,
            "1.2.3.4a": False,
            "255.255.255.2555": False,
        }.items():
            with self.subTest(text=text):
                self.assertEqual(allow_ip_input(text), expected)
        for text in ("0.0.0.0", "127.0.0.1", "255.255.255.255"):
            with self.subTest(text=text):
                self.assertTrue(is_ipv4(text))
        for text in ("256.0.0.1", "1.2.3", "1..2.3", "", "1.2.3.4.5"):
            with self.subTest(text=repr(text)):
                self.assertFalse(is_ipv4(text))

    def test_universe_hint(self):
        for text, expected in {
            "0": "0.0.0",
            "1": "0.0.1",
            "291": "1.2.3",
            "32767": "127.15.15",
            "32768": "",
            "": "",
            "x": "",
        }.items():
            with self.subTest(text=text):
                self.assertEqual(universe_hint(text), expected)


class TestValidateForm(unittest.TestCase):
    def test_defaults_and_good(self):
        self.assertEqual(validate_form(good()), {})
        self.assertEqual(validate_form(DEFAULTS), {"output_dir": "choose an output folder"})

    def test_single_changes(self):
        cases = {
            ("installation_name", ""): {"installation_name": "required"},
            ("sequence_name", "   "): {"sequence_name": "required"},
            ("chips_tag", "чип"): {"chips_tag": "Latin letters only"},
            ("developer_notes", "заметка"): {"developer_notes": "Latin letters only"},
            ("chips", ""): {"chips": "numbers only"},
            ("chips", "1.5"): {"chips": "numbers only"},
            ("chips", "0"): {"chips": "must be 1..100000"},
            ("fps", "61"): {"fps": "must be 1..60"},
            ("port", "70000"): {"port": "must be 1..65535"},
            ("start_channel", "510"): {"start_channel": "must be 1..509"},
            ("wait_complete", "yes"): {"wait_complete": "must be 0 or 1"},
            ("start_on_change", "2"): {"start_on_change": "must be 0 or 1"},
            ("ip", "300.1.1.1"): {"ip": "invalid IPv4 address"},
            ("output_dir", " "): {"output_dir": "choose an output folder"},
            ("start_channel", "5"): {},
            ("chips_per_universe", "128"): {},
        }
        for (key, value), expected in cases.items():
            with self.subTest(key=key, value=value):
                values = good()
                values[key] = value
                self.assertEqual(validate_form(values), expected)

    def test_layout_errors(self):
        values = good()
        values["start_channel"] = "5"
        values["chips_per_universe"] = "128"
        self.assertEqual(
            validate_form(values), {"chips_per_universe": "layout does not fit Art-Net"}
        )
        values = good()
        values["start_universe"] = "32767"
        values["chips"] = "200"
        self.assertEqual(
            validate_form(values), {"chips_per_universe": "layout does not fit Art-Net"}
        )

    def test_too_many_parts(self):
        values = good()
        values["duration_s"] = "10000"
        values["part_seconds"] = "1"
        self.assertEqual(validate_form(values), {"part_seconds": "more than 9999 slices"})

    def test_missing_key(self):
        values = good()
        del values["fps"]
        self.assertEqual(validate_form(values), {"fps": "numbers only"})

    def test_compression(self):
        self.assertEqual(list(DEFAULTS)[-2], "compression")
        self.assertEqual(DEFAULTS["compression"], "lzma")
        for value in ("deflate9", "bzip2", "lzma"):
            with self.subTest(value=value):
                values = good()
                values["compression"] = value
                self.assertNotIn("compression", validate_form(values))
                self.assertEqual(parse_form(values).compression, value)
        for value in ("", "LZMA", "zip"):
            with self.subTest(value=value):
                values = good()
                values["compression"] = value
                self.assertEqual(
                    validate_form(values)["compression"], "unknown compression method"
                )
        values = good()
        del values["compression"]
        self.assertEqual(
            validate_form(values)["compression"], "unknown compression method"
        )


class TestParseForm(unittest.TestCase):
    def test_parse(self):
        values = good()
        values.update(
            installation_name=" Crystal Links Model 1 ",
            sequence_name="Random Loop",
            sequence_version="2",
            chips="300",
            fps="30",
            duration_s="6",
            part_seconds="2",
            skip_enabled="1",
            skip_frames="5",
            wait_complete="0",
            start_on_change="0",
            developer_notes=" note ",
            ip="127.0.0.1",
            port="6455",
        )
        self.assertEqual(
            parse_form(values),
            RecordConfig(
                info=ShowInfo("Crystal Links Model 1", "chip", "Random Loop", 2),
                layout=make_layout(300, 0, 1, 0),
                fps=30,
                duration_frames=180,
                frames_per_part=60,
                skip_frames=5,
                wait_complete=False,
                developer_notes=" note ",
                ip="127.0.0.1",
                port=6455,
                output_dir=Path("C:\\Users\\Андрей\\shows"),
                start_on_change=False,
            ),
        )

    def test_skip_disabled(self):
        values = good()
        values["skip_frames"] = "7"
        values["skip_enabled"] = "0"
        self.assertEqual(parse_form(values).skip_frames, 0)

    def test_parse_error_message(self):
        values = good()
        values["fps"] = "0"
        values["chips"] = "x"
        with self.assertRaises(ValueError) as ctx:
            parse_form(values)
        self.assertEqual(str(ctx.exception), "chips: numbers only")


class TestSummaryLine(unittest.TestCase):
    def test_summary(self):
        self.assertEqual(
            summary_line(good()),
            "128 chips/universe | 1 universes | stride 416 | 600 frames | 1 slices",
        )
        values = good()
        values["chips"] = "300"
        values["duration_s"] = "150"
        values["part_seconds"] = "60"
        self.assertEqual(
            summary_line(values),
            "128 chips/universe | 3 universes | stride 1200 | 9000 frames | 3 slices",
        )
        values["duration_s"] = "0"
        self.assertEqual(
            summary_line(values),
            "128 chips/universe | 3 universes | stride 1200 | manual stop"
            " | 3600 frames per slice",
        )
        values["fps"] = ""
        self.assertEqual(summary_line(values), "Check the highlighted fields")

    def test_text_error_keeps_summary(self):
        values = good()
        values["sequence_name"] = ""
        summary = summary_line(values)
        self.assertTrue(summary.startswith("128 chips/universe"))
        self.assertNotIn("file:", summary)

    def test_name_length(self):
        with self.subTest():
            self.assertTrue(allow_name_input("x" * 40))
        with self.subTest():
            self.assertFalse(allow_name_input("x" * 41))
        with self.subTest():
            self.assertTrue(allow_name_input(""))
        with self.subTest():
            self.assertFalse(allow_name_input("Радуга"))
        values = good()
        values["installation_name"] = "x" * 41
        values["sequence_name"] = "y" * 40
        self.assertEqual(validate_form(values), {"installation_name": "max 40 characters"})
        values["chips_tag"] = "z" * 60
        self.assertEqual(validate_form(values), {"installation_name": "max 40 characters"})


class TestPatchMode(unittest.TestCase):
    def test_patch_key(self):
        self.assertEqual(list(DEFAULTS)[-1], "patch_csv")
        self.assertEqual(DEFAULTS["patch_csv"], "")
        self.assertFalse(is_patch_mode({}))
        self.assertFalse(is_patch_mode({"patch_csv": ""}))
        self.assertFalse(is_patch_mode({"patch_csv": "  "}))
        self.assertTrue(is_patch_mode({"patch_csv": "a.csv"}))

    def test_patch_mode_validation(self):
        self.assertEqual(validate_form(patched(), OK), {})
        self.assertEqual(validate_form(patched()), {"patch_csv": "patch CSV not loaded"})
        self.assertEqual(
            validate_form(patched(), BAD), {"patch_csv": "row 2: CHIP_ID 2, expected 1"}
        )
        values = good()
        values["chips"] = "abc"
        self.assertEqual(validate_form(values, OK), {"chips": "numbers only"})

    def test_parse_form_patch(self):
        self.assertIs(parse_form(patched(), OK).layout, OK.layout)
        self.assertEqual(parse_form(good(), OK).layout, make_layout(104, 0, 1, 0))
        with self.assertRaises(ValueError) as ctx:
            parse_form(patched())
        self.assertEqual(str(ctx.exception), "patch_csv: patch CSV not loaded")

    def test_summary_patch(self):
        self.assertEqual(
            summary_line(patched(), OK),
            "1-2 chips/universe | 2 universes | stride 12 | 600 frames | 1 slices",
        )
        self.assertEqual(
            summary_line(patched(), SAME),
            "1 chips/universe | 2 universes | stride 8 | 600 frames | 1 slices",
        )
        self.assertEqual(summary_line(patched(), BAD), "Check the highlighted fields")

    def test_per_universe_text(self):
        self.assertEqual(per_universe_text(good(), make_layout(104, 0, 1, 0)), "128")
        values = good()
        values["chips_per_universe"] = "50"
        self.assertEqual(per_universe_text(values, make_layout(104, 0, 1, 50)), "50")


if __name__ == "__main__":
    unittest.main()

