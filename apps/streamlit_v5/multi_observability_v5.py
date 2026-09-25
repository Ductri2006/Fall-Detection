"""Detector-box proxy for per-person pose and V5 window observability.

Boxes are observations, not manually verified person identities. The detector
may miss visible people or produce false positives; report this as a proxy.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict


def _torso_center(pose: dict):
    points = pose.get("landmarks", [])
    good = [points[i] for i in (11, 12, 23, 24)
            if len(points) > i and points[i]["valid"]]
    if len(good) < 2:
        return None
    return (sum(point["x"] for point in good) / len(good),
            sum(point["y"] for point in good) / len(good))


def associate_boxes(detections: list[dict], poses: list[dict],
                    frame: int, source_time_ms: float) -> list[dict]:
    """Match at most one pose to each detected person box for one frame."""
    candidates = []
    for box_index, box in enumerate(detections):
        left, top, right, bottom = box["bbox_xyxy"]
        width, height = right - left, bottom - top
        if width <= 0 or height <= 0:
            continue
        for pose_index, pose in enumerate(poses):
            center = _torso_center(pose)
            if center is None:
                continue
            x, y = center
            if not (left - .02 <= x <= right + .02 and top - .02 <= y <= bottom + .02):
                continue
            distance = (((x - (left + right) / 2) / width) ** 2 +
                        ((y - (top + bottom) / 2) / height) ** 2) ** .5
            preferred = pose.get("detector_box_index") == box_index
            candidates.append((0 if preferred else 1, distance, box_index, pose_index))
    chosen = {}
    used_poses = set()
    for _, _, box_index, pose_index in sorted(candidates):
        if box_index not in chosen and pose_index not in used_poses:
            chosen[box_index] = poses[pose_index]
            used_poses.add(pose_index)
    return [dict(frame=frame, source_time_ms=source_time_ms, box_id=index,
                 confidence=box["confidence"], bbox_xyxy=box["bbox_xyxy"],
                 track_id=chosen[index]["track_id"] if index in chosen else None,
                 key_joint_fraction=(chosen[index].get("key_joint_fraction")
                                     if index in chosen else None),
                 pose_origin=chosen[index].get("pose_origin") if index in chosen else None)
            for index, box in enumerate(detections)]


def summarize_observability(box_rows: list[dict], windows: list[dict]) -> dict:
    """Count detected-person samples with a pose and a recent scorable V5 window."""
    ends_by_track = defaultdict(list)
    for window in windows:
        if window["quality_ok"]:
            ends_by_track[window["track_id"]].append(float(window["end_ms"]))
    for ends in ends_by_track.values():
        ends.sort()
    total = with_pose = with_quality_pose = with_scorable = 0
    per_track = defaultdict(lambda: dict(box_samples=0, quality_pose_samples=0,
                                         scorable_samples=0))
    for row in box_rows:
        total += 1
        track_id = row["track_id"]
        if track_id is None:
            continue
        with_pose += 1
        stats = per_track[track_id]
        stats["box_samples"] += 1
        quality_pose = (row["key_joint_fraction"] is not None and
                        row["key_joint_fraction"] >= .75)
        if quality_pose:
            with_quality_pose += 1
            stats["quality_pose_samples"] += 1
        ends = ends_by_track[track_id]
        time_ms = float(row["source_time_ms"])
        index = bisect_right(ends, time_ms + 50) - 1
        if quality_pose and index >= 0 and time_ms - 500 <= ends[index] <= time_ms + 50:
            with_scorable += 1
            stats["scorable_samples"] += 1
    return {
        "schema": "v5_multi_detected_person_observability_v1",
        "denominator_note": "YOLO person boxes capped at 8 per frame; proxy, not manual ground truth or persistent identity",
        "sample_rate_hz": 15,
        "detected_person_box_samples": total,
        "box_samples_with_pose": with_pose,
        "box_samples_with_at_least_75pct_key_joints": with_quality_pose,
        "box_samples_with_recent_quality_v5_window": with_scorable,
        "per_track_box_samples": {str(key): value for key, value in sorted(per_track.items())},
    }
