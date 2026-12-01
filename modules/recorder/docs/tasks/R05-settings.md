# R05 — settings.json

## Goal
Implement `recorder/core/settings.py` exactly as specified in
`modules/recorder/docs/ARCHITECTURE.md` section 8. `load_settings` never raises.

## Files
- create `modules/recorder/core/settings.py`
- create `modules/recorder/tests/test_settings.py`
- update `modules/recorder/docs/progress.md`

Imports: `json`, `os`, `collections.abc.Mapping`, `pathlib.Path`,
`from recorder.core.fields import DEFAULTS`.

## Tests (modules/recorder/tests/test_settings.py) — all required
`setUp`: temp dir, `self.path = Path(tmp) / SETTINGS_FILE`.
1. Missing file: `load_settings(path) == DEFAULTS` and `is not DEFAULTS` (a copy).
2. Broken files (subTest), each -> `== DEFAULTS`: bytes `b"{not json"`, `b"\xff\xfe\x00"`,
   `b"[1, 2]"`, `b'"text"'`, `b""`.
3. File `{"chips": "300", "fps": 30, "unknown": "x", "ip": null}` -> chips "300",
   fps == DEFAULTS["fps"] (int ignored), ip == DEFAULTS["ip"] (null ignored), no "unknown" key,
   `set(values) == set(DEFAULTS)`.
4. Round trip: DEFAULTS + chips "1536" + output_dir "C:\\Users\\Андрей\\shows" + extra key "extra" ->
   save; the folder holds only `settings.json` (no .tmp); load gives chips "1536" and the same
   output_dir; `list(json.loads(file))` == `list(DEFAULTS)` (same keys, same order, no "extra");
   the file text contains "Андрей" (not \u escapes).
5. `save_settings(path, {"chips": "5"})` -> file chips "5", fps == DEFAULTS["fps"].
6. Save chips "5", then chips "6" -> load gives "6".

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests), < 5 s.
- `modules/recorder/docs/progress.md`: R05 = done, one note line.
