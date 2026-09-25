"""Label-free pose extraction for uploaded videos using the training-time V2 engine."""
from __future__ import annotations

import argparse
import gzip
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from data_policy import sha256, write_json
from pose_core import VideoClock
from pose_engine_v2 import CONFIG_PATH, CausalFrameSampler, PoseEngineV2, load_config

def extract(source: Path, output_dir: Path, seconds: int = 60, update=None) -> dict:
    import cv2
    import mediapipe as mp
    import numpy as np

    if not 1 <= seconds <= 600:
        raise ValueError("Duration must be 1..600 seconds")
    source = Path(source).resolve(); output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "pose_manifest.json"
    if manifest_path.exists():
        raise ValueError("Use a fresh output directory")
    config = load_config(); source_hash = sha256(source)
    implementation = output_dir / "implementation"; implementation.mkdir()
    for path in (Path(__file__), ROOT / "pose_engine_v2.py", ROOT / "pose_core.py", ROOT / "pose_config_v2.json"):
        shutil.copyfile(path, implementation / path.name)
    manifest = {
        "schema": "pose_inference_v2", "status": "started",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "data_role": "development_upload", "source_path": str(source), "source_sha256": source_hash,
        "training_performed": False, "fresh_test_eligible": False, "annotation_input_used": False,
        "config": config, "config_sha256": sha256(CONFIG_PATH), "worker_sha256": sha256(Path(__file__)),
        "engine_sha256": sha256(ROOT / "pose_engine_v2.py"), "core_sha256": sha256(ROOT / "pose_core.py"),
        "mediapipe": mp.__version__, "opencv": cv2.__version__, "numpy": np.__version__,
        "limit_seconds": seconds, "track_id": None, "num_poses": 1,
    }
    write_json(manifest_path, manifest)
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise ValueError("Không mở được video")
    fps = float(capture.get(cv2.CAP_PROP_FPS)); clock = VideoClock(fps)
    sampler = CausalFrameSampler(config["sample_hz"])
    temporary = output_dir / "pose_frames.jsonl.gz.tmp"; final = output_dir / "pose_frames.jsonl.gz"
    decoded = emitted = with_pose = missing = partial = resets = 0
    previous_pose_ms = None; pose_times = []; started = time.perf_counter()

    def consume(sample, stream, engine):
        nonlocal emitted, with_pose, missing, partial, resets, previous_pose_ms
        target_ms, source_ms, frame_index, frame = sample
        if source_ms >= seconds * 1000:
            return
        reset = previous_pose_ms is not None and source_ms - previous_pose_ms > config["gap_reset_ms"]
        if reset:
            engine.reset(); resets += 1
        timestamp_ms = round(source_ms); tick = time.perf_counter(); pose = engine.process(frame, timestamp_ms)
        pose_ms = (time.perf_counter() - tick) * 1000
        record = {
            "frame": emitted, "source_frame": frame_index, "source_frame_number": frame_index,
            "source_time_ms": source_ms, "sampler_target_ms": target_ms, "timestamp_ms": timestamp_ms,
            "timestamp_source": "container_pos_msec" if not clock.fallback else "nominal_fps_fallback",
            "segment": resets, "gap_reset": reset, "track_id": None, "pose_ms": pose_ms, **pose,
        }
        record["width"] = pose["original_width"]; record["height"] = pose["original_height"]
        stream.write((json.dumps(record, allow_nan=False) + "\n").encode("utf-8"))
        emitted += 1; with_pose += int(pose["pose_present"]); missing += int(pose["quality"] == "missing")
        partial += int(pose["quality"] == "partial"); pose_times.append(pose_ms); previous_pose_ms = source_ms
        if update and emitted % 15 == 0:
            update(emitted)

    try:
        with PoseEngineV2() as engine, gzip.open(temporary, "wb", compresslevel=6) as stream:
            frame_index = 0
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                source_ms, _ = clock.next(float(capture.get(cv2.CAP_PROP_POS_MSEC)))
                if source_ms > seconds * 1000 + 1000:
                    break
                for sample in sampler.push(source_ms, frame_index, frame):
                    consume(sample, stream, engine)
                decoded += 1; frame_index += 1
            for sample in sampler.finish():
                consume(sample, stream, engine)
        if not emitted:
            raise ValueError("Không trích xuất được khung xương nào")
        temporary.replace(final); times = np.asarray(pose_times, dtype=float)
        manifest.update(
            status="complete", completed_utc=datetime.now(timezone.utc).isoformat(), nominal_fps=fps,
            decoded_frames=decoded, pose_frames=emitted, frames=emitted, frames_with_pose=with_pose,
            missing_frames=missing, partial_frames=partial, history_resets=resets,
            fallback_frames=emitted if clock.fallback else 0,
            timestamp_fallback_used=clock.fallback, pose_ms_median=float(np.median(times)),
            pose_ms_p95=float(np.percentile(times, 95)), wall_seconds=time.perf_counter()-started,
            output_sha256=sha256(final), output_bytes=final.stat().st_size,
            note="Uses the same 15 Hz causal pose engine as training; one untracked person only.",
        )
        write_json(manifest_path, manifest); return manifest
    except Exception as exc:
        manifest.update(status="failed", error=str(exc)); write_json(manifest_path, manifest); raise
    finally:
        capture.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True); parser.add_argument("--seconds", type=int, default=60)
    args = parser.parse_args()
    print(json.dumps(extract(Path(args.source), Path(args.output), args.seconds,
          lambda n: print(json.dumps({"frames_processed": n}), flush=True)), ensure_ascii=True), flush=True)
