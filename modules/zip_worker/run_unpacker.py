"""Unpacker command line entry point (task U04).

Console program: watches incoming/ for JSON v1 zips, unpacks and publishes
them into shows/. See modules/zip_worker/docs/ARCHITECTURE.md section 8.
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # noqa: E402

from zip_worker.unpacker.pipeline import Limits, Paths, ensure_folders  # noqa: E402
from zip_worker.unpacker.runner import (  # noqa: E402
    LOCK_NAME,
    LOG_NAME,
    Runner,
    acquire_lock,
    clean_work,
    release_lock,
)

MB: int = 1024 * 1024


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parse the unpacker command line arguments."""
    parser = argparse.ArgumentParser(
        prog="run_unpacker.py",
        description="Unpack JSON v1 show zips from incoming/ into shows/.",
    )
    parser.add_argument("--root", required=True,
                        help="root folder with incoming/, work/, shows/, ...")
    parser.add_argument("--poll", type=float, default=1.0,
                        help="seconds between polls (default 1.0)")
    parser.add_argument("--once", action="store_true",
                        help="process one scan and exit")
    parser.add_argument("--max-zip-mb", type=int, default=200,
                        help="max size of the .zip file in MB (default 200)")
    parser.add_argument("--max-files", type=int, default=1000,
                        help="max number of entries in the zip (default 1000)")
    parser.add_argument("--max-total-mb", type=int, default=4096,
                        help="max total uncompressed size in MB (default 4096)")
    return parser.parse_args(argv)


def now_text() -> str:
    """Current local time as ISO 8601 text without microseconds."""
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def main(argv: list[str] | None = None) -> int:
    """Run the unpacker poll loop; returns the process exit code."""
    args = parse_args(argv)
    paths = Paths(Path(args.root))
    ensure_folders(paths)
    lock = acquire_lock(paths.root / LOCK_NAME)
    if lock is None:
        print(f"error: another unpacker is already running for {paths.root}",
              file=sys.stderr)
        return 1
    limits = Limits(args.max_zip_mb * MB, args.max_files, args.max_total_mb * MB)
    log_file = open(paths.root / LOG_NAME, "a", encoding="utf-8")

    def log(line: str) -> None:
        """Print one finished line to stdout and append it to the log file."""
        print(line, flush=True)
        log_file.write(line + "\n")
        log_file.flush()

    try:
        clean_work(paths)
        runner = Runner(paths, limits, log, now_text, assume_stable=args.once)
        log(f"{now_text()} started: root {paths.root}")
        while True:
            runner.poll_once()
            if args.once:
                break
            time.sleep(args.poll)
    except KeyboardInterrupt:
        pass
    finally:
        log(f"{now_text()} stopped")
        log_file.close()
        release_lock(lock)
    return 0


if __name__ == "__main__":
    sys.exit(main())
