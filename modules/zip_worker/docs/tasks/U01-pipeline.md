# U01 — Unpacker pipeline: folders, stability, archive check, extraction

## Goal
Implement `zip_worker/unpacker/pipeline.py` exactly as specified in
`modules/zip_worker/docs/ARCHITECTURE.md` section 5. No printing, no loops over time,
no `time.sleep`.

## Files
- create `modules/zip_worker/__init__.py` (empty)
- create `modules/zip_worker/unpacker/__init__.py` (empty)
- create `modules/zip_worker/unpacker/pipeline.py`
- create `modules/zip_worker/tests/__init__.py` (empty)
- create `modules/zip_worker/tests/test_pipeline.py`
- update `modules/zip_worker/docs/progress.md`

Do not touch `modules/zip_worker/working_zips_area/`.
Imports: `from common.format import META_FILE, ZIP_SUFFIX, sanitize_name`,
`from common.validate import validate_zip_listing`.

## Implementation hints
- Paths: 6 short `@property` methods returning `self.root / "<name>"`.
- `check_archive`: `size` check first (outside the `try`), then one `try:` around
  `with zipfile.ZipFile(zip_path) as zf:` holding steps 2-4, and `except ZIP_ERRORS:` for step 5.
- `_entry_is_readable` has its own `try/except ZIP_ERRORS` and returns a bool.

## Test helpers (put in test_pipeline.py)
```python
def make_zip(path: Path, files: dict[str, bytes], method: int = zipfile.ZIP_DEFLATED) -> Path:
    with zipfile.ZipFile(path, "w", compression=method) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path

GOOD = {"seq_slice_0000.json": b'{"seq":[]}', "seq_slice_0001.json": b'{"seq":[1]}', "meta.json": b"{}"}
```
Every test works inside its own `tempfile.TemporaryDirectory()` (create it in `setUp`,
clean it in `tearDown`).

## Tests (modules/zip_worker/tests/test_pipeline.py) — all required
1. `Paths(tmp / "area")`: `.incoming == tmp/"area"/"incoming"`, `.status == tmp/"area"/"status"`.
   `ensure_folders` called twice does not fail; the root then contains exactly the 6 FOLDER_NAMES.
2. Candidates: files `b.zip`, `a.zip`, `c.zip.part`, `d.txt`, `e.ZIP` and a FOLDER `dir.zip` ->
   `[p.name for p in list_candidates(tmp)] == ["a.zip", "b.zip"]`.
3. `show_name`: `Path("x/Random_Loop_3f2a1b4c.zip")` -> "Random_Loop_3f2a1b4c";
   `Path("Моё шоу (2).zip")` -> "2"; `Path(".zip")` -> "show".
4. Stability on file `a.zip` with content `b"12"`: first `is_stable` False, second True;
   rewrite with `b"123"` -> False, then True; `forget` -> next call False;
   delete the file -> False; a path that never existed -> False.
5. Good archives: `make_zip(GOOD)` with deflate and with `ZIP_STORED` -> `check_archive(..., Limits()) == []`.
6. Listing errors:
   - entries meta.json, `../evil.json`, seq_slice_0000.json -> `["zip: unexpected entry '../evil.json'"]`
   - GOOD with `Limits(max_files=2)` -> `["zip: 3 entries, limit is 2"]`
   - GOOD with `Limits(max_total_bytes=10)` -> `["zip: uncompressed size 23 exceeds limit 10"]`
7. File size: GOOD zip, `size = path.stat().st_size`, `Limits(max_zip_bytes=size - 1)` ->
   `[f"zip: file size {size} exceeds limit {size - 1}"]`.
8. Not a zip: file `a.zip` with content `b"this is not a zip"` -> `["zip: not a valid zip file"]`.
9. CRC: `make_zip({"meta.json": b"{}", "seq_slice_0000.json": b"A" * 100}, zipfile.ZIP_STORED)`;
   in the raw bytes find `b"A" * 100` and change its first byte to `ord("B")`; write back ->
   `["zip: corrupt entry 'seq_slice_0000.json'"]`.
10. Damaged deflate: `make_zip({"meta.json": b"{}", "seq_slice_0000.json": os.urandom(2000)})`;
    `start = raw.find(b"seq_slice_0000.json") + len("seq_slice_0000.json")`; XOR 0xFF every byte in
    `range(start + 10, start + 400)`; write back -> `["zip: corrupt entry 'seq_slice_0000.json'"]`
    (must not raise).
11. Extract GOOD into `tmp / "work" / "show"`: folder holds exactly the 3 names, each with the
    original bytes; `meta.json` mtime_ns >= `seq_slice_0001.json` mtime_ns; a second
    `extract_archive` into the same dest raises FileExistsError.

## Acceptance
- `python -m unittest discover -s modules/zip_worker/tests -t modules -v` passes, < 2 s.
- No `testzip`, no `extractall` in `pipeline.py`.
- `modules/zip_worker/docs/progress.md`: U01 = done, one note line.
