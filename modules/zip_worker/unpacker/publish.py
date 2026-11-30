"""Unpacker publish: content validation, publish/replace, accept, reject, status.

File operations only (task U2): no printing, no time calls, no sleeping.
The `stamp` parameter of publish is given by the caller.
"""

import json
import os
import shutil
from pathlib import Path

from common.format import META_FILE
from common.validate import validate_meta, validate_part
from zip_worker.unpacker.pipeline import Paths

# --- constants -------------------------------------------------------------

STATE_PROCESSING: str = "processing"
STATE_PUBLISHED: str = "published"
STATE_REJECTED: str = "rejected"


# --- helpers ----------------------------------------------------------------


def _load_json(path: Path) -> object | None:
    """Parse a file as JSON; None on missing file, bad UTF-8 or bad JSON."""
    try:
        return json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


# --- content validation ------------------------------------------------------


def validate_extracted(folder: Path) -> list[str]:
    """Validate an extracted show folder; empty list means fully valid.

    Stops at the first failing step and returns its errors:
    meta.json presence, meta.json JSON, validate_meta, part file names
    against meta.parts, then validate_part for every part (one at a time).
    """
    meta_path = folder / META_FILE
    if not meta_path.is_file():
        return [f"{META_FILE}: missing"]
    doc = _load_json(meta_path)
    if doc is None:
        return [f"{META_FILE}: not valid JSON"]
    errors = validate_meta(doc)
    if errors:
        return errors
    doc_dict: dict[str, object] = doc  # type: ignore[assignment]
    meta: dict[str, object] = doc_dict["meta"]  # type: ignore[assignment]
    parts: list[object] = meta["parts"]  # type: ignore[assignment]
    expected = [str(part["file"]) for part in parts]  # type: ignore[index]
    on_disk = sorted(entry.name for entry in folder.iterdir() if entry.name != META_FILE)
    for name in expected:
        if name not in on_disk:
            return [f"parts: missing file '{name}'"]
    for name in on_disk:
        if name not in expected:
            return [f"parts: unexpected file '{name}'"]
    stride = int(meta["seq_f_s"])  # type: ignore[arg-type]
    for part in parts:
        part_name = str(part["file"])  # type: ignore[index]
        part_doc = _load_json(folder / part_name)
        if part_doc is None:
            return [f"{part_name}: not valid JSON"]
        frames = int(part["frames"])  # type: ignore[index]
        errors = validate_part(part_doc, part_name, stride, frames)
        if errors:
            return errors
    return []


# --- publish and archive handling --------------------------------------------


def publish(work_folder: Path, paths: Paths, name: str, stamp: str) -> None:
    """Make work_folder the show paths.shows/name, replacing an old one.

    The old show is renamed aside first; if the rename into shows/ fails,
    the old show is put back and the OSError is re-raised (runner retries).
    `stamp` is a caller-supplied text, e.g. '20261130T143210'.
    """
    target = paths.shows / name
    old: Path | None = None
    if target.exists():
        old = paths.work / f"_old_{name}_{stamp}"
        os.rename(target, old)
    try:
        os.rename(work_folder, target)
    except OSError:
        if old is not None:
            os.rename(old, target)  # put the old show back
        raise
    if old is not None:
        shutil.rmtree(old, ignore_errors=True)


def accept(zip_path: Path, paths: Paths) -> None:
    """Move an accepted zip into processed/, replacing an old file with the name."""
    os.replace(zip_path, paths.processed / zip_path.name)


def reject(zip_path: Path, paths: Paths, errors: list[str]) -> None:
    """Move a refused zip into rejected/ and write the reasons as a text file.

    The reasons go to <zip file name>.error.txt, one per line, UTF-8.
    """
    os.replace(zip_path, paths.rejected / zip_path.name)
    text = "\n".join(errors) + "\n"
    (paths.rejected / f"{zip_path.name}.error.txt").write_text(text, encoding="utf-8")


def write_status(paths: Paths, name: str, state: str, error: str, updated: str) -> None:
    """Atomically write status/<name>.json: tmp file first, then os.replace.

    UE only ever sees a complete status file.
    """
    data = {"name": name, "state": state, "error": error, "updated": updated}
    tmp = paths.status / f"{name}.json.tmp"
    final = paths.status / f"{name}.json"
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, final)
