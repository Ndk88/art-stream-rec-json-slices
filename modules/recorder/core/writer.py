"""Streaming part writer: parts to disk, meta.json and the final zip (R03).

Each frame is appended to the open part file as it arrives so the worker
loop never blocks on a large json.dumps. finish() validates everything and
packs the zip atomically (write .zip.part, then rename). No printing, no
time calls.
"""

import json
import os
import shutil
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import BinaryIO

from common.format import (
    META_FILE,
    PARTIAL_SUFFIX,
    ZIP_SUFFIX,
    Layout,
    PartInfo,
    ShowInfo,
    build_debug,
    build_meta,
    dumps_compact,
    part_file_name,
    zip_base_name,
)
from common.validate import validate_meta, validate_part

ZIP_METHODS: dict[str, tuple[int, int | None]] = {   # name -> (zipfile method, compresslevel)
    "deflate9": (zipfile.ZIP_DEFLATED, 9),
    "bzip2": (zipfile.ZIP_BZIP2, 9),
    "lzma": (zipfile.ZIP_LZMA, None),    # zipfile has no level for LZMA
}
COMPRESSION_METHODS: tuple[str, ...] = tuple(ZIP_METHODS)   # ("deflate9", "bzip2", "lzma")
DEFAULT_COMPRESSION: str = "lzma"
COMPRESSION_LABELS: dict[str, str] = {"deflate9": "deflate9", "bzip2": "bzip2", "lzma": "LZMA"}
MIB: int = 1024 * 1024


def compression_line(method: str, raw_bytes: int, zip_bytes: int, seconds: float) -> str:
    """One log line with the method, sizes, ratio and time of the zip writing."""
    ratio = raw_bytes / zip_bytes if zip_bytes > 0 else 0.0
    return (f"compression: {COMPRESSION_LABELS.get(method, method)}, "
            f"{raw_bytes / MIB:.2f} MB -> {zip_bytes / MIB:.2f} MB ({ratio:.1f}x), {seconds:.1f} s")


class PartWriter:
    """Streams recorded frames into part files, then packs them into a zip.

    The part files are kept in a temp folder until finish() succeeds; on
    any error before the final rename (or on abort()) the folder is either
    kept (debugging) or removed.
    """

    def __init__(self, temp_dir: Path, stride: int, frames_per_part: int) -> None:
        """Create the temp folder for part files.

        Raises ValueError if stride < 1 or frames_per_part < 1 and
        FileExistsError if temp_dir already exists.
        """
        if stride < 1:
            raise ValueError("stride must be >= 1")
        if frames_per_part < 1:
            raise ValueError("frames_per_part must be >= 1")
        self.temp_dir: Path = temp_dir
        self.stride: int = stride
        self.frames_per_part: int = frames_per_part
        self.parts: list[PartInfo] = []
        self.frames_total: int = 0
        self.raw_bytes: int = 0
        self._file: BinaryIO | None = None
        self._part_frames: int = 0
        self._prev: bytes | None = None
        temp_dir.mkdir(parents=True, exist_ok=False)

    def add_frame(self, frame: bytes) -> None:
        """Append one frame to the open part, closing the part when full.

        Files stay byte-identical to dumps_compact(encode_part(...)): holds
        are written as {}, the first frame of every part is always full.
        Raises ValueError if len(frame) != stride.
        """
        if len(frame) != self.stride:
            raise ValueError("frame length does not match stride")
        if self._file is None:  # start a new part
            self._file = open(self.temp_dir / part_file_name(len(self.parts)), "wb")
            self._file.write(b'{"seq":[')
            self._part_frames = 0
            self._prev = None
        else:
            self._file.write(b",")
        if frame == self._prev:
            self._file.write(b"{}")
        else:
            self._file.write(b'{"d":' + dumps_compact(list(frame)) + b"}")
            self._prev = frame
        self._part_frames += 1
        self.frames_total += 1
        if self._part_frames == self.frames_per_part:
            self._close_part()

    def finish(
        self,
        out_dir: Path,
        info: ShowInfo,
        layout: Layout,
        fps: int,
        counters: Mapping[str, int],
        developer_notes: str,
        seq_id: str,
        recorded_at: str,
        recorder_version: str,
        compression: str = DEFAULT_COMPRESSION,
        seq_mode: str = "",
    ) -> Path:
        """Validate everything, build meta.json and pack the show zip.

        On any error before the final rename the temp folder is kept (useful
        for debugging). Raises ValueError when the compression method is
        unknown, there are no frames, the layout stride does not match, or a
        self-check/validate_meta fails. Returns the path of the written .zip
        file.
        """
        if compression not in ZIP_METHODS:
            raise ValueError(f"unknown compression '{compression}'")
        self._close_part()
        if not self.parts:
            raise ValueError("no frames recorded")
        if layout.stride != self.stride:
            raise ValueError("layout stride does not match the writer stride")
        for part in self.parts:
            with open(self.temp_dir / part.file, "rb") as f:
                doc = json.loads(f.read())
            errors = validate_part(doc, part.file, self.stride, part.frames)
            if errors:
                raise ValueError(errors[0])
        doc = {
            "meta": build_meta(
                info, layout, fps, self.parts, seq_id, recorded_at, recorder_version
            ),
            "debug": build_debug(counters, developer_notes, seq_mode),
        }
        errors = validate_meta(doc)
        if errors:
            raise ValueError(errors[0])
        (self.temp_dir / META_FILE).write_bytes(dumps_compact(doc))
        raw = (self.temp_dir / META_FILE).stat().st_size
        for part in self.parts:
            raw += (self.temp_dir / part.file).stat().st_size
        self.raw_bytes = raw
        out_dir.mkdir(parents=True, exist_ok=True)
        base = zip_base_name(info.installation_name, info.sequence_name, info.sequence_version)
        method, level = ZIP_METHODS[compression]
        partial = out_dir / (base + ZIP_SUFFIX + PARTIAL_SUFFIX)
        with zipfile.ZipFile(partial, "w", method, compresslevel=level) as zf:
            for part in self.parts:
                zf.write(self.temp_dir / part.file, arcname=part.file)
            zf.write(self.temp_dir / META_FILE, arcname=META_FILE)
        zip_path = out_dir / (base + ZIP_SUFFIX)
        os.replace(partial, zip_path)
        shutil.rmtree(self.temp_dir, ignore_errors=True)
        return zip_path

    def abort(self) -> None:
        """Close the open part file and remove the temp folder."""
        if self._file is not None:
            self._file.close()
            self._file = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _close_part(self) -> None:
        """Close the open part file and remember its PartInfo."""
        if self._file is None:
            return
        self._file.write(b"]}")
        self._file.close()
        self._file = None
        self.parts.append(
            PartInfo(
                part_file_name(len(self.parts)),
                self.frames_total - self._part_frames + 1,
                self._part_frames,
            )
        )
