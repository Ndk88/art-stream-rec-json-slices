"""Tests for unpacker/publish.py (task U02)."""

import json
import tempfile
import unittest
from pathlib import Path

from common.format import (
    META_FILE,
    ShowInfo,
    build_debug,
    build_meta,
    dumps_compact,
    encode_part,
    make_layout,
    plan_parts,
)
from zip_worker.unpacker.pipeline import Paths, ensure_folders
from zip_worker.unpacker.publish import (
    STATE_PUBLISHED,
    accept,
    publish,
    reject,
    validate_extracted,
    write_status,
)


def make_show(folder: Path, value: int = 1) -> None:
    """Valid show: 2 chips (stride 8), 5 frames at 10 fps, parts of 3 + 2 frames."""
    folder.mkdir(parents=True)
    parts = plan_parts(5, 3)
    meta = build_meta(ShowInfo("I", "t", "S", 1), make_layout(2, 0, 1, 0), 10, parts,
                      "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b", "2026-11-30T14:32:10+03:00", "0.1.0")
    frames = [bytes([value] * 8)] * 5
    for p in parts:
        doc = encode_part(frames[p.first_f - 1:p.first_f - 1 + p.frames], 8)
        (folder / p.file).write_bytes(dumps_compact(doc))
    (folder / "meta.json").write_bytes(dumps_compact({"meta": meta, "debug": build_debug({}, "")}))


class PublishTest(unittest.TestCase):
    """validate_extracted, publish/replace, accept, reject, write_status."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.paths = Paths(Path(self._tmp.name))
        ensure_folders(self.paths)
        self.show = self.paths.work / "show_a"
        make_show(self.show)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_validate_extracted_valid(self) -> None:
        """A freshly made show folder passes validation."""
        self.assertEqual(validate_extracted(self.show), [])

    def test_validate_extracted_meta_problems(self) -> None:
        """Missing, non-JSON, bad-UTF-8 and bad-fr_v meta.json give exact errors."""
        meta_path = self.show / META_FILE
        original = meta_path.read_bytes()

        def check(case: str, content: bytes | None, expected: list[str]) -> None:
            with self.subTest(case=case):
                if content is None:
                    meta_path.unlink()
                else:
                    meta_path.write_bytes(content)
                self.assertEqual(validate_extracted(self.show), expected)
                meta_path.write_bytes(original)

        check("missing", None, [f"{META_FILE}: missing"])
        check("not json", b"{not json", [f"{META_FILE}: not valid JSON"])
        check("bad utf-8", b"\xff\xfe{}", [f"{META_FILE}: not valid JSON"])
        check(
            "bad fr_v",
            original.replace(b'"fr_v":"1"', b'"fr_v":"2"'),
            ["meta: fr_v must be '1'"],
        )

    def test_validate_extracted_missing_part(self) -> None:
        """Deleting a part file reports the missing name."""
        (self.show / "seq_slice_0001.json").unlink()
        self.assertEqual(validate_extracted(self.show), ["parts: missing file 'seq_slice_0001.json'"])

    def test_validate_extracted_unexpected_file(self) -> None:
        """An extra file in the folder is reported as unexpected."""
        (self.show / "seq_slice_0002.json").write_bytes(b"{}")
        self.assertEqual(
            validate_extracted(self.show), ["parts: unexpected file 'seq_slice_0002.json'"]
        )

    def test_validate_extracted_bad_parts(self) -> None:
        """Bad part contents are reported in order, one part at a time."""
        part1 = self.show / "seq_slice_0000.json"
        part2 = self.show / "seq_slice_0001.json"
        part1.write_bytes(b"[")
        self.assertEqual(validate_extracted(self.show), ["seq_slice_0000.json: not valid JSON"])
        part1.write_bytes(b'{"seq":[{"d":[1,1,1,1,1,1,1,1]},{}]}')
        self.assertEqual(
            validate_extracted(self.show), ["seq_slice_0000.json: has 2 frames, expected 3"]
        )
        part1.write_bytes(b'{"seq":[{"d":[1,1,1,1,1,1,1,1]},{},{}]}')
        part2.write_bytes(b'{"seq":[{},{}]}')
        self.assertEqual(
            validate_extracted(self.show),
            ["seq_slice_0001.json: frame 1: first frame must be full"],
        )

    def test_publish_new(self) -> None:
        """Publishing a new show moves the folder into shows/."""
        publish(self.show, self.paths, "show_a", "20261130T143210")
        target = self.paths.shows / "show_a"
        self.assertTrue((target / META_FILE).is_file())
        self.assertFalse(self.show.exists())
        self.assertEqual(validate_extracted(target), [])

    def test_publish_replace(self) -> None:
        """Publishing over an old show replaces it completely."""
        target = self.paths.shows / "show_a"
        make_show(target, value=9)
        (target / "extra.txt").write_bytes(b"x")
        publish(self.show, self.paths, "show_a", "20261130T143210")
        self.assertEqual(
            sorted(p.name for p in target.iterdir()),
            ["meta.json", "seq_slice_0000.json", "seq_slice_0001.json"],
        )
        self.assertIn(b"[1,1,1,1,1,1,1,1]", (target / "seq_slice_0000.json").read_bytes())
        self.assertEqual(list(self.paths.work.iterdir()), [])
        self.assertEqual(sorted(p.name for p in self.paths.shows.iterdir()), ["show_a"])

    def test_publish_failure_restores_old_show(self) -> None:
        """A failed publish puts the old show back and leaves work/ as it was."""
        target = self.paths.shows / "show_a"
        make_show(target, value=9)
        with self.assertRaises(OSError):
            publish(self.paths.work / "does_not_exist", self.paths, "show_a", "x")
        self.assertIn(b"[9,9,9,9,9,9,9,9]", (target / "seq_slice_0000.json").read_bytes())
        self.assertEqual(sorted(p.name for p in self.paths.work.iterdir()), ["show_a"])

    def test_accept(self) -> None:
        """Accept moves the zip into processed/, replacing an old file."""
        incoming_zip = self.paths.incoming / "show_a.zip"
        incoming_zip.write_bytes(b"new")
        processed_zip = self.paths.processed / "show_a.zip"
        processed_zip.write_bytes(b"old")
        accept(incoming_zip, self.paths)
        self.assertFalse(incoming_zip.exists())
        self.assertEqual(processed_zip.read_bytes(), b"new")

    def test_reject(self) -> None:
        """Reject moves the zip into rejected/ and writes the reasons file."""
        incoming_zip = self.paths.incoming / "show_a.zip"
        incoming_zip.write_bytes(b"new")
        rejected_zip = self.paths.rejected / "show_a.zip"
        rejected_zip.write_bytes(b"old")
        reject(incoming_zip, self.paths, ["zip: no part files", "second"])
        self.assertFalse(incoming_zip.exists())
        self.assertEqual(rejected_zip.read_bytes(), b"new")
        error_text = (self.paths.rejected / "show_a.zip.error.txt").read_text("utf-8")
        self.assertEqual(error_text, "zip: no part files\nsecond\n")

    def test_write_status(self) -> None:
        """write_status rewrites the file atomically, no .tmp left behind."""
        write_status(self.paths, "show_a", "processing", "", "t1")
        write_status(self.paths, "show_a", STATE_PUBLISHED, "Ошибка", "t2")
        self.assertEqual(sorted(p.name for p in self.paths.status.iterdir()), ["show_a.json"])
        doc = json.loads((self.paths.status / "show_a.json").read_bytes().decode("utf-8"))
        self.assertEqual(
            doc, {"name": "show_a", "state": "published", "error": "Ошибка", "updated": "t2"}
        )


if __name__ == "__main__":
    unittest.main()

