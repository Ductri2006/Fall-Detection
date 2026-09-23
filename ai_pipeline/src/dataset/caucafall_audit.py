"""Audit CAUCAFall and build a reproducible, subject-disjoint manifest.

The source dataset is treated as immutable. Filename anomalies are resolved in
the manifest only; this module never renames, moves, or deletes raw files.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Sequence


CLASS_NAMES = {0: "nofall", 1: "fall"}
FALL_ACTIVITIES = {
    "fall backwards",
    "fall forward",
    "fall left",
    "fall right",
    "fall sitting",
}
NONFALL_ACTIVITIES = {
    "hop",
    "kneel",
    "pick up object",
    "sit down",
    "walk",
}
EXPECTED_ACTIVITIES = FALL_ACTIVITIES | NONFALL_ACTIVITIES
SPLIT_BY_SUBJECT = {
    1: "train",
    2: "train",
    3: "train",
    4: "train",
    5: "train",
    6: "train",
    7: "train",
    8: "val",
    9: "test",
    10: "test",
}

AI_PIPELINE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_ROOT = AI_PIPELINE_ROOT / "data" / "raw" / "caucafall" / "extracted"
DEFAULT_MANIFEST = AI_PIPELINE_ROOT / "data" / "metadata" / "caucafall_manifest.csv"
DEFAULT_REPORT = AI_PIPELINE_ROOT / "data" / "metadata" / "caucafall_audit.json"

MANIFEST_FIELDS = (
    "subject_id",
    "subject",
    "activity",
    "activity_group",
    "split",
    "frame_id",
    "image_path",
    "label_path",
    "source_video_path",
    "pairing_status",
    "object_count",
    "class_ids",
    "class_name",
    "image_decode_checked",
    "image_readable",
    "valid",
    "issues",
)


@dataclass(frozen=True)
class LabelAudit:
    object_count: int
    class_ids: tuple[int, ...]
    issues: tuple[str, ...]


@dataclass(frozen=True)
class ManifestRow:
    subject_id: int
    subject: str
    activity: str
    activity_group: str
    split: str
    frame_id: str
    image_path: str
    label_path: str
    source_video_path: str
    pairing_status: str
    object_count: int
    class_ids: str
    class_name: str
    image_decode_checked: bool
    image_readable: bool | None
    valid: bool
    issues: str


def locate_dataset_root(path: Path) -> Path:
    """Resolve an extracted CAUCAFall path to the folder containing subjects."""

    path = path.expanduser().resolve()
    candidates = (
        path,
        path / "CAUCAFall",
        path / "Dataset CAUCAFall" / "CAUCAFall",
    )
    for candidate in candidates:
        if candidate.is_dir() and any(
            child.is_dir()
            and re.fullmatch(r"Subject\.\d+", child.name, flags=re.IGNORECASE)
            for child in candidate.iterdir()
        ):
            return candidate
    raise FileNotFoundError(
        "Could not find CAUCAFall subject folders under "
        f"{path}. Expected Subject.N or Dataset CAUCAFall/CAUCAFall/Subject.N."
    )


def parse_subject_id(name: str) -> int:
    match = re.fullmatch(r"Subject\.(\d+)", name, flags=re.IGNORECASE)
    if match is None:
        raise ValueError(f"Invalid CAUCAFall subject folder: {name}")
    return int(match.group(1))


def split_for_subject(subject_id: int) -> str:
    try:
        return SPLIT_BY_SUBJECT[subject_id]
    except KeyError as exc:
        raise ValueError(f"No split configured for Subject.{subject_id}") from exc


def _normalise_stem(stem: str) -> str:
    normalised = stem.strip().casefold()
    normalised = re.sub(r"\s*-\s*copia$", "", normalised)
    return normalised


def stems_are_repairable(image_stem: str, label_stem: str) -> bool:
    """Return True for the small, unambiguous naming anomalies in CAUCAFall."""

    image_key = _normalise_stem(image_stem)
    label_key = _normalise_stem(label_stem)
    if image_key == label_key:
        return True
    return label_key in {f"{image_key}a", f"{image_key}w"}


def audit_label(path: Path) -> LabelAudit:
    issues: list[str] = []
    class_ids: list[int] = []

    try:
        lines = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()]
    except (OSError, UnicodeError):
        return LabelAudit(0, (), ("unreadable_label",))

    lines = [line for line in lines if line]
    if not lines:
        return LabelAudit(0, (), ("empty_label",))

    for line_number, line in enumerate(lines, 1):
        parts = line.split()
        if len(parts) != 5:
            issues.append(f"invalid_yolo_field_count_line_{line_number}")
            continue

        try:
            class_id = int(parts[0])
            x_center, y_center, width, height = (float(value) for value in parts[1:])
        except ValueError:
            issues.append(f"non_numeric_yolo_value_line_{line_number}")
            continue

        class_ids.append(class_id)
        if class_id not in CLASS_NAMES:
            issues.append(f"unknown_class_{class_id}_line_{line_number}")
        if not (0.0 <= x_center <= 1.0 and 0.0 <= y_center <= 1.0):
            issues.append(f"center_out_of_range_line_{line_number}")
        if not (0.0 < width <= 1.0 and 0.0 < height <= 1.0):
            issues.append(f"size_out_of_range_line_{line_number}")

    return LabelAudit(len(lines), tuple(class_ids), tuple(sorted(set(issues))))


def _relative(path: Path | None, root: Path) -> str:
    if path is None:
        return ""
    return path.relative_to(root).as_posix()


def _class_name(class_ids: Sequence[int]) -> str:
    unique = sorted(set(class_ids))
    if not unique:
        return ""
    if len(unique) == 1:
        return CLASS_NAMES.get(unique[0], f"unknown_{unique[0]}")
    return "mixed"


def _load_cv2_if_needed(check_images: bool):
    if not check_images:
        return None
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "--check-images requires opencv-python in the active environment"
        ) from exc
    return cv2


def _validate_classes_file(activity_dir: Path, activity_group: str) -> list[str]:
    path = activity_dir / "classes.txt"
    if not path.is_file():
        return ["missing_classes_file"]

    try:
        classes = [
            line.strip().casefold()
            for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
    except (OSError, UnicodeError):
        return ["unreadable_classes_file"]

    expected = ["nofall", "fall"] if activity_group == "fall" else ["nofall"]
    return [] if classes == expected else ["unexpected_classes_file"]


def _match_labels(
    images: Sequence[Path], labels: Sequence[Path]
) -> tuple[dict[Path, tuple[Path, str]], list[Path], list[dict[str, str]]]:
    available = set(labels)
    exact_by_stem: dict[str, list[Path]] = {}
    for label in labels:
        exact_by_stem.setdefault(label.stem.casefold(), []).append(label)

    matches: dict[Path, tuple[Path, str]] = {}
    repairs: list[dict[str, str]] = []

    for image in images:
        exact = [
            label
            for label in exact_by_stem.get(image.stem.casefold(), [])
            if label in available
        ]
        if len(exact) == 1:
            label = exact[0]
            matches[image] = (label, "exact")
            available.remove(label)
            continue

        repair_candidates = [
            label
            for label in available
            if stems_are_repairable(image.stem, label.stem)
        ]
        if len(repair_candidates) == 1:
            label = repair_candidates[0]
            matches[image] = (label, "repaired_name")
            repairs.append({"image": image.name, "label": label.name})
            available.remove(label)

    return matches, sorted(available), repairs


def audit_dataset(
    dataset_root: Path,
    *,
    check_images: bool = False,
    progress: Callable[[int, int], None] | None = None,
) -> tuple[list[ManifestRow], dict[str, object]]:
    """Audit an extracted dataset and return manifest rows plus a JSON report."""

    root = locate_dataset_root(dataset_root)
    cv2 = _load_cv2_if_needed(check_images)
    rows: list[ManifestRow] = []
    issue_counts: Counter[str] = Counter()
    object_class_counts: Counter[int] = Counter()
    pairing_counts: Counter[str] = Counter()
    activity_counts: Counter[str] = Counter()
    split_counts: Counter[str] = Counter()
    orphan_labels: list[str] = []
    name_repairs: list[dict[str, str]] = []
    video_count = 0

    subject_dirs = sorted(
        (path for path in root.iterdir() if path.is_dir()),
        key=lambda path: parse_subject_id(path.name),
    )
    all_images = sorted(root.rglob("*.png"), key=lambda path: path.as_posix().casefold())
    total_images = len(all_images)
    processed_images = 0

    for subject_dir in subject_dirs:
        subject_id = parse_subject_id(subject_dir.name)
        split = split_for_subject(subject_id)
        activity_dirs = sorted(
            (path for path in subject_dir.iterdir() if path.is_dir()),
            key=lambda path: path.name.casefold(),
        )

        for activity_dir in activity_dirs:
            activity_key = activity_dir.name.casefold()
            if activity_key in FALL_ACTIVITIES:
                activity_group = "fall"
            elif activity_key in NONFALL_ACTIVITIES:
                activity_group = "nofall"
            else:
                activity_group = "unknown"

            directory_issues = _validate_classes_file(activity_dir, activity_group)
            if activity_key not in EXPECTED_ACTIVITIES:
                directory_issues.append("unknown_activity")

            videos = sorted(activity_dir.glob("*.avi"))
            video_count += len(videos)
            if len(videos) != 1:
                directory_issues.append("unexpected_video_count")
            source_video = videos[0] if len(videos) == 1 else None

            images = sorted(activity_dir.glob("*.png"))
            labels = sorted(
                path
                for path in activity_dir.glob("*.txt")
                if path.name.casefold() != "classes.txt"
            )
            matches, unmatched_labels, repairs = _match_labels(images, labels)
            orphan_labels.extend(_relative(path, root) for path in unmatched_labels)
            name_repairs.extend(
                {
                    "image_path": _relative(activity_dir / repair["image"], root),
                    "label_path": _relative(activity_dir / repair["label"], root),
                }
                for repair in repairs
            )

            for image in images:
                issues = list(directory_issues)
                matched = matches.get(image)
                if matched is None:
                    label = None
                    pairing_status = "missing_label"
                    label_audit = LabelAudit(0, (), ("missing_label",))
                else:
                    label, pairing_status = matched
                    label_audit = audit_label(label)

                issues.extend(label_audit.issues)
                if activity_group == "nofall" and 1 in label_audit.class_ids:
                    issues.append("fall_label_in_nofall_activity")

                image_readable: bool | None = None
                if cv2 is not None:
                    image_readable = cv2.imread(str(image), cv2.IMREAD_COLOR) is not None
                    if not image_readable:
                        issues.append("unreadable_image")

                unique_issues = tuple(sorted(set(issues)))
                issue_counts.update(unique_issues)
                object_class_counts.update(label_audit.class_ids)
                pairing_counts[pairing_status] += 1
                activity_counts[activity_dir.name] += 1
                split_counts[split] += 1

                rows.append(
                    ManifestRow(
                        subject_id=subject_id,
                        subject=subject_dir.name,
                        activity=activity_dir.name,
                        activity_group=activity_group,
                        split=split,
                        frame_id=image.stem,
                        image_path=_relative(image, root),
                        label_path=_relative(label, root),
                        source_video_path=_relative(source_video, root),
                        pairing_status=pairing_status,
                        object_count=label_audit.object_count,
                        class_ids=",".join(str(item) for item in label_audit.class_ids),
                        class_name=_class_name(label_audit.class_ids),
                        image_decode_checked=check_images,
                        image_readable=image_readable,
                        valid=not unique_issues,
                        issues=";".join(unique_issues),
                    )
                )

                processed_images += 1
                if progress is not None:
                    progress(processed_images, total_images)

    valid_rows = sum(row.valid for row in rows)
    report: dict[str, object] = {
        "dataset": "CAUCAFall",
        "dataset_root": str(root),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_immutable": True,
        "image_decode_checked": check_images,
        "split_policy": {
            "strategy": "subject_disjoint",
            "train_subjects": [1, 2, 3, 4, 5, 6, 7],
            "val_subjects": [8],
            "test_subjects": [9, 10],
        },
        "counts": {
            "subjects": len(subject_dirs),
            "videos": video_count,
            "images": len(rows),
            "valid_rows": valid_rows,
            "invalid_rows": len(rows) - valid_rows,
            "orphan_labels": len(orphan_labels),
            "name_repairs": len(name_repairs),
        },
        "pairing_counts": dict(sorted(pairing_counts.items())),
        "object_class_counts": {
            CLASS_NAMES.get(key, str(key)): value
            for key, value in sorted(object_class_counts.items())
        },
        "split_image_counts": dict(sorted(split_counts.items())),
        "activity_image_counts": dict(sorted(activity_counts.items())),
        "issue_counts": dict(sorted(issue_counts.items())),
        "name_repairs": name_repairs,
        "orphan_label_paths": orphan_labels,
        "invalid_rows": [
            {"image_path": row.image_path, "issues": row.issues}
            for row in rows
            if not row.valid
        ],
    }
    return rows, report


def write_manifest(rows: Iterable[ManifestRow], path: Path) -> None:
    path = path.expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))


def write_report(report: dict[str, object], path: Path) -> None:
    path = path.expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit CAUCAFall and build a subject-disjoint CSV manifest."
    )
    parser.add_argument(
        "--dataset-root",
        type=Path,
        default=DEFAULT_DATASET_ROOT,
        help="Extracted CAUCAFall folder (default: ai_pipeline/data/raw/caucafall/extracted)",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help="Output CSV manifest path",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT,
        help="Output JSON audit report path",
    )
    parser.add_argument(
        "--check-images",
        action="store_true",
        help="Decode every PNG with OpenCV to detect unreadable images",
    )
    parser.add_argument(
        "--fail-on-invalid",
        action="store_true",
        help="Exit with status 2 when invalid rows remain",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    last_reported = 0

    def show_progress(current: int, total: int) -> None:
        nonlocal last_reported
        if args.check_images and (current - last_reported >= 2500 or current == total):
            print(f"Checked images: {current}/{total}", flush=True)
            last_reported = current

    rows, report = audit_dataset(
        args.dataset_root,
        check_images=args.check_images,
        progress=show_progress,
    )
    write_manifest(rows, args.manifest)
    write_report(report, args.report)

    counts = report["counts"]
    assert isinstance(counts, dict)
    print(f"Dataset root: {report['dataset_root']}")
    print(f"Images: {counts['images']}")
    print(f"Valid rows: {counts['valid_rows']}")
    print(f"Invalid rows: {counts['invalid_rows']}")
    print(f"Manifest: {args.manifest.expanduser().resolve()}")
    print(f"Report: {args.report.expanduser().resolve()}")

    if args.fail_on_invalid and counts["invalid_rows"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
