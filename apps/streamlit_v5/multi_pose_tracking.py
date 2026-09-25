"""Conservative anonymous pose association for the V5 multi-person pilot.

This tracker deliberately starts a new ID when geometry is ambiguous. It does
not identify people across disappearances, camera cuts, or separate videos.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from pose_core import KEY_JOINTS


@dataclass
class _Track:
    track_id: int
    time_ms: float
    anchor: tuple[float, float]
    size: float
    segment: int
    appearance: tuple[float, float, float] | None = None
    first_appearance: tuple[float, float, float] | None = None
    torso_vertical: float | None = None
    created_ms: float = 0


def _geometry(pose: dict):
    points = pose.get("landmarks", [])
    valid = [points[i] for i in KEY_JOINTS if len(points) > i and points[i]["valid"]]
    if len(valid) < 4:
        return None
    xs = sorted(p["x"] for p in valid)
    ys = sorted(p["y"] for p in valid)
    middle = len(valid) // 2
    anchor = ((xs[middle - 1] + xs[middle]) / 2, (ys[middle - 1] + ys[middle]) / 2) if len(valid) % 2 == 0 else (xs[middle], ys[middle])
    size = max(xs[-1] - xs[0], ys[-1] - ys[0], .03)
    return anchor, size


def _appearance(pose: dict, frame):
    """Median Lab colour inside the inner shoulder/hip quadrilateral.

    It is a short-lived association cue, not an identity or biometric feature.
    A missing or tiny torso has no appearance measurement.
    """
    if frame is None:
        return None
    import cv2
    import numpy as np

    points = pose.get("landmarks", [])
    if len(points) <= 24 or not all(points[i]["valid"] for i in (11, 12, 23, 24)):
        return None
    shoulder_y = (points[11]["y"] + points[12]["y"]) / 2
    hip_y = (points[23]["y"] + points[24]["y"]) / 2
    if abs(hip_y - shoulder_y) < .04:
        return None
    height, width = frame.shape[:2]
    corners = np.array([(points[i]["x"] * width, points[i]["y"] * height)
                        for i in (11, 12, 24, 23)], dtype=np.float32)
    center = corners.mean(axis=0)
    polygon = np.round(center + .55 * (corners - center)).astype(np.int32)
    left = max(0, int(polygon[:, 0].min()))
    right = min(width, int(polygon[:, 0].max()) + 1)
    top = max(0, int(polygon[:, 1].min()))
    bottom = min(height, int(polygon[:, 1].max()) + 1)
    if right - left < 3 or bottom - top < 3:
        return None
    local_polygon = polygon - (left, top)
    mask = np.zeros((bottom - top, right - left), dtype=np.uint8)
    cv2.fillConvexPoly(mask, local_polygon, 255)
    if cv2.countNonZero(mask) < 15:
        return None
    pixels = cv2.cvtColor(frame[top:bottom, left:right], cv2.COLOR_BGR2LAB)[mask > 0]
    return tuple(float(value) for value in np.median(pixels, axis=0))


def _color_distance(first, second) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(first, second)))


def _torso_vertical(pose: dict) -> float | None:
    points = pose.get("landmarks", [])
    if len(points) <= 24 or not all(points[i]["valid"] for i in (11, 12, 23, 24)):
        return None
    return (points[23]["y"] + points[24]["y"] - points[11]["y"] - points[12]["y"]) / 2


class PoseTracker:
    def __init__(self, max_gap_ms: int = 500, ambiguity_margin: float = .02,
                 appearance_threshold: float = 80, appearance_min_age_ms: int = 1500):
        self.max_gap_ms = max_gap_ms
        self.ambiguity_margin = ambiguity_margin
        self.appearance_threshold = appearance_threshold
        self.appearance_min_age_ms = appearance_min_age_ms
        self.active: dict[int, _Track] = {}
        self.next_id = 1
        self.last_time_ms = None
        self.identity_resets = 0
        self.appearance_rejections = 0

    @staticmethod
    def _cost(track: _Track, anchor, size, elapsed_ms: float) -> float:
        distance = math.dist(track.anchor, anchor) / math.sqrt(2)
        scale = abs(math.log(size / track.size))
        return distance + .035 * scale

    def step(self, time_ms: float, poses: list[dict], segment: int = 0, frame=None) -> list[dict]:
        if self.last_time_ms is not None and time_ms <= self.last_time_ms:
            raise ValueError("Tracker timestamps must increase")
        self.last_time_ms = time_ms
        self.active = {key: track for key, track in self.active.items()
                       if track.segment == segment and time_ms - track.time_ms <= self.max_gap_ms}
        geometries = [_geometry(pose) for pose in poses]
        appearances = [_appearance(pose, frame) for pose in poses]
        torso_verticals = [_torso_vertical(pose) for pose in poses]
        costs = {}
        appearance_conflicts = set()
        for tid, track in self.active.items():
            elapsed = time_ms - track.time_ms
            gate = .10 + .00015 * elapsed
            for index, geometry in enumerate(geometries):
                if geometry is None:
                    continue
                cost = self._cost(track, *geometry, elapsed)
                if cost <= gate:
                    current = appearances[index]
                    if (poses[index].get("pose_origin") == "full_frame" and
                            current is not None and track.appearance is not None and
                            time_ms - track.created_ms >= self.appearance_min_age_ms):
                        drift = _color_distance(current, track.appearance)
                        if track.first_appearance is not None:
                            drift = max(drift, _color_distance(current, track.first_appearance))
                        fast_descent = (track.torso_vertical is not None and
                                        torso_verticals[index] is not None and
                                        0 < torso_verticals[index] < .95 * track.torso_vertical and
                                        math.dist(track.anchor, geometry[0]) > .02)
                        if drift > self.appearance_threshold and not fast_descent:
                            appearance_conflicts.add(index)
                            self.appearance_rejections += 1
                            continue
                        cost += .0005 * drift
                    costs[(tid, index)] = cost

        # A close second choice is a possible identity swap. Retire all tracks
        # involved in that local ambiguity before creating replacement IDs.
        retired = set()
        for index in range(len(poses)):
            choices = sorted((cost, tid) for (tid, candidate), cost in costs.items() if candidate == index)
            if len(choices) > 1 and choices[1][0] - choices[0][0] < self.ambiguity_margin:
                retired.update(tid for _, tid in choices[:2])
        for tid in self.active:
            choices = sorted((cost, index) for (candidate_tid, index), cost in costs.items() if candidate_tid == tid)
            if len(choices) > 1 and choices[1][0] - choices[0][0] < self.ambiguity_margin:
                retired.add(tid)
        self.identity_resets += len(retired)
        for tid in retired:
            self.active.pop(tid, None)
        costs = {(tid, index): cost for (tid, index), cost in costs.items() if tid not in retired}

        matches = {}
        used_tracks = set()
        for (tid, index), _ in sorted(costs.items(), key=lambda item: item[1]):
            if tid not in used_tracks and index not in matches:
                matches[index] = tid
                used_tracks.add(tid)

        output = []
        for index, pose in enumerate(poses):
            geometry = geometries[index]
            if geometry is None:
                continue
            tid = matches.get(index)
            status = "matched"
            if tid is None:
                tid = self.next_id
                self.next_id += 1
                status = ("new_after_ambiguity" if retired else
                          "new_after_appearance" if index in appearance_conflicts else "new")
            color = appearances[index]
            previous = self.active.get(tid)
            if previous is not None:
                if color is None:
                    color = previous.appearance
                elif previous.appearance is not None:
                    color = tuple(.8 * old + .2 * new for old, new in zip(previous.appearance, color))
            first = (previous.first_appearance if previous is not None and
                     previous.first_appearance is not None else color)
            vertical = torso_verticals[index]
            if vertical is None and previous is not None:
                vertical = previous.torso_vertical
            created_ms = previous.created_ms if previous is not None else time_ms
            self.active[tid] = _Track(tid, time_ms, *geometry, segment, color, first,
                                      vertical, created_ms)
            output.append({**pose, "track_id": tid, "track_status": status})
        return output
