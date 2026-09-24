"""Shared pose engine for SAFER extraction and future video/live inference."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

os.environ.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")

from data_policy import sha256
from pose_core import summarize_landmarks


ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "pose_config_v2.json"


def load_config() -> dict:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    required = {
        "model_file",
        "model_sha256",
        "mediapipe_version",
        "num_poses",
        "sample_hz",
        "input_long_side",
        "color_space",
    }
    if not required.issubset(config):
        raise ValueError("Incomplete pose V2 configuration")
    if config["color_space"] != "RGB" or config["sample_hz"] != 15:
        raise ValueError("Unexpected pose V2 color/sampling configuration")
    return config


def resize_for_pose(frame, long_side: int):
    import cv2

    height, width = frame.shape[:2]
    if min(width, height) <= 0 or long_side <= 0:
        raise ValueError("Invalid pose image dimensions")
    scale = min(1.0, long_side / max(width, height))
    target = (max(1, round(width * scale)), max(1, round(height * scale)))
    if target == (width, height):
        return frame, target
    return cv2.resize(frame, target, interpolation=cv2.INTER_AREA), target


class PoseEngineV2:
    def __init__(self):
        import mediapipe as mp

        self.mp = mp
        self.config = load_config()
        self.model_path = ROOT / self.config["model_file"]
        if mp.__version__ != self.config["mediapipe_version"]:
            raise ValueError("MediaPipe version differs from pose V2 configuration")
        if sha256(self.model_path) != self.config["model_sha256"]:
            raise ValueError("Pose model hash differs from pose V2 configuration")
        self.landmarker = None
        self.previous_timestamp = None
        self.reset()

    def reset(self):
        if self.landmarker is not None:
            self.landmarker.close()
        options = self.mp.tasks.vision.PoseLandmarkerOptions(
            base_options=self.mp.tasks.BaseOptions(model_asset_path=str(self.model_path)),
            running_mode=self.mp.tasks.vision.RunningMode.VIDEO,
            num_poses=self.config["num_poses"],
            min_pose_detection_confidence=self.config["min_pose_detection_confidence"],
            min_pose_presence_confidence=self.config["min_pose_presence_confidence"],
            min_tracking_confidence=self.config["min_tracking_confidence"],
            output_segmentation_masks=False,
        )
        self.landmarker = self.mp.tasks.vision.PoseLandmarker.create_from_options(options)
        self.previous_timestamp = None

    def process(self, frame, timestamp_ms: int) -> dict:
        import cv2

        if self.previous_timestamp is not None and timestamp_ms <= self.previous_timestamp:
            raise ValueError("Pose timestamps must strictly increase within a segment")
        original_height, original_width = frame.shape[:2]
        resized, (input_width, input_height) = resize_for_pose(
            frame, self.config["input_long_side"]
        )
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        result = self.landmarker.detect_for_video(
            self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb), timestamp_ms
        )
        self.previous_timestamp = timestamp_ms
        summary = summarize_landmarks(
            result.pose_landmarks[0] if result.pose_landmarks else [],
            original_width,
            original_height,
            self.config,
        )
        summary.update(
            pose_input_width=input_width,
            pose_input_height=input_height,
            original_width=original_width,
            original_height=original_height,
        )
        return summary

    def close(self):
        if self.landmarker is not None:
            self.landmarker.close()
            self.landmarker = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()


class CausalFrameSampler:
    """Select the last decoded frame at or before each fixed-rate target time."""

    def __init__(self, sample_hz: float):
        if not math.isfinite(sample_hz) or sample_hz <= 0:
            raise ValueError("Invalid sample rate")
        self.step_ms = 1000.0 / sample_hz
        self.next_target_ms = 0.0
        self.previous = None
        self.last_emitted_source_ms = None

    def push(self, source_ms: float, frame_index: int, frame):
        if self.previous is not None and source_ms <= self.previous[0]:
            raise ValueError("Decoded timestamps must strictly increase")
        emitted = []
        while self.previous is not None and self.next_target_ms < source_ms:
            previous_ms, previous_index, previous_frame = self.previous
            if previous_ms != self.last_emitted_source_ms:
                emitted.append((self.next_target_ms, previous_ms, previous_index, previous_frame))
                self.last_emitted_source_ms = previous_ms
            self.next_target_ms += self.step_ms
        self.previous = (source_ms, frame_index, frame)
        return emitted

    def finish(self):
        emitted = []
        if self.previous is not None:
            previous_ms, previous_index, previous_frame = self.previous
            if (
                self.next_target_ms <= previous_ms + 1e-6
                and previous_ms != self.last_emitted_source_ms
            ):
                emitted.append((self.next_target_ms, previous_ms, previous_index, previous_frame))
                self.last_emitted_source_ms = previous_ms
        return emitted
