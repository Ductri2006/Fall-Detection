from __future__ import annotations

from datetime import datetime, timezone
import time
import unittest

import numpy as np

from ai_pipeline.src.capture.frame_source import (
    FramePacket,
    LatestFrameBuffer,
    RtspFrameSource,
)


def _packet(sequence: int) -> FramePacket:
    return FramePacket(
        sequence=sequence,
        captured_at_utc=datetime.now(timezone.utc),
        captured_at_monotonic=time.monotonic(),
        frame=np.full((2, 3, 3), sequence, dtype=np.uint8),
    )


class _FakeCapture:
    def __init__(self) -> None:
        self.released = False

    def read(self):
        time.sleep(0.01)
        if self.released:
            return False, None
        return True, np.zeros((4, 6, 3), dtype=np.uint8)

    def release(self) -> None:
        self.released = True


class LatestFrameBufferTest(unittest.TestCase):
    def test_new_frame_replaces_stale_frame(self) -> None:
        buffer = LatestFrameBuffer()

        self.assertFalse(buffer.put(_packet(1)))
        self.assertTrue(buffer.put(_packet(2)))

        latest = buffer.get(timeout=0.01)
        self.assertIsNotNone(latest)
        self.assertEqual(2, latest.sequence)
        self.assertIsNone(buffer.get(timeout=0.01))


class RtspFrameSourceTest(unittest.TestCase):
    def test_reads_frames_and_never_exposes_password_in_stats(self) -> None:
        captures: list[_FakeCapture] = []

        def factory(_url: str, _timeout_ms: int) -> _FakeCapture:
            capture = _FakeCapture()
            captures.append(capture)
            return capture

        source = RtspFrameSource(
            "rtsp://admin:SECRET@192.0.2.1:554/ch1/main",
            sample_every_n=2,
            capture_factory=factory,
        )

        source.start()
        try:
            first = source.read(timeout=1.0)
        finally:
            source.stop()

        self.assertIsNotNone(first)
        self.assertEqual(1, first.sequence)
        stats = source.stats()
        self.assertGreaterEqual(stats.received_frames, 1)
        self.assertGreaterEqual(stats.emitted_frames, 1)
        self.assertNotIn("SECRET", stats.source)
        self.assertIn("***", stats.source)
        self.assertTrue(captures[0].released)

    def test_rejects_invalid_sampling_interval(self) -> None:
        with self.assertRaises(ValueError):
            RtspFrameSource("rtsp://camera/stream", sample_every_n=0)


if __name__ == "__main__":
    unittest.main()
