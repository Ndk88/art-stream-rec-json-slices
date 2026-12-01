# R06 — Background worker

## Goal
Implement `recorder/core/worker.py` exactly as specified in
`modules/recorder/docs/ARCHITECTURE.md` section 9. Follow the pseudocode line by line.
This is the only threaded code of the recorder: keep it exactly as written, do not add locks,
events or extra threads.

## Files
- create `modules/recorder/core/worker.py`
- create `modules/recorder/tests/test_worker.py`
- update `modules/recorder/docs/progress.md`

Do NOT modify other files. Imports: `queue`, `socket`, `threading`, `time`, `uuid`,
`collections.abc.Callable`, `dataclasses.dataclass`, `datetime.datetime`;
`from common.protocol import ArtDmxPacket, ArtNetParseError, parse_packet`;
`from recorder.core.assembler import FrameAssembler, UniverseStatus`;
`from recorder.core.fields import RecordConfig`;
`from recorder.core.session import ARMED, RECORDING, RecordingSession`;
`from recorder.core.writer import PartWriter`.
If the file ends up over 250 lines, keep it readable and report the count (rule 6).

## Test helpers (put in test_worker.py exactly like this)
These tests use real UDP on 127.0.0.1 with port 0 (the OS picks a free port).
```python
def make_config(out: Path, duration_frames: int = 30, fps: int = 30, part: int = 15) -> RecordConfig:
    """2 universes (256 chips), ip 127.0.0.1, port 0 (the OS picks a free port)."""
    return RecordConfig(info=ShowInfo("Test Inst", "chip", "Worker Test", 1),
                        layout=make_layout(256, 0, 1, 0), fps=fps, duration_frames=duration_frames,
                        frames_per_part=part, skip_frames=0, wait_complete=True,
                        developer_notes="worker test", ip="127.0.0.1", port=0, output_dir=out)


class Sender:
    """Sends 2-universe frames at 60 fps in a thread; frame i has every byte = i % 256."""

    def __init__(self, address: tuple[str, int], seconds: float) -> None:
        self.address, self.seconds = address, seconds
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self) -> "Sender":
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join(2.0)

    def _run(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            start = time.monotonic()
            i = 0
            while not self._stop.is_set() and time.monotonic() - start < self.seconds:
                for port in (0, 1):
                    sock.sendto(build_artdmx(port, bytes([i % 256]) * 512, i % 255 + 1), self.address)
                i += 1
                time.sleep(max(0.0, start + i / 60 - time.monotonic()))


def wait_for(predicate: Callable[[], bool], timeout: float = 8.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return False
```
Test class: `setUp` makes a temp dir `self.out`, `self.messages = []`, `self.worker = None`;
`tearDown` calls `self.worker.stop()` if it is not None, then cleans the temp dir. Methods:
```python
    def start(self, **kwargs: int) -> Worker:
        self.worker = Worker(make_config(self.out, **kwargs))
        self.worker.start()
        return self.worker

    def collect(self) -> list[str]:
        self.messages += self.worker.take_messages()
        return self.messages

    def has(self, prefix: str) -> bool:
        return any(m.startswith(prefix) for m in self.collect())
```

## Tests (modules/recorder/tests/test_worker.py) — all required
1. Start/stop: `w = self.start()`; `w.address` ip "127.0.0.1", port != 0; `status().state == STATE_LISTENING`;
   `collect() == [f"listening on 127.0.0.1:{port}"]`; `take_messages() == []` afterwards;
   `w.stop()` -> `status().state == STATE_STOPPED`, last message "stopped"; set `self.worker = None`.
2. Port busy: second `Worker(dataclasses.replace(make_config(self.out), port=w.address[1])).start()`
   raises OSError.
3. Counting: send `b"garbage"`, an ArtPoll (`b"Art-Net\x00" + (0x2000).to_bytes(2, "little") + b"\x00\x0e"`)
   and `build_artdmx(0, bytes(512))` -> within 3 s `status().packets == 1` and `status().invalid == 1`;
   universes ports `[0, 1]`; universe 0 has `packets == 1`.
4. Duration recording: `self.start(duration_frames=30, fps=30, part=15)`, `start_record()`,
   `with Sender(w.address, 4.0):` wait for a message starting with "saved: ".
   Zip path (text after "saved: ") == `self.out / "Test_Inst_Worker_Test_v1.zip"`;
   messages include "record armed: waiting for Art-Net" and "saving"; meta seq_f "30", 2 parts,
   debug developer_notes "worker test"; decoded frames: 30 frames whose first bytes strictly increase;
   no folder starting with TEMP_PREFIX left in `self.out`; within 2 s state is STATE_LISTENING
   and `status().frames == 30`.
5. Manual stop: `self.start(duration_frames=0)`, `start_record()`, with Sender: wait until
   `status().frames >= 10`, `stop_record()`, wait for "saved: "; meta seq_f >= 10.
6. Already recording: `self.start(duration_frames=0)`, `start_record()` twice -> a message
   "already recording" within 2 s.
7. Stop without data: `start_record()`, wait for "record armed", `stop_record()` -> message
   "error: no frames recorded"; `self.out` is empty (temp folder removed, no zip).
8. Shutdown while recording: `self.start(duration_frames=0)`, `start_record()`, with Sender: wait until
   `status().frames >= 5`, `w.stop()`; set `self.worker = None`; `take_messages()` contains
   "recording aborted"; `self.out` is empty.

## Acceptance
- `python -m unittest discover -s modules/recorder/tests -t modules -v` passes (all recorder tests),
  < 10 s, no ResourceWarning, and passes 3 runs in a row (timing must not be flaky).
- No `print`, no tkinter in `worker.py`.
- `modules/recorder/docs/progress.md`: R06 = done, one note line.
