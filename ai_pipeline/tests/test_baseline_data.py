from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import yaml

from ai_pipeline.src.dataset.caucafall_prepare import sha256
from ai_pipeline.src.detection.baseline_data import (
    baseline_summary, select_baseline_rows, verify_training_files, write_training_view,
)


def rows_fixture():
    rows = []
    for subject in range(1, 9):
        split = "train" if subject <= 7 else "val"
        for cls in (0, 1):
            name = f"subject{subject:02d}_activity_{cls}"
            rows.append({"subject_id": str(subject), "activity": "activity", "split": split,
                         "object_count": "1", "class_ids": str(cls), "valid": "True",
                         "processed_image": f"images/{split}/{name}.png",
                         "processed_label": f"labels/{split}/{name}.txt",
                         "image_sha256": hashlib.sha256(name.encode()).hexdigest(),
                         "label_sha256": hashlib.sha256(str(cls).encode()).hexdigest()})
    return rows


class BaselineSelectionTest(unittest.TestCase):
    def test_full_counts_enforced_by_default(self):
        with self.assertRaisesRegex(ValueError, "Full baseline"):
            select_baseline_rows(rows_fixture())

    def test_sorted_independent_copies_and_test_sentinel(self):
        rows = rows_fixture()
        selected = select_baseline_rows(rows + [{"split": "test"}], enforce_counts=False)
        self.assertEqual(selected, select_baseline_rows(list(reversed(rows)), enforce_counts=False))
        self.assertEqual(16, len(selected))
        selected[0]["activity"] = "changed"
        self.assertEqual("activity", rows[0]["activity"])

    def test_within_split_duplicates_kept_and_reported(self):
        rows = rows_fixture()
        rows[1]["image_sha256"] = rows[0]["image_sha256"]
        selected = select_baseline_rows(rows, enforce_counts=False)
        report = baseline_summary(selected)
        self.assertEqual(16, len(selected))
        self.assertEqual(1, report["within_split_duplicate_images"])
        self.assertEqual(1, report["within_split_duplicate_groups"])
        self.assertEqual({"train": 1, "val": 0}, report["duplicate_images_by_split"])

    def test_cross_split_identical_hashes_rejected_case_insensitively(self):
        rows = rows_fixture()
        rows[-1]["image_sha256"] = rows[0]["image_sha256"].upper()
        with self.assertRaisesRegex(ValueError, "crosses"):
            select_baseline_rows(rows, enforce_counts=False)

    def test_bad_hash_and_metadata_rejected(self):
        for key, value in (("image_sha256", "a" * 63), ("label_sha256", "z" * 64),
                           ("image_sha256", "a" * 64 + "\n"), ("split", "val"),
                           ("subject_id", "9"), ("subject_id", "not-an-id"),
                           ("object_count", "2"), ("class_ids", "0,1"), ("valid", "false"),
                           ("issues", "bad-box"), ("class_name", "other")):
            with self.subTest(key=key, value=value):
                rows = rows_fixture()
                rows[0][key] = value
                with self.assertRaises(ValueError):
                    select_baseline_rows(rows, enforce_counts=False)
        with self.assertRaisesRegex(ValueError, "both classes"):
            select_baseline_rows(rows_fixture()[:-1], enforce_counts=False)

    def test_unsafe_mismatched_and_noncanonical_paths_rejected(self):
        values = ("/images/train/x.png", "C:/images/train/x.png", "images/val/x.png",
                  "images/train/../x.png", "images\\train\\x.png", "images/train/x\ny.png",
                  "images/train/x\ry.png", "images/train/x.png\n", "images/train/x?.png",
                  "images//train/x.png", "images/train/./x.png", "images/train/x.jpg",
                  "images/train/x.png")  # final case has a mismatched label stem
        for value in values:
            with self.subTest(value=value):
                rows = rows_fixture()
                rows[0]["processed_image"] = value
                with self.assertRaises(ValueError):
                    select_baseline_rows(rows, enforce_counts=False)

    def test_duplicate_names_rejected(self):
        rows = rows_fixture()
        with self.assertRaisesRegex(ValueError, "Duplicate image"):
            select_baseline_rows(rows + [dict(rows[0])], enforce_counts=False)


class BaselineFilesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "prepared"
        self.destination = self.base / "run" / "dataset"
        self.rows = rows_fixture()
        for index, row in enumerate(self.rows):
            image, label = (self.root / row[field] for field in ("processed_image", "processed_label"))
            image.parent.mkdir(parents=True, exist_ok=True)
            label.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(image), np.full((480, 720, 3), index + 1, np.uint8))
            label.write_text(f"{row['class_ids']} 0.5 0.5 0.4 0.6\n", encoding="utf-8")
            row.update(image_sha256=sha256(image), label_sha256=sha256(label))

    def test_verify_train_val_only_and_no_source_changes(self):
        before = {p: sha256(p) for p in self.root.rglob("*") if p.is_file()}
        # A malformed, nonexistent test path must not be parsed or opened.
        report = verify_training_files(self.root, self.rows + [{"split": "test", "processed_image": "/NEVER_OPEN"}])
        self.assertEqual(16, report["verified_pairs"])
        self.assertEqual(16, report["decoded_images"])
        self.assertEqual({"train": 14, "val": 2}, report["split_counts"])
        self.assertEqual(sum(p.stat().st_size for p in before), report["bytes_verified"])
        self.assertEqual(0, report["test_images_used"])
        self.assertEqual(before, {p: sha256(p) for p in before})

    def test_skip_decode_still_verifies_hashes_and_labels(self):
        with patch("cv2.imread", side_effect=AssertionError("decode was requested")):
            report = verify_training_files(self.root, self.rows, decode=False)
        self.assertEqual(0, report["decoded_images"])
        self.assertTrue(report["hashes_verified"])
        self.assertTrue(report["labels_verified"])

    def test_changed_hash_rejected(self):
        (self.root / self.rows[0]["processed_label"]).write_text("0 0.2 0.3 0.2 0.2\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Source changed"):
            verify_training_files(self.root, self.rows)

    def test_correct_hash_does_not_hide_invalid_or_mismatched_label(self):
        label = self.root / self.rows[0]["processed_label"]
        for text in ("1 0.5 0.5 0.4 0.6\n", "0 1.5 0.5 0.4 0.6\n", ""):
            with self.subTest(text=text):
                label.write_text(text, encoding="utf-8")
                self.rows[0]["label_sha256"] = sha256(label)
                with self.assertRaisesRegex(ValueError, "Annotation content"):
                    verify_training_files(self.root, self.rows)

    def test_missing_file_and_changed_image_dimensions_rejected(self):
        image = self.root / self.rows[0]["processed_image"]
        cv2.imwrite(str(image), np.zeros((10, 10, 3), dtype=np.uint8))
        self.rows[0]["image_sha256"] = sha256(image)
        with self.assertRaisesRegex(ValueError, "720x480"):
            verify_training_files(self.root, self.rows)
        image.unlink()
        with self.assertRaisesRegex(ValueError, "Missing file"):
            verify_training_files(self.root, self.rows)

    def test_stale_npy_sidecar_rejected(self):
        image = self.root / self.rows[0]["processed_image"]
        image.with_suffix(".npy").write_bytes(b"stale-image")
        with self.assertRaisesRegex(ValueError, "npy sidecar"):
            verify_training_files(self.root, self.rows)
        with self.assertRaisesRegex(ValueError, "npy sidecar"):
            write_training_view(self.root, self.rows, self.destination)
        self.assertFalse(self.destination.exists())

    def test_symlink_redirect_rejected_before_file_open(self):
        original_resolve = Path.resolve
        chosen = self.root / self.rows[0]["processed_image"]

        def redirected(path, *args, **kwargs):
            if path == chosen:
                return self.root / "images" / "test" / "NEVER_OPEN.png"
            return original_resolve(path, *args, **kwargs)

        # Windows symlink creation may need admin rights; mock only resolution
        # to verify the guard and that no file/hash open takes place afterwards.
        with patch.object(Path, "resolve", redirected), patch(
                "ai_pipeline.src.detection.baseline_data.relative_file",
                side_effect=AssertionError("must reject before opening any file")):
            with self.assertRaisesRegex(ValueError, "symlink"):
                verify_training_files(self.root, self.rows)

    def test_no_copy_view_lists_exact_selected_images_and_omits_test_yaml(self):
        before = {p: sha256(p) for p in self.root.rglob("*") if p.is_file()}
        report = write_training_view(self.root, self.rows + [{"split": "test"}], self.destination)
        config = yaml.safe_load((self.destination / "caucafall_baseline.yaml").read_text(encoding="utf-8"))
        self.assertNotIn("test", config)
        self.assertEqual({0: "nofall", 1: "fall"}, config["names"])
        self.assertEqual("train.txt", config["train"])
        self.assertEqual("val.txt", config["val"])
        for split in ("train", "val"):
            paths = (self.destination / f"{split}.txt").read_text(encoding="utf-8").splitlines()
            expected = [(self.root / row["processed_image"]).resolve().as_posix()
                        for row in self.rows if row["split"] == split]
            self.assertEqual(expected, paths)
        self.assertEqual(0, report["copied_bytes"])
        self.assertEqual(0, report["image_copies"])
        self.assertEqual(0, report["test_images_used"])
        self.assertEqual(before, {p: sha256(p) for p in self.root.rglob("*") if p.is_file()})
        self.assertFalse(list(self.destination.rglob("*.png")))
        with self.assertRaises(FileExistsError):
            write_training_view(self.root, self.rows, self.destination)

    def test_view_cannot_overlap_source(self):
        with self.assertRaisesRegex(ValueError, "overlap"):
            write_training_view(self.root, self.rows, self.root / "view")


if __name__ == "__main__":
    unittest.main()
