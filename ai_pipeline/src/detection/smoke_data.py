"""Select a small, reproducible CAUCAFall subset without touching test files."""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

from ..dataset.caucafall_audit import CLASS_NAMES, audit_label, split_for_subject
from ..dataset.caucafall_prepare import read_csv, relative_file, sha256

REQUIRED = ("subject_id", "activity", "split", "object_count", "class_ids", "valid",
            "processed_image", "processed_label", "image_sha256", "label_sha256")


@dataclass(frozen=True)
class SmokeConfig:
    seed: int = 42
    epochs: int = 3
    imgsz: int = 640
    batch: int = 2
    workers: int = 0
    train_per_subject_class: int = 20
    val_per_class: int = 40
    lr0: float = 0.001

    def validate(self) -> None:
        bounds = {"seed": (0, 2**31 - 1), "epochs": (1, 5), "imgsz": (320, 640),
                  "batch": (1, 4), "workers": (0, 0),
                  "train_per_subject_class": (1, 40), "val_per_class": (1, 80)}
        for key, (low, high) in bounds.items():
            value = getattr(self, key)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"Smoke-only limit: {key} must be an integer in [{low}, {high}]")
        if self.imgsz % 32 or type(self.lr0) not in (int, float) or not 0 < self.lr0 <= 0.01:
            raise ValueError("imgsz must be divisible by 32; 0 < lr0 <= 0.01")


def load_config(path: Path) -> SmokeConfig:
    import yaml
    with path.open(encoding="utf-8") as stream:
        values = yaml.safe_load(stream)
    if not isinstance(values, dict) or set(values) - set(asdict(SmokeConfig())):
        raise ValueError("Config must be a mapping of known SmokeConfig fields")
    config = SmokeConfig(**values)
    config.validate()
    return config


def select_subset(rows: list[dict[str, str]], config: SmokeConfig) -> list[dict[str, str]]:
    """Balance subject/class, round-robin activities, skip exact image repeats.

    Selection uses annotation class, NOT the activity's name. Non-fall frames
    can occur inside a video whose activity is called 'Fall backwards'.
    Test manifest rows are skipped before inspecting their paths or labels.
    """
    config.validate()
    groups = defaultdict(list)
    names_seen = set()
    for row in rows:
        if row["split"] == "test":
            continue
        subject = int(row["subject_id"])
        split = row["split"]
        if split not in {"train", "val"} or split != split_for_subject(subject):
            raise ValueError("Subject split violation in prepared manifest")
        if row["valid"].lower() != "true" or row["object_count"] != "1" or row["class_ids"] not in {"0", "1"}:
            raise ValueError("Expected one valid annotated object of class 0 or 1 per image")
        if row["processed_image"].casefold() in names_seen:
            raise ValueError("Duplicate image path in manifest")
        names_seen.add(row["processed_image"].casefold())
        groups[subject, int(row["class_ids"])].append(row)
    expected = {(subject, cls) for subject in range(1, 9) for cls in (0, 1)}
    if set(groups) != expected:
        raise ValueError("Smoke subset requires both classes for all subjects 1-8")
    selected = []
    hashes_seen = set()
    for (subject, cls), candidates in sorted(groups.items()):
        activities = defaultdict(list)
        for row in candidates:
            activities[row["activity"]].append(row)
        buckets = []
        for activity in sorted(activities):
            ranked = sorted(activities[activity], key=lambda r: hashlib.sha256(
                f"{config.seed}|{r['processed_image']}".encode()).digest())
            buckets.append(deque(ranked))
        needed = config.train_per_subject_class if subject <= 7 else config.val_per_class
        taken = 0
        while taken < needed and any(buckets):
            for bucket in buckets:
                while bucket and bucket[0]["image_sha256"] in hashes_seen:
                    bucket.popleft()
                if bucket and taken < needed:
                    row = bucket.popleft()
                    hashes_seen.add(row["image_sha256"])
                    selected.append(dict(row))
                    taken += 1
        if taken != needed:
            raise ValueError(f"Not enough unique images for subject {subject}, class {cls}")
    return selected


def subset_summary(rows: list[dict[str, str]]) -> dict:
    return {
        "total_images": len(rows),
        "split_counts": dict(Counter(r["split"] for r in rows)),
        "split_class_counts": dict(sorted(Counter(
            f"{r['split']}/{CLASS_NAMES[int(r['class_ids'])]}" for r in rows).items())),
        "subject_class_counts": dict(sorted(Counter(
            f"S{r['subject_id']}/{CLASS_NAMES[int(r['class_ids'])]}" for r in rows).items())),
        "activity_counts": dict(sorted(Counter(f"{r['split']}/{r['activity']}" for r in rows).items())),
        "test_images_used": 0,
        "selection": "SHA256(seed|path) ranking; round-robin activities per subject/class; unique image hashes",
    }


def build_subset(root: Path, rows: list[dict[str, str]], destination: Path) -> dict:
    """Independent copies keep YOLO caches away from the full prepared dataset."""
    import cv2
    import yaml

    root = root.resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite subset: {destination}")
    destination.mkdir(parents=True)
    copied_bytes = 0
    for row in rows:
        split = row["split"]
        if split not in {"train", "val"}:
            raise ValueError("Test files must never enter a smoke subset")
        for column, kind, suffix, hash_key in (
            ("processed_image", "images", ".png", "image_sha256"),
            ("processed_label", "labels", ".txt", "label_sha256"),
        ):
            relative = PurePosixPath(row[column])
            if relative.parts[:2] != (kind, split) or len(relative.parts) != 3:
                raise ValueError("Prepared path disagrees with split or file type")
            source = relative_file(root, row[column], suffix)
            target = destination / relative
            if sha256(source) != row[hash_key]:
                raise ValueError(f"Source changed since Stage 5.2: {row[column]}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise FileExistsError(f"Subset filename collision: {target.name}")
            shutil.copyfile(source, target)
            if sha256(target) != row[hash_key]:
                raise ValueError(f"Copy verification failed: {target.name}")
            copied_bytes += target.stat().st_size
        if PurePosixPath(row["processed_image"]).stem != PurePosixPath(row["processed_label"]).stem:
            raise ValueError("Image and label stems differ")
        image = cv2.imread(str(destination / row["processed_image"]))
        if image is None or image.shape[:2] != (480, 720):
            raise ValueError("Expected readable CAUCAFall RGB image at 720x480")
        label = audit_label(destination / row["processed_label"])
        if label.issues or label.object_count != 1 or label.class_ids != (int(row["class_ids"]),):
            raise ValueError("Annotation content disagrees with manifest")
    with (destination / "subset_manifest.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (destination / "caucafall_smoke.yaml").open("w", encoding="utf-8") as stream:
        yaml.safe_dump({"path": destination.resolve().as_posix(), "train": "images/train",
                        "val": "images/val", "names": CLASS_NAMES}, stream, sort_keys=False)
    report = {**subset_summary(rows), "copied_bytes": copied_bytes,
              "manifest_sha256": sha256(destination / "subset_manifest.csv")}
    (destination / "subset_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
