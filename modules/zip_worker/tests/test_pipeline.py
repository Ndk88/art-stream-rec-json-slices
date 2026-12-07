"""Tests for zip_worker.unpacker.pipeline (task U01)."""

import os
import random
import tempfile
import unittest
import zipfile
from pathlib import Path

from zip_worker.unpacker.pipeline import (
    FOLDER_NAMES,
    Limits,
    Paths,
    StabilityTracker,
    check_archive,
    ensure_folders,
    extract_archive,
    list_candidates,
    show_name,
)

GOOD = {"seq_slice_0000.json": b'{"seq":[]}', "seq_slice_0001.json": b'{"seq":[1]}', "meta.json": b"{}"}


def make_zip(path: Path, files: dict[str, bytes], method: int = zipfile.ZIP_DEFLATED) -> Path:
    """Create a zip at path with the given name -> bytes entries."""
    with zipfile.ZipFile(path, "w", compression=method) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


class PipelineTestCase(unittest.TestCase):
    """Base class: every test works inside its own temporary directory."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_paths_and_ensure_folders(self) -> None:
        paths = Paths(root=self.tmp / "area")
        self.assertEqual(paths.incoming, self.tmp / "area" / "incoming")
        self.assertEqual(paths.status, self.tmp / "area" / "status")
        ensure_folders(paths)
        ensure_folders(paths)
        found = sorted(p.name for p in paths.root.iterdir())
        self.assertEqual(found, sorted(FOLDER_NAMES))
        for name in FOLDER_NAMES:
            self.assertTrue((paths.root / name).is_dir())

    def test_list_candidates(self) -> None:
        (self.tmp / "b.zip").write_bytes(b"")
        (self.tmp / "a.zip").write_bytes(b"")
        (self.tmp / "c.zip.part").write_bytes(b"")
        (self.tmp / "d.txt").write_bytes(b"")
        (self.tmp / "e.ZIP").write_bytes(b"")
        (self.tmp / "dir.zip").mkdir()
        found = list_candidates(self.tmp)
        self.assertEqual([p.name for p in found], ["a.zip", "b.zip"])

    def test_show_name(self) -> None:
        self.assertEqual(
            show_name(Path("x/Random_Loop_3f2a1b4c.zip")), "Random_Loop_3f2a1b4c"
        )
        self.assertEqual(show_name(Path("Моё шоу (2).zip")), "2")
        self.assertEqual(show_name(Path(".zip")), "show")
        long_name = "Installation_Name_Test_Step_7_Sequence_Name_Test_Step_7_v1"
        self.assertEqual(show_name(Path(long_name + ".zip")), long_name)
        self.assertEqual(show_name(Path("x" * 120 + ".zip")), "x" * 100)

    def test_stability_tracker(self) -> None:
        path = self.tmp / "a.zip"
        tracker = StabilityTracker()
        path.write_bytes(b"12")
        self.assertFalse(tracker.is_stable(path))
        self.assertTrue(tracker.is_stable(path))
        path.write_bytes(b"123")
        self.assertFalse(tracker.is_stable(path))
        self.assertTrue(tracker.is_stable(path))
        tracker.forget(path)
        self.assertFalse(tracker.is_stable(path))
        path.unlink()
        self.assertFalse(tracker.is_stable(path))
        self.assertFalse(tracker.is_stable(self.tmp / "never_existed.zip"))

    def test_check_archive_good(self) -> None:
        deflate = make_zip(self.tmp / "good_deflate.zip", GOOD)
        self.assertEqual(check_archive(deflate, Limits()), [])
        stored = make_zip(self.tmp / "good_stored.zip", GOOD, zipfile.ZIP_STORED)
        self.assertEqual(check_archive(stored, Limits()), [])
        bzip2 = make_zip(self.tmp / "good_bzip2.zip", GOOD, zipfile.ZIP_BZIP2)
        self.assertEqual(check_archive(bzip2, Limits()), [])
        lzma = make_zip(self.tmp / "good_lzma.zip", GOOD, zipfile.ZIP_LZMA)
        self.assertEqual(check_archive(lzma, Limits()), [])
        dest = self.tmp / "work" / "lzma"
        extract_archive(lzma, dest)
        for name, data in GOOD.items():
            self.assertEqual((dest / name).read_bytes(), data)

    def test_check_archive_listing_errors(self) -> None:
        evil = make_zip(
            self.tmp / "evil.zip",
            {
                "meta.json": b"{}",
                "../evil.json": b"{}",
                "seq_slice_0000.json": b'{"seq":[]}',
            },
        )
        self.assertEqual(
            check_archive(evil, Limits()), ["zip: unexpected entry '../evil.json'"]
        )
        good = make_zip(self.tmp / "many.zip", GOOD)
        self.assertEqual(
            check_archive(good, Limits(max_files=2)), ["zip: 3 entries, limit is 2"]
        )
        self.assertEqual(
            check_archive(good, Limits(max_total_bytes=10)),
            ["zip: uncompressed size 23 exceeds limit 10"],
        )

    def test_check_archive_file_size(self) -> None:
        path = make_zip(self.tmp / "big.zip", GOOD)
        size = path.stat().st_size
        self.assertEqual(
            check_archive(path, Limits(max_zip_bytes=size - 1)),
            [f"zip: file size {size} exceeds limit {size - 1}"],
        )

    def test_check_archive_not_a_zip(self) -> None:
        path = self.tmp / "a.zip"
        path.write_bytes(b"this is not a zip")
        self.assertEqual(check_archive(path, Limits()), ["zip: not a valid zip file"])

    def test_check_archive_bad_crc(self) -> None:
        path = make_zip(
            self.tmp / "crc.zip",
            {"meta.json": b"{}", "seq_slice_0000.json": b"A" * 100},
            zipfile.ZIP_STORED,
        )
        raw = bytearray(path.read_bytes())
        start = raw.find(b"A" * 100)
        self.assertGreaterEqual(start, 0)
        raw[start] = ord("B")
        path.write_bytes(bytes(raw))
        self.assertEqual(
            check_archive(path, Limits()), ["zip: corrupt entry 'seq_slice_0000.json'"]
        )

    def test_check_archive_damaged_deflate(self) -> None:
        path = make_zip(
            self.tmp / "damaged.zip",
            {"meta.json": b"{}", "seq_slice_0000.json": os.urandom(2000)},
        )
        raw = bytearray(path.read_bytes())
        start = raw.find(b"seq_slice_0000.json") + len("seq_slice_0000.json")
        self.assertGreaterEqual(start, len("seq_slice_0000.json"))
        for i in range(start + 10, start + 400):
            raw[i] ^= 0xFF
        path.write_bytes(bytes(raw))
        self.assertEqual(
            check_archive(path, Limits()), ["zip: corrupt entry 'seq_slice_0000.json'"]
        )

    def test_check_archive_corrupt_lzma(self) -> None:
        path = make_zip(
            self.tmp / "corrupt_lzma.zip",
            {
                "meta.json": b"{}",
                "seq_slice_0000.json": random.Random(1).randbytes(50_000),
            },
            zipfile.ZIP_LZMA,
        )
        raw = bytearray(path.read_bytes())
        mid = len(raw) // 2
        raw[mid : mid + 64] = b"\xff" * 64
        path.write_bytes(bytes(raw))
        self.assertEqual(
            check_archive(path, Limits()), ["zip: corrupt entry 'seq_slice_0000.json'"]
        )

    def test_check_archive_corrupt_bzip2(self) -> None:
        path = make_zip(
            self.tmp / "corrupt_bzip2.zip",
            {
                "meta.json": b"{}",
                "seq_slice_0000.json": random.Random(1).randbytes(50_000),
            },
            zipfile.ZIP_BZIP2,
        )
        raw = bytearray(path.read_bytes())
        mid = len(raw) // 2
        raw[mid : mid + 64] = b"\xff" * 64
        path.write_bytes(bytes(raw))
        self.assertEqual(
            check_archive(path, Limits()), ["zip: corrupt entry 'seq_slice_0000.json'"]
        )

    def test_extract_archive(self) -> None:
        path = make_zip(self.tmp / "show.zip", GOOD)
        dest = self.tmp / "work" / "show"
        extract_archive(path, dest)
        found = sorted(p.name for p in dest.iterdir())
        self.assertEqual(found, sorted(GOOD))
        for name, data in GOOD.items():
            self.assertEqual((dest / name).read_bytes(), data)
        meta_mtime = (dest / "meta.json").stat().st_mtime_ns
        seq2_mtime = (dest / "seq_slice_0001.json").stat().st_mtime_ns
        self.assertGreaterEqual(meta_mtime, seq2_mtime)
        with self.assertRaises(FileExistsError):
            extract_archive(path, dest)


if __name__ == "__main__":
    unittest.main()

