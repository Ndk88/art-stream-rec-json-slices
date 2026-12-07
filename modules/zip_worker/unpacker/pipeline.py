"""Unpacker pipeline: folders, stability, archive check, extraction (task U01).

File operations only: no printing, no sleeping, no GUI. A damaged zip must
give an error message, never crash the unpacker.
"""

import lzma
import zlib
import zipfile
from dataclasses import dataclass
from pathlib import Path

from common.format import MAX_SHOW_NAME_LENGTH, META_FILE, ZIP_SUFFIX, sanitize_name
from common.validate import validate_zip_listing

# --- constants -------------------------------------------------------------

READ_CHUNK: int = 1024 * 1024
ALLOWED_METHODS: tuple[int, ...] = (
    zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA,
)
ZIP_ERRORS: tuple[type[Exception], ...] = (
    zipfile.BadZipFile, zlib.error, lzma.LZMAError, EOFError, OSError, ValueError,
    NotImplementedError,
)
FOLDER_NAMES: tuple[str, ...] = (
    "incoming", "work", "shows", "processed", "rejected", "status",
)


# --- dataclasses -----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Paths:
    """The six folders of one unpacker root."""

    root: Path

    @property
    def incoming(self) -> Path:
        """Where other programs drop <name>.zip files."""
        return self.root / "incoming"

    @property
    def work(self) -> Path:
        """Temporary extraction area, on the same disk as shows/."""
        return self.root / "work"

    @property
    def shows(self) -> Path:
        """Published show folders; Unreal Engine reads this."""
        return self.root / "shows"

    @property
    def processed(self) -> Path:
        """Accepted zip files."""
        return self.root / "processed"

    @property
    def rejected(self) -> Path:
        """Refused zip files plus their <name>.error.txt files."""
        return self.root / "rejected"

    @property
    def status(self) -> Path:
        """Current state of each show, one <name>.json per show."""
        return self.root / "status"


@dataclass(frozen=True, slots=True)
class Limits:
    """Limits for accepting a zip archive."""

    max_zip_bytes: int = 200 * 1024 * 1024
    max_files: int = 1000
    max_total_bytes: int = 4 * 1024 * 1024 * 1024


# --- folders and candidates -------------------------------------------------


def ensure_folders(paths: Paths) -> None:
    """Create every folder of FOLDER_NAMES under paths.root if missing."""
    for name in FOLDER_NAMES:
        (paths.root / name).mkdir(parents=True, exist_ok=True)


def list_candidates(incoming: Path) -> list[Path]:
    """Regular files in incoming ending with '.zip' (case-sensitive), by name."""
    candidates = [
        entry
        for entry in incoming.iterdir()
        if entry.name.endswith(ZIP_SUFFIX) and entry.is_file()
    ]
    return sorted(candidates, key=lambda path: path.name)


def show_name(zip_path: Path) -> str:
    """Show name of a zip file: sanitized file name without '.zip', up to 100 characters."""
    return sanitize_name(zip_path.name[: -len(ZIP_SUFFIX)], MAX_SHOW_NAME_LENGTH)


# --- stability --------------------------------------------------------------


class StabilityTracker:
    """Remembers (size, mtime_ns) per path; a file is stable when unchanged."""

    def __init__(self) -> None:
        self._keys: dict[Path, tuple[int, int]] = {}

    def is_stable(self, path: Path) -> bool:
        """True if size and mtime_ns match the previous call for the path.

        Always stores the new key. If stat fails (file gone) the path is
        forgotten and False is returned.
        """
        try:
            info = path.stat()
        except OSError:
            self.forget(path)
            return False
        key = (info.st_size, info.st_mtime_ns)
        stable = self._keys.get(path) == key
        self._keys[path] = key
        return stable

    def forget(self, path: Path) -> None:
        """Drop the remembered key for the path (no error if absent)."""
        self._keys.pop(path, None)


# --- archive check and extraction -------------------------------------------


def _entry_is_readable(zf: zipfile.ZipFile, name: str) -> bool:
    """True if the entry reads completely; any ZIP_ERRORS exception gives False."""
    try:
        with zf.open(name) as f:
            while f.read(READ_CHUNK):
                pass
    except ZIP_ERRORS:
        return False
    return True


def check_archive(zip_path: Path, limits: Limits) -> list[str]:
    """Check a zip archive; returns the first problem found, or [] if safe.

    Steps: file size, entry listing (validate_zip_listing returns its whole
    list), encryption, compression method, complete readability of every
    entry. A damaged archive never raises.
    """
    size = zip_path.stat().st_size
    if size > limits.max_zip_bytes:
        return [f"zip: file size {size} exceeds limit {limits.max_zip_bytes}"]
    try:
        with zipfile.ZipFile(zip_path) as zf:
            infos = zf.infolist()
            entries = [(info.filename, info.file_size) for info in infos]
            listing_errors = validate_zip_listing(
                entries, limits.max_files, limits.max_total_bytes
            )
            if listing_errors:
                return listing_errors
            for info in infos:
                if info.flag_bits & 0x1:
                    return [f"zip: encrypted entry '{info.filename}'"]
                if info.compress_type not in ALLOWED_METHODS:
                    return [f"zip: unsupported compression in '{info.filename}'"]
            for info in infos:
                if not _entry_is_readable(zf, info.filename):
                    return [f"zip: corrupt entry '{info.filename}'"]
    except ZIP_ERRORS:
        return ["zip: not a valid zip file"]
    return []


def extract_archive(zip_path: Path, dest: Path) -> None:
    """Unpack a checked zip into dest: part files first, meta.json last.

    Call only after check_archive returned []. Raises FileExistsError if
    dest already exists.
    """
    dest.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(zip_path) as zf:
        names = {info.filename for info in zf.infolist()}
    ordered = sorted(name for name in names if name != META_FILE)
    if META_FILE in names:
        ordered.append(META_FILE)
    with zipfile.ZipFile(zip_path) as zf:
        for name in ordered:
            (dest / name).write_bytes(zf.read(name))

