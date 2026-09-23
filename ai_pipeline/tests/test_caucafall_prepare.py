from __future__ import annotations

import csv
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import yaml

from ai_pipeline.src.dataset.caucafall_audit import audit_dataset, write_manifest
from ai_pipeline.src.dataset.caucafall_prepare import (
    OUTPUT_FIELDS, main, plan_dataset, prepare_dataset, read_csv,
    relative_file, sha256, verify_prepared,
)


class CaucafallPrepareTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.root = self.base / "raw" / "CAUCAFall"
        self.manifest = self.base / "metadata" / "manifest.csv"
        self.output = self.base / "processed with spaces" / "caucafall_yolo"
        for subject in (1, 8, 9):
            activity = self.root / f"Subject.{subject}" / "Fall backwards"
            activity.mkdir(parents=True)
            (activity / "classes.txt").write_text("nofall\nfall\n", encoding="utf-8")
            (activity / "video.avi").write_bytes(b"unused video")
            for cls in (0, 1):
                stem = f"frame{subject}{cls}"
                image_stem = stem + " - copia" if subject == 1 and cls == 1 else stem
                image = np.full((80, 100, 3), subject * 15 + cls * 20, dtype=np.uint8)
                self.assertTrue(cv2.imwrite(str(activity / f"{image_stem}.png"), image))
                (activity / f"{stem}.txt").write_text(
                    f"\ufeff{cls}  0.5 0.5 0.4 0.6\n\n", encoding="utf-8"
                )
        missing = self.root / "Subject.1" / "Fall backwards" / "missing.png"
        cv2.imwrite(str(missing), np.zeros((80, 100, 3), dtype=np.uint8))
        self.audit()

    def audit(self) -> None:
        rows, _ = audit_dataset(self.root, check_images=True)
        write_manifest(rows, self.manifest)

    def change_manifest(self, key: str, value: str, index: int = 0) -> None:
        rows = read_csv(self.manifest, ())
        rows[index][key] = value
        with self.manifest.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def build(self) -> dict:
        return prepare_dataset(self.root, self.manifest, self.output)

    def test_dry_run_has_no_writes_and_keeps_disjoint_split(self) -> None:
        report = prepare_dataset(self.root, self.manifest, self.output, dry_run=True)
        self.assertFalse(self.output.parent.exists())
        self.assertEqual("dry_run", report["status"])
        self.assertEqual(6, report["valid_pairs"])
        self.assertEqual(1, report["excluded_count"])
        self.assertEqual({"train": 2, "val": 2, "test": 2}, report["split_image_counts"])

    def test_build_copies_repairs_normalizes_and_verifies_without_raw_changes(self) -> None:
        before = {p: sha256(p) for p in self.root.rglob("*") if p.is_file()}
        report = self.build()
        self.assertEqual("complete", report["status"])
        self.assertEqual(before, {p: sha256(p) for p in before})
        self.assertEqual(1, len(report["repaired_pairs"]))
        rows = read_csv(self.output / "prepared_manifest.csv", OUTPUT_FIELDS)
        self.assertEqual(6, len(rows))
        self.assertFalse(list(self.output.rglob("*.avi")))
        for row in rows:
            self.assertEqual(Path(row["processed_image"]).stem, Path(row["processed_label"]).stem)
            label = self.output / row["processed_label"]
            self.assertFalse(label.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertFalse(label.samefile(self.root / row["label_path"]))
        plan = plan_dataset(self.root, self.manifest)
        verification = verify_prepared(plan, self.output)
        self.assertEqual(6, verification["decoded_images"])
        self.assertEqual(0, verification["cross_split_exact_duplicates"])
        for preview in report["previews"]:
            self.assertIsNotNone(cv2.imread(str(self.output / preview)))
        data = yaml.safe_load((self.output / "caucafall.yaml").read_text())
        self.assertEqual(self.output.as_posix(), data["path"])
        self.assertEqual({0: "nofall", 1: "fall"}, data["names"])
        with redirect_stdout(io.StringIO()):
            code = main(["--dataset-root", str(self.root), "--manifest", str(self.manifest),
                         "--output", str(self.output), "--verify-only"])
        self.assertEqual(0, code)

    def test_rejects_existing_destination_without_overwriting(self) -> None:
        self.output.mkdir(parents=True)
        sentinel = self.output / "keep.txt"
        sentinel.write_text("user data")
        with self.assertRaises(FileExistsError):
            self.build()
        self.assertEqual("user data", sentinel.read_text())

    def test_rejects_output_inside_raw(self) -> None:
        with self.assertRaisesRegex(ValueError, "overlap"):
            prepare_dataset(self.root, self.manifest, self.root / "processed")

    def test_rejects_split_tampering(self) -> None:
        self.change_manifest("split", "test")
        with self.assertRaisesRegex(ValueError, "split violation"):
            self.build()
        self.assertFalse(self.output.exists())

    def test_rejects_subject_path_mismatch(self) -> None:
        self.change_manifest("subject", "Subject.8")
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.build()

    def test_rejects_unsafe_and_missing_paths(self) -> None:
        for unsafe in ("../outside.png", "/outside.png", "C:/outside.png", "..\\outside.png", "missing.png"):
            with self.subTest(path=unsafe), self.assertRaises(ValueError):
                relative_file(self.root, unsafe, ".png")

    def test_rejects_missing_source_label(self) -> None:
        self.change_manifest("label_path", "Subject.1/Fall backwards/absent.txt")
        with self.assertRaisesRegex(ValueError, "Missing file"):
            self.build()

    def test_rejects_changed_label_class(self) -> None:
        label = self.root / "Subject.1" / "Fall backwards" / "frame10.txt"
        label.write_text("1 0.5 0.5 0.4 0.6\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed label"):
            self.build()

    def test_rejects_nan_and_empty_labels(self) -> None:
        label = self.root / "Subject.1" / "Fall backwards" / "frame10.txt"
        for contents in ("0 nan 0.5 0.4 0.6", ""):
            label.write_text(contents, encoding="utf-8")
            with self.subTest(contents=contents), self.assertRaises(ValueError):
                self.build()

    def test_rejects_output_filename_collisions(self) -> None:
        activity = self.root / "Subject.1" / "Fall backwards"
        for name in ("same-name", "same name"):
            cv2.imwrite(str(activity / f"{name}.png"), np.zeros((80, 100, 3), dtype=np.uint8))
            (activity / f"{name}.txt").write_text("0 0.5 0.5 0.4 0.6\n")
        self.audit()
        with self.assertRaisesRegex(ValueError, "collision"):
            self.build()

    def test_rejects_insufficient_disk_before_writes(self) -> None:
        from collections import namedtuple
        usage = namedtuple("Usage", "total used free")(100, 99, 1)
        with patch("ai_pipeline.src.dataset.caucafall_prepare.shutil.disk_usage", return_value=usage):
            with self.assertRaisesRegex(OSError, "Insufficient disk"):
                self.build()
        self.assertFalse(self.output.parent.exists())

    def test_rejects_exact_duplicate_images_across_splits(self) -> None:
        source = self.root / "Subject.1" / "Fall backwards" / "frame10.png"
        target = self.root / "Subject.8" / "Fall backwards" / "frame80.png"
        target.write_bytes(source.read_bytes())
        with self.assertRaisesRegex(RuntimeError, "crosses splits"):
            self.build()
        self.assertFalse(self.output.exists())
        partials = list(self.output.parent.glob("*.incomplete-*"))
        self.assertEqual(1, len(partials))
        self.assertTrue((partials[0] / "FAILED.txt").exists())

    def test_rejects_corrupt_image_and_does_not_publish(self) -> None:
        (self.root / "Subject.1" / "Fall backwards" / "frame10.png").write_bytes(b"broken")
        with self.assertRaisesRegex(RuntimeError, "Unreadable"):
            self.build()
        self.assertFalse(self.output.exists())

    def test_verify_detects_extra_image(self) -> None:
        self.build()
        (self.output / "images" / "train" / "extra.png").write_bytes(b"extra")
        with self.assertRaisesRegex(ValueError, "Missing or extra"):
            verify_prepared(plan_dataset(self.root, self.manifest), self.output)

    def test_verify_detects_tampered_processed_label(self) -> None:
        self.build()
        label = next((self.output / "labels" / "train").glob("*.txt"))
        label.write_text("1 0.1 0.1 0.1 0.1\n")
        with self.assertRaisesRegex(ValueError, "label changed"):
            verify_prepared(plan_dataset(self.root, self.manifest), self.output)

    def test_verify_detects_raw_image_changes(self) -> None:
        self.build()
        (self.root / "Subject.1" / "Fall backwards" / "frame10.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            verify_prepared(plan_dataset(self.root, self.manifest), self.output)

    def test_cli_returns_failure_for_modified_source_manifest(self) -> None:
        self.build()
        with self.manifest.open("a", encoding="utf-8") as stream:
            stream.write("\n")
        with redirect_stdout(io.StringIO()):
            code = main(["--dataset-root", str(self.root), "--manifest", str(self.manifest),
                         "--output", str(self.output), "--verify-only"])
        self.assertEqual(2, code)

    def test_installed_yolo_loader_reads_all_pairs_and_caches_are_accepted(self) -> None:
        from ai_pipeline.src.dataset.caucafall_loader_check import check_loader
        self.build()
        report = check_loader(self.output)
        self.assertFalse(report["training_started"])
        for split in ("train", "val", "test"):
            self.assertEqual(2, report["splits"][split]["images_loaded"])
            self.assertEqual([2, 3, 640, 640], report["splits"][split]["batch_shape"])
        self.assertEqual(6, verify_prepared(plan_dataset(self.root, self.manifest), self.output)["verified_pairs"])


if __name__ == "__main__":
    unittest.main()
