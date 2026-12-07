"""Tests for recorder.core.tips (R15)."""

import unittest

from recorder.core.fields import DEFAULTS
from recorder.core.tips import FIELD_TIPS, field_tip, output_file_name


def good() -> dict[str, str]:
    values = dict(DEFAULTS)
    values["output_dir"] = "C:\\shows"
    return values


class TestOutputFileName(unittest.TestCase):
    def test_output_file_name(self):
        values = good()
        values["installation_name"] = "Crystal Links Model 1"
        values["sequence_name"] = "Random Loop!"
        values["sequence_version"] = "12"
        self.assertEqual(output_file_name(values), "Crystal_Links_Model_1_Random_Loop_v12.zip")
        self.assertEqual(output_file_name(good()), "Installation_Sequence_v1.zip")

    def test_output_file_name_empty_on_name_errors(self):
        for key, value in (
            ("sequence_version", "0"),
            ("sequence_name", ""),
            ("installation_name", "x" * 41),
        ):
            with self.subTest(key=key, value=value):
                values = good()
                values[key] = value
                self.assertEqual(output_file_name(values), "")

    def test_output_file_name_ignores_other_errors(self):
        values = good()
        values["start_channel"] = "700"
        values["output_dir"] = ""
        self.assertEqual(output_file_name(values), "Installation_Sequence_v1.zip")


class TestFieldTips(unittest.TestCase):
    def test_field_tips(self):
        for key, tip in FIELD_TIPS.items():
            with self.subTest(key=key):
                self.assertTrue(tip[0].isupper() or tip[0].isdigit())
        self.assertNotIn("output_dir", FIELD_TIPS)
        self.assertEqual(field_tip("output_dir", good()), "")

    def test_static_tips(self):
        self.assertEqual(
            field_tip("duration_s", good()),
            "Seconds of the entire animation, 0 = manual stop",
        )
        self.assertEqual(field_tip("port", good()), "Art-Net uses 6454")

    def test_start_universe_tip(self):
        for value, expected in (
            ("0", "First universe: 0.0.0 (U0)"),
            ("16", "First universe: 0.1.0 (U16)"),
            ("", "First universe"),
        ):
            with self.subTest(value=value):
                values = good()
                values["start_universe"] = value
                self.assertEqual(field_tip("start_universe", values), expected)

    def test_chips_per_universe_tip(self):
        self.assertEqual(field_tip("chips_per_universe", good()), "0 = auto (now 128)")
        values = good()
        values["start_channel"] = "300"
        self.assertEqual(field_tip("chips_per_universe", values), "0 = auto (now 53)")
        values["start_channel"] = "700"
        self.assertEqual(field_tip("chips_per_universe", values), "0 = auto")
        values["start_channel"] = "1"
        values["chips_per_universe"] = "50"
        self.assertEqual(field_tip("chips_per_universe", values), "0 = auto")


if __name__ == "__main__":
    unittest.main()