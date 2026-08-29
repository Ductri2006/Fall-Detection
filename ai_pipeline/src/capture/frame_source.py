"""Threaded RTSP frame source that keeps only the newest frame."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
import time
from typing import Any, Callable

try:
    from ai_pipeline.src.capture.rtsp_probe import (
        ProbeError,
        _open_capture,
        redact_rtsp_url,
    )
except ModuleNotFoundError:  # Direct script execution from this folder.
    from rtsp_probe import ProbeError, _open_capture, redact_rtsp_url


CaptureFactory = Callable[[str, int], Any]


@dataclass(frozen=True)
class FramePacket:
    """One camera frame plus timestamps needed by later AI stages."""

    sequence: int
    captured_at_utc: datetime
    captured_at_monotonic: float
    frame: Any


@dataclass(frozen=True)
class FrameSourceStats:
    """Thread-safe snapshot of capture health."""

    source: str
    received_frames: int
    emitted_frames: int
    overwritten_frames: int
    failed_reads: int
    reconnects: int
    runtime_seconds: float
    measured_fps: float
    last_error: str | None


class LatestFrameBuffer:
    """A one-item queue that replaces stale frames instead of adding lag."""

    def __init__(self) -> None:
        self._queue: Queue[FramePacket] = Queue(maxsize=1)

    def put(self, packet: FramePacket) -> bool:
        """Store a packet and return whether an older packet was discarded."""

        overwritten = False
        try:
            self._queue.put_nowait(packet)
        except Full:
            try:
                self._queue.get_nowait()
                overwritten = True
            except Empty:
                pass
            self._queue.put_nowait(packet)
        return overwritten

    def get(self, timeout: float | None = None) -> FramePacket | None:
        try:
            return self._queue.get(timeout=timeout)
        except Empty:
            return None

    def clear(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except Empty:
                return


def _default_capture_factory(url: str, timeout_ms: int) -> Any:
    os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
    try:
        import cv2
    except ImportError as exc:
        raise ProbeError(
            "OpenCV chưa được cài; hãy cài ai_pipeline/requirements.txt"
        ) from exc
    return _open_capture(cv2, url, timeout_ms)


class RtspFrameSource:
    """Read RTSP in a worker thread and expose the most recent frame.

    The raw URL is kept private. Public status and errors always use a redacted
    source so camera credentials do not enter normal application logs.
    """

    def __init__(
        self,
        url: str,
        *,
        timeout_ms: int = 5_000,
        reconnect_delay_seconds: float = 1.0,
        sample_every_n: int = 1,
        capture_factory: CaptureFactory | None = None,
    ) -> None:
        if not url.strip():
            raise ValueError("RTSP URL must not be empty")
        if timeout_ms <= 0:
            raise ValueError("Timeout must be greater than zero")
        if reconnect_delay_seconds < 0:
            raise ValueError("Reconnect delay must not be negative")
        if sample_every_n <= 0:
            raise ValueError("sample_every_n must be greater than zero")

        self._url = url
        self._safe_source = redact_rtsp_url(url)
        self._timeout_ms = timeout_ms
        self._reconnect_delay_seconds = reconnect_delay_seconds
        self._sample_every_n = sample_every_n
        self._capture_factory = capture_factory or _default_capture_factory

        self._buffer = LatestFrameBuffer()
        self._stop_event = Event()
        self._stats_lock = Lock()
        self._thread: Thread | None = None
        self._started_once = False

        self._received_frames = 0
        self._emitted_frames = 0
        self._overwritten_frames = 0
        self._failed_reads = 0
        self._reconnects = 0
        self._started_at: float | None = None
        self._stopped_at: float | None = None
        self._first_frame_at: float | None = None
        self._last_frame_at: float | None = None
        self._last_error: str | None = None

    @property
    def source(self) -> str:
        return self._safe_source

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> "RtspFrameSource":
        if self._started_once:
            raise RuntimeError("A stopped frame source cannot be restarted")
        self._started_once = True
        self._buffer.clear()
        self._stop_event.clear()
        with self._stats_lock:
            self._started_at = time.monotonic()
        self._thread = Thread(
            target=self._capture_loop,
            name="rtsp-frame-source",
            daemon=True,
        )
        self._thread.start()
        return self

    def read(self, timeout: float | None = None) -> FramePacket | None:
        if not self._started_once:
            raise RuntimeError("Frame source must be started before reading")
        if timeout is not None and timeout < 0:
            raise ValueError("Read timeout must not be negative")
        return self._buffer.get(timeout=timeout)

    def stop(self, join_timeout: float | None = None) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread is None:
            return
        if join_timeout is None:
            join_timeout = self._timeout_ms / 1_000 + 1.0
        thread.join(timeout=join_timeout)

    def stats(self) -> FrameSourceStats:
        now = time.monotonic()
        with self._stats_lock:
            started_at = self._started_at
            finished_at = self._stopped_at or now
            runtime = (
                0.0
                if started_at is None
                else max(0.0, finished_at - started_at)
            )
            if (
                self._received_frames > 1
                and self._first_frame_at is not None
                and self._last_frame_at is not None
                and self._last_frame_at > self._first_frame_at
            ):
                measured_fps = (self._received_frames - 1) / (
                    self._last_frame_at - self._first_frame_at
                )
            else:
                measured_fps = 0.0
            return FrameSourceStats(
                source=self._safe_source,
                received_frames=self._received_frames,
                emitted_frames=self._emitted_frames,
                overwritten_frames=self._overwritten_frames,
                failed_reads=self._failed_reads,
                reconnects=self._reconnects,
                runtime_seconds=runtime,
                measured_fps=measured_fps,
                last_error=self._last_error,
            )

    def __enter__(self) -> "RtspFrameSource":
        return self.start()

    def __exit__(self, *_: object) -> None:
        self.stop()

    def _capture_loop(self) -> None:
        capture: Any | None = None
        opened_once = False
        sequence = 0

        try:
            while not self._stop_event.is_set():
                if capture is None:
                    try:
                        capture = self._capture_factory(
                            self._url,
                            self._timeout_ms,
                        )
                        if opened_once:
                            with self._stats_lock:
                                self._reconnects += 1
                        opened_once = True
                        with self._stats_lock:
                            self._last_error = None
                    except Exception as exc:
                        self._record_error(str(exc))
                        if self._stop_event.wait(
                            self._reconnect_delay_seconds
                        ):
                            break
                        continue

                try:
                    ok, frame = capture.read()
                except Exception as exc:
                    ok, frame = False, None
                    self._record_error(str(exc))

                captured_at = time.monotonic()
                if not ok or frame is None:
                    with self._stats_lock:
                        self._failed_reads += 1
                        if self._last_error is None:
                            self._last_error = (
                                f"Không đọc được frame từ {self._safe_source}"
                            )
                    capture.release()
                    capture = None
                    if self._stop_event.wait(
                        self._reconnect_delay_seconds
                    ):
                        break
                    continue

                sequence += 1
                with self._stats_lock:
                    self._received_frames += 1
                    self._first_frame_at = self._first_frame_at or captured_at
                    self._last_frame_at = captured_at
                    self._last_error = None

                if (sequence - 1) % self._sample_every_n != 0:
                    continue

                packet = FramePacket(
                    sequence=sequence,
                    captured_at_utc=datetime.now(timezone.utc),
                    captured_at_monotonic=captured_at,
                    frame=frame,
                )
                overwritten = self._buffer.put(packet)
                with self._stats_lock:
                    self._emitted_frames += 1
                    if overwritten:
                        self._overwritten_frames += 1
        finally:
            if capture is not None:
                capture.release()
            with self._stats_lock:
                self._stopped_at = time.monotonic()

    def _record_error(self, message: str) -> None:
        safe_message = message.replace(self._url, self._safe_source)
        with self._stats_lock:
            self._last_error = safe_message
