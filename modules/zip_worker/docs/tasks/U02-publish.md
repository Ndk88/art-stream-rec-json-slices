# U02 — Unpacker publish: content validation, publish/replace, accept, reject, status

## Goal
Implement `zip_worker/unpacker/publish.py` exactly as specified in
`modules/zip_worker/docs/ARCHITECTURE.md` section 6. No printing, no time calls,
no `time.sleep`.

## Files
- create `modules/zip_worker/unpacker/publish.py`
- create `modules/zip_worker/tests/test_publish.py`
- update `modules/zip_worker/docs/progress.md`

Do NOT modify `pipeline.py`. Imports: `json`, `os`, `shutil`, `pathlib.Path`,
`from common.format import META_FILE`, `from common.validate import validate_meta, validate_part`,
`from zip_worker.unpacker.pipeline import Paths`.

## Test helper (put in test_publish.py exactly like this)
```python
def make_show(folder: Path, value: int = 1) -> None:
    """Valid show: 2 chips (stride 8), 5 frames at 10 fps, parts of 3 + 2 frames."""
    folder.mkdir(parents=True)
    parts = plan_parts(5, 3)
    meta = build_meta(ShowInfo("I", "t", "S", 1), make_layout(2, 0, 1, 0), 10, parts,
                      "3f2a1b4c-9d0e-4f61-8a2b-0c1d2e3f4a5b", "2026-11-30T14:32:10+03:00", "0.1.0")
    frames = [bytes([value] * 8)] * 5
    for p in parts:
        doc = encode_part(frames[p.first_f - 1:p.first_f - 1 + p.frames], 8)
        (folder / p.file).write_bytes(dumps_compact(doc))
    (folder / "meta.json").write_bytes(dumps_compact({"meta": meta, "debug": build_debug({}, "")}))
```
`setUp`: `tempfile.TemporaryDirectory()`, `paths = Paths(Path(tmp))`, `ensure_folders(paths)`,
`show = paths.work / "show_a"`, `make_show(show)`. `tearDown`: cleanup.

## Tests (modules/zip_worker/tests/test_publish.py) — all required
1. `validate_extracted(show) == []`.
2. Meta problems (subTest; restore the original meta.json bytes after each case):
   - meta.json deleted -> `["meta.json: missing"]`
   - content `b"{not json"` -> `["meta.json: not valid JSON"]`
   - content `b"\xff\xfe{}"` -> `["meta.json: not valid JSON"]`
   - original bytes with `b'"fr_v":"1"'` replaced by `b'"fr_v":"2"'` -> `["meta: fr_v must be '1'"]`
3. Delete `seq_slice_0001.json` -> `["parts: missing file 'seq_slice_0001.json'"]`.
4. Add `seq_slice_0002.json` (content `b"{}"`) -> `["parts: unexpected file 'seq_slice_0002.json'"]`.
5. Bad parts, in this order on the same folder:
   - `seq_slice_0000.json` = `b"["` -> `["seq_slice_0000.json: not valid JSON"]`
   - `seq_slice_0000.json` = `b'{"seq":[{"d":[1,1,1,1,1,1,1,1]},{}]}'` ->
     `["seq_slice_0000.json: has 2 frames, expected 3"]`
   - `seq_slice_0000.json` = `b'{"seq":[{"d":[1,1,1,1,1,1,1,1]},{},{}]}'` and
     `seq_slice_0001.json` = `b'{"seq":[{},{}]}'` -> `["seq_slice_0001.json: frame 1: first frame must be full"]`
6. Publish new: `publish(show, paths, "show_a", "20261130T143210")` ->
   `shows/show_a/meta.json` is a file, `show` no longer exists,
   `validate_extracted(shows/show_a) == []`.
7. Publish replace: `make_show(shows/show_a, value=9)` plus a file `extra.txt` in it; publish ->
   `shows/show_a` holds exactly `meta.json`, `seq_slice_0000.json`, `seq_slice_0001.json`;
   `seq_slice_0000.json` bytes contain `b"[1,1,1,1,1,1,1,1]"`; `work/` is empty;
   `shows/` holds only `show_a`.
8. Publish failure restores the old show: `make_show(shows/show_a, value=9)`;
   `publish(paths.work / "does_not_exist", paths, "show_a", "x")` raises OSError;
   `shows/show_a/seq_slice_0000.json` still contains `b"[9,9,9,9,9,9,9,9]"`;
   `work/` holds only `show_a` (the folder from setUp).
9. Accept: `incoming/show_a.zip` = `b"new"`, `processed/show_a.zip` = `b"old"`; `accept` ->
   incoming file gone, processed file == `b"new"`.
10. Reject: `incoming/show_a.zip` = `b"new"`, `rejected/show_a.zip` = `b"old"`;
    `reject(z, paths, ["zip: no part files", "second"])` -> incoming file gone,
    rejected file == `b"new"`, `rejected/show_a.zip.error.txt` (UTF-8) ==
    `"zip: no part files\nsecond\n"`.
11. Status: `write_status(paths, "show_a", "processing", "", "t1")`, then
    `write_status(paths, "show_a", STATE_PUBLISHED, "Ошибка", "t2")` -> `status/` holds only
    `show_a.json` (no .tmp); its JSON == `{"name": "show_a", "state": "published",
    "error": "Ошибка", "updated": "t2"}`.

## Acceptance
- `python -m unittest discover -s modules/zip_worker/tests -t modules -v` passes (U01 tests too), < 2 s.
- `modules/zip_worker/docs/progress.md`: U02 = done, one note line.
