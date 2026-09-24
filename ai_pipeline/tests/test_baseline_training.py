"""CPU-only tests for Stage 5.4 training protocol and artifact safeguards."""

from __future__ import annotations

import copy
import csv
import json
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from ai_pipeline.src.dataset.caucafall_prepare import sha256
from ai_pipeline.src.detection.baseline_train import (
    BaselineConfig,
    atomic_json,
    load_config,
    read_results,
    training_kwargs,
    validate_resume,
    verify_loader,
)


class BaselineConfigTest(unittest.TestCase):
    def test_default_configuration_and_conservative_augmentation(self):
        config = BaselineConfig()
        config.validate()
        self.assertEqual((42, 30, 640, 8, 16, 0, 8),
                         (config.seed, config.epochs, config.imgsz, config.batch,
                          config.nbs, config.workers, config.patience))
        self.assertEqual(0.001, config.lr0)
        self.assertEqual(3, config.warmup_epochs)

    def test_invalid_integer_limits_and_incompatible_accumulation(self):
        config = BaselineConfig()
        cases = (("seed", -1), ("epochs", 0), ("epochs", 101),
                 ("imgsz", 319), ("imgsz", 641), ("imgsz", 639),
                 ("batch", 0), ("batch", 17), ("nbs", 4), ("nbs", 10),
                 ("workers", 1), ("patience", 0), ("patience", 31),
                 ("warmup_epochs", -1), ("warmup_epochs", 31))
        for field, value in cases:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                replace(config, **{field: value}).validate()

    def test_boolean_values_are_not_numeric_configuration(self):
        for field in asdict(BaselineConfig()):
            with self.subTest(field=field), self.assertRaises(ValueError):
                replace(BaselineConfig(), **{field: True}).validate()

    def test_nonfinite_and_out_of_range_float_values(self):
        fields = ("lr0", "lrf", "warmup_epochs", "hsv_h", "hsv_s", "hsv_v",
                  "translate", "scale", "fliplr")
        for field in fields:
            for value in (float("nan"), float("inf"), -float("inf")):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    replace(BaselineConfig(), **{field: value}).validate()
        for field, value in (("lr0", 0), ("lr0", 0.011), ("lrf", 0),
                             ("lrf", 1.01), ("hsv_h", 0.051), ("hsv_s", 0.51),
                             ("hsv_v", 0.51), ("translate", 0.11), ("scale", 0.31),
                             ("fliplr", 1.01), ("fliplr", -0.1)):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                replace(BaselineConfig(), **{field: value}).validate()

    def test_valid_small_configuration_and_no_augmentation(self):
        config = replace(BaselineConfig(), epochs=2, patience=2, warmup_epochs=0,
                         batch=1, nbs=1, imgsz=320, hsv_h=0, hsv_s=0, hsv_v=0,
                         translate=0, scale=0, fliplr=0)
        config.validate()

    def test_config_loading_rejects_unknown_fields_and_nonmapping(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("epochs: 10\npatience: 5\n", encoding="utf-8")
            self.assertEqual(10, load_config(path).epochs)
            for text in ("epoch: 10\n", "[1, 2]\n", "null\n", "batch: true\n"):
                path.write_text(text, encoding="utf-8")
                with self.subTest(text=text), self.assertRaises(ValueError):
                    load_config(path)

    def test_training_arguments_disable_label_changing_transforms(self):
        config = BaselineConfig()
        kwargs = training_kwargs(config, Path("dataset.yaml"), Path("run"), "0")
        expected = {"optimizer": "AdamW", "warmup_bias_lr": 0, "amp": True,
                    "val": True, "fraction": 1.0, "cache": False,
                    "epochs": 30, "batch": 8, "nbs": 16, "workers": 0,
                    "imgsz": 640, "seed": 42, "patience": 8,
                    "lr0": 0.001, "warmup_epochs": 3,
                    "degrees": 0, "shear": 0, "perspective": 0, "flipud": 0,
                    "mosaic": 0, "mixup": 0, "cutmix": 0, "close_mosaic": 0}
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertEqual(value, kwargs[key])
        self.assertEqual(0.5, kwargs["fliplr"])
        self.assertFalse(training_kwargs(config, Path("data.yaml"), Path("cpu"), "cpu")["amp"])

    def test_hardware_preflight_changes_duration_not_batch_or_augmentation(self):
        config = BaselineConfig()
        full = training_kwargs(config, Path("data.yaml"), Path("run"), "0")
        short = training_kwargs(config, Path("data.yaml"), Path("run"), "0", preflight=True)
        self.assertEqual((2, 3), (short["epochs"], short["patience"]))
        for key in ("batch", "nbs", "imgsz", "workers", "amp", "optimizer",
                    "hsv_h", "hsv_s", "hsv_v", "translate", "scale", "fliplr"):
            with self.subTest(key=key):
                self.assertEqual(full[key], short[key])


class BaselineResultsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "results.csv"

    def write_results(self, epochs, *, altered=None, omit=None):
        fields = ("epoch", "time", "train/box_loss", "train/cls_loss", "train/dfl_loss",
                  "val/box_loss", "val/cls_loss", "val/dfl_loss", "metrics/precision(B)",
                  "metrics/recall(B)", "metrics/mAP50(B)", "metrics/mAP50-95(B)")
        fields = [field for field in fields if field != omit]
        with self.path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for epoch in epochs:
                row = {field: 0.5 for field in fields}
                row.update(epoch=epoch, time=epoch * 3)
                if altered:
                    row.update(altered)
                writer.writerow(row)

    def test_complete_results_and_explicit_early_stopping_are_accepted(self):
        self.write_results([1, 2, 3])
        self.assertEqual(3, len(read_results(self.path, 3)))
        self.assertEqual(3, len(read_results(self.path, 30, allow_short=True)))

    def test_incomplete_unexplained_or_excess_epochs_rejected(self):
        self.write_results([1, 2])
        with self.assertRaises(ValueError):
            read_results(self.path, 3)
        with self.assertRaises(ValueError):
            read_results(self.path, 1, allow_short=True)

    def test_empty_duplicate_gapped_and_noninteger_epochs_rejected(self):
        for epochs in ([], [1, 1], [1, 3], [2, 3], [1, 2.5]):
            self.write_results(epochs)
            with self.subTest(epochs=epochs), self.assertRaises(ValueError):
                read_results(self.path, 10, allow_short=True)

    def test_missing_metrics_and_nonfinite_values_rejected(self):
        for key in ("train/box_loss", "val/cls_loss", "metrics/mAP50-95(B)"):
            self.write_results([1], omit=key)
            with self.subTest(missing=key), self.assertRaises(ValueError):
                read_results(self.path, 1)
        for value in (float("nan"), float("inf"), -float("inf")):
            self.write_results([1], altered={"metrics/recall(B)": value})
            with self.subTest(value=value), self.assertRaises(ValueError):
                read_results(self.path, 1)


class BaselineLoaderTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.rows = []
        labels = []
        for index, (split, subject, cls) in enumerate((("train", 1, 0), ("train", 2, 1), ("val", 8, 1))):
            stem = f"subject{subject:02d}_frame{index}"
            image = self.root / "images" / split / f"{stem}.png"
            label = self.root / "labels" / split / f"{stem}.txt"
            image.parent.mkdir(parents=True, exist_ok=True)
            label.parent.mkdir(parents=True, exist_ok=True)
            # verify_loader checks loader metadata and annotation content; it
            # must not decode images again after the separate SHA/decode audit.
            image.write_bytes(b"verified-by-separate-data-preflight")
            label.write_text(f"{cls} 0.5 0.5 0.4 0.6\n", encoding="utf-8")
            self.rows.append({"subject_id": str(subject), "split": split,
                              "class_ids": str(cls), "object_count": "1", "valid": "True",
                              "width": "720", "height": "480",
                              "processed_image": image.relative_to(self.root).as_posix(),
                              "processed_label": label.relative_to(self.root).as_posix(),
                              "image_sha256": sha256(image), "label_sha256": sha256(label)})
            labels.append({"im_file": str(image), "shape": (480, 720),
                           "cls": np.array([[cls]], dtype=np.float32),
                           "bboxes": np.array([[0.5, 0.5, 0.4, 0.6]], dtype=np.float32),
                           "normalized": True, "bbox_format": "xywh", "segments": []})
        self.dataset = SimpleNamespace(im_files=[entry["im_file"] for entry in labels[:2]],
                                       labels=labels[:2])
        self.val_dataset = SimpleNamespace(im_files=[labels[2]["im_file"]], labels=[labels[2]])

    def test_correct_train_and_val_loaders_accepted(self):
        verify_loader(self.dataset, self.root, self.rows, "train")
        verify_loader(self.val_dataset, self.root, self.rows, "val")

    def test_consistently_reordered_images_and_labels_are_valid(self):
        dataset = copy.deepcopy(self.dataset)
        dataset.im_files.reverse()
        dataset.labels.reverse()
        verify_loader(dataset, self.root, self.rows, "train")

    def test_rectangular_validation_loader_can_consume_shape_metadata(self):
        # Ultralytics BaseDataset.set_rectangle pops shape after preparing
        # rectangular batches; source decoding has already verified dimensions.
        dataset = copy.deepcopy(self.val_dataset)
        dataset.rect = True
        for label in dataset.labels:
            label.pop("shape")
        verify_loader(dataset, self.root, self.rows, "val")

    def test_nonrectangular_loader_still_requires_shape(self):
        for rect in (False, None):
            dataset = copy.deepcopy(self.dataset)
            if rect is not None:
                dataset.rect = rect
            dataset.labels[0].pop("shape")
            with self.subTest(rect=rect), self.assertRaises(ValueError):
                verify_loader(dataset, self.root, self.rows, "train")

    def test_rectangular_loader_rejects_present_incorrect_shape(self):
        dataset = copy.deepcopy(self.val_dataset)
        dataset.rect = True
        dataset.labels[0]["shape"] = (720, 480)
        with self.assertRaises(ValueError):
            verify_loader(dataset, self.root, self.rows, "val")

    def test_dropped_added_duplicate_and_wrong_split_images_rejected(self):
        dropped = copy.deepcopy(self.dataset)
        dropped.im_files.pop()
        dropped.labels.pop()
        duplicate = copy.deepcopy(self.dataset)
        duplicate.im_files[1] = duplicate.im_files[0]
        duplicate.labels[1] = copy.deepcopy(duplicate.labels[0])
        extra = copy.deepcopy(self.dataset)
        extra.im_files.extend(self.val_dataset.im_files)
        extra.labels.extend(self.val_dataset.labels)
        for dataset in (dropped, duplicate, extra, self.val_dataset):
            with self.subTest(paths=dataset.im_files), self.assertRaises(ValueError):
                verify_loader(dataset, self.root, self.rows, "train")

    def test_stale_cache_classes_and_boxes_rejected(self):
        for key, value in (("cls", np.array([[1]], dtype=np.float32)),
                           ("bboxes", np.array([[0.5, 0.5, 0.1, 0.2]], dtype=np.float32)),
                           ("bboxes", np.array([[np.nan, 0.5, 0.4, 0.6]], dtype=np.float32)),
                           ("shape", (720, 480)), ("normalized", False),
                           ("bbox_format", "xyxy")):
            dataset = copy.deepcopy(self.dataset)
            dataset.labels[0][key] = value
            with self.subTest(key=key, value=str(value)), self.assertRaises(ValueError):
                verify_loader(dataset, self.root, self.rows, "train")

    def test_label_count_or_label_path_mismatch_rejected(self):
        missing = copy.deepcopy(self.dataset)
        missing.labels.pop()
        wrong = copy.deepcopy(self.dataset)
        wrong.labels[0]["im_file"] = self.val_dataset.im_files[0]
        for dataset in (missing, wrong):
            with self.subTest(dataset=dataset), self.assertRaises(ValueError):
                verify_loader(dataset, self.root, self.rows, "train")

    def test_permuted_labels_cannot_be_paired_with_wrong_images(self):
        # YOLO indexes im_files and labels together during actual training.
        # Equal unordered sets are insufficient to prove correct pairing.
        dataset = copy.deepcopy(self.dataset)
        dataset.labels.reverse()
        with self.assertRaises(ValueError):
            verify_loader(dataset, self.root, self.rows, "train")


class BaselineArtifactsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name).resolve()
        self.config = BaselineConfig()
        self.manifest_hash = "a" * 64

    def make_resume(self):
        checkpoint = self.output / "resume_last.pt"
        checkpoint.write_bytes(b"local-test-checkpoint-not-loaded-as-pickle")
        report = {"stage": "5.4", "phase": "baseline", "status": "interrupted",
                  "config": asdict(self.config), "source_manifest_sha256": self.manifest_hash}
        state = {"sha256": sha256(checkpoint), "epoch": 2,
                 "source_manifest_sha256": self.manifest_hash, "config": asdict(self.config)}
        atomic_json(self.output / "baseline_report.json", report)
        atomic_json(self.output / "resume_state.json", state)
        return checkpoint, report, state

    def test_atomic_json_replaces_valid_document(self):
        path = self.output / "status.json"
        atomic_json(path, {"status": "training", "epoch": 1})
        atomic_json(path, {"status": "training", "epoch": 2})
        self.assertEqual({"status": "training", "epoch": 2}, json.loads(path.read_text(encoding="utf-8")))

    def test_atomic_json_rejects_nan_without_corrupting_previous_document(self):
        path = self.output / "status.json"
        atomic_json(path, {"epoch": 1})
        before = path.read_bytes()
        with self.assertRaises(ValueError):
            atomic_json(path, {"metric": float("nan")})
        self.assertEqual(before, path.read_bytes())

    def test_atomic_replace_failure_preserves_existing_report(self):
        path = self.output / "status.json"
        atomic_json(path, {"epoch": 1})
        before = path.read_bytes()
        with patch("ai_pipeline.src.detection.baseline_train.os.replace", side_effect=OSError("locked")):
            with self.assertRaises(OSError):
                atomic_json(path, {"epoch": 2})
        self.assertEqual(before, path.read_bytes())

    def test_matching_interrupted_checkpoint_accepted_without_pickle_load(self):
        checkpoint, _, _ = self.make_resume()
        self.assertEqual(checkpoint, validate_resume(self.output, self.config, self.manifest_hash))

    def test_missing_or_tampered_checkpoint_rejected(self):
        checkpoint, _, _ = self.make_resume()
        checkpoint.write_bytes(b"changed")
        with self.assertRaises((ValueError, FileNotFoundError)):
            validate_resume(self.output, self.config, self.manifest_hash)
        checkpoint.unlink()
        with self.assertRaises((ValueError, FileNotFoundError)):
            validate_resume(self.output, self.config, self.manifest_hash)

    def test_wrong_stage_phase_completed_status_or_report_config_rejected(self):
        _, report, _ = self.make_resume()
        for key, value in (("stage", "5.3"), ("phase", "preflight"),
                           ("status", "complete"), ("status", "planned"),
                           ("status", None), ("config", {"epochs": 2})):
            changed = {**report, key: value}
            atomic_json(self.output / "baseline_report.json", changed)
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_resume(self.output, self.config, self.manifest_hash)

    def test_resume_state_manifest_config_hash_and_epoch_rejected(self):
        _, _, state = self.make_resume()
        for key, value in (("source_manifest_sha256", "b" * 64),
                           ("config", {**asdict(self.config), "batch": 4}),
                           ("sha256", "c" * 64),
                           ("epoch", self.config.epochs), ("epoch", 0), ("epoch", True)):
            atomic_json(self.output / "resume_state.json", {**state, key: value})
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_resume(self.output, self.config, self.manifest_hash)

    def test_requested_config_and_current_manifest_must_match_saved_run(self):
        self.make_resume()
        with self.assertRaises(ValueError):
            validate_resume(self.output, replace(self.config, batch=4), self.manifest_hash)
        with self.assertRaises(ValueError):
            validate_resume(self.output, self.config, "b" * 64)


if __name__ == "__main__":
    unittest.main()
