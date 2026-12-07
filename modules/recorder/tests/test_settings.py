"""Tests for recorder.core.settings (R05)."""

import json
import tempfile
import unittest
from pathlib import Path

from recorder.core.fields import DEFAULTS
from recorder.core.settings import SETTINGS_FILE, load_settings, save_settings


class TestSettings(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / SETTINGS_FILE

    def write_bytes(self, raw: bytes) -> None:
        self.path.write_bytes(raw)

    def test_missing_file_gives_copy_of_defaults(self):
        values = load_settings(self.path)
        self.assertEqual(values, DEFAULTS)
        self.assertIsNot(values, DEFAULTS)

    def test_broken_files_give_defaults(self):
        for raw in (b"{not json", b"\xff\xfe\x00", b"[1, 2]", b'"text"', b""):
            with self.subTest(raw=raw):
                self.write_bytes(raw)
                self.assertEqual(load_settings(self.path), DEFAULTS)

    def test_only_str_values_of_defaults_are_taken(self):
        doc = {"chips": "300", "fps": 30, "unknown": "x", "ip": None}
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        values = load_settings(self.path)
        self.assertEqual(values["chips"], "300")
        self.assertEqual(values["fps"], DEFAULTS["fps"])
        self.assertEqual(values["ip"], DEFAULTS["ip"])
        self.assertNotIn("unknown", values)
        self.assertEqual(set(values), set(DEFAULTS))

    def test_compression_fallback(self):
        doc = dict(DEFAULTS)
        doc["chips"] = "300"
        doc["compression"] = "lzma"
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        values = load_settings(self.path)
        self.assertEqual(values["compression"], "lzma")
        self.assertEqual(values["chips"], "300")
        doc["compression"] = "zstd"
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        values = load_settings(self.path)
        self.assertEqual(values["compression"], DEFAULTS["compression"])
        self.assertEqual(values["chips"], "300")

    def test_round_trip(self):
        values = dict(DEFAULTS)
        values["chips"] = "1536"
        values["output_dir"] = "C:\\Users\\Андрей\\shows"
        values["extra"] = "drop me"
        save_settings(self.path, values)
        self.assertEqual([p.name for p in self.path.parent.iterdir()], [SETTINGS_FILE])
        loaded = load_settings(self.path)
        self.assertEqual(loaded["chips"], "1536")
        self.assertEqual(loaded["output_dir"], "C:\\Users\\Андрей\\shows")
        file_doc = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(list(file_doc), list(DEFAULTS))
        self.assertIn("Андрей", self.path.read_text(encoding="utf-8"))

    def test_save_missing_keys_fall_back_to_defaults(self):
        save_settings(self.path, {"chips": "5"})
        file_doc = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(file_doc["chips"], "5")
        self.assertEqual(file_doc["fps"], DEFAULTS["fps"])

    def test_save_overwrites_previous_file(self):
        save_settings(self.path, {"chips": "5"})
        save_settings(self.path, {"chips": "6"})
        self.assertEqual(load_settings(self.path)["chips"], "6")


if __name__ == "__main__":
    unittest.main()
