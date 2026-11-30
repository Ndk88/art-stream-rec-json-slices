"""Unpacker runner: poll loop, lock file, log (task U03).

No printing, no time calls, no sleep: log and now_text are injected.
"""

import re
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from zip_worker.unpacker.pipeline import (
    Limits,
    Paths,
    StabilityTracker,
    check_archive,
    extract_archive,
    list_candidates,
    show_name,
)
from zip_worker.unpacker.publish import (
    STATE_PROCESSING,
    STATE_PUBLISHED,
    STATE_REJECTED,
    accept,
    publish,
    reject,
    validate_extracted,
    write_status,
)

# --- constants ---------------------------------------------------------------

LOCK_NAME: str = "unpacker.lock"
LOG_NAME: str = "unpacker.log"
MAX_PUBLISH_ATTEMPTS: int = 5


# --- lock and clean -----------------------------------------------------------


def acquire_lock(path: Path) -> BinaryIO | None:
    """Acquire an exclusive OS lock on path; None if already locked."""
    handle = open(path, "a+b")
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def release_lock(handle: BinaryIO) -> None:
    """Release the OS lock and close the handle."""
    if sys.platform == "win32":
        import msvcrt

        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
    handle.close()


def clean_work(paths: Paths) -> None:
    """Delete every entry in work/ (folders with rmtree, files with unlink)."""
    for entry in paths.work.iterdir():
        if entry.is_dir():
            shutil.rmtree(entry, ignore_errors=True)
        else:
            entry.unlink(missing_ok=True)


# --- runner -------------------------------------------------------------------


class Runner:
    """Polls incoming/ for zips, processes them, publishes or rejects."""

    def __init__(
        self,
        paths: Paths,
        limits: Limits,
        log: Callable[[str], None],
        now_text: Callable[[], str],
        assume_stable: bool = False,
    ) -> None:
        self._paths = paths
        self._limits = limits
        self._log = log
        self._now_text = now_text
        self._assume_stable = assume_stable
        self._stability = StabilityTracker()
        self._failures: dict[str, int] = {}

    def poll_once(self) -> int:
        """One scan of incoming/; returns how many zips were finished."""
        finished = 0
        for zip_path in list_candidates(self._paths.incoming):
            if not self._assume_stable and not self._stability.is_stable(zip_path):
                continue
            if self.process(zip_path):
                finished += 1
        return finished

    def process(self, zip_path: Path) -> bool:
        """Process one zip; True means done (published or rejected)."""
        name = show_name(zip_path)
        work = self._paths.work / name
        try:
            self._status(name, STATE_PROCESSING, "")
            errors = check_archive(zip_path, self._limits)
            if not errors:
                if work.exists():
                    shutil.rmtree(work)
                extract_archive(zip_path, work)
                errors = validate_extracted(work)
            if errors:
                return self._reject(zip_path, name, errors)
            try:
                publish(work, self._paths, name, re.sub(r"[^0-9A-Za-z]", "", self._now_text()))
            except OSError as exc:
                shutil.rmtree(work, ignore_errors=True)
                attempts = self._failures.get(name, 0) + 1
                self._failures[name] = attempts
                if attempts < MAX_PUBLISH_ATTEMPTS:
                    self._log(f"{self._now_text()} {name}: publish retry {attempts}: {exc}")
                    return False
                return self._reject(zip_path, name, [f"publish failed: {exc}"])
            accept(zip_path, self._paths)
            self._finish(zip_path, name)
            self._status(name, STATE_PUBLISHED, "")
            self._log(f"{self._now_text()} {name}: published")
            return True
        except Exception as exc:
            shutil.rmtree(work, ignore_errors=True)
            return self._reject(zip_path, name, [f"internal error: {exc}"])

    def _reject(self, zip_path: Path, name: str, errors: list[str]) -> bool:
        """Move zip to rejected/, write status, log; always True (done)."""
        shutil.rmtree(self._paths.work / name, ignore_errors=True)
        try:
            reject(zip_path, self._paths, errors)
        except OSError as exc:
            self._log(f"{self._now_text()} {name}: cannot move to rejected: {exc}")
        self._finish(zip_path, name)
        self._status(name, STATE_REJECTED, errors[0])
        self._log(f"{self._now_text()} {name}: rejected: {errors[0]}")
        return True

    def _finish(self, zip_path: Path, name: str) -> None:
        """Forget stability key and clear publish failures for name."""
        self._stability.forget(zip_path)
        self._failures.pop(name, None)

    def _status(self, name: str, state: str, error: str) -> None:
        """Write status file; log a warning on OSError only."""
        try:
            write_status(self._paths, name, state, error, self._now_text())
        except OSError as exc:
            self._log(f"{self._now_text()} {name}: cannot write status: {exc}")