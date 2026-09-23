"""Prepare a verified YOLO dataset from the Stage 5.1 manifest, without training.

Raw files are read only. Independent copies are built in a new staging folder;
the final destination is published only after all integrity checks pass.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable, Sequence

from .caucafall_audit import (
    AI_PIPELINE_ROOT, CLASS_NAMES, DEFAULT_DATASET_ROOT, DEFAULT_MANIFEST,
    MANIFEST_FIELDS, audit_label, locate_dataset_root, split_for_subject,
    stems_are_repairable,
)

DEFAULT_OUTPUT = AI_PIPELINE_ROOT / "data" / "processed" / "caucafall_yolo"
SPLITS = ("train", "val", "test")
OUTPUT_FIELDS = (*MANIFEST_FIELDS, "processed_image", "processed_label",
                 "image_sha256", "source_label_sha256", "label_sha256")
Progress = Callable[[str, int, int], None]


@dataclass(frozen=True)
class Item:
    row: dict[str, str]
    image: Path
    label: Path
    image_out: str
    label_out: str


@dataclass(frozen=True)
class Plan:
    root: Path
    manifest: Path
    manifest_hash: str
    items: list[Item]
    excluded: list[dict[str, str]]
    copy_bytes: int


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def relative_file(root: Path, value: str, suffix: str) -> Path:
    """Reject absolute, escaping, symlink-escaping and malformed manifest paths."""
    path = PurePosixPath(value)
    if (not value or "\\" in value or ":" in value or path.is_absolute()
            or ".." in path.parts or path.suffix.lower() != suffix):
        raise ValueError(f"Unsafe or unexpected path: {value!r}")
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError(f"Missing file or path outside dataset: {value}")
    return resolved


def slug(value: str) -> str:
    result = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    if not result:
        raise ValueError(f"Cannot create a safe filename from {value!r}")
    return result


def read_csv(path: Path, required: Sequence[str]) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not set(required).issubset(reader.fieldnames or []):
            raise ValueError(f"Missing required columns in {path}")
        rows = list(reader)
    if not rows or any(None in row or any(v is None for v in row.values()) for row in rows):
        raise ValueError(f"Empty or malformed CSV: {path}")
    return rows


def plan_dataset(dataset_root: Path, manifest: Path, *, progress: Progress | None = None) -> Plan:
    root = locate_dataset_root(dataset_root)
    manifest = manifest.resolve()
    manifest_hash = sha256(manifest)
    rows = read_csv(manifest, MANIFEST_FIELDS)
    items: list[Item] = []
    excluded: list[dict[str, str]] = []
    images_seen: set[str] = set()
    labels_seen: set[str] = set()
    names_seen: set[str] = set()
    copy_bytes = 0
    for row_number, row in enumerate(rows, 1):
        if progress and (row_number % 1000 == 0 or row_number == len(rows)):
            progress("preflight", row_number, len(rows))
        valid = row["valid"].lower()
        if valid not in {"true", "false"}:
            raise ValueError(f"Invalid boolean for {row['image_path']}: {valid}")
        subject_id = int(row["subject_id"])
        if row["split"] != split_for_subject(subject_id):
            raise ValueError(f"Subject split violation: {row['image_path']}")
        image_parts = PurePosixPath(row["image_path"]).parts
        if (len(image_parts) != 3 or image_parts[0] != f"Subject.{subject_id}"
                or row["subject"] != image_parts[0] or row["activity"] != image_parts[1]):
            raise ValueError(f"Subject/activity does not match image path: {row['image_path']}")
        image_key = row["image_path"].casefold()
        if image_key in images_seen:
            raise ValueError(f"Duplicate source image: {row['image_path']}")
        images_seen.add(image_key)
        if valid == "false":
            excluded.append({"image_path": row["image_path"], "issues": row["issues"] or "manifest_invalid"})
            continue
        if row["issues"] or row["image_readable"].lower() == "false":
            raise ValueError(f"Valid row has unresolved issues: {row['image_path']}")
        image = relative_file(root, row["image_path"], ".png")
        label = relative_file(root, row["label_path"], ".txt")
        if image.parent != label.parent:
            raise ValueError(f"Image and label are from different activities: {image.name}")
        status = row["pairing_status"]
        if not ((status == "exact" and image.stem.casefold() == label.stem.casefold())
                or (status == "repaired_name" and stems_are_repairable(image.stem, label.stem))):
            raise ValueError(f"Unexpected manifest pairing: {image.name} / {label.name}")
        label_key = str(label).casefold()
        if label_key in labels_seen:
            raise ValueError(f"Label reused by more than one image: {label}")
        labels_seen.add(label_key)
        checked = audit_label(label)
        expected_classes = tuple(int(value) for value in row["class_ids"].split(","))
        if (checked.issues or checked.object_count != int(row["object_count"])
                or checked.class_ids != expected_classes):
            raise ValueError(f"Invalid or changed label since audit: {label}")
        name = f"subject{subject_id:02d}_{slug(row['activity'])}_{slug(image.stem)}"
        if name.casefold() in names_seen:
            raise ValueError(f"Output filename collision: {name}")
        names_seen.add(name.casefold())
        split = row["split"]
        items.append(Item(row, image, label, f"images/{split}/{name}.png", f"labels/{split}/{name}.txt"))
        copy_bytes += image.stat().st_size + label.stat().st_size
    if {item.row["split"] for item in items} != set(SPLITS):
        raise ValueError("Every split must contain at least one valid pair")
    if sha256(manifest) != manifest_hash:
        raise ValueError("Manifest changed during preflight; run again")
    return Plan(root, manifest, manifest_hash, items, excluded, copy_bytes)


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def verify_prepared(plan: Plan, output: Path, *, yaml_root: Path | None = None,
                    progress: Progress | None = None) -> dict:
    """Read-only verification of every output pair, source hash and decoded image."""
    import cv2
    import yaml

    output = output.resolve()
    if sha256(plan.manifest) != plan.manifest_hash:
        raise ValueError("Source manifest changed during preparation")
    config = yaml.safe_load((output / "caucafall.yaml").read_text(encoding="utf-8"))
    expected_config = {"path": (yaml_root or output).as_posix(),
                       **{split: f"images/{split}" for split in SPLITS}, "names": CLASS_NAMES}
    if config != expected_config:
        raise ValueError("Unexpected YOLO configuration")
    rows = read_csv(output / "prepared_manifest.csv", OUTPUT_FIELDS)
    indexed = {row["processed_image"]: row for row in rows}
    if len(indexed) != len(rows) or set(indexed) != {item.image_out for item in plan.items}:
        raise ValueError("Prepared manifest does not match the source manifest")
    expected_images = {item.image_out for item in plan.items}
    expected_labels = {item.label_out for item in plan.items}
    actual_images = {p.relative_to(output).as_posix() for p in (output / "images").rglob("*") if p.is_file()}
    # Ultralytics creates these three metadata caches when loading labels.
    allowed_caches = {output / "labels" / f"{split}.cache" for split in SPLITS}
    actual_labels = {p.relative_to(output).as_posix() for p in (output / "labels").rglob("*")
                     if p.is_file() and p not in allowed_caches}
    if actual_images != expected_images or actual_labels != expected_labels:
        raise ValueError("Missing or extra images/labels in processed dataset")
    hashes: dict[str, tuple[str, str]] = {}
    duplicate_images = 0
    resolutions: Counter[str] = Counter()
    class_counts = {split: Counter() for split in SPLITS}
    for i, item in enumerate(plan.items, 1):
        row = indexed[item.image_out]
        if any(row[key] != item.row[key] for key in MANIFEST_FIELDS) or row["processed_label"] != item.label_out:
            raise ValueError(f"Prepared metadata was altered: {item.image_out}")
        image = relative_file(output, item.image_out, ".png")
        label = relative_file(output, item.label_out, ".txt")
        if image.samefile(item.image) or label.samefile(item.label):
            raise ValueError("Processed data must be independent copies, not links to raw")
        image_hash = sha256(image)
        if image_hash != row["image_sha256"] or sha256(item.image) != image_hash:
            raise ValueError(f"Source/output image hash mismatch: {item.image_out}")
        if sha256(item.label) != row["source_label_sha256"] or sha256(label) != row["label_sha256"]:
            raise ValueError(f"Source/output label changed: {item.label_out}")
        split = row["split"]
        prior = hashes.get(image_hash)
        if prior:
            if prior[0] != split:
                raise ValueError(f"Exact duplicate image crosses splits: {prior[1]} / {item.image_out}")
            duplicate_images += 1
        hashes[image_hash] = (split, item.image_out)
        decoded = cv2.imread(str(image), cv2.IMREAD_COLOR)
        if decoded is None or min(decoded.shape[:2]) < 10:
            raise ValueError(f"Unreadable or too-small image: {image}")
        height, width = decoded.shape[:2]
        resolutions[f"{width}x{height}"] += 1
        checked = audit_label(label)
        if (checked.issues or checked.object_count != int(row["object_count"])
                or checked.class_ids != tuple(int(v) for v in row["class_ids"].split(","))):
            raise ValueError(f"Prepared label invalid: {label}")
        class_counts[split].update(CLASS_NAMES[c] for c in checked.class_ids)
        if progress and (i % 1000 == 0 or i == len(plan.items)):
            progress("verify", i, len(plan.items))
    for split, counts in class_counts.items():
        if set(counts) != set(CLASS_NAMES.values()):
            raise ValueError(f"Split {split} does not contain both classes")
    return {"verified_pairs": len(rows), "decoded_images": len(rows),
            "source_and_output_hashes_verified": True, "independent_copies_verified": True,
            "cross_split_exact_duplicates": 0, "within_split_duplicate_images": duplicate_images,
            "resolutions": dict(resolutions),
            "object_class_counts_by_split": {k: dict(v) for k, v in class_counts.items()}}


def make_previews(output: Path, items: list[Item]) -> list[str]:
    """Draw deterministic QA contact sheets; never change training images."""
    import cv2
    from PIL import Image, ImageDraw

    (output / "previews").mkdir()
    paths: list[str] = []
    for split in SPLITS:
        selected: list[Item] = []
        for class_id in CLASS_NAMES:
            groups: dict[tuple[str, str], list[Item]] = {}
            for item in items:
                if item.row["split"] == split and str(class_id) in item.row["class_ids"].split(","):
                    groups.setdefault((item.row["activity"], item.row["subject"]), []).append(item)
            keys = sorted(groups)
            for index in sorted({0, len(keys) // 2, len(keys) - 1}):
                group = groups[keys[index]]
                selected.append(group[len(group) // 2])
        sheet = Image.new("RGB", (1440, 720), "#18202c")
        draw = ImageDraw.Draw(sheet)
        for index, item in enumerate(selected):
            image = cv2.imread(str(output / item.image_out))
            height, width = image.shape[:2]
            for line in (output / item.label_out).read_text(encoding="utf-8").splitlines():
                cls, xc, yc, bw, bh = map(float, line.split())
                color = (0, 70, 255) if int(cls) == 1 else (40, 220, 40)
                p1 = (round((xc - bw / 2) * width), round((yc - bh / 2) * height))
                p2 = (round((xc + bw / 2) * width), round((yc + bh / 2) * height))
                cv2.rectangle(image, p1, p2, color, max(2, width // 300))
                cv2.putText(image, CLASS_NAMES[int(cls)], (max(0, p1[0]), max(18, p1[1] - 5)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
            thumb = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
            thumb.thumbnail((470, 295))
            x, y = (index % 3) * 480, (index // 3) * 360
            sheet.paste(thumb, (x + (480 - thumb.width) // 2, y + 5))
            draw.text((x + 10, y + 305), f"{split} | {item.row['subject']} | {item.row['activity']}", fill="white")
            draw.text((x + 10, y + 325), f"{item.image.name} | {item.row['class_name']}", fill="white")
        relative = f"previews/{split}_labels.jpg"
        sheet.save(output / relative, quality=90)
        paths.append(relative)
    return paths


def prepare_dataset(dataset_root: Path, manifest: Path, output: Path, *,
                    dry_run: bool = False, progress: Progress | None = None) -> dict:
    plan = plan_dataset(dataset_root, manifest, progress=progress)
    output = output.expanduser().resolve()
    if output.is_relative_to(plan.root) or plan.root.is_relative_to(output):
        raise ValueError("Output must not overlap the raw dataset")
    if plan.manifest.is_relative_to(output):
        raise ValueError("Output must not contain the source manifest")
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}; use --verify-only or a new --output")
    ancestor = output.parent
    while not ancestor.exists():
        ancestor = ancestor.parent
    free = shutil.disk_usage(ancestor).free
    reserve = max(1024 ** 3, plan.copy_bytes // 10)
    if free < plan.copy_bytes + reserve:
        raise OSError(f"Insufficient disk space: need {plan.copy_bytes + reserve} bytes, free {free}")
    summary = {"dataset": "CAUCAFall", "stage": "5.2", "status": "dry_run" if dry_run else "building",
               "dataset_root": str(plan.root), "source_manifest": str(plan.manifest),
               "source_manifest_sha256": plan.manifest_hash, "output_root": str(output),
               "valid_pairs": len(plan.items), "excluded_count": len(plan.excluded), "excluded": plan.excluded,
               "estimated_copy_bytes": plan.copy_bytes, "free_bytes_before": free,
               "split_image_counts": dict(Counter(item.row["split"] for item in plan.items)),
               "subjects_by_split": {s: sorted({int(i.row['subject_id']) for i in plan.items if i.row['split'] == s}) for s in SPLITS},
               "repaired_pairs": [{"image_path": i.row["image_path"], "label_path": i.row["label_path"],
                                   "processed_image": i.image_out, "processed_label": i.label_out}
                                  for i in plan.items if i.row["pairing_status"] == "repaired_name"],
               "copy_mode": "independent_copies", "image_transform": "none",
               "label_transform": "UTF-8 without BOM; whitespace/newlines normalized; coordinates and classes unchanged"}
    if dry_run:
        return summary
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f"{output.name}.incomplete-", dir=output.parent))
    try:
        for kind in ("images", "labels"):
            for split in SPLITS:
                (staging / kind / split).mkdir(parents=True)
        rows: list[dict[str, str]] = []
        for index, item in enumerate(plan.items, 1):
            image_hash, label_hash = sha256(item.image), sha256(item.label)
            shutil.copyfile(item.image, staging / item.image_out)
            text = item.label.read_text(encoding="utf-8-sig")
            normalized = "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip()) + "\n"
            label_output = staging / item.label_out
            label_output.write_text(normalized, encoding="utf-8", newline="\n")
            rows.append({**item.row, "processed_image": item.image_out, "processed_label": item.label_out,
                         "image_sha256": image_hash, "source_label_sha256": label_hash,
                         "label_sha256": sha256(label_output)})
            if progress and (index % 1000 == 0 or index == len(plan.items)):
                progress("copy", index, len(plan.items))
        write_csv(staging / "prepared_manifest.csv", rows)
        import yaml
        config = {"path": output.as_posix(), **{split: f"images/{split}" for split in SPLITS}, "names": CLASS_NAMES}
        (staging / "caucafall.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
        summary["verification"] = verify_prepared(plan, staging, yaml_root=output, progress=progress)
        summary["previews"] = make_previews(staging, plan.items)
        summary["status"] = "complete"
        summary["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        write_json(staging / "prepare_report.json", summary)
        # No replace/delete operation: a pre-existing destination is never overwritten.
        if output.exists():
            raise FileExistsError(f"Destination appeared during build: {output}")
        staging.rename(output)
        return summary
    except Exception as exc:
        (staging / "FAILED.txt").write_text(str(exc) + "\n", encoding="utf-8")
        raise RuntimeError(f"Build did not publish a dataset. Partial files retained at {staging}: {exc}") from exc


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-root", type=Path, default=DEFAULT_DATASET_ROOT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Validate manifest and disk space without writing")
    mode.add_argument("--verify-only", action="store_true", help="Recheck existing dataset without writing")
    args = parser.parse_args(argv)

    def progress(phase: str, current: int, total: int) -> None:
        print(f"{phase}: {current}/{total}", flush=True)

    try:
        if args.verify_only:
            plan = plan_dataset(args.dataset_root, args.manifest, progress=progress)
            saved = json.loads((args.output / "prepare_report.json").read_text(encoding="utf-8"))
            if saved.get("status") != "complete" or saved.get("source_manifest_sha256") != plan.manifest_hash:
                raise ValueError("Missing completion status or source manifest changed since build")
            report = verify_prepared(plan, args.output, progress=progress)
        else:
            report = prepare_dataset(args.dataset_root, args.manifest, args.output,
                                     dry_run=args.dry_run, progress=progress)
        print(json.dumps(report, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
