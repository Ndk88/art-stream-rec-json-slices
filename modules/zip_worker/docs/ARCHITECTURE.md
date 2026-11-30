# zip_worker — Architecture

Read-only for the implementing agent. Changes are made by the user/reviewer only.
Sections marked **(outline)** get their exact API before the matching task is issued.

## 1. Goal

Console program on the UE server. It watches `incoming/` for JSON v1 zips
(`docs/JSON-V1-SPEC.md`), checks and unpacks them, and publishes a show folder in `shows/`
only when everything is valid. UE reads `shows/` and trusts every folder there.
Standard library only, Python 3.13, Windows 11. Started manually or from a `.bat`.

## 2. Folders (contract with the outside world)

```
<root>/
  incoming/    other programs put <name>.zip here (copy as <name>.zip.part, then rename)
  work/        temporary extraction; must be on the same disk as shows/
  shows/       published shows: shows/<name>/meta.json + seq_NNNN.json  (UE reads this)
  processed/   accepted zips
  rejected/    refused zips + <zip file name>.error.txt
  status/      <name>.json with the current state of each show
```

One writer per folder: only the unpacker writes into work/, shows/, processed/, rejected/,
status/. UE only reads shows/ and status/.

## 3. Lifecycle of one archive

```
NEW -> STABLE -> CHECKED -> EXTRACTED -> VALIDATED -> PUBLISHED
  any failure -> REJECTED (zip to rejected/ + reason)
```
1. STABLE: the file's size and mtime did not change between two polls.
2. CHECKED: zip size, entry listing (`validate_zip_listing`), no encryption, only
   stored/deflate compression, every entry readable with a correct CRC.
3. EXTRACTED: into `work/<name>/`, part files first, `meta.json` last.
4. VALIDATED: `validate_meta`, part files match `meta.parts`, every part `validate_part`. (U02)
5. PUBLISHED: replace `shows/<name>/` completely, move zip to processed/. (U02)

## 4. File layout

```
modules/zip_worker/
  __init__.py              empty
  run_unpacker.py          U03  CLI entry point
  unpacker/
    __init__.py            empty
    pipeline.py            U01  folders, stability, archive check, extraction
    publish.py             U02  content validation, publish/replace, reject, status files
    runner.py              U03  poll loop, lock file, log
  tests/
    __init__.py            empty
    test_pipeline.py       U01
    test_publish.py        U02
    test_runner.py         U03
  working_zips_area/       demo root folder (not used by tests)
  docs/  ARCHITECTURE.md  progress.md  tasks/
```

Entry point is `run_unpacker.py`, NOT `unpacker.py`: that name would clash with the
`unpacker/` package. It puts `modules/` at the front of `sys.path`.

## 5. unpacker/pipeline.py (U01)

### 5.1 Constants

```python
READ_CHUNK: int = 1024 * 1024
ALLOWED_METHODS: tuple[int, ...] = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
ZIP_ERRORS: tuple[type[Exception], ...] = (
    zipfile.BadZipFile, zlib.error, EOFError, OSError, ValueError, NotImplementedError,
)
FOLDER_NAMES: tuple[str, ...] = ("incoming", "work", "shows", "processed", "rejected", "status")
```
`ZIP_ERRORS` is the full list of exceptions that a damaged zip can raise in `zipfile`.
A damaged archive must give an error message, never crash the unpacker.

### 5.2 API

```python
@dataclass(frozen=True, slots=True)
class Paths:
    root: Path
    # @property for each folder: incoming, work, shows, processed, rejected, status
    #   -> root / "<name>"

@dataclass(frozen=True, slots=True)
class Limits:
    max_zip_bytes: int = 200 * 1024 * 1024          # size of the .zip file itself
    max_files: int = 1000                           # entries in the zip
    max_total_bytes: int = 4 * 1024 * 1024 * 1024   # sum of uncompressed sizes

def ensure_folders(paths: Paths) -> None
    # mkdir(parents=True, exist_ok=True) for every name in FOLDER_NAMES under paths.root

def list_candidates(incoming: Path) -> list[Path]
    # regular files (not folders) whose name ends with ".zip" (case-sensitive), sorted by name.
    # "x.zip.part", "x.ZIP", "x.txt" are not candidates.

def show_name(zip_path: Path) -> str
    # sanitize_name(file name without the final ".zip")

class StabilityTracker:
    def is_stable(self, path: Path) -> bool
        # stat the file; key = (st_size, st_mtime_ns).
        # True only if the key equals the key stored by the previous call for the same path.
        # Always stores the new key. If stat fails (file gone): forget the path, return False.
    def forget(self, path: Path) -> None

def check_archive(zip_path: Path, limits: Limits) -> list[str]
def extract_archive(zip_path: Path, dest: Path) -> None
```

### 5.3 check_archive(zip_path, limits) -> list[str]

Returns the FIRST problem found as a one-item list, or `[]` if the archive is safe.
Exception: step 2 returns the whole list from `validate_zip_listing`.
1. `zip_path.stat().st_size > limits.max_zip_bytes` ->
   `zip: file size <size> exceeds limit <max_zip_bytes>`
2. Open with `zipfile.ZipFile`; `entries = [(i.filename, i.file_size) for i in infolist()]`;
   `validate_zip_listing(entries, limits.max_files, limits.max_total_bytes)`; if not empty,
   return it.
3. For each entry in order:
   - `flag_bits & 0x1` -> `zip: encrypted entry '<name>'`
   - `compress_type not in ALLOWED_METHODS` -> `zip: unsupported compression in '<name>'`
4. For each entry in order, read it completely (private helper
   `_entry_is_readable(zf, name) -> bool`: `with zf.open(name) as f: while f.read(READ_CHUNK): pass`,
   any exception in ZIP_ERRORS -> False). Not readable -> `zip: corrupt entry '<name>'`.
   (CRC mismatches are raised by zipfile as BadZipFile while reading.)
5. Any exception in ZIP_ERRORS around steps 2-4 (e.g. opening a non-zip file) ->
   `zip: not a valid zip file`.

Do not use `ZipFile.testzip()`: on damaged deflate data it raises `zlib.error`
instead of returning the bad name.

### 5.4 extract_archive(zip_path, dest) -> None

Call only after `check_archive` returned `[]`.
`dest.mkdir(parents=True, exist_ok=False)` (an existing dest raises FileExistsError).
Write every entry with `(dest / name).write_bytes(zf.read(name))`: all names except
`meta.json` sorted by name first, `meta.json` last. Never use `extractall`.
Entry names are safe here because `validate_zip_listing` allows only `meta.json` and
`seq_NNNN.json`.

## 6. unpacker/publish.py (U02, outline)

- `validate_extracted(folder) -> list[str]`: read and `json.loads` meta.json
  (`validate_meta`), the set of `seq_*.json` files must equal the files in `meta.parts`,
  each part: `json.loads` + `validate_part(doc, file, stride, frames)`. One part in memory at a time.
- `publish(work_folder, paths, name)`: if `shows/<name>` exists, rename it to
  `work/_old_<name>_<timestamp>`; rename `work_folder` to `shows/<name>`; delete the old folder
  (retry later if Windows refuses because UE has a file open).
- `reject(zip_path, paths, errors)`: move zip to rejected/ (replace an existing file with the
  same name), write `<zip name>.error.txt` (one error per line), delete `work/<name>` if present.
- `write_status(paths, name, state, error, now_text)`: `status/<name>.json` =
  `{"name", "state", "error", "updated"}`, written via a temp file + `os.replace`.

## 7. unpacker/runner.py and run_unpacker.py (U03, outline)

- At start: `ensure_folders`, delete leftovers in work/, take a lock file
  `<root>/unpacker.lock` (second instance exits with a message).
- Loop every `--poll` seconds (default 1.0): candidates -> stability -> process one archive
  end to end -> next. Any unexpected exception while processing one archive -> reject it with
  `internal error: <text>`; the loop never dies on one bad file.
- Log: one line per state change to stdout and `<root>/unpacker.log`.
- CLI: `--root` (required), `--poll`, `--once` (process what is there, then exit),
  `--max-zip-mb`, `--max-files`, `--max-total-mb`.
