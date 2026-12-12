"""Background worker: UDP receive, recording session, writer, status (R06).

The worker thread is the ONLY place that touches the socket, assembler,
session and writer after start(). The UI thread only calls the public
methods. No printing, no tkinter.
"""

import queue
import socket
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from common.protocol import ArtDmxPacket, ArtNetParseError, parse_packet
from recorder.core.assembler import FrameAssembler, UniverseStatus
from recorder.core.fields import RecordConfig
from recorder.core.session import ARMED, RECORDING, RecordingSession, idle_text
from recorder.core.writer import PartWriter, compression_line

# --- constants -------------------------------------------------------------

RECORDER_VERSION: str = "0.1.4"
RECV_BUFSIZE: int = 2048
SOCKET_TIMEOUT: float = 0.005
RCVBUF_BYTES: int = 8 * 1024 * 1024
STATUS_INTERVAL: float = 0.1
TEMP_PREFIX: str = "_recording_"
STATE_LISTENING: str = "listening"
STATE_ARMED: str = "armed"
STATE_RECORDING: str = "recording"
STATE_SAVING: str = "saving"
STATE_STOPPED: str = "stopped"
WRITE_PROBE: str = ".write_test"


@dataclass(frozen=True, slots=True)
class WorkerStatus:
    """Read-only status snapshot for the UI."""

    state: str
    frames: int  # session.frames_out, 0 without a session
    target_frames: int  # config.duration_frames
    fps: int
    counters: dict[str, int]  # session.debug_counters(), {} without a session
    universes: tuple[UniverseStatus, ...]
    packets: int  # valid ArtDmx/ArtNzs packets received
    invalid: int  # datagrams that raised ArtNetParseError
    ignored: tuple[int, ...] = ()  # port-addresses outside the layout
    seq_mode: str = ""  # assembler.sequence_mode(); "" = unknown


def now_text() -> str:
    """Local ISO 8601 timestamp with second precision and offset."""
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def open_socket(ip: str, port: int) -> socket.socket:
    """Create and bind the UDP socket; OSError goes to the caller.

    The receive buffer is raised to RCVBUF_BYTES (best effort, the OS may
    ignore it). On bind failure the socket is closed and the OSError
    re-raised.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, RCVBUF_BYTES)
    except OSError:
        pass
    try:
        sock.bind((ip, port))
    except OSError:
        sock.close()
        raise
    return sock


def prepare_output_dir(path: Path) -> None:
    """Create the folder if it is missing and prove it is writable.

    OSError if the path is a file, the folder cannot be created or the
    probe file cannot be written.
    """
    path.mkdir(parents=True, exist_ok=True)
    probe = path / WRITE_PROBE
    probe.write_bytes(b"")
    probe.unlink()


class Worker:
    """Receives Art-Net in a background thread and records it as a v1 zip.

    Messages pushed to take_messages() (exact): "listening on {ip}:{port}",
    "record armed: waiting for Art-Net",
    "record armed: waiting for Art-Net (starts on the first DMX change)",
    "recording started", "already recording", "saving", "saved: {zip_path}",
    "error: {exc}", "recording aborted", "stopped".
    """

    def __init__(
        self, config: RecordConfig, clock: Callable[[], float] = time.monotonic
    ) -> None:
        """Create a stopped worker; the socket opens in start()."""
        self.config: RecordConfig = config
        self.assembler: FrameAssembler = FrameAssembler(config.layout)
        self._clock = clock
        self._commands: queue.Queue[str] = queue.Queue()
        self._lock = threading.Lock()
        self._messages: list[str] = []
        self._status = WorkerStatus(
            state=STATE_STOPPED,
            frames=0,
            target_frames=config.duration_frames,
            fps=config.fps,
            counters={},
            universes=(),
            packets=0,
            invalid=0,
        )
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._session: RecordingSession | None = None
        self._writer: PartWriter | None = None
        self._seq_id: str = ""
        self._recorded_at: str = ""
        self._packets: int = 0
        self._invalid: int = 0

    @property
    def address(self) -> tuple[str, int]:
        """(ip, port) the worker socket is bound to."""
        return self._sock.getsockname()  # type: ignore[union-attr]

    def start(self) -> None:
        """Open the UDP socket and start the worker thread.

        OSError goes to the caller when the port cannot be bound.
        """
        self._sock = open_socket(self.config.ip, self.config.port)
        ip, port = self.address
        self._say(f"listening on {ip}:{port}")
        self._publish_status()
        self._thread = threading.Thread(target=self._run, name="artnet-worker", daemon=True)
        self._thread.start()

    def start_record(self) -> None:
        """Ask the worker to start a recording (command queue)."""
        self._commands.put("start")

    def stop_record(self) -> None:
        """Ask the worker to stop the current recording (command queue)."""
        self._commands.put("stop")

    def stop(self, timeout: float = 5.0) -> None:
        """Ask the worker to shut down and join the thread."""
        self._commands.put("shutdown")
        if self._thread is not None:
            self._thread.join(timeout)

    def is_alive(self) -> bool:
        """True while the worker thread is running."""
        return self._thread is not None and self._thread.is_alive()

    def status(self) -> WorkerStatus:
        """Latest status snapshot."""
        with self._lock:
            return self._status

    def take_messages(self) -> list[str]:
        """All messages since the last call, then start a new list."""
        with self._lock:
            messages, self._messages = self._messages, []
            return messages

    # --- worker thread -----------------------------------------------------

    def _say(self, text: str) -> None:
        """Append one message for the UI."""
        with self._lock:
            self._messages.append(text)

    def _run(self) -> None:
        """Worker loop: commands, receive, record, status; cleanup at the end."""
        sock = self._sock
        if sock is None:
            return
        sock.settimeout(SOCKET_TIMEOUT)
        next_status = 0.0
        try:
            while self._handle_commands():
                self._receive()
                self._record_step()
                now = self._clock()
                if now >= next_status:
                    self._publish_status()
                    next_status = now + STATUS_INTERVAL
        finally:
            if self._writer is not None:
                self._writer.abort()
                self._writer = None
                self._say("recording aborted")
            sock.close()
            self._say("stopped")
            self._publish_status(STATE_STOPPED)

    def _handle_commands(self) -> bool:
        """Process queued commands; False means shutdown."""
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                return True
            if command == "shutdown":
                return False
            if command == "start":
                self._begin_record()
            elif command == "stop":
                if self._session is not None:
                    self._session.stop()

    def _begin_record(self) -> None:
        """Create the writer and a fresh session for a new recording."""
        if self._writer is not None:
            self._say("already recording")
            return
        self._seq_id = str(uuid.uuid4())
        self._recorded_at = now_text()
        try:
            self._writer = PartWriter(
                self.config.output_dir / f"{TEMP_PREFIX}{self._seq_id[:8]}",
                self.config.layout.stride,
                self.config.frames_per_part,
            )
        except OSError as exc:
            self._say(f"error: {exc}")
            return
        self._session = RecordingSession(
            self.assembler,
            self.config.fps,
            self.config.wait_complete,
            self.config.skip_frames,
            self.config.duration_frames,
            self.config.start_on_change,
        )
        if self.config.start_on_change:
            self._say("record armed: waiting for Art-Net (starts on the first DMX change)")
            self._say(idle_text(self._session.idle))
        else:
            self._say("record armed: waiting for Art-Net")

    def _receive(self) -> None:
        """Receive one datagram (5 ms timeout) and feed the assembler."""
        sock = self._sock
        if sock is None:
            return
        try:
            raw, addr = sock.recvfrom(RECV_BUFSIZE)
        except (TimeoutError, ConnectionResetError):
            return
        now = self._clock()
        try:
            packet = parse_packet(raw)
        except ArtNetParseError:
            self._invalid += 1
            return
        if not isinstance(packet, ArtDmxPacket):
            return
        self._packets += 1
        if self.assembler.on_packet(packet, now, addr[0]):
            frame = self.assembler.latest_complete()
            if (
                frame is not None
                and self._session is not None
                and self._writer is not None
                and self._session.state in (ARMED, RECORDING)
            ):
                self._session.on_source_frame(frame, now)

    def _record_step(self) -> None:
        """Tick the session, write frames, save when the recording is over."""
        if self._session is None or self._writer is None:
            return
        if self._session.state in (ARMED, RECORDING):
            armed = self._session.state == ARMED
            try:
                for frame in self._session.tick(self._clock()):
                    self._writer.add_frame(frame)
                if armed and self._session.state != ARMED:
                    self._say("recording started")
            except OSError as exc:  # disk full, folder or network share gone
                self._writer.abort()
                self._writer = None
                self._session.stop()
                self._say(f"error: recording lost: {exc}")
                return
        if self._session.state not in (ARMED, RECORDING):
            self._save(self._session, self._writer)

    def _save(self, session: RecordingSession, writer: PartWriter) -> None:
        """Finish and zip the recording; on error keep the temp folder."""
        self._publish_status(STATE_SAVING)
        self._say("saving")
        try:
            started = time.perf_counter()
            path = writer.finish(
                self.config.output_dir,
                self.config.info,
                self.config.layout,
                self.config.fps,
                session.debug_counters(),
                self.config.developer_notes,
                self._seq_id,
                self._recorded_at,
                RECORDER_VERSION,
                compression=self.config.compression,
                seq_mode=self.assembler.sequence_mode(),
            )
            seconds = time.perf_counter() - started
            self._say(f"saved: {path}")
            self._say(
                compression_line(
                    self.config.compression,
                    writer.raw_bytes,
                    path.stat().st_size,
                    seconds,
                )
            )
        except (ValueError, OSError) as exc:
            if writer.frames_total == 0:
                writer.abort()  # nothing recorded: drop the temp folder
            self._say(f"error: {exc}")
        self._writer = None  # the session stays for the last status

    def _state(self) -> str:
        """Current worker state derived from writer and session."""
        if self._writer is None or self._session is None:
            return STATE_LISTENING
        if self._session.state == ARMED:
            return STATE_ARMED
        if self._session.state == RECORDING:
            return STATE_RECORDING
        return STATE_SAVING

    def _publish_status(self, state: str | None = None) -> None:
        """Build a status snapshot and store it under the lock."""
        session = self._session
        status = WorkerStatus(
            state=state if state is not None else self._state(),
            frames=session.frames_out if session is not None else 0,
            target_frames=self.config.duration_frames,
            fps=self.config.fps,
            counters=session.debug_counters() if session is not None else {},
            universes=tuple(self.assembler.universe_status(self._clock())),
            packets=self._packets,
            invalid=self._invalid,
            ignored=self.assembler.ignored_ports(),
            seq_mode=self.assembler.sequence_mode(),
        )
        with self._lock:
            self._status = status
