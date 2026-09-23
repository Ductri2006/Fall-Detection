"""Validate the full train/validation split and publish a no-copy YOLO view.

Test rows are discarded before any of their metadata or files are examined.
Images and annotations remain read-only; Ultralytics may subsequently create
its derived train/val label caches in the existing processed dataset.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path, PurePosixPath

from ..dataset.caucafall_audit import CLASS_NAMES, audit_label, split_for_subject
from ..dataset.caucafall_prepare import relative_file, sha256

REQUIRED = ("subject_id", "activity", "split", "object_count", "class_ids", "valid",
            "processed_image", "processed_label", "image_sha256", "label_sha256")
BASELINE_SPLIT_COUNTS = {"train": 13244, "val": 2125}
BASELINE_CLASS_COUNTS = {"train/nofall": 9101, "train/fall": 4143,
                         "val/nofall": 1421, "val/fall": 704}
_HASH = re.compile(r"[0-9a-fA-F]{64}\Z")


def _prepared_path(value: str, kind: str, split: str, suffix: str) -> PurePosixPath:
    """Require canonical relative paths safe in Windows and line-based lists."""
    if (not isinstance(value, str) or not value
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
            or any(char in value for char in '\\:*?"<>|')):
        raise ValueError("Unsafe prepared path (control characters are forbidden)")
    path = PurePosixPath(value)
    if (path.is_absolute() or path.as_posix() != value or ".." in path.parts
            or len(path.parts) != 3 or path.parts[:2] != (kind, split)
            or path.suffix != suffix or path.name.endswith((".", " "))):
        raise ValueError("Prepared path disagrees with split/type or is not canonical")
    return path


def select_baseline_rows(rows: list[dict[str, str]], *,
                         enforce_counts: bool = True) -> list[dict[str, str]]:
    """Select ALL train/val rows, retaining within-split repeated image hashes.

    No file access occurs here. ``enforce_counts=False`` only relaxes the
    expected full-dataset counts (for isolated tests); all safety checks remain.
    """
    selected = []
    image_names: set[str] = set()
    label_names: set[str] = set()
    hashes: dict[str, str] = {}
    groups: set[tuple[int, int]] = set()
    for original in rows:
        # Deliberately first: even a sentinel test row with no other keys works.
        if original.get("split") == "test":
            continue
        if any(key not in original or not isinstance(original[key], str) for key in REQUIRED):
            raise ValueError("Missing or malformed required train/val manifest fields")
        row = dict(original)
        try:
            subject = int(row["subject_id"])
        except ValueError as exc:
            raise ValueError("Invalid subject ID in prepared manifest") from exc
        split = row["split"]
        if (subject not in range(1, 9) or split not in {"train", "val"}
                or split != split_for_subject(subject)):
            raise ValueError("Subject split violation in prepared manifest")
        if (row["valid"].lower() != "true" or row["object_count"] != "1"
                or row["class_ids"] not in {"0", "1"}
                or row.get("issues", "") or row.get("image_readable", "true").lower() == "false"):
            raise ValueError("Expected one valid annotated object of class 0 or 1")
        cls = int(row["class_ids"])
        if ("subject" in row and row["subject"] != f"Subject.{subject}") or (
                "class_name" in row and row["class_name"] != CLASS_NAMES[cls]):
            raise ValueError("Subject/class metadata disagrees with manifest")
        image = _prepared_path(row["processed_image"], "images", split, ".png")
        label = _prepared_path(row["processed_label"], "labels", split, ".txt")
        if image.stem != label.stem:
            raise ValueError("Image and label stems differ")
        # Stage 5.2 creates globally unique basenames, including across splits.
        for path, seen, kind in ((image, image_names, "image"), (label, label_names, "label")):
            key = path.name.casefold()
            if key in seen:
                raise ValueError(f"Duplicate {kind} filename in prepared manifest")
            seen.add(key)
        for field in ("image_sha256", "label_sha256"):
            if _HASH.fullmatch(row[field]) is None:
                raise ValueError(f"Malformed SHA256 in {field}")
        digest = row["image_sha256"].lower()
        if digest in hashes and hashes[digest] != split:
            raise ValueError("Exact duplicate image crosses train/val splits")
        hashes[digest] = split
        groups.add((subject, cls))
        selected.append(row)
    if groups != {(subject, cls) for subject in range(1, 9) for cls in (0, 1)}:
        raise ValueError("Baseline requires both classes for all subjects 1-8")
    selected.sort(key=lambda row: (row["split"], int(row["subject_id"]), row["processed_image"]))
    if enforce_counts:
        split_counts = dict(Counter(row["split"] for row in selected))
        class_counts = dict(Counter(f"{r['split']}/{CLASS_NAMES[int(r['class_ids'])]}" for r in selected))
        if split_counts != BASELINE_SPLIT_COUNTS or class_counts != BASELINE_CLASS_COUNTS:
            raise ValueError("Full baseline split/class counts differ from verified Stage 5.2 dataset")
    return selected


def baseline_summary(rows: list[dict[str, str]]) -> dict:
    """Summarize selected rows; repeated frames are reported, never removed."""
    rows = select_baseline_rows(rows, enforce_counts=False)
    duplicates = Counter((r["split"], r["image_sha256"].lower()) for r in rows)
    by_split = {split: sum(count - 1 for (part, _), count in duplicates.items() if part == split)
                for split in ("train", "val")}
    return {
        "total_images": len(rows),
        "split_counts": dict(Counter(r["split"] for r in rows)),
        "classes": dict(CLASS_NAMES),
        "split_class_counts": dict(sorted(Counter(
            f"{r['split']}/{CLASS_NAMES[int(r['class_ids'])]}" for r in rows).items())),
        "subject_class_counts": dict(sorted(Counter(
            f"S{r['subject_id']}/{CLASS_NAMES[int(r['class_ids'])]}" for r in rows).items())),
        "subjects_by_split": {split: sorted({int(r["subject_id"]) for r in rows if r["split"] == split})
                              for split in ("train", "val")},
        "test_images_used": 0,
        "within_split_duplicate_images": sum(by_split.values()),
        "within_split_duplicate_groups": sum(count > 1 for count in duplicates.values()),
        "duplicate_images_by_split": by_split,
        "cross_split_exact_duplicates": 0,
        "selection": "All train/val rows; within-split exact repeats retained; test untouched",
    }


def _resolved_pair(root: Path, row: dict[str, str]) -> tuple[Path, Path]:
    # Even an internal symlink must not redirect a selected train/val path to
    # a different split (especially test). Validate before opening any file.
    for field in ("processed_image", "processed_label"):
        candidate = root / row[field]
        if candidate.resolve() != candidate:
            raise ValueError(f"Prepared path redirects through a symlink: {row[field]}")
    image = relative_file(root, row["processed_image"], ".png")
    label = relative_file(root, row["processed_label"], ".txt")
    # Ultralytics can prefer stale .npy data even when cache=False.
    if image.with_suffix(".npy").exists() or (root / row["processed_image"]).with_suffix(".npy").exists():
        raise ValueError(f"Unexpected .npy sidecar for chosen image: {row['processed_image']}")
    return image, label


def verify_training_files(root: Path, rows: list[dict[str, str]], *, decode: bool = True) -> dict:
    """Read-only train/val SHA256, annotation and optional RGB decode checks."""
    rows = select_baseline_rows(rows, enforce_counts=False)
    root = root.resolve()
    if decode:
        import cv2
    byte_counts: Counter[str] = Counter()
    for row in rows:
        image, label = _resolved_pair(root, row)
        for path, field in ((image, "image_sha256"), (label, "label_sha256")):
            if sha256(path) != row[field].lower():
                raise ValueError(f"Source changed since Stage 5.2: {row['processed_image']} ({field})")
            byte_counts[row["split"]] += path.stat().st_size
        checked = audit_label(label)
        if (checked.issues or checked.object_count != 1
                or checked.class_ids != (int(row["class_ids"]),)):
            raise ValueError(f"Annotation content disagrees with manifest: {row['processed_label']}")
        if decode:
            image_data = cv2.imread(str(image), cv2.IMREAD_COLOR)
            if image_data is None or image_data.shape != (480, 720, 3):
                raise ValueError(f"Expected readable CAUCAFall RGB image at 720x480: {row['processed_image']}")
    return {**baseline_summary(rows), "verified_pairs": len(rows),
            "decoded_images": len(rows) if decode else 0, "hashes_verified": True,
            "labels_verified": True, "bytes_verified": sum(byte_counts.values()),
            "bytes_by_split": dict(byte_counts), "source_writes": 0}


def write_training_view(root: Path, rows: list[dict[str, str]], destination: Path) -> dict:
    """Create an exclusive run-local list/YAML view without copying any images.

    Call ``verify_training_files`` first for complete integrity verification.
    This function rechecks path existence/safety but does not repeat image
    hashing/decoding. No test key or test path is written to the YOLO YAML.
    """
    import yaml

    rows = select_baseline_rows(rows, enforce_counts=False)
    root = root.resolve()
    destination = destination.resolve()
    if destination.is_relative_to(root) or root.is_relative_to(destination):
        raise ValueError("Training view must not overlap the processed dataset")
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite training view: {destination}")
    lists: dict[str, list[str]] = {"train": [], "val": []}
    for row in rows:
        image, _ = _resolved_pair(root, row)
        # Check resolved roots too: arbitrary directories can contain newlines.
        image_text = image.as_posix()
        if "\n" in image_text or "\r" in image_text:
            raise ValueError("Resolved image path contains a forbidden line separator")
        lists[row["split"]].append(image_text)
    destination.mkdir(parents=True, exist_ok=False)
    for split, paths in lists.items():
        (destination / f"{split}.txt").write_text("\n".join(paths) + "\n", encoding="utf-8", newline="\n")
    yaml_path = destination / "caucafall_baseline.yaml"
    yaml_path.write_text(yaml.safe_dump({"path": destination.as_posix(), "train": "train.txt",
                                        "val": "val.txt", "names": CLASS_NAMES}, sort_keys=False), encoding="utf-8")
    manifest = destination / "selected_manifest.csv"
    fields = list(REQUIRED) + sorted(set().union(*(row.keys() for row in rows)) - set(REQUIRED))
    with manifest.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    report = {**baseline_summary(rows), "dataset_root": root.as_posix(),
              "view_root": destination.as_posix(), "yaml_path": yaml_path.as_posix(),
              "manifest_sha256": sha256(manifest), "yaml_sha256": sha256(yaml_path),
              "list_sha256": {split: sha256(destination / f"{split}.txt") for split in lists},
              "copied_bytes": 0, "image_copies": 0, "label_copies": 0, "source_writes": 0,
              "cache_policy": "Only derived processed labels/train.cache and labels/val.cache may be rebuilt by Ultralytics"}
    (destination / "training_view_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
