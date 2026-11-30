"""Tests for run_unpacker.py (task U04)."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from zip_worker.run_unpacker import main, parse_args
from zip_worker.tests.test_runner import make_show_zip
from zip_worker.unpacker.runner import LOCK_NAME, acquire_lock, release_lock


class RunUnpackerTest(unittest.TestCase):
    """CLI argument parsing and main() with --once."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "area"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_main(self, *args: str) -> tuple[int, str, str]:
        """Run main with --root <root>; return (exit code, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--root", str(self.root), *args])
        return code, out.getvalue(), err.getvalue()

    def test_parse_args(self) -> None:
        """Defaults are as specified; missing --root raises SystemExit."""
        args = parse_args(["--root", "x"])
        self.assertEqual(args.root, "x")
        self.assertEqual(args.poll, 1.0)
        self.assertFalse(args.once)
        self.assertEqual(args.max_zip_mb, 200)
        self.assertEqual(args.max_files, 1000)
        self.assertEqual(args.max_total_mb, 4096)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit):
                parse_args([])

    def test_once(self) -> None:
        """--once processes the zip, cleans work/, logs 3 lines, exits 0."""
        (self.root / "incoming").mkdir(parents=True)
        make_show_zip(self.root / "incoming" / "show_a.zip")
        (self.root / "work" / "leftover").mkdir(parents=True)
        code, out, err = self.run_main("--once")
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertTrue((self.root / "shows" / "show_a" / "meta.json").is_file())
        self.assertEqual(list((self.root / "work").iterdir()), [])
        lines = out.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertIn(" started: root ", lines[0])
        self.assertTrue(lines[1].endswith(" show_a: published"))
        self.assertTrue(lines[2].endswith(" stopped"))
        log_lines = (self.root / "unpacker.log").read_text("utf-8").splitlines()
        self.assertEqual(log_lines, lines)

    def test_limits(self) -> None:
        """--max-files 2 rejects a zip with 3 entries."""
        (self.root / "incoming").mkdir(parents=True)
        make_show_zip(self.root / "incoming" / "show_a.zip")
        code, _out, _err = self.run_main("--once", "--max-files", "2")
        self.assertEqual(code, 0)
        self.assertEqual(
            (self.root / "rejected" / "show_a.zip.error.txt").read_text("utf-8"),
            "zip: 3 entries, limit is 2\n",
        )

    def test_second_instance(self) -> None:
        """While the lock is held by another instance, main exits with 1."""
        self.root.mkdir(parents=True)
        lock = acquire_lock(self.root / LOCK_NAME)
        try:
            code, out, err = self.run_main("--once")
        finally:
            release_lock(lock)
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("another unpacker is already running", err)


if __name__ == "__main__":
    unittest.main()
