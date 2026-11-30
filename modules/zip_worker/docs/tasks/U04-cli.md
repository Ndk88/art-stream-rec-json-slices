# U04 — Unpacker command line entry point

## Goal
Implement `zip_worker/run_unpacker.py` exactly as specified in
`modules/zip_worker/docs/ARCHITECTURE.md` section 8. Follow the pseudocode of `main`.

## Files
- create `modules/zip_worker/run_unpacker.py`
- create `modules/zip_worker/tests/test_run_unpacker.py`
- update `modules/zip_worker/docs/progress.md`

Do NOT modify files in `unpacker/`. The `sys.path.insert(...)` line goes right after the
standard library imports and before `from zip_worker...` imports (add `# noqa: E402` to those).

NEVER run `run_unpacker.py` from the terminal without `--once`: it loops forever.
Tests call `main([...])` directly with `--once`.

## Tests (modules/zip_worker/tests/test_run_unpacker.py) — all required
Use `from zip_worker.tests.test_runner import make_show_zip`.
`setUp`: temp dir, `self.root = Path(tmp) / "area"`. Helper method:
```python
    def run_main(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--root", str(self.root), *args])
        return code, out.getvalue(), err.getvalue()
```
1. `parse_args(["--root", "x"])`: root "x", poll 1.0, once False, max_zip_mb 200, max_files 1000,
   max_total_mb 4096. `parse_args([])` raises SystemExit (wrap stderr in redirect_stderr).
2. Once: create `root/incoming/`, `make_show_zip(root/incoming/show_a.zip)`, create folder
   `root/work/leftover`. `run_main("--once")` -> code 0, stderr "", `shows/show_a/meta.json` is a file,
   `work/` is empty; stdout has exactly 3 lines: first contains `" started: root "`, second ends with
   `" show_a: published"`, third ends with `" stopped"`; `root/unpacker.log` lines == the stdout lines.
3. Limits: same zip, `run_main("--once", "--max-files", "2")` ->
   `rejected/show_a.zip.error.txt` == `"zip: 3 entries, limit is 2\n"`.
4. Second instance: create `root`; `lock = acquire_lock(root / LOCK_NAME)`;
   `run_main("--once")` inside try/finally that releases the lock -> code 1, stdout "",
   stderr contains "another unpacker is already running".

## Acceptance
- `python -m unittest discover -s modules/zip_worker/tests -t modules -v` passes (all zip_worker tests), < 3 s.
- `modules/zip_worker/docs/progress.md`: U04 = done, one note line.
- After the task, the user (not the agent) runs it by hand once with a root OUTSIDE the
  repository (the unpacker empties `work/` at start):
  `python modules/zip_worker/run_unpacker.py --root C:\AI\art-stream-test`
  and stops it with Ctrl+C.
