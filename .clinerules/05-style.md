# Code style

- Type hints on every function. Docstring on every public function and class.
- Use `@dataclass(frozen=True, slots=True)` for packet data, plain `@dataclass` for mutable state.
- Use `struct` for binary parsing/building. Byte order must match ARCHITECTURE.md tables.
- Constants in UPPER_CASE, defined once (in `artnet/protocol.py`), imported elsewhere.
- No global mutable state. Pass time in as `now: float` so logic is testable without sleeping.
- Only `sniffer.py` and `tools/send_test.py` may print. Library code returns values.
- Tests: `unittest` only, one test file per module, method names `test_<behavior>`.
- Prefer small pure functions over clever code. Readability beats brevity.
