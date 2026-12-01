"""Tests for unpacker/runner.py (task U03)."""

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from common.format import (
    ShowInfo,
    build_debug,
    build_meta,
    dumps_compact,
    encode_part,
    make_layout,
    plan_parts,
)
from zip_worker.unpacker.pipeline import Limits, Paths, ensure_folders
from zip_worker.unpacker.runner import (
    MAX_PUBLISH_ATTEMPTS,
    Runner,
    acquire_lock,
    clean_work,
    release_lock,
)


def make_show_zip(path: Path, value: int = 1, fr_v: str = "1") -> Path:
    """Valid show zip: 2 chips (stride 8), 5 frames at 10 fps, parts of 3 + 2 frames."""
    parts = plan_parts(5, 3)
    meta = build_meta(ShowInfo("I", "t", "S", 1), make_layout(2, 0, 1, 0), 10, parts,
                      "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b", "2026-11-30T14:32:10+03:00", "0.1.0")
    meta["fr_v"] = fr_v
    frames = [bytes([value] * 8)] * 5
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in parts:
            zf.writestr(p.file, dumps_compact(encode_part(frames[p.first_f - 1:p.first_f - 1 + p.frames], 8)))
        zf.writestr("meta.json", dumps_compact({"meta": meta, "debug": build_debug({}, "")}))
    return path


class RunnerTest(unittest.TestCase):
    """Runner poll loop, lock, clean_work."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.paths = Paths(Path(self._tmp.name))
        ensure_folders(self.paths)
        self.lines: list[str] = []
        self.runner = Runner(self.paths, Limits(), self.lines.append,
                             lambda: "2026-11-30T14:32:10+03:00")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def status(self, name: str) -> dict[str, object]:
        """Parsed JSON of status/<name>.json."""
        return json.loads((self.paths.status / f"{name}.json").read_bytes().decode("utf-8"))

    def test_publish_flow(self) -> None:
        """First poll not stable, second publishes; all folders in expected state."""
        make_show_zip(self.paths.incoming / "show_a.zip")
        self.assertEqual(self.runner.poll_once(), 0)
        self.assertEqual(self.runner.poll_once(), 1)
        self.assertTrue((self.paths.shows / "show_a" / "meta.json").is_file())
        self.assertTrue((self.paths.processed / "show_a.zip").is_file())
        self.assertEqual(list(self.paths.incoming.iterdir()), [])
        self.assertEqual(list(self.paths.work.iterdir()), [])
        self.assertEqual(
            self.status("show_a"),
            {"name": "show_a", "state": "published", "error": "",
             "updated": "2026-11-30T14:32:10+03:00"},
        )
        self.assertEqual(self.lines, ["2026-11-30T14:32:10+03:00 show_a: published"])

    def test_assume_stable(self) -> None:
        """With assume_stable=True the first poll processes immediately."""
        make_show_zip(self.paths.incoming / "show_a.zip")
        runner = Runner(self.paths, Limits(), self.lines.append,
                        lambda: "t", assume_stable=True)
        self.assertEqual(runner.poll_once(), 1)

    def test_replace(self) -> None:
        """A new zip with the same name replaces the old show completely."""
        make_show_zip(self.paths.incoming / "show_a.zip", value=1)
        self.runner.poll_once()
        self.runner.poll_once()
        make_show_zip(self.paths.incoming / "show_a.zip", value=7)
        self.runner.poll_once()
        self.assertEqual(self.runner.poll_once(), 1)
        self.assertIn(b"[7,7,7,7,7,7,7,7]",
                      (self.paths.shows / "show_a" / "seq_slice_0000.json").read_bytes())
        self.assertEqual(list(self.paths.work.iterdir()), [])

    def test_bad_archive(self) -> None:
        """A non-zip file is rejected with the correct error."""
        (self.paths.incoming / "bad.zip").write_bytes(b"not a zip")
        self.runner.poll_once()
        self.assertEqual(self.runner.poll_once(), 1)
        self.assertTrue((self.paths.rejected / "bad.zip").is_file())
        self.assertEqual(
            (self.paths.rejected / "bad.zip.error.txt").read_text("utf-8"),
            "zip: not a valid zip file\n",
        )
        self.assertEqual(self.status("bad")["state"], "rejected")
        self.assertEqual(self.status("bad")["error"], "zip: not a valid zip file")
        self.assertEqual(
            self.lines,
            ["2026-11-30T14:32:10+03:00 bad: rejected: zip: not a valid zip file"],
        )

    def test_bad_content(self) -> None:
        """A zip with fr_v != '1' is rejected; shows/ is untouched."""
        make_show_zip(self.paths.incoming / "show_b.zip", fr_v="2")
        self.runner.poll_once()
        self.assertEqual(self.runner.poll_once(), 1)
        self.assertEqual(
            (self.paths.rejected / "show_b.zip.error.txt").read_text("utf-8"),
            "meta: fr_v must be '1'\n",
        )
        self.assertFalse((self.paths.shows / "show_b").exists())
        self.assertEqual(list(self.paths.work.iterdir()), [])

    def test_growing_file(self) -> None:
        """A file that changes size is not processed until it is stable."""
        path = self.paths.incoming / "show_a.zip"
        path.write_bytes(b"PK")
        self.runner.poll_once()
        make_show_zip(path)
        self.assertEqual(self.runner.poll_once(), 0)
        self.assertEqual(self.runner.poll_once(), 1)
        self.assertTrue((self.paths.shows / "show_a").is_dir())

    def test_publish_retry_then_reject(self) -> None:
        """After MAX_PUBLISH_ATTEMPTS failed publishes the zip is rejected."""
        make_show_zip(self.paths.incoming / "show_a.zip")
        with mock.patch("zip_worker.unpacker.runner.publish",
                        side_effect=OSError("locked")):
            self.assertEqual(self.runner.poll_once(), 0)
            results = [self.runner.poll_once() for _ in range(MAX_PUBLISH_ATTEMPTS)]
            self.assertEqual(results, [0, 0, 0, 0, 1])
        retry_lines = [line for line in self.lines if "publish retry" in line]
        self.assertEqual(len(retry_lines), 4)
        self.assertEqual(
            (self.paths.rejected / "show_a.zip.error.txt").read_text("utf-8"),
            "publish failed: locked\n",
        )
        self.assertEqual(list(self.paths.work.iterdir()), [])

    def test_publish_retry_then_success(self) -> None:
        """A publish that succeeds after a retry publishes the show."""
        make_show_zip(self.paths.incoming / "show_a.zip")
        with mock.patch("zip_worker.unpacker.runner.publish",
                        side_effect=OSError("locked")):
            self.runner.poll_once()
            self.runner.poll_once()
        self.assertEqual(self.runner.poll_once(), 1)
        self.assertTrue((self.paths.shows / "show_a").is_dir())

    def test_internal_error(self) -> None:
        """An unexpected exception is reported as an internal error."""
        make_show_zip(self.paths.incoming / "show_a.zip")
        with mock.patch("zip_worker.unpacker.runner.validate_extracted",
                        side_effect=KeyError("boom")):
            self.runner.poll_once()
            self.assertEqual(self.runner.poll_once(), 1)
        self.assertEqual(
            (self.paths.rejected / "show_a.zip.error.txt").read_text("utf-8"),
            "internal error: 'boom'\n",
        )
        self.assertEqual(list(self.paths.work.iterdir()), [])

    def test_clean_work(self) -> None:
        """clean_work removes every entry inside work/."""
        folder = self.paths.work / "a"
        folder.mkdir(parents=True)
        (folder / "x.json").write_bytes(b"{}")
        (self.paths.work / "f.txt").write_bytes(b"x")
        clean_work(self.paths)
        self.assertEqual(list(self.paths.work.iterdir()), [])

    def test_lock(self) -> None:
        """Only one process can hold the lock at a time."""
        lock_path = self.paths.root / "unpacker.lock"
        first = acquire_lock(lock_path)
        self.assertIsNotNone(first)
        second = acquire_lock(lock_path)
        self.assertIsNone(second)
        release_lock(first)
        third = acquire_lock(lock_path)
        self.assertIsNotNone(third)
        release_lock(third)


if __name__ == "__main__":
    unittest.main()