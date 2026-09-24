"""Resumable per-video SAFER pose extraction using the shared V2 engine."""
from __future__ import annotations

import gzip
import json
import math
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from data_policy import sha256, write_json
from pose_core import VideoClock
from pose_engine_v2 import CONFIG_PATH, CausalFrameSampler, PoseEngineV2, load_config


ROOT = Path(__file__).resolve().parent


def merge_intervals(intervals: list[dict], merge_gap_ms: float = 0) -> list[tuple[float, float]]:
    ordered = sorted((float(x["start_ms"]), float(x["end_ms"])) for x in intervals)
    merged = []
    for start, end in ordered:
        if start >= end:
            raise ValueError("Invalid timeline interval")
        if merged and start <= merged[-1][1] + merge_gap_ms:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def interval_index(timestamp_ms: float, intervals: list[tuple[float, float]], hint: int = 0):
    while hint < len(intervals) and timestamp_ms >= intervals[hint][1]:
        hint += 1
    if hint < len(intervals) and intervals[hint][0] <= timestamp_ms < intervals[hint][1]:
        return hint, True
    return hint, False


def extract_manifest_item(item: dict, output_dir: Path, max_seconds: float | None = None) -> dict:
    import cv2
    import mediapipe as mp
    import numpy as np

    if item.get("split") not in {"train", "validation"}:
        raise ValueError("Locked test/quarantine video cannot enter pose extraction")
    if item.get("pose_extraction_eligible") is not True or item.get("training_eligible") is not False:
        raise ValueError("Unexpected preparation gate state")
    source = Path(item["source_path"])
    timeline_path = Path(item["timeline_path"])
    if sha256(source) != item["sha256"]:
        raise ValueError("Source video hash changed after acquisition lock")
    timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    config = load_config()
    intervals = merge_intervals(timeline["intervals"], config["gap_reset_ms"])
    if not intervals:
        raise ValueError("No labeled interval available for development pose extraction")
    config_hash = sha256(CONFIG_PATH)
    output_dir = Path(output_dir)
    manifest_path = output_dir / "pose_manifest.json"
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        data_path = output_dir / "pose_frames.jsonl.gz"
        if (
            existing.get("status") == "complete"
            and existing.get("source_sha256") == item["sha256"]
            and existing.get("config_sha256") == config_hash
            and data_path.exists()
            and existing.get("output_sha256") == sha256(data_path)
        ):
            return {**existing, "resumed_without_reprocessing": True}
        if (
            existing.get("status") in {"started", "failed"}
            and existing.get("source_sha256") == item["sha256"]
            and existing.get("config_sha256") == config_hash
            and not data_path.exists()
        ):
            temporary = output_dir / "pose_frames.jsonl.gz.tmp"
            if temporary.exists():
                temporary.unlink()
        else:
            raise ValueError("Incomplete or mismatched output exists; use a fresh directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    implementation = output_dir / "implementation"
    implementation.mkdir(exist_ok=True)
    for path in (CONFIG_PATH, Path(__file__), ROOT / "pose_engine_v2.py", ROOT / "pose_core.py"):
        shutil.copyfile(path, implementation / path.name)
    manifest = {
        "schema": "pose_run_v2",
        "status": "started",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_path": str(source),
        "source_sha256": item["sha256"],
        "timeline_path": str(timeline_path),
        "timeline_sha256": sha256(timeline_path),
        "split": item["split"],
        "subject": item["subject"],
        "subject_namespace": item["subject_namespace"],
        "cohort": item["cohort"],
        "camera": item["camera"],
        "training_eligible": False,
        "fresh_test_eligible": False,
        "config": config,
        "config_sha256": config_hash,
        "worker_sha256": sha256(Path(__file__)),
        "engine_sha256": sha256(ROOT / "pose_engine_v2.py"),
        "core_sha256": sha256(ROOT / "pose_core.py"),
        "mediapipe": mp.__version__,
        "opencv": cv2.__version__,
        "numpy": np.__version__,
        "max_seconds": max_seconds,
    }
    write_json(manifest_path, manifest)
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise ValueError("Cannot decode development video")
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    clock = VideoClock(fps)
    sampler = CausalFrameSampler(config["sample_hz"])
    temporary_path = output_dir / "pose_frames.jsonl.gz.tmp"
    final_path = output_dir / "pose_frames.jsonl.gz"
    decoded = emitted = with_pose = key_visible = missing = partial = resets = skipped = 0
    pose_times = []
    previous_pose_ms = None
    hint = 0
    started = time.perf_counter()

    def consume(sample, stream, engine):
        nonlocal emitted, with_pose, key_visible, missing, partial, resets
        nonlocal previous_pose_ms, hint, skipped
        target_ms, source_ms, frame_index, frame = sample
        hint, allowed = interval_index(source_ms, intervals, hint)
        if not allowed:
            skipped += 1
            return
        if max_seconds is not None and source_ms >= max_seconds * 1000:
            return
        reset = (
            previous_pose_ms is not None
            and source_ms - previous_pose_ms > config["gap_reset_ms"]
        )
        if reset:
            engine.reset()
            resets += 1
        timestamp_ms = round(source_ms)
        tick = time.perf_counter()
        pose = engine.process(frame, timestamp_ms)
        pose_ms = (time.perf_counter() - tick) * 1000
        record = {
            "frame": emitted,
            "source_frame": frame_index,
            "source_frame_number": frame_index,
            "source_time_ms": source_ms,
            "sampler_target_ms": target_ms,
            "timestamp_ms": timestamp_ms,
            "timestamp_source": "container_pos_msec" if not clock.fallback else "nominal_fps_fallback",
            "segment": resets,
            "gap_reset": reset,
            "track_id": None,
            "pose_ms": pose_ms,
            **pose,
        }
        record["width"] = pose["original_width"]
        record["height"] = pose["original_height"]
        stream.write((json.dumps(record, allow_nan=False) + "\n").encode("utf-8"))
        emitted += 1
        pose_times.append(pose_ms)
        with_pose += int(pose["pose_present"])
        key_visible += int(pose["quality"] == "key_joints_visible")
        missing += int(pose["quality"] == "missing")
        partial += int(pose["quality"] == "partial")
        previous_pose_ms = source_ms

    try:
        with PoseEngineV2() as engine, gzip.open(temporary_path, "wb", compresslevel=6) as stream:
            frame_index = 0
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                source_ms, _ = clock.next(float(capture.get(cv2.CAP_PROP_POS_MSEC)))
                if max_seconds is not None and source_ms > max_seconds * 1000 + 1000:
                    break
                for sample in sampler.push(source_ms, frame_index, frame):
                    consume(sample, stream, engine)
                decoded += 1
                frame_index += 1
            for sample in sampler.finish():
                consume(sample, stream, engine)
        temporary_path.replace(final_path)
        pose_array = np.asarray(pose_times, dtype=float)
        manifest.update(
            status="complete",
            completed_utc=datetime.now(timezone.utc).isoformat(),
            nominal_fps=fps,
            decoded_frames=decoded,
            sampled_frames_considered=emitted + skipped,
            pose_frames=emitted,
            skipped_unannotated_samples=skipped,
            frames_with_pose=with_pose,
            frames_key_joints_visible=key_visible,
            missing_frames=missing,
            partial_frames=partial,
            history_resets=resets,
            timestamp_fallback_used=clock.fallback,
            pose_ms_median=float(np.median(pose_array)) if emitted else None,
            pose_ms_p95=float(np.percentile(pose_array, 95)) if emitted else None,
            wall_seconds=time.perf_counter() - started,
            output_bytes=final_path.stat().st_size,
            output_sha256=sha256(final_path),
            accuracy_measured=False,
            note="Coverage is not keypoint accuracy; training eligibility remains false pending window QA.",
        )
        write_json(manifest_path, manifest)
        return manifest
    except Exception as exc:
        manifest.update(status="failed", error=str(exc))
        write_json(manifest_path, manifest)
        raise
    finally:
        capture.release()
