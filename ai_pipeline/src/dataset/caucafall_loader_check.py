"""Load every prepared split with installed Ultralytics; no model or training."""

from __future__ import annotations

import argparse
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .caucafall_prepare import DEFAULT_OUTPUT, OUTPUT_FIELDS, SPLITS, read_csv, write_json


def check_loader(output: Path) -> dict:
    import numpy as np
    import yaml
    import ultralytics
    from ultralytics.data.dataset import YOLODataset

    output = output.resolve()
    data = yaml.safe_load((output / "caucafall.yaml").read_text(encoding="utf-8"))
    if Path(data["path"]).resolve() != output or data["names"] != {0: "nofall", 1: "fall"}:
        raise ValueError("YAML root or class names do not match the prepared dataset")
    rows = read_csv(output / "prepared_manifest.csv", OUTPUT_FIELDS)
    report = {"status": "complete", "ultralytics_version": ultralytics.__version__,
              "model_loaded": False, "training_started": False, "network_required": False,
              "image_cache": False, "label_cache_files": True, "splits": {}}
    for split in SPLITS:
        if data[split] != f"images/{split}":
            raise ValueError(f"Unexpected YAML split path: {split}")
        # Inputs have already passed the preparer's filesystem/hash checks.
        # Lexical Windows path normalization avoids 60,000 redundant disk lookups.
        expected = {os.path.normcase(os.path.abspath(output / row["processed_image"])): row
                    for row in rows if row["split"] == split}
        dataset = YOLODataset(img_path=str(output / data[split]), data=data, imgsz=640,
                              augment=False, cache=False, batch_size=2, rect=False,
                              prefix=f"{split}: ")
        actual_paths = {os.path.normcase(os.path.abspath(path)) for path in dataset.im_files}
        if actual_paths != set(expected) or len(dataset) != len(expected):
            raise ValueError(f"Ultralytics skipped or duplicated images in {split}")
        class_counts: Counter[str] = Counter()
        for label in dataset.labels:
            row = expected[os.path.normcase(os.path.abspath(label["im_file"]))]
            classes = tuple(int(value) for value in label["cls"].flatten())
            if classes != tuple(int(value) for value in row["class_ids"].split(",")):
                raise ValueError(f"Ultralytics labels do not match manifest: {row['processed_image']}")
            if len(label["bboxes"]) != int(row["object_count"]) or not np.isfinite(label["bboxes"]).all():
                raise ValueError(f"Invalid boxes loaded for {row['processed_image']}")
            class_counts.update(data["names"][value] for value in classes)
        indices = [0, len(dataset) // 2]
        batch = YOLODataset.collate_fn([dataset[index] for index in indices])
        if tuple(batch["img"].shape) != (2, 3, 640, 640):
            raise ValueError(f"Unexpected batch shape in {split}: {batch['img'].shape}")
        report["splits"][split] = {"images_loaded": len(dataset), "object_class_counts": dict(class_counts),
                                   "batch_shape": list(batch["img"].shape), "sample_indices": indices}
        del dataset, batch
    report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(output / "loader_check_report.json", report)
    return report


def main() -> int:
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        print(json.dumps(check_loader(args.output), indent=2))
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
