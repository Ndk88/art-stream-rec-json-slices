# U03 — Unpacker runner

## Goal
Implement `zip_worker/unpacker/runner.py` exactly as specified in
`modules/zip_worker/docs/ARCHITECTURE.md` section 7. Follow the pseudocode line by line.
No printing (use the injected `log`), no time calls (use the injected `now_text`), no sleep.

## Files
- create `modules/zip_worker/unpacker/runner.py`
- create `modules/zip_worker/tests/test_runner.py`
- update `modules/zip_worker/docs/progress.md`

Do NOT modify `pipeline.py` or `publish.py`. Imports: `re`, `shutil`, `sys`,
`collections.abc.Callable`, `pathlib.Path`, `typing.BinaryIO`; from `zip_worker.unpacker.pipeline`:
`Limits, Paths, StabilityTracker, check_archive, extract_archive, list_candidates, show_name`;
from `zip_worker.unpacker.publish`: `STATE_PROCESSING, STATE_PUBLISHED, STATE_REJECTED, accept,
publish, reject, validate_extracted, write_status`.
Import `msvcrt` / `fcntl` inside the functions, only for the matching platform.

## Test helper (put in test_runner.py exactly like this; U04 tests import it)
```python
def make_show_zip(path: Path, value: int = 1, fr_v: str = "1") -> Path:
    """Valid show zip: 2 chips (stride 8), 5 frames at 10 fps, parts of 3 + 2 frames."""
    parts = plan_parts(5, 3)
    meta = build_meta(ShowInfo("I", "t", "S", 1), make_layout(2, 0, 1, 0), 10, parts,
                      "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b", "2026-11-30T14:32:10+03:00", "0.1.0")
    meta["fr_v"] = fr_v
    frames = [bytes([value] * 8)] * 5
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in parts:
            zf.writestr(p.file, dumps_compact(encode_part(frames[p.first_f - 1:p.first_f - 1 + p.frames], 8)))
        zf.writestr("meta.json", dumps_compact({"meta": meta, "debug": build_debug({}, "")}))
    return path
```
`setUp`: temp dir, `paths = Paths(Path(tmp))`, `ensure_folders(paths)`, `self.lines = []`,
`self.runner = Runner(paths, Limits(), self.lines.append, lambda: "2026-11-30T14:32:10+03:00")`.
Helper method `status(name)` = parsed JSON of `status/<name>.json`.

## Tests (modules/zip_worker/tests/test_runner.py) — all required
1. Publish flow: `make_show_zip(incoming/show_a.zip)`; first `poll_once() == 0` (not stable yet),
   second `== 1`. Then: `shows/show_a/meta.json` is a file; `processed/show_a.zip` is a file;
   `incoming/` and `work/` are empty; `status("show_a") == {"name": "show_a", "state": "published",
   "error": "", "updated": "2026-11-30T14:32:10+03:00"}`;
   `self.lines == ["2026-11-30T14:32:10+03:00 show_a: published"]`.
2. `Runner(..., lambda: "t", assume_stable=True)`: first `poll_once() == 1`.
3. Replace: publish show_a with value 1 (two polls), then a new show_a.zip with value 7 (two polls) ->
   `shows/show_a/seq_slice_0000.json` contains `b"[7,7,7,7,7,7,7,7]"`; `work/` empty.
4. Bad archive: `incoming/bad.zip` = `b"not a zip"`; two polls (second returns 1) ->
   `rejected/bad.zip` exists; `rejected/bad.zip.error.txt` == `"zip: not a valid zip file\n"`;
   status state "rejected", error "zip: not a valid zip file";
   `self.lines == ["2026-11-30T14:32:10+03:00 bad: rejected: zip: not a valid zip file"]`.
5. Bad content: `make_show_zip(incoming/show_b.zip, fr_v="2")`, two polls ->
   error.txt == `"meta: fr_v must be '1'\n"`; `shows/show_b` does not exist; `work/` empty.
6. Growing file: `incoming/show_a.zip` = `b"PK"`; poll; overwrite with `make_show_zip`;
   next poll returns 0 (changed), the one after returns 1 and `shows/show_a` exists.
7. Publish retry then reject: inside
   `with mock.patch("zip_worker.unpacker.runner.publish", side_effect=OSError("locked")):`
   one poll, then `MAX_PUBLISH_ATTEMPTS` polls -> results `[0, 0, 0, 0, 1]`;
   exactly 4 log lines contain "publish retry"; error.txt == `"publish failed: locked\n"`; `work/` empty.
8. Publish retry then success: under the same patch 2 polls; after the patch one poll returns 1
   and `shows/show_a` exists.
9. Internal error: patch `zip_worker.unpacker.runner.validate_extracted` with
   `side_effect=KeyError("boom")`; two polls (second returns 1) ->
   error.txt == `"internal error: 'boom'\n"`; `work/` empty.
10. `clean_work`: `work/a/x.json` and `work/f.txt` exist -> after the call `work/` is empty.
11. Lock: `first = acquire_lock(root / "unpacker.lock")` is not None; a second `acquire_lock` on the
    same path is None; `release_lock(first)`; acquiring again works; release it.

## Acceptance
- `python -m unittest discover -s modules/zip_worker/tests -t modules -v` passes (U01, U02 too), < 3 s.
- No `print`, no `time` import in `runner.py`.
- `modules/zip_worker/docs/progress.md`: U03 = done, one note line.
