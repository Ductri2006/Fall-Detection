from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from ai_pipeline.src.dataset.caucafall_audit import (
    audit_dataset,
    audit_label,
    locate_dataset_root,
    split_for_subject,
    stems_are_repairable,
    write_manifest,
    write_report,
)


class CaucafallAuditTest(unittest.TestCase):
    def test_locates_nested_extracted_dataset(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            extracted = Path(temporary)
            expected = extracted / "Dataset CAUCAFall" / "CAUCAFall"
            (expected / "Subject.1").mkdir(parents=True)

            self.assertEqual(expected.resolve(), locate_dataset_root(extracted))

    def test_subject_split_is_disjoint_and_reproducible(self) -> None:
        self.assertEqual("train", split_for_subject(1))
        self.assertEqual("train", split_for_subject(7))
        self.assertEqual("val", split_for_subject(8))
        self.assertEqual("test", split_for_subject(9))
        self.assertEqual("test", split_for_subject(10))

    def test_recognises_known_filename_anomalies(self) -> None:
        self.assertTrue(stems_are_repairable("cas200091 - copia", "cas200091"))
        self.assertTrue(stems_are_repairable("sals800096", "sals800096a"))
        self.assertTrue(stems_are_repairable("cams900140", "cams900140w"))
        self.assertFalse(stems_are_repairable("frame001", "frame002"))

    def test_label_audit_validates_yolo_values(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            label = Path(temporary) / "frame.txt"
            label.write_text("1 0.5 0.5 0.25 0.75\n", encoding="utf-8")
            valid = audit_label(label)

            self.assertEqual((1,), valid.class_ids)
            self.assertEqual(1, valid.object_count)
            self.assertEqual((), valid.issues)

            label.write_text("2 1.2 0.5 0 0.75\n", encoding="utf-8")
            invalid = audit_label(label)
            self.assertIn("unknown_class_2_line_1", invalid.issues)
            self.assertIn("center_out_of_range_line_1", invalid.issues)
            self.assertIn("size_out_of_range_line_1", invalid.issues)

    def test_audit_repairs_names_and_marks_missing_label(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "CAUCAFall"
            activity = root / "Subject.1" / "Fall backwards"
            activity.mkdir(parents=True)
            (activity / "classes.txt").write_text("nofall\nfall\n", encoding="utf-8")
            (activity / "FallBackwardsS1.avi").write_bytes(b"video")
            (activity / "cas100001.png").write_bytes(b"image")
            (activity / "cas100001a.txt").write_text(
                "1 0.5 0.5 0.2 0.4\n", encoding="utf-8"
            )
            (activity / "cas100002.png").write_bytes(b"image")

            rows, report = audit_dataset(root)

            self.assertEqual(2, len(rows))
            self.assertEqual("repaired_name", rows[0].pairing_status)
            self.assertTrue(rows[0].valid)
            self.assertEqual("missing_label", rows[1].pairing_status)
            self.assertFalse(rows[1].valid)
            self.assertEqual(1, report["counts"]["name_repairs"])
            self.assertEqual(1, report["counts"]["invalid_rows"])

    def test_writes_utf8_manifest_and_json_report(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "CAUCAFall"
            activity = root / "Subject.8" / "Walk"
            activity.mkdir(parents=True)
            (activity / "classes.txt").write_text("nofall\n", encoding="utf-8")
            (activity / "WalkS8.avi").write_bytes(b"video")
            (activity / "cams800001.png").write_bytes(b"image")
            (activity / "cams800001.txt").write_text(
                "0 0.5 0.5 0.2 0.4\n", encoding="utf-8"
            )
            rows, report = audit_dataset(root)
            manifest_path = Path(temporary) / "metadata" / "manifest.csv"
            report_path = Path(temporary) / "metadata" / "report.json"

            write_manifest(rows, manifest_path)
            write_report(report, report_path)

            with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
                manifest_rows = list(csv.DictReader(stream))
            saved_report = json.loads(report_path.read_text(encoding="utf-8"))

            self.assertEqual("val", manifest_rows[0]["split"])
            self.assertEqual("nofall", manifest_rows[0]["class_name"])
            self.assertEqual(1, saved_report["counts"]["valid_rows"])


if __name__ == "__main__":
    unittest.main()
