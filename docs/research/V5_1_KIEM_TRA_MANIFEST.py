"""Validate V5.1 metadata and video hashes without decoding or scoring sealed video.

Usage: python V5_1_KIEM_TRA_MANIFEST.py manifest.csv --registry exposed_hashes.json --stage intake|ready
Exit code 0 means that stage is ready; 2 means that review or more data is needed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

FIELDS = (
    "clip_id", "path", "sha256", "person_id", "session_id", "event_id",
    "camera_id", "location_id", "duration_s", "scored_duration_s", "label",
    "onset_s", "role", "pose_version", "provenance_note",
)
HASH = re.compile(r"^[0-9a-f]{64}$")
ROLES = {"new_development", "sealed_test"}
VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv"}


def file_hash(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def number(value: str, name: str, line: int, errors: list[str]) -> float | None:
    try:
        result = float(value)
        if result != result or result in (float("inf"), float("-inf")):
            raise ValueError()
        return result
    except ValueError:
        errors.append(f"line {line}: invalid {name}")
        return None


def check(manifest: Path, registry: Path, stage: str) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    with registry.open(encoding="utf-8-sig") as stream:
        history = json.load(stream)
    exposed = {row["sha256"].lower() for row in history["entries"]}
    with manifest.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        missing = set(FIELDS) - set(reader.fieldnames or [])
        if missing:
            return {"status": "FAIL", "errors": [f"missing columns: {sorted(missing)}"], "warnings": [], "summary": {}}
        rows = list(reader)
    if not rows:
        errors.append("manifest has no video rows")

    clip_ids: set[str] = set()
    hashes: set[str] = set()
    roles_by_person: dict[str, set[str]] = defaultdict(set)
    roles_by_session: dict[str, set[str]] = defaultdict(set)
    dev_people: set[str] = set()
    dev_cameras: set[str] = set()
    dev_events: set[tuple[str, str, str]] = set()
    dev_fall_people: set[str] = set()
    dev_long_adl_people: set[str] = set()
    dev_adl_scored_seconds = 0.0
    roles_count: dict[str, int] = defaultdict(int)

    for line, row in enumerate(rows, start=2):
        row = {key: (value or "").strip() for key, value in row.items() if key is not None}
        for key in ("clip_id", "path", "sha256", "person_id", "session_id",
                    "camera_id", "location_id", "duration_s", "role", "provenance_note"):
            if not row.get(key):
                errors.append(f"line {line}: missing {key}")
        clip = row.get("clip_id", "")
        if clip in clip_ids:
            errors.append(f"line {line}: duplicate clip_id")
        clip_ids.add(clip)
        digest = row.get("sha256", "").lower()
        if not HASH.fullmatch(digest):
            errors.append(f"line {line}: invalid sha256")
        if digest in hashes:
            errors.append(f"line {line}: duplicate video hash in manifest")
        hashes.add(digest)
        if digest in exposed:
            errors.append(f"line {line}: video hash already exposed in research history")

        path = Path(row.get("path", ""))
        if not path.is_file():
            errors.append(f"line {line}: video file missing")
        elif path.suffix.lower() not in VIDEO_SUFFIXES:
            errors.append(f"line {line}: unexpected video suffix")
        elif HASH.fullmatch(digest) and file_hash(path) != digest:
            errors.append(f"line {line}: video hash does not match manifest")

        role = row.get("role", "")
        if role not in ROLES:
            errors.append(f"line {line}: role must be new_development or sealed_test")
        roles_count[role] += 1
        person = row.get("person_id", "")
        session = row.get("session_id", "")
        if person:
            roles_by_person[person].add(role)
        if session:
            roles_by_session[session].add(role)
        label = row.get("label", "").lower()
        if role == "new_development" and label not in {"fall", "adl"}:
            errors.append(f"line {line}: development label must be fall or adl")
        if role == "sealed_test" and (label or row.get("event_id") or row.get("onset_s")):
            errors.append(f"line {line}: sealed test label, event_id and onset_s must stay blank")
        duration = number(row.get("duration_s", ""), "duration_s", line, errors)
        if duration is not None and duration <= 0:
            errors.append(f"line {line}: duration_s must be positive")
        scored = None
        if row.get("scored_duration_s"):
            scored = number(row["scored_duration_s"], "scored_duration_s", line, errors)
            if scored is not None and (scored <= 0 or (duration is not None and scored > duration)):
                errors.append(f"line {line}: scored_duration_s must be in (0, duration_s]")
        elif stage == "ready" and role == "new_development":
            errors.append(f"line {line}: scored_duration_s needed after pose quality review")
        if role == "new_development" and label == "fall":
            event = row.get("event_id", "")
            if not event:
                errors.append(f"line {line}: Fall requires event_id")
            onset = number(row.get("onset_s", ""), "onset_s", line, errors)
            if onset is not None and (onset < 0 or (duration is not None and onset >= duration)):
                errors.append(f"line {line}: onset_s outside video")
            if role == "new_development" and event:
                dev_events.add((person, session, event))
                dev_fall_people.add(person)
        elif role == "new_development" and label == "adl" and (row.get("event_id") or row.get("onset_s")):
            errors.append(f"line {line}: ADL event_id and onset_s must be blank")
        if stage == "ready" and role == "new_development" and row.get("pose_version") != "mediapipe_pose_v2":
            errors.append(f"line {line}: pose_version must be mediapipe_pose_v2")
        if role == "sealed_test" and (row.get("pose_version") or row.get("scored_duration_s")):
            errors.append(f"line {line}: sealed test pose fields must stay blank before evaluation")
        if role == "new_development":
            dev_people.add(person)
            dev_cameras.add(row.get("camera_id", ""))
            if label == "adl" and scored is not None and scored >= 300 and duration is not None and duration >= 300:
                dev_adl_scored_seconds += scored
                dev_long_adl_people.add(person)

    for person, values in roles_by_person.items():
        if len(values) > 1:
            errors.append(f"person_id {person}: crosses development and sealed test")
    for session, values in roles_by_session.items():
        if len(values) > 1:
            errors.append(f"session_id {session}: crosses development and sealed test")
    if not roles_count["sealed_test"]:
        warnings.append("No sealed_test row yet; final test must be locked before final V5.1 training")
    if stage == "ready":
        if dev_adl_scored_seconds < 20 * 3600:
            errors.append("new development has less than 20 hours of scored ADL")
        if len(dev_events) < 30:
            errors.append("new development has fewer than 30 distinct Fall events")
        if len(dev_fall_people) < 5:
            errors.append("new development Fall events come from fewer than 5 people")
        if len(dev_people) < 10:
            errors.append("new development has fewer than 10 people")
        if len(dev_long_adl_people) < 5:
            errors.append("new development long ADL comes from fewer than 5 people")
        if len(dev_cameras) < 3:
            errors.append("new development has fewer than 3 camera views")
        if not roles_count["sealed_test"]:
            errors.append("sealed test assignment is absent")
    return {
        "status": "PASS" if not errors else "FAIL",
        "scope": "metadata, file hashes and role separation only; pose quality, action labels and continuous ADL require separate review",
        "stage": stage,
        "errors": errors,
        "warnings": warnings,
        "summary": {"videos": len(rows), "role_counts": dict(roles_count),
                    "development_people": len(dev_people),
                    "development_fall_people": len(dev_fall_people),
                    "development_long_adl_people": len(dev_long_adl_people),
                    "development_cameras": len(dev_cameras),
                    "development_fall_events": len(dev_events),
                    "development_scored_adl_hours": round(dev_adl_scored_seconds / 3600, 3)},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--registry", type=Path, required=True,
                        help="Private registry of already exposed source hashes")
    parser.add_argument("--stage", choices=("intake", "ready"), default="intake")
    args = parser.parse_args()
    result = check(args.manifest, args.registry, args.stage)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
