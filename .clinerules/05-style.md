# Code style

- Type hints on every function. Docstring on every public function and class.
- `@dataclass(frozen=True, slots=True)` for value objects, plain `@dataclass` for mutable state.
- Constants in UPPER_CASE, defined once (format constants in `common/format.py`,
  Art-Net constants in `common/protocol.py`), imported elsewhere.
- No global mutable state. Pass time in as `now: float` so logic is testable without sleeping.
- Library code never prints and never touches tkinter. Only entry points
  (`run_recorder.py`, `run_unpacker.py`) print; only `modules/recorder/ui/` imports tkinter.
- Tests: `unittest` only, one test file per source file, method names `test_<behavior>`.
- Prefer small pure functions over clever code. Readability beats brevity.
