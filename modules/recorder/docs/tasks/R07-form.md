# R07 — Input form

## Goal
Implement `recorder/ui/form.py` exactly as specified in
`modules/recorder/docs/ARCHITECTURE.md` section 10.1 (read the whole section 10 intro too).
All rules come from `core/fields.py`: the form only shows fields, filters typing and shows errors.

## Files
- create `modules/recorder/ui/__init__.py` (empty)
- create `modules/recorder/ui/form.py`
- create `modules/recorder/tests/test_form.py`
- update `modules/recorder/docs/progress.md`

Imports: `tkinter as tk`, `collections.abc` (`Callable`, `Mapping`), `from tkinter import filedialog, ttk`,
from `recorder.core.fields`: `DEFAULTS, allow_digits_input, allow_ip_input, allow_text_input,
summary_line, universe_hint, validate_form`.

The tests open a hidden real window (`tk.Tk()` + `withdraw()`); this is allowed. Do NOT start
`run_recorder.py`. Do not try to look at the window: you cannot see it, the user checks it by hand.

## Test helpers (put in test_form.py exactly like this)
```python
def good() -> dict[str, str]:
    values = dict(DEFAULTS)
    values["output_dir"] = "C:\\Users\\Андрей\\shows"
    return values
```
```python
    def setUp(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        self.calls = 0
        self.form = FormPanel(self.root, good(), self.count)
        self.form.pack()

    def tearDown(self) -> None:
        self.root.destroy()
        del self.root
        gc.collect()  # free Tk variables in the main thread (worker threads must never do it)

    def count(self) -> None:
        self.calls += 1
```

## Tests (modules/recorder/tests/test_form.py) — all required
1. Round trip: `get_values() == good()`. Set good() + chips "1536", fps "44", wait_complete "0",
   skip_enabled "1", developer_notes "hello" -> `get_values()` equals it and `fps_choice` is "custom".
   Then the same with fps "30" -> `fps_choice` "30" and `get_values()["fps"] == "30"`.
2. `set_values({"chips": "7"})` -> chips "7", port == DEFAULTS["port"], `list(values) == list(DEFAULTS)`.
3. Typing filters (subTest; set the entry state "normal" first, then `entry.insert("end", typed)`,
   check `entry.get()`):
   | key | typed | result |
   |---|---|---|
   | sequence_name | "Радуга" | "Sequence" |
   | sequence_name | "_2" | "Sequence_2" |
   | chips | "x" | "104" |
   | chips | "5" | "1045" |
   | port | "-" | "6454" |
   | ip | "a" | "0.0.0.0" |
   | fps_custom | "." | "" |
   | fps_custom | "4" | "4" |
   (the cases run one after another on the same form, so "1045" follows "104")
4. Output folder accepts Cyrillic: clear `entries["output_dir"]`, insert "D:\\Шоу" ->
   `get_values()["output_dir"] == "D:\\Шоу"`.
5. Errors and summary: `refresh() == {}`; `summary_var` ==
   "128 chips/universe | 1 universes | stride 416 | 600 frames | 1 parts"; `hint_var` "0.0.0".
   Set `vars["sequence_name"]` "" and `vars["start_universe"]` "291" -> sequence_name error label
   text "required", `hint_var` "1.2.3". Set `fps_choice` "custom" -> fps error label "numbers only",
   `summary_var` "check the highlighted fields". Set `vars["fps_custom"]` "44" -> fps error label "".
   Set sequence_name "Back" -> its error label "".
6. on_change: setting `vars["chips"]` increases `self.calls`; `set_values(good())` increases it by exactly 1.
7. Lock: `set_locked(True)` -> `locked` True and entries sequence_name, chips, ip, output_dir,
   fps_custom have state "disabled" (`str(entry.cget("state"))`). `set_locked(False)` -> chips "normal",
   fps_custom "disabled" (fps is 60); then `fps_choice` "custom" -> fps_custom "normal".

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  < 10 s, 3 runs in a row.
- `modules/recorder/docs/progress.md`: R07 = done, one note line.
