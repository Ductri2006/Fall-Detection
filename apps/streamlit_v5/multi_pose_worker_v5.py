"""Extract all visible poses and conservative anonymous tracks for V5 research."""
from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from data_policy import sha256, write_json
from multi_observability_v5 import associate_boxes
from multi_pose_tracking import PoseTracker, _geometry
from pose_core import VideoClock, summarize_landmarks
from pose_engine_v2 import CausalFrameSampler, PoseEngineV2, resize_for_pose

PERSON_DETECTOR = Path(os.environ.get("V5_PERSON_DETECTOR_FILE",
                                   str(ROOT / "models/yolo11n_coco.pt")))
PERSON_DETECTOR_SHA256 = "0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1"


class CropPoseEngine:
    """Recover people missed by full-frame pose using detected person crops."""

    def __init__(self, model_path: Path, config: dict, max_crop_poses: int):
        import mediapipe as mp
        from ultralytics import YOLO

        if not PERSON_DETECTOR.is_file() or sha256(PERSON_DETECTOR) != PERSON_DETECTOR_SHA256:
            raise ValueError("Person detector checkpoint is missing or modified")
        self.mp = mp
        self.config = config
        self.max_crop_poses = max_crop_poses
        self.last_detections = []
        self.detector = YOLO(str(PERSON_DETECTOR))
        options = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
            running_mode=mp.tasks.vision.RunningMode.IMAGE,
            num_poses=1,
            min_pose_detection_confidence=config["min_pose_detection_confidence"],
            min_pose_presence_confidence=config["min_pose_presence_confidence"],
            min_tracking_confidence=config["min_tracking_confidence"],
            output_segmentation_masks=False,
        )
        self.landmarker = mp.tasks.vision.PoseLandmarker.create_from_options(options)

    def process(self, frame) -> list[dict]:
        import cv2

        height, width = frame.shape[:2]
        found = self.detector(frame, verbose=False, device="cpu", conf=.25,
                              classes=[0], imgsz=640, max_det=8)[0]
        self.last_detections = [dict(
            bbox_xyxy=[float(x1) / width, float(y1) / height,
                       float(x2) / width, float(y2) / height],
            confidence=float(confidence))
            for (x1, y1, x2, y2), confidence in zip(found.boxes.xyxy, found.boxes.conf)]
        poses = []
        for box_index, (box, confidence) in enumerate(zip(found.boxes.xyxy, found.boxes.conf)):
            if box_index >= self.max_crop_poses:
                break
            x1, y1, x2, y2 = map(float, box)
            pad_x, pad_y = .20 * (x2 - x1), .20 * (y2 - y1)
            left, top = max(0, int(x1 - pad_x)), max(0, int(y1 - pad_y))
            right, bottom = min(width, int(x2 + pad_x)), min(height, int(y2 + pad_y))
            if right - left < 32 or bottom - top < 32:
                continue
            crop = frame[top:bottom, left:right]
            resized, (input_width, input_height) = resize_for_pose(crop, self.config["input_long_side"])
            rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
            result = self.landmarker.detect(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb))
            if not result.pose_landmarks:
                continue
            projected = [SimpleNamespace(
                x=(left + point.x * (right - left)) / width,
                y=(top + point.y * (bottom - top)) / height,
                z=point.z,
                visibility=point.visibility,
                presence=point.presence,
            ) for point in result.pose_landmarks[0]]
            pose = summarize_landmarks(projected, width, height, self.config)
            pose.update(pose_input_width=input_width, pose_input_height=input_height,
                        original_width=width, original_height=height,
                        pose_origin="person_crop", detector_confidence=float(confidence),
                        detector_box_index=box_index)
            if _geometry(pose) is not None:
                poses.append(pose)
        return poses

    def close(self):
        self.landmarker.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()


def combine_poses(full: list[dict], crops: list[dict]) -> list[dict]:
    """Prefer a full-frame observation when both routes see the same body."""
    output = []
    for pose in [{**row, "pose_origin": "full_frame"} for row in full] + crops:
        geometry = _geometry(pose)
        if geometry is None:
            continue
        center = geometry[0]
        duplicates = [index for index, old in enumerate(output)
                      if (old_geometry := _geometry(old)) is not None
                      and (sum((center[d] - old_geometry[0][d]) ** 2 for d in (0, 1)) ** .5) < .14]
        if duplicates:
            index = duplicates[0]
            if pose["key_joint_fraction"] > output[index]["key_joint_fraction"] + .25:
                output[index] = pose
        else:
            output.append(pose)
    return output


class MultiPoseEngine(PoseEngineV2):
    def __init__(self, max_poses: int = 4):
        if not 2 <= max_poses <= 4:
            raise ValueError("max_poses must be 2..4")
        self.max_poses = max_poses
        super().__init__()

    def reset(self):
        if self.landmarker is not None:
            self.landmarker.close()
        options = self.mp.tasks.vision.PoseLandmarkerOptions(
            base_options=self.mp.tasks.BaseOptions(model_asset_path=str(self.model_path)),
            running_mode=self.mp.tasks.vision.RunningMode.VIDEO,
            num_poses=self.max_poses,
            min_pose_detection_confidence=self.config["min_pose_detection_confidence"],
            min_pose_presence_confidence=self.config["min_pose_presence_confidence"],
            min_tracking_confidence=self.config["min_tracking_confidence"],
            output_segmentation_masks=False,
        )
        self.landmarker = self.mp.tasks.vision.PoseLandmarker.create_from_options(options)
        self.previous_timestamp = None

    def process_all(self, frame, timestamp_ms: int) -> list[dict]:
        import cv2

        if self.previous_timestamp is not None and timestamp_ms <= self.previous_timestamp:
            raise ValueError("Pose timestamps must strictly increase within a segment")
        height, width = frame.shape[:2]
        resized, (input_width, input_height) = resize_for_pose(frame, self.config["input_long_side"])
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        result = self.landmarker.detect_for_video(
            self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb), timestamp_ms
        )
        self.previous_timestamp = timestamp_ms
        return [dict(summarize_landmarks(points, width, height, self.config),
                     pose_input_width=input_width, pose_input_height=input_height,
                     original_width=width, original_height=height)
                for points in result.pose_landmarks]


def extract(source: Path, output_dir: Path, seconds: int = 60, max_poses: int = 4, update=None) -> dict:
    import cv2
    import mediapipe as mp

    if not 1 <= seconds <= 600:
        raise ValueError("Duration must be 1..600 seconds")
    source = Path(source).resolve()
    output_dir = Path(output_dir).resolve()
    if shutil.disk_usage(output_dir.parent).free < 5 * 1024**3:
        raise RuntimeError("Fewer than 5 GB free on the output drive")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError("Use a fresh output directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    from pose_engine_v2 import CONFIG_PATH, load_config
    config = load_config()
    source_hash = sha256(source)
    manifest_path = output_dir / "pose_manifest.json"
    implementation = output_dir / "implementation"
    implementation.mkdir()
    sources = (Path(__file__), ROOT / "multi_pose_tracking.py", ROOT / "pose_engine_v2.py",
               ROOT / "multi_observability_v5.py", ROOT / "pose_core.py", CONFIG_PATH)
    for path in sources:
        shutil.copyfile(path, implementation / path.name)
    manifest = {
        "schema": "pose_inference_v5_multi_pilot", "status": "started",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_path": str(source), "source_sha256": source_hash,
        "data_role": "development_upload", "fresh_test_eligible": False,
        "training_performed": False, "annotation_input_used": False,
        "base_pose_config": config, "base_pose_config_sha256": sha256(CONFIG_PATH),
        "worker_sha256": sha256(Path(__file__)), "tracker_sha256": sha256(ROOT / "multi_pose_tracking.py"),
        "max_poses": max_poses, "sample_hz": config["sample_hz"],
        "person_detector_file": str(PERSON_DETECTOR),
        "person_detector_sha256": PERSON_DETECTOR_SHA256,
        "person_detector_confidence": .25,
        "person_detector_max_boxes": 8,
        "crop_pose_limit": max_poses,
        "mediapipe": mp.__version__, "opencv": cv2.__version__,
        "limit_seconds": seconds,
    }
    write_json(manifest_path, manifest)
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise ValueError("Không mở được video")
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    clock = VideoClock(fps)
    sampler = CausalFrameSampler(config["sample_hz"])
    tracker = PoseTracker(max_gap_ms=config["gap_reset_ms"])
    temporary = output_dir / "pose_tracks.jsonl.gz.tmp"
    final = output_dir / "pose_tracks.jsonl.gz"
    observation_temporary = output_dir / "person_observations.jsonl.gz.tmp"
    observation_final = output_dir / "person_observations.jsonl.gz"
    decoded = sampled = detected = tracked = resets = crop_added = box_count = boxes_with_pose = 0
    frames_at_detector_cap = 0
    max_visible = 0
    previous_pose_ms = None
    started = time.perf_counter()

    def consume(sample, stream, observation_stream, engine):
        nonlocal sampled, detected, tracked, resets, previous_pose_ms, max_visible, crop_added
        nonlocal box_count, boxes_with_pose, frames_at_detector_cap
        target_ms, source_ms, source_frame, frame = sample
        if source_ms >= seconds * 1000:
            return
        gap_reset = previous_pose_ms is not None and source_ms - previous_pose_ms > config["gap_reset_ms"]
        if gap_reset:
            engine.reset()
            resets += 1
        tick = time.perf_counter()
        full_poses = engine.process_all(frame, round(source_ms))
        crop_poses = crop_engine.process(frame)
        if len(crop_engine.last_detections) >= 8:
            frames_at_detector_cap += 1
        poses = combine_poses(full_poses, crop_poses)
        crop_added += sum(pose.get("pose_origin") == "person_crop" for pose in poses)
        pose_ms = (time.perf_counter() - tick) * 1000
        matched = tracker.step(source_ms, poses, resets, frame=frame)
        box_rows = associate_boxes(crop_engine.last_detections, matched, sampled, source_ms)
        box_count += len(box_rows)
        boxes_with_pose += sum(row["track_id"] is not None for row in box_rows)
        for row in box_rows:
            observation_stream.write((json.dumps(row, allow_nan=False) + "\n").encode("utf-8"))
        max_visible = max(max_visible, len(poses))
        detected += len(poses)
        tracked += len(matched)
        for pose in matched:
            row = {
                "frame": sampled, "source_frame": source_frame, "source_frame_number": source_frame,
                "source_time_ms": source_ms, "sampler_target_ms": target_ms,
                "timestamp_ms": round(source_ms),
                "timestamp_source": "container_pos_msec" if not clock.fallback else "nominal_fps_fallback",
                "segment": resets, "gap_reset": gap_reset, "pose_ms": pose_ms,
                "width": pose["original_width"], "height": pose["original_height"], **pose,
            }
            stream.write((json.dumps(row, allow_nan=False) + "\n").encode("utf-8"))
        sampled += 1
        previous_pose_ms = source_ms
        if update and sampled % 15 == 0:
            update(sampled)

    try:
        with (MultiPoseEngine(max_poses) as engine,
              CropPoseEngine(ROOT / config["model_file"], config, max_poses) as crop_engine,
              gzip.open(temporary, "wb", compresslevel=6) as stream,
              gzip.open(observation_temporary, "wb", compresslevel=6) as observation_stream):
            frame_index = 0
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                source_ms, _ = clock.next(float(capture.get(cv2.CAP_PROP_POS_MSEC)))
                if source_ms > seconds * 1000 + 1000:
                    break
                for sample in sampler.push(source_ms, frame_index, frame):
                    consume(sample, stream, observation_stream, engine)
                decoded += 1
                frame_index += 1
            for sample in sampler.finish():
                consume(sample, stream, observation_stream, engine)
        if not sampled:
            raise ValueError("Không trích xuất được khung hình nào")
        temporary.replace(final)
        observation_temporary.replace(observation_final)
        manifest.update(status="complete", completed_utc=datetime.now(timezone.utc).isoformat(),
                        nominal_fps=fps, decoded_frames=decoded, sampled_frames=sampled,
                        pose_detections=detected, tracked_observations=tracked,
                        track_count=tracker.next_id - 1, identity_resets=tracker.identity_resets,
                        appearance_rejections=tracker.appearance_rejections,
                        crop_observations_added=crop_added,
                        detected_person_box_samples=box_count,
                        box_samples_with_pose=boxes_with_pose,
                        frames_at_detector_cap=frames_at_detector_cap,
                        person_observations_file=observation_final.name,
                        person_observations_sha256=sha256(observation_final),
                        max_visible_poses=max_visible, history_resets=resets,
                        timestamp_fallback_used=clock.fallback,
                        wall_seconds=time.perf_counter() - started,
                        output_sha256=sha256(final), output_bytes=final.stat().st_size,
                        note="Research pilot; anonymous geometry/torso-colour IDs. Detector boxes are an observability proxy, not person ground truth.")
        write_json(manifest_path, manifest)
        return manifest
    except Exception as exc:
        manifest.update(status="failed", error=str(exc))
        write_json(manifest_path, manifest)
        raise
    finally:
        capture.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--max-poses", type=int, default=4)
    args = parser.parse_args()
    print(json.dumps(extract(Path(args.source), Path(args.output), args.seconds, args.max_poses,
                             lambda count: print(json.dumps({"frames_processed": count}), flush=True)),
                     ensure_ascii=True), flush=True)
