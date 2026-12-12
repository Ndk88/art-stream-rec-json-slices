"""Tests for recorder.core.writer (R03)."""

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from common.format import (
    PartInfo,
    ShowInfo,
    decode_part,
    dumps_compact,
    encode_part,
    make_layout,
)
from common.validate import validate_meta
from recorder.core.writer import (
    COMPRESSION_METHODS,
    DEFAULT_COMPRESSION,
    MIB,
    ZIP_METHODS,
    PartWriter,
    compression_line,
)

INFO = ShowInfo("Inst", "tag", "Random Loop", 3)
SEQ_ID = "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b"


def frames_abc() -> list[bytes]:
    """7 frames of stride 8: a a b b b c a."""
    a, b, c = bytes([1] * 8), bytes([2] * 8), bytes(range(8))
    return [a, a, b, b, b, c, a]


class TestPartWriter(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.root = root
        self.temp = root / "rec_tmp"
        self.out = root / "out"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def finish(self, w: PartWriter) -> Path:
        return w.finish(self.out, INFO, make_layout(2, 0, 1, 0), 10, {"missing_frames": 2},
                        "notes", SEQ_ID, "2026-11-30T14:32:10+03:00", "0.1.0")

    def test_init(self):
        """Creates the folder; existing folder and stride 0 / fpp 0 raise."""
        w = PartWriter(self.temp, 8, 3)
        self.assertTrue(self.temp.is_dir())
        with self.assertRaises(FileExistsError):
            PartWriter(self.temp, 8, 3)
        with self.assertRaises(ValueError):
            PartWriter(self.root / "stride0", 0, 3)
        with self.assertRaises(ValueError):
            PartWriter(self.root / "fpp0", 8, 0)
        w.abort()

    def test_streaming(self):
        """add_frame writes files identical to dumps_compact(encode_part(...))."""
        frames = frames_abc()
        w = PartWriter(self.temp, 8, 3)
        for frame in frames:
            w.add_frame(frame)
        self.assertEqual(
            w.parts, [PartInfo("seq_slice_0000.json", 1, 3), PartInfo("seq_slice_0001.json", 4, 3)]
        )
        self.assertEqual(w.frames_total, 7)
        p1 = (self.temp / "seq_slice_0000.json").read_bytes()
        p2 = (self.temp / "seq_slice_0001.json").read_bytes()
        self.assertEqual(p1, dumps_compact(encode_part(frames[0:3], 8)))
        self.assertEqual(p2, dumps_compact(encode_part(frames[3:6], 8)))
        self.assertEqual(
            p2, b'{"seq":[{"d":[2,2,2,2,2,2,2,2]},{},{"d":[0,1,2,3,4,5,6,7]}]}'
        )
        w.abort()

    def test_bad_frame_length(self):
        """A frame whose length is not the stride raises ValueError."""
        w = PartWriter(self.temp, 8, 3)
        with self.assertRaises(ValueError):
            w.add_frame(bytes(7))
        w.abort()

    def test_finish(self):
        """finish packs a fully validated zip and removes the temp folder."""
        w = PartWriter(self.temp, 8, 3)
        for frame in frames_abc():
            w.add_frame(frame)
        z = self.finish(w)
        self.assertEqual(z, self.out / "Inst_Random_Loop_v3.zip")
        self.assertEqual([p.name for p in self.out.iterdir()], [z.name])
        self.assertFalse(self.temp.exists())
        self.assertEqual(w.parts[-1], PartInfo("seq_slice_0002.json", 7, 1))
        with zipfile.ZipFile(z) as zf:
            self.assertEqual(
                zf.namelist(), ["seq_slice_0000.json", "seq_slice_0001.json", "seq_slice_0002.json", "meta.json"]
            )
            for entry in zf.infolist():
                self.assertEqual(entry.compress_type, zipfile.ZIP_LZMA)
            meta_doc = json.loads(zf.read("meta.json"))
            decoded: list[bytes] = []
            for name in zf.namelist():
                if name != "meta.json":
                    decoded += decode_part(json.loads(zf.read(name)))
        self.assertEqual(validate_meta(meta_doc), [])
        self.assertEqual(meta_doc["meta"]["seq_f"], "7")
        self.assertEqual(meta_doc["meta"]["seq_d"], "0.700")
        self.assertEqual(meta_doc["meta"]["seq_v"], "3")
        self.assertEqual(meta_doc["debug"]["missing_frames"], "2")
        self.assertEqual(meta_doc["debug"]["developer_notes"], "notes")
        self.assertNotIn("seq_mode", meta_doc["debug"])
        self.assertEqual(decoded, frames_abc())

    def test_finish_seq_mode(self):
        """seq_mode is the last debug key; an unknown value raises ValueError."""
        w = PartWriter(self.temp, 8, 3)
        for frame in frames_abc():
            w.add_frame(frame)
        z = w.finish(self.out, INFO, make_layout(2, 0, 1, 0), 10, {"lost_packets": 4},
                     "", SEQ_ID, "2026-11-30T14:32:10+03:00", "0.1.4",
                     seq_mode="shared")
        with zipfile.ZipFile(z) as zf:
            meta_doc = json.loads(zf.read("meta.json"))
        debug = meta_doc["debug"]
        self.assertEqual(list(debug)[-1], "seq_mode")
        self.assertEqual(debug["seq_mode"], "shared")
        self.assertEqual(debug["lost_packets"], "4")
        w2 = PartWriter(self.root / "tmp2", 8, 3)
        w2.add_frame(frames_abc()[0])
        with self.assertRaises(ValueError):
            w2.finish(self.out, INFO, make_layout(2, 0, 1, 0), 10, {"lost_packets": 4},
                      "", SEQ_ID, "2026-11-30T14:32:10+03:00", "0.1.4",
                      seq_mode="nope")
        w2.abort()

    def test_finish_exact_boundary(self):
        """Frames exactly filling whole parts: 6 frames -> two parts."""
        w = PartWriter(self.temp, 8, 3)
        for frame in frames_abc()[:6]:
            w.add_frame(frame)
        z = self.finish(w)
        self.assertEqual(len(w.parts), 2)
        self.assertTrue(z.exists())

    def test_finish_errors(self):
        """No frames or a mismatched layout stride raise; no zip is written."""
        w = PartWriter(self.temp, 8, 3)
        with self.assertRaises(ValueError):
            self.finish(w)
        w.abort()
        w2 = PartWriter(self.root / "t2", 12, 3)
        w2.add_frame(bytes(12))
        with self.assertRaises(ValueError):
            self.finish(w2)
        self.assertFalse((self.out / "Inst_Random_Loop_v3.zip").exists())
        w2.abort()

    def test_abort(self):
        """abort removes the temp folder even with an open part."""
        w = PartWriter(self.temp, 8, 3)
        w.add_frame(frames_abc()[0])
        w.abort()
        self.assertFalse(self.temp.exists())

    def test_constants(self):
        """The compression constants match ARCHITECTURE 14.1."""
        self.assertEqual(COMPRESSION_METHODS, ("deflate9", "bzip2", "lzma"))
        self.assertEqual(DEFAULT_COMPRESSION, "lzma")
        self.assertEqual(ZIP_METHODS["deflate9"], (zipfile.ZIP_DEFLATED, 9))
        self.assertEqual(ZIP_METHODS["bzip2"], (zipfile.ZIP_BZIP2, 9))
        self.assertEqual(ZIP_METHODS["lzma"], (zipfile.ZIP_LZMA, None))

    def test_finish_methods(self):
        """finish packs every entry with the chosen compression method."""
        for name, method in (
            ("deflate9", zipfile.ZIP_DEFLATED),
            ("bzip2", zipfile.ZIP_BZIP2),
            ("lzma", zipfile.ZIP_LZMA),
        ):
            with self.subTest(compression=name):
                temp = self.root / name / "tmp"
                out = self.root / name / "out"
                w = PartWriter(temp, 8, 3)
                for frame in frames_abc():
                    w.add_frame(frame)
                z = w.finish(out, INFO, make_layout(2, 0, 1, 0), 10, {"missing_frames": 2},
                             "notes", SEQ_ID, "2026-11-30T14:32:10+03:00", "0.1.0",
                             compression=name)
                with zipfile.ZipFile(z) as zf:
                    entries = zf.infolist()
                    self.assertTrue(entries)
                    for entry in entries:
                        self.assertEqual(entry.compress_type, method)
                    decoded: list[bytes] = []
                    for entry_name in zf.namelist():
                        if entry_name != "meta.json":
                            decoded += decode_part(json.loads(zf.read(entry_name)))
                    total = sum(entry.file_size for entry in entries)
                self.assertEqual(decoded, frames_abc())
                self.assertEqual(w.raw_bytes, total)
                self.assertGreater(w.raw_bytes, 0)

    def test_unknown_compression(self):
        """An unknown method raises; the temp folder is kept, no zip is written."""
        w = PartWriter(self.temp, 8, 3)
        for frame in frames_abc():
            w.add_frame(frame)
        with self.assertRaises(ValueError) as ctx:
            w.finish(self.out, INFO, make_layout(2, 0, 1, 0), 10, {"missing_frames": 2},
                     "notes", SEQ_ID, "2026-11-30T14:32:10+03:00", "0.1.0",
                     compression="zstd")
        self.assertIn("unknown compression 'zstd'", str(ctx.exception))
        self.assertTrue(self.temp.exists())
        zips = list(self.out.glob("*.zip")) if self.out.exists() else []
        self.assertEqual(zips, [])
        w.abort()

    def test_compression_line(self):
        """The log line format of ARCHITECTURE 14.1, exact strings."""
        self.assertEqual(
            compression_line("lzma", 16_520_012, 13_070, 1.284),
            "compression: LZMA, 15.75 MB -> 0.01 MB (1264.0x), 1.3 s",
        )
        self.assertEqual(
            compression_line("deflate9", 2 * MIB, MIB, 0.04),
            "compression: deflate9, 2.00 MB -> 1.00 MB (2.0x), 0.0 s",
        )
        self.assertEqual(
            compression_line("bzip2", 10, 0, 0.0),
            "compression: bzip2, 0.00 MB -> 0.00 MB (0.0x), 0.0 s",
        )


if __name__ == "__main__":
    unittest.main()
