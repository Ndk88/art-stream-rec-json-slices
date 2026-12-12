"""Tests for core/worker.py (R06): real UDP on 127.0.0.1 with port 0."""

import dataclasses
import json
import socket
import tempfile
import threading
import time
import unittest
import zipfile
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from common.format import ShowInfo, decode_part, make_layout
from common.protocol import build_artdmx
from recorder.core.fields import RecordConfig
from recorder.core.worker import (
    RECORDER_VERSION,
    STATE_LISTENING,
    STATE_STOPPED,
    TEMP_PREFIX,
    WRITE_PROBE,
    Worker,
    prepare_output_dir,
)
from recorder.core.writer import PartWriter

ZIP_NAME: str = "Test_Inst_Worker_Test_v1.zip"


def make_config(out: Path, duration_frames: int = 30, fps: int = 30, part: int = 15) -> RecordConfig:
    """2 universes (256 chips), ip 127.0.0.1, port 0 (OS picks a free port)."""
    return RecordConfig(
        info=ShowInfo("Test Inst", "chip", "Worker Test", 1),
        layout=make_layout(256, 0, 1, 0),
        fps=fps,
        duration_frames=duration_frames,
        frames_per_part=part,
        skip_frames=0,
        wait_complete=True,
        developer_notes="worker test",
        ip="127.0.0.1",
        port=0,
        output_dir=out,
    )


class Sender:
    """Sends a 60 fps Art-Net stream to addr for `seconds` in a thread."""

    def __init__(self, addr: tuple[str, int], seconds: float, fps: int = 60,
                 shared_seq: bool = False) -> None:
        self.addr: tuple[str, int] = addr
        self.seconds: float = seconds
        self.fps: int = fps
        self.shared_seq: bool = shared_seq
        self.thread: threading.Thread | None = None
        self._stop: bool = False

    def __enter__(self) -> "Sender":
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()
        if self.thread is not None:
            self.thread.join()

    def stop(self) -> None:
        """Stop sending as soon as possible (idempotent)."""
        self._stop = True

    def _run(self) -> None:
        end = time.monotonic() + self.seconds
        i = 0
        n = 0
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            while not self._stop and time.monotonic() < end:
                for port in (0, 1):
                    seq = n % 255 + 1 if self.shared_seq else 0
                    sock.sendto(build_artdmx(port, bytes([i % 256]) * 512, seq), self.addr)
                    n += 1
                i += 1
                time.sleep(1.0 / self.fps)


def wait_for(predicate: Callable[[], bool], timeout: float = 8.0) -> bool:
    """Poll every 20 ms until predicate() is True or the timeout expires."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class WorkerTests(unittest.TestCase):
    """End-to-end worker tests with real UDP traffic on 127.0.0.1."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.out: Path = Path(self._tmp.name)
        self.messages: list[str] = []
        self.worker: Worker | None = None

    def tearDown(self) -> None:
        if self.worker is not None:
            self.worker.stop()
        self._tmp.cleanup()

    def start(self, **kwargs: int) -> Worker:
        self.worker = Worker(make_config(self.out, **kwargs))
        self.worker.start()
        return self.worker

    def collect(self) -> list[str]:
        self.messages += self.worker.take_messages()
        return self.messages

    def has(self, prefix: str) -> bool:
        return any(m.startswith(prefix) for m in self.collect())

    def read_meta(self) -> dict[str, object]:
        """meta.json of the recording zip in self.out."""
        with zipfile.ZipFile(self.out / ZIP_NAME) as zf:
            return json.loads(zf.read("meta.json"))

    def read_frames(self) -> list[bytes]:
        """All frames decoded from the parts of the recording zip."""
        frames: list[bytes] = []
        with zipfile.ZipFile(self.out / ZIP_NAME) as zf:
            meta = json.loads(zf.read("meta.json"))["meta"]
            for part in meta["parts"]:
                frames.extend(decode_part(json.loads(zf.read(part["file"]))))
        return frames

    def test_start_and_stop(self) -> None:
        w = self.start()
        self.assertEqual(w.address[0], "127.0.0.1")
        port = w.address[1]
        self.assertNotEqual(port, 0)
        self.assertEqual(w.status().state, STATE_LISTENING)
        self.assertEqual(self.collect(), [f"listening on 127.0.0.1:{port}"])
        self.assertEqual(w.take_messages(), [])
        w.stop()
        self.assertEqual(w.status().state, STATE_STOPPED)
        self.assertEqual(self.collect()[-1], "stopped")
        self.worker = None

    def test_port_busy(self) -> None:
        w = self.start()
        self.addCleanup(w.stop)
        config = dataclasses.replace(make_config(self.out), port=w.address[1])
        with self.assertRaises(OSError):
            Worker(config).start()

    def test_packet_counting(self) -> None:
        w = self.start()
        self.addCleanup(w.stop)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.sendto(b"garbage", w.address)
            sock.sendto(
                b"Art-Net\x00" + (0x2000).to_bytes(2, "little") + b"\x00\x0e", w.address
            )
            sock.sendto(build_artdmx(0, bytes(512)), w.address)
            sock.sendto(build_artdmx(7, bytes(512)), w.address)
        self.assertTrue(
            wait_for(lambda: w.status().packets == 2 and w.status().invalid == 1, timeout=3.0)
        )
        self.assertEqual(w.status().packets, 2)
        self.assertEqual(w.status().invalid, 1)
        self.assertEqual(w.status().ignored, (7,))
        self.assertEqual([u.port_address for u in w.status().universes], [0, 1])
        self.assertEqual(w.status().universes[0].packets, 1)

    def test_duration_recording(self) -> None:
        w = self.start(duration_frames=30, fps=30, part=15)
        w.start_record()
        sender = Sender(w.address, 4.0)
        with sender:
            self.assertTrue(wait_for(lambda: self.has("record armed: waiting for Art-Net")))
            self.assertTrue(wait_for(lambda: self.has("saving")))
            self.assertTrue(wait_for(lambda: self.has("saved: ")))
            self.assertTrue(wait_for(lambda: self.has("compression: LZMA, ")))
            sender.stop()
        saved = next(m for m in self.messages if m.startswith("saved: "))
        self.assertEqual(saved[len("saved: "):], str(self.out / ZIP_NAME))
        self.assertTrue(
            self.has("record armed: waiting for Art-Net (starts on the first DMX change)")
        )
        self.assertLess(self.messages.index("recording started"), self.messages.index(saved))
        armed = self.messages.index(
            "record armed: waiting for Art-Net (starts on the first DMX change)"
        )
        self.assertTrue(
            self.messages[armed + 1].startswith(("idle frame: black", "warning: idle frame"))
        )
        index = self.messages.index(saved)
        compression_msg = self.messages[index + 1]
        self.assertTrue(compression_msg.startswith("compression: LZMA, "))
        self.assertTrue(compression_msg.endswith(" s"))
        meta = self.read_meta()["meta"]
        self.assertEqual(meta["seq_f"], "30")
        self.assertEqual(len(meta["parts"]), 2)
        self.assertEqual(self.read_meta()["debug"]["developer_notes"], "worker test")
        self.assertEqual(self.read_meta()["debug"]["seq_mode"], "off")
        frames = self.read_frames()
        self.assertEqual(len(frames), 30)
        for prev, cur in zip(frames, frames[1:]):
            self.assertLess(prev[0], cur[0])
        self.assertFalse(any(p.name.startswith(TEMP_PREFIX) for p in self.out.iterdir()))
        self.assertTrue(
            wait_for(
                lambda: w.status().state == STATE_LISTENING and w.status().frames == 30,
                timeout=2.0,
            )
        )
        self.worker = None

    def test_compression_recording(self) -> None:
        config = dataclasses.replace(make_config(self.out), compression="deflate9")
        w = Worker(config)
        self.worker = w
        w.start()
        w.start_record()
        sender = Sender(w.address, 4.0)
        with sender:
            self.assertTrue(wait_for(lambda: self.has("record armed: waiting for Art-Net")))
            self.assertTrue(wait_for(lambda: self.has("saved: ")))
            sender.stop()
        with zipfile.ZipFile(self.out / ZIP_NAME) as zf:
            for name in zf.namelist():
                self.assertEqual(zf.getinfo(name).compress_type, zipfile.ZIP_DEFLATED)
        self.assertTrue(self.has("compression: deflate9, "))
        self.worker = None

    def test_version(self) -> None:
        self.assertEqual(RECORDER_VERSION, "0.1.4")

    def test_manual_stop(self) -> None:
        w = self.start(duration_frames=0)
        w.start_record()
        sender = Sender(w.address, 5.0)
        with sender:
            self.assertTrue(wait_for(lambda: w.status().frames >= 10))
            w.stop_record()
            self.assertTrue(wait_for(lambda: self.has("saved: ")))
            sender.stop()
        self.assertGreaterEqual(int(self.read_meta()["meta"]["seq_f"]), 10)

    def test_already_recording(self) -> None:
        w = self.start(duration_frames=0)
        w.start_record()
        w.start_record()
        self.assertTrue(wait_for(lambda: self.has("already recording"), timeout=2.0))

    def test_stop_without_data(self) -> None:
        w = self.start()
        w.start_record()
        self.assertTrue(wait_for(lambda: self.has("record armed"), timeout=2.0))
        w.stop_record()
        self.assertTrue(wait_for(lambda: self.has("error: no frames recorded"), timeout=2.0))
        self.assertEqual(list(self.out.iterdir()), [])

    def test_shutdown_while_recording(self) -> None:
        w = self.start(duration_frames=0)
        w.start_record()
        sender = Sender(w.address, 5.0)
        with sender:
            self.assertTrue(wait_for(lambda: w.status().frames >= 5))
            w.stop()
            sender.stop()
        self.worker = None
        self.assertIn("recording aborted", w.take_messages())
        self.assertEqual(list(self.out.iterdir()), [])

    def test_shared_sequence_recording(self) -> None:
        w = self.start(duration_frames=30, fps=30, part=15)
        w.start_record()
        sender = Sender(w.address, 4.0, shared_seq=True)
        with sender:
            self.assertTrue(wait_for(lambda: self.has("record armed: waiting for Art-Net")))
            self.assertTrue(wait_for(lambda: self.has("saved: ")))
            sender.stop()
        meta = self.read_meta()["debug"]
        self.assertEqual(meta["seq_mode"], "shared")
        self.assertEqual(meta["lost_packets"], "0")
        self.assertEqual(w.status().seq_mode, "shared")
        self.worker = None

    def test_disk_error_while_recording(self) -> None:
        w = self.start(duration_frames=0)
        self.addCleanup(w.stop)
        w.start_record()
        with Sender(w.address, 5.0):
            self.assertTrue(wait_for(lambda: w.status().frames >= 3))
            with mock.patch.object(PartWriter, "add_frame", side_effect=OSError("disk full")):
                self.assertTrue(
                    wait_for(
                        lambda: self.has("error: recording lost: disk full"), timeout=3.0
                    )
                )
            self.assertTrue(w.is_alive())
            self.assertTrue(
                wait_for(lambda: w.status().state == STATE_LISTENING, timeout=2.0)
            )
            self.assertFalse(any(p.name.startswith(TEMP_PREFIX) for p in self.out.iterdir()))
            armed = sum(
                1 for m in self.collect() if m.startswith("record armed: waiting for Art-Net")
            )
            w.start_record()
            self.assertTrue(
                wait_for(
                    lambda: sum(
                        1
                        for m in self.collect()
                        if m.startswith("record armed: waiting for Art-Net")
                    )
                    > armed,
                    timeout=2.0,
                )
            )


class PrepareOutputDirTests(unittest.TestCase):
    """prepare_output_dir: creation, probe, and the wrong-path cases."""

    def test_prepare_output_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / "a" / "b"
            prepare_output_dir(target)
            self.assertTrue(target.is_dir())
            self.assertFalse((target / WRITE_PROBE).exists())
            prepare_output_dir(target)
            file_path = base / "file.txt"
            file_path.write_bytes(b"x")
            with self.assertRaises(OSError):
                prepare_output_dir(file_path)
            with self.assertRaises(OSError):
                prepare_output_dir(file_path / "sub")
