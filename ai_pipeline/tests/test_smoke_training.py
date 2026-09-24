from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import yaml

from ai_pipeline.src.dataset.caucafall_prepare import sha256
from ai_pipeline.src.detection.smoke_data import (
    SmokeConfig, build_subset, load_config, select_subset, subset_summary,
)
from ai_pipeline.src.detection.smoke_train import check_table_backend, ensure_weights, main, read_training_results


def manifest_rows():
    rows = []
    for subject in range(1, 9):
        split = "train" if subject <= 7 else "val"
        for cls in (0, 1):
            for activity in ("activity_a", "activity_b"):
                for index in range(3):
                    name = f"s{subject}_{cls}_{activity}_{index}"
                    rows.append({"subject_id": str(subject), "activity": activity, "split": split,
                                 "object_count": "1", "class_ids": str(cls), "valid": "True",
                                 "processed_image": f"images/{split}/{name}.png",
                                 "processed_label": f"labels/{split}/{name}.txt",
                                 "image_sha256": name, "label_sha256": "unused"})
    return rows


class SmokeSelectionTest(unittest.TestCase):
    def setUp(self):
        self.rows = manifest_rows()
        self.config = SmokeConfig(train_per_subject_class=2, val_per_class=2)

    def test_reproducible_independent_of_manifest_order(self):
        first = select_subset(self.rows, self.config)
        self.assertEqual(first, select_subset(list(reversed(self.rows)), self.config))
        self.assertNotEqual(first, select_subset(self.rows, replace(self.config, seed=123)))

    def test_balanced_split_subject_class_and_activity(self):
        selected = select_subset(self.rows, self.config)
        report = subset_summary(selected)
        self.assertEqual({"train": 28, "val": 4}, report["split_counts"])
        self.assertEqual({"train/nofall": 14, "train/fall": 14, "val/nofall": 2, "val/fall": 2},
                         report["split_class_counts"])
        for subject in range(1, 9):
            for cls in ("0", "1"):
                part = [r for r in selected if r["subject_id"] == str(subject) and r["class_ids"] == cls]
                self.assertEqual({"activity_a", "activity_b"}, {r["activity"] for r in part})

    def test_test_rows_are_skipped_without_opening_or_parsing_their_paths(self):
        self.rows.append({"split": "test", "processed_image": "NEVER_OPEN_THIS"})
        self.assertEqual(32, len(select_subset(self.rows, self.config)))

    def test_subject_leakage_rejected(self):
        self.rows[0]["split"] = "val"
        with self.assertRaisesRegex(ValueError, "Subject split"):
            select_subset(self.rows, self.config)

    def test_duplicates_avoided_and_insufficient_unique_images_rejected(self):
        for row in self.rows:
            row["image_sha256"] = f"s{row['subject_id']}_{row['class_ids']}"
        with self.assertRaisesRegex(ValueError, "Not enough unique"):
            select_subset(self.rows, self.config)
        selected = select_subset(self.rows, replace(self.config, train_per_subject_class=1, val_per_class=1))
        self.assertEqual(16, len({r["image_sha256"] for r in selected}))

    def test_missing_class_bad_annotation_and_duplicate_paths_rejected(self):
        with self.assertRaisesRegex(ValueError, "both classes"):
            select_subset([r for r in self.rows if r["subject_id"] != "8"], self.config)
        for field, value in (("class_ids", "2"), ("valid", "False"), ("object_count", "2")):
            rows = manifest_rows()
            rows[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                select_subset(rows, self.config)
        with self.assertRaisesRegex(ValueError, "Duplicate image path"):
            select_subset(self.rows + [dict(self.rows[0])], self.config)

    def test_safety_limits(self):
        for field, value in (("epochs", 100), ("batch", 16), ("workers", 4), ("imgsz", 641),
                             ("train_per_subject_class", 999), ("val_per_class", 0),
                             ("lr0", float("nan")), ("seed", True)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                replace(self.config, **{field: value}).validate()

    def test_missing_windows_architecture_has_actionable_error(self):
        with patch("ai_pipeline.src.detection.smoke_train.os.name", "nt"), \
                patch("ai_pipeline.src.detection.smoke_train.platform.machine", return_value=""):
            with self.assertRaisesRegex(RuntimeError, "PROCESSOR_ARCHITECTURE"):
                check_table_backend()

    def test_polars_checkpoint_table_backend_works(self):
        self.assertTrue(check_table_backend())


class SmokeArtifactsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "prepared"
        self.output = self.base / "subset"
        self.config = SmokeConfig(train_per_subject_class=1, val_per_class=1)
        self.rows = select_subset(manifest_rows(), self.config)
        for index, row in enumerate(self.rows):
            image, label = (self.root / row[key] for key in ("processed_image", "processed_label"))
            image.parent.mkdir(parents=True, exist_ok=True)
            label.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(image), np.full((480, 720, 3), index + 1, dtype=np.uint8))
            label.write_text(f"{row['class_ids']} 0.5 0.5 0.4 0.6\n", encoding="utf-8")
            row.update(image_sha256=sha256(image), label_sha256=sha256(label))

    def test_copies_verified_no_test_yaml_and_sources_unchanged(self):
        before = {p: sha256(p) for p in self.root.rglob("*") if p.is_file()}
        report = build_subset(self.root, self.rows, self.output)
        self.assertEqual(16, report["total_images"])
        self.assertEqual(0, report["test_images_used"])
        self.assertGreater(report["copied_bytes"], 0)
        self.assertEqual(before, {p: sha256(p) for p in before})
        data = yaml.safe_load((self.output / "caucafall_smoke.yaml").read_text(encoding="utf-8"))
        self.assertNotIn("test", data)
        self.assertEqual({0: "nofall", 1: "fall"}, data["names"])
        for row in self.rows:
            self.assertFalse((self.output / row["processed_image"]).samefile(self.root / row["processed_image"]))
        with self.assertRaises(FileExistsError):
            build_subset(self.root, self.rows, self.output)

    def test_tampered_source_rejected(self):
        (self.root / self.rows[0]["processed_label"]).write_text("1 0.2 0.2 0.1 0.1\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Source changed"):
            build_subset(self.root, self.rows, self.output)

    def test_path_traversal_rejected(self):
        self.rows[0]["processed_image"] = "images/train/../../outside.png"
        with self.assertRaises(ValueError):
            build_subset(self.root, self.rows, self.output)

    def test_test_file_rejected(self):
        self.rows[0]["split"] = "test"
        with self.assertRaisesRegex(ValueError, "Test files"):
            build_subset(self.root, self.rows, self.output)

    def test_invalid_annotation_rejected_even_when_hash_matches(self):
        label = self.root / self.rows[0]["processed_label"]
        label.write_text("9 0.5 0.5 0.2 0.2\n", encoding="utf-8")
        self.rows[0]["label_sha256"] = sha256(label)
        with self.assertRaisesRegex(ValueError, "Annotation content"):
            build_subset(self.root, self.rows, self.output)

    def test_dry_run_has_no_outputs(self):
        manifest = self.root / "prepared_manifest.csv"
        with manifest.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(self.rows[0]))
            writer.writeheader()
            writer.writerows(self.rows)
        config = self.base / "config.yaml"
        config.write_text("train_per_subject_class: 1\nval_per_class: 1\n", encoding="utf-8")
        captured = io.StringIO()
        with redirect_stdout(captured):
            code = main(["--config", str(config), "--dataset", str(self.root),
                         "--output", str(self.output), "--dry-run"])
        self.assertEqual(0, code)
        self.assertFalse(self.output.exists())
        self.assertEqual("planned", json.loads(captured.getvalue())["status"])

    def test_unknown_config_and_wrong_weights_rejected(self):
        config = self.base / "bad.yaml"
        config.write_text("epoch: 3\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "known SmokeConfig"):
            load_config(config)
        model = self.base / "model.pt"
        with self.assertRaises(FileNotFoundError):
            ensure_weights(model, download=False)
        model.write_bytes(b"not a trusted model")
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            ensure_weights(model, download=False)

    def test_incomplete_and_nonfinite_training_results_rejected(self):
        result = self.base / "results.csv"
        result.write_text("epoch,train/box_loss\n1,nan\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "requested epochs"):
            read_training_results(result, 3)
        with self.assertRaisesRegex(ValueError, "non-finite"):
            read_training_results(result, 1)


if __name__ == "__main__":
    unittest.main()
