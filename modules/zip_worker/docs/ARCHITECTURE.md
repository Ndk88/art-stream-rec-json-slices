# zip_worker — Architecture

Read-only for the implementing agent. Changes are made by the user/reviewer only.
Sections marked **(outline)** get their exact API before the matching task is issued.

## 1. Goal

Console program on the UE server. It watches `incoming/` for JSON show zips (format version 2)
(`docs/JSON-SPEC.md`), checks and unpacks them, and publishes a show folder in `shows/`
only when everything is valid. UE reads `shows/` and trusts every folder there.
Standard library only, Python 3.13, Windows 11. Started manually or from a `.bat`.

## 2. Folders (contract with the outside world)

```
<root>/
  incoming/    other programs put <name>.zip here (copy as <name>.zip.part, then rename)
  work/        temporary extraction; must be on the same disk as shows/
  shows/       published shows: shows/<name>/meta.json + seq_slice_NNNN.json  (UE reads this)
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
   stored/deflate/bzip2/LZMA compression, every entry readable with a correct CRC.
3. EXTRACTED: into `work/<name>/`, part files first, `meta.json` last.
4. VALIDATED: `validate_meta`, part files match `meta.parts`, every part `validate_part`. (U02)
5. PUBLISHED: replace `shows/<name>/` completely, move zip to processed/. (U02)

## 4. File layout

```
modules/zip_worker/
  __init__.py              empty
  run_unpacker.py          U04  CLI entry point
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
    test_run_unpacker.py   U04
  working_zips_area/       demo root folder (not used by tests)
  docs/  ARCHITECTURE.md  progress.md  tasks/
```

Entry point is `run_unpacker.py`, NOT `unpacker.py`: that name would clash with the
`unpacker/` package. It puts `modules/` at the front of `sys.path`.

## 5. unpacker/pipeline.py (U01)

### 5.1 Constants

```python
READ_CHUNK: int = 1024 * 1024
ALLOWED_METHODS: tuple[int, ...] = (
    zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA,
)   # bzip2 and LZMA since recorder 0.1.1 (U05)
ZIP_ERRORS: tuple[type[Exception], ...] = (
    zipfile.BadZipFile, zlib.error, lzma.LZMAError, EOFError, OSError, ValueError,
    NotImplementedError,
)   # damaged bzip2 data raises OSError; damaged LZMA data raises lzma.LZMAError (U05)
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
    # sanitize_name(file name without the final ".zip", MAX_SHOW_NAME_LENGTH)  (100, not 40)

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
`seq_slice_NNNN.json`.

## 6. unpacker/publish.py (U02)

### 6.1 Constants

```python
STATE_PROCESSING: str = "processing"
STATE_PUBLISHED: str = "published"
STATE_REJECTED: str = "rejected"
```

### 6.2 API

```python
def validate_extracted(folder: Path) -> list[str]
def publish(work_folder: Path, paths: Paths, name: str, stamp: str) -> None
def accept(zip_path: Path, paths: Paths) -> None
def reject(zip_path: Path, paths: Paths, errors: list[str]) -> None
def write_status(paths: Paths, name: str, state: str, error: str, updated: str) -> None
```
Private helper `_load_json(path: Path) -> object | None`:
`json.loads(path.read_bytes().decode("utf-8"))`; returns None on
`OSError`, `UnicodeDecodeError` or `json.JSONDecodeError`.

### 6.3 validate_extracted(folder) -> list[str]

Stops at the first failing step and returns its errors:
1. `folder / "meta.json"` is not a file -> `["meta.json: missing"]`
2. `_load_json` returns None -> `["meta.json: not valid JSON"]`
3. `validate_meta(doc)` not empty -> return it
4. `expected` = file names from `meta["parts"]` in order; `on_disk` = sorted names of
   everything in the folder except `meta.json` (files and folders).
   First name of `expected` not in `on_disk` -> `["parts: missing file '<name>'"]`;
   then first name of `on_disk` not in `expected` -> `["parts: unexpected file '<name>'"]`.
5. For each part in meta order: `_load_json` None -> `["<file>: not valid JSON"]`;
   else `validate_part(doc, file, int(meta["seq_f_s"]), int(part["frames"]))`, not empty ->
   return it. Only one part is loaded at a time.
6. `[]`

### 6.4 publish(work_folder, paths, name, stamp)

Makes `work_folder` the show `paths.shows / name`, replacing an old one completely:
```
target = paths.shows / name
old = None
if target.exists():
    old = paths.work / f"_old_{name}_{stamp}"
    os.rename(target, old)
try:
    os.rename(work_folder, target)
except OSError:
    if old is not None: os.rename(old, target)     # put the old show back
    raise                                          # the runner retries later
if old is not None:
    shutil.rmtree(old, ignore_errors=True)         # leftovers are cleaned at next start
```
`stamp` is a text like `20261130T143210` given by the caller (no time calls here).

### 6.5 accept, reject, write_status

- `accept`: `os.replace(zip_path, paths.processed / zip_path.name)` (replaces an old file).
- `reject`: `os.replace(zip_path, paths.rejected / zip_path.name)`, then write
  `paths.rejected / f"{zip_path.name}.error.txt"` = `"\n".join(errors) + "\n"`, UTF-8.
- `write_status`: `data = {"name": name, "state": state, "error": error, "updated": updated}`;
  write `json.dumps(data, ensure_ascii=False)` (UTF-8) to `status/<name>.json.tmp`, then
  `os.replace` it to `status/<name>.json`. UE never sees a half-written status file.

## 7. unpacker/runner.py (U03)

### 7.1 Constants and helpers

```python
LOCK_NAME: str = "unpacker.lock"
LOG_NAME: str = "unpacker.log"
MAX_PUBLISH_ATTEMPTS: int = 5

def acquire_lock(path: Path) -> BinaryIO | None
def release_lock(handle: BinaryIO) -> None
def clean_work(paths: Paths) -> None
```
Lock = an OS lock on an open file, so it disappears automatically if the process dies
(a plain "file exists" check would block forever after a crash):
```
acquire_lock(path):
    handle = open(path, "a+b")
    try:
        if sys.platform == "win32":
            import msvcrt; handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl; fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close(); return None
    return handle

release_lock(handle):
    on win32: handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)  (ignore OSError)
    handle.close()
```
`clean_work`: delete every entry in `work/` (folders with `shutil.rmtree(..., ignore_errors=True)`,
files with `unlink(missing_ok=True)`).

### 7.2 Runner

```python
class Runner:
    def __init__(self, paths: Paths, limits: Limits, log: Callable[[str], None],
                 now_text: Callable[[], str], assume_stable: bool = False) -> None
    def poll_once(self) -> int
    def process(self, zip_path: Path) -> bool
```
`log` receives finished lines; `now_text()` returns the current time as text (ISO 8601).
Both are injected so the runner has no clock and no print of its own.
Private state: `_stability = StabilityTracker()`, `_failures: dict[str, int] = {}`
(publish attempts per show name).

Log lines (exact): `f"{now_text()} {name}: published"`,
`f"{now_text()} {name}: rejected: {errors[0]}"`,
`f"{now_text()} {name}: publish retry {attempts}: {exc}"`.

```
poll_once():
    finished = 0
    for zip_path in list_candidates(paths.incoming):
        if not assume_stable and not _stability.is_stable(zip_path): continue
        if process(zip_path): finished += 1
    return finished

process(zip_path) -> bool:                      # False = retry later
    name = show_name(zip_path); work = paths.work / name
    try:
        _status(name, STATE_PROCESSING, "")
        errors = check_archive(zip_path, limits)
        if not errors:
            if work.exists(): shutil.rmtree(work)
            extract_archive(zip_path, work)
            errors = validate_extracted(work)
        if errors: return _reject(zip_path, name, errors)
        try:
            publish(work, paths, name, re.sub(r"[^0-9A-Za-z]", "", now_text()))
        except OSError as exc:
            shutil.rmtree(work, ignore_errors=True)
            attempts = _failures.get(name, 0) + 1; _failures[name] = attempts
            if attempts < MAX_PUBLISH_ATTEMPTS:
                log(retry line); return False
            return _reject(zip_path, name, [f"publish failed: {exc}"])
        accept(zip_path, paths); _finish(zip_path, name)
        _status(name, STATE_PUBLISHED, ""); log(published line); return True
    except Exception as exc:                    # one bad archive must never stop the loop
        shutil.rmtree(work, ignore_errors=True)
        return _reject(zip_path, name, [f"internal error: {exc}"])

_reject(zip_path, name, errors) -> bool:
    shutil.rmtree(paths.work / name, ignore_errors=True)
    try: reject(zip_path, paths, errors)
    except OSError as exc: log(f"{now_text()} {name}: cannot move to rejected: {exc}")
    _finish(zip_path, name); _status(name, STATE_REJECTED, errors[0]); log(rejected line)
    return True

_finish(zip_path, name): _stability.forget(zip_path); _failures.pop(name, None)
_status(name, state, error): write_status(paths, name, state, error, now_text());
    on OSError only log f"{now_text()} {name}: cannot write status: {exc}"
```
Import `publish` and `validate_extracted` by name into runner.py (tests replace them with
`unittest.mock.patch("zip_worker.unpacker.runner.publish", ...)`).

## 8. run_unpacker.py (U04)

```python
MB: int = 1024 * 1024
def parse_args(argv: list[str] | None) -> argparse.Namespace
def now_text() -> str        # datetime.now().astimezone().replace(microsecond=0).isoformat()
def main(argv: list[str] | None = None) -> int
if __name__ == "__main__": sys.exit(main())
```
At the top, before the project imports:
`sys.path.insert(0, str(Path(__file__).resolve().parent.parent))`.

Arguments: `--root` (required), `--poll` (float, 1.0), `--once` (flag), `--max-zip-mb` (int, 200),
`--max-files` (int, 1000), `--max-total-mb` (int, 4096).

```
main(argv):
    args = parse_args(argv); paths = Paths(Path(args.root)); ensure_folders(paths)
    lock = acquire_lock(paths.root / LOCK_NAME)
    if lock is None:
        print(f"error: another unpacker is already running for {paths.root}", file=sys.stderr)
        return 1
    limits = Limits(args.max_zip_mb * MB, args.max_files, args.max_total_mb * MB)
    log_file = open(paths.root / LOG_NAME, "a", encoding="utf-8")
    log(line) = print(line, flush=True); log_file.write(line + "\n"); log_file.flush()
    try:
        clean_work(paths)
        runner = Runner(paths, limits, log, now_text, assume_stable=args.once)
        log(f"{now_text()} started: root {paths.root}")
        while True:
            runner.poll_once()
            if args.once: break
            time.sleep(args.poll)
    except KeyboardInterrupt: pass
    finally:
        log(f"{now_text()} stopped"); log_file.close(); release_lock(lock)
    return 0
```
`--once` sets `assume_stable=True`: one scan cannot see a file "unchanged twice", and
`--once` is meant for files that are already complete.

Example `.bat` line (Windows):
`python D:\art-stream-rec-json-slices\modules\zip_worker\run_unpacker.py --root D:\art-stream`
