"""Stage 5.4: verified full train/validation baseline; never evaluate test.

Use --preflight for a bounded hardware check, then a new run for the baseline.
Existing source images/labels are read-only; derived YOLO label caches may update.
"""

from __future__ import annotations

import argparse
import csv
import importlib.metadata
import json
import math
import os
import platform
import shutil
import sys
import time
import traceback
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from ..dataset.caucafall_audit import AI_PIPELINE_ROOT, CLASS_NAMES
from ..dataset.caucafall_prepare import DEFAULT_OUTPUT, read_csv, relative_file, sha256
from .baseline_data import (REQUIRED, baseline_summary, select_baseline_rows,
                            verify_training_files, write_training_view)
from .smoke_data import SmokeConfig, build_subset, select_subset
from .smoke_train import DEFAULT_WEIGHTS, WEIGHTS_URL, Tee, check_table_backend, command_output, ensure_weights

DEFAULT_CONFIG = AI_PIPELINE_ROOT / "configs" / "caucafall_baseline.yaml"


@dataclass(frozen=True)
class BaselineConfig:
    seed: int = 42
    epochs: int = 30
    imgsz: int = 640
    batch: int = 8
    nbs: int = 16
    workers: int = 0
    lr0: float = 0.001
    lrf: float = 0.01
    patience: int = 8
    warmup_epochs: float = 3
    hsv_h: float = 0.01
    hsv_s: float = 0.2
    hsv_v: float = 0.3
    translate: float = 0.05
    scale: float = 0.1
    fliplr: float = 0.5

    def validate(self):
        for key, (lo, hi) in {"seed": (0, 2**31-1), "epochs": (1, 100),
                              "imgsz": (320, 640), "batch": (1, 16),
                              "nbs": (1, 64), "workers": (0, 0),
                              "patience": (1, self.epochs)}.items():
            value = getattr(self, key)
            if type(value) is not int or not lo <= value <= hi:
                raise ValueError(f"Invalid integer range: {key}")
        if self.imgsz % 32 or self.nbs < self.batch or self.nbs % self.batch:
            raise ValueError("imgsz must use stride 32; nbs must be a multiple of batch")
        for key, hi in {"lr0": .01, "lrf": 1, "warmup_epochs": self.epochs,
                        "hsv_h": .05, "hsv_s": .5, "hsv_v": .5,
                        "translate": .1, "scale": .3, "fliplr": 1}.items():
            value = getattr(self, key)
            if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= hi:
                raise ValueError(f"Invalid numeric range: {key}")
            if key in {"lr0", "lrf"} and value == 0:
                raise ValueError(f"{key} must be positive")


def load_config(path: Path) -> BaselineConfig:
    import yaml
    values = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(values, dict) or set(values) - set(asdict(BaselineConfig())):
        raise ValueError("Config must contain only known BaselineConfig fields")
    config = BaselineConfig(**values)
    config.validate()
    return config


def atomic_json(path: Path, data):
    # Serialize first, so a nonfinite metric cannot replace a valid old report.
    content = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, path)


def training_kwargs(config, data_yaml, output, device, *, preflight=False):
    config.validate()
    return dict(data=str(data_yaml), project=str(output), name="train", exist_ok=False,
                device=device, epochs=2 if preflight else config.epochs,
                patience=3 if preflight else config.patience,
                imgsz=config.imgsz, batch=config.batch, nbs=config.nbs, workers=config.workers,
                seed=config.seed, deterministic=True, amp=device != "cpu", cache=False,
                optimizer="AdamW", lr0=config.lr0, lrf=config.lrf, momentum=.9,
                weight_decay=.0005, cos_lr=True,
                warmup_epochs=min(config.warmup_epochs, 1) if preflight else config.warmup_epochs,
                warmup_bias_lr=0.0, warmup_momentum=.8,
                hsv_h=config.hsv_h, hsv_s=config.hsv_s, hsv_v=config.hsv_v,
                translate=config.translate, scale=config.scale, fliplr=config.fliplr,
                degrees=0., flipud=0., shear=0., perspective=0.,
                mosaic=0., mixup=0., cutmix=0., copy_paste=0., close_mosaic=0,
                multi_scale=False, rect=False, freeze=None,
                save=True, save_period=-1 if preflight else 5, val=True, plots=True,
                resume=False, fraction=1., compile=False, verbose=False)


def read_results(path, max_epochs, *, allow_short=False):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = [{k.strip(): float(v) for k, v in row.items()} for row in csv.DictReader(stream)]
    required = {"epoch", "train/box_loss", "train/cls_loss", "train/dfl_loss",
                "val/box_loss", "val/cls_loss", "val/dfl_loss", "metrics/precision(B)",
                "metrics/recall(B)", "metrics/mAP50(B)", "metrics/mAP50-95(B)"}
    if not rows or len(rows) > max_epochs or (len(rows) < max_epochs and not allow_short):
        raise ValueError("Training epoch count is incomplete or exceeds the plan")
    if [r.get("epoch") for r in rows] != list(range(1, len(rows)+1)):
        raise ValueError("Training epochs must be contiguous from 1")
    if any(not required.issubset(row) or not all(math.isfinite(v) for v in row.values()) for row in rows):
        raise ValueError("Missing/non-finite training loss or metric")
    return rows


def verify_loader(dataset, root, rows, split):
    """Compare actual cache-backed YOLO labels against verified source files."""
    import numpy as np
    expected = {str((root / r["processed_image"]).resolve()).casefold(): r
                for r in rows if r["split"] == split}
    actual = [str(Path(p).resolve()).casefold() for p in dataset.im_files]
    if len(actual) != len(set(actual)) or set(actual) != set(expected):
        raise ValueError(f"{split}: loader image list differs from manifest")
    if len(dataset.labels) != len(expected):
        raise ValueError(f"{split}: loader skipped/added labels")
    seen = set()
    for index, label in enumerate(dataset.labels):
        key = str(Path(label["im_file"]).resolve()).casefold()
        if key not in expected or key in seen or key != actual[index]:
            raise ValueError(f"{split}: duplicate/unexpected cached label")
        seen.add(key)
        row = expected[key]
        source = relative_file(root, row["processed_label"], ".txt")
        values = np.asarray([float(v) for v in source.read_text(encoding="utf-8-sig").split()])
        if (values.shape != (5,) or np.asarray(label["cls"]).shape != (1, 1)
                or np.asarray(label["bboxes"]).shape != (1, 4)
                or not np.array_equal(np.asarray(label["cls"]), [[int(row["class_ids"])]])
                or not np.allclose(label["bboxes"], values[1:].reshape(1, 4), atol=1e-6, rtol=0)
                # Rectangular validation removes shape after sorting labels.
                or ("shape" in label and tuple(label["shape"]) != (480, 720))
                or ("shape" not in label and not getattr(dataset, "rect", False))
                or label.get("bbox_format") != "xywh" or label.get("normalized") is not True):
            raise ValueError(f"{split}: stale/invalid cached bbox or class: {source.name}")
    return {"images": len(actual), "objects": len(seen), "labels_match_source": True}


def validate_resume(output, config, manifest_hash):
    report = json.loads((output / "baseline_report.json").read_text(encoding="utf-8"))
    state = json.loads((output / "resume_state.json").read_text(encoding="utf-8"))
    if (report.get("stage") != "5.4" or report.get("phase") != "baseline"
            or report.get("status") not in {"training", "failed", "interrupted"} or report.get("config") != asdict(config)
            or report.get("source_manifest_sha256") != manifest_hash
            or state.get("config") != asdict(config)
            or state.get("source_manifest_sha256") != manifest_hash):
        raise ValueError("Resume run/config/manifest mismatch or run already complete")
    epoch = state.get("epoch")
    if type(epoch) is not int or not 1 <= epoch < config.epochs:
        raise ValueError("Resume checkpoint has no remaining planned epochs")
    checkpoint = output / "resume_last.pt"
    if sha256(checkpoint) != state.get("sha256"):
        raise ValueError("Resume checkpoint SHA256 mismatch")
    return checkpoint


def source_files(config_path):
    return [Path(__file__), Path(__file__).with_name("baseline_data.py"),
            Path(__file__).with_name("smoke_train.py"), Path(__file__).with_name("smoke_data.py"),
            AI_PIPELINE_ROOT / "src" / "dataset" / "caucafall_prepare.py",
            AI_PIPELINE_ROOT / "src" / "dataset" / "caucafall_audit.py", config_path]


def initialize_runtime(output, device, report):
    settings_dir = output / "ultralytics_settings"
    settings_dir.mkdir(exist_ok=True)
    os.environ.update(YOLO_CONFIG_DIR=str(settings_dir), YOLO_OFFLINE="true", YOLO_AUTOINSTALL="false",
                      MPLCONFIGDIR=str(output / "matplotlib_cache"), CUBLAS_WORKSPACE_CONFIG=":4096:8")
    font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf"
    font_dir = settings_dir / "Ultralytics"
    font_dir.mkdir(exist_ok=True)
    if font.is_file() and not (font_dir / "Arial.ttf").exists():
        shutil.copyfile(font, font_dir / "Arial.ttf")
    polars_version = check_table_backend()
    import torch
    import ultralytics
    from ultralytics import YOLO, settings
    if ultralytics.__version__ != "8.3.200" or not torch.__version__.startswith("2.7.1"):
        raise RuntimeError("Baseline verified with ultralytics==8.3.200 and torch==2.7.1")
    settings.update({key: False for key in ("sync", "clearml", "comet", "dvc", "hub", "mlflow",
                                           "neptune", "raytune", "tensorboard", "wandb")})
    settings.update(weights_dir=str(DEFAULT_WEIGHTS.parent), runs_dir=str(output), datasets_dir=str(output / "dataset"))
    if device != "cpu":
        if not device.isdecimal() or not torch.cuda.is_available() or int(device) >= torch.cuda.device_count():
            raise RuntimeError("CUDA device unavailable; no silent CPU fallback")
        torch.cuda.set_device(int(device))
        gpu = {"name": torch.cuda.get_device_name(),
               "total_memory_bytes": torch.cuda.get_device_properties(int(device)).total_memory}
    else:
        gpu = {"name": "CPU (explicit)"}
    torch.set_num_threads(4)
    report["environment"] = {"python": platform.python_version(), "torch": torch.__version__,
                             "ultralytics": ultralytics.__version__, "cuda_build": torch.version.cuda,
                             "polars": polars_version, "machine": platform.machine(), "device": device,
                             "device_info": gpu,
                             "nvidia_smi": command_output(["nvidia-smi", "--query-gpu=name,driver_version,memory.free",
                                                            "--format=csv,noheader"]),
                             "git_branch": command_output(["git", "-c", f"safe.directory={AI_PIPELINE_ROOT.parent.as_posix()}",
                                                            "branch", "--show-current"]),
                             "git_commit": command_output(["git", "-c", f"safe.directory={AI_PIPELINE_ROOT.parent.as_posix()}",
                                                            "rev-parse", "HEAD"])}
    atomic_json(output / "environment.json", report["environment"])
    atomic_json(output / "package_versions.json", {d.metadata["Name"]: d.version for d in
                                                   importlib.metadata.distributions() if d.metadata["Name"]})
    return torch, YOLO


def run(args, config, rows, output, report, resume_checkpoint=None):
    torch, YOLO = initialize_runtime(output, args.device, report)
    report["pretrained"] = {"sha256": ensure_weights(DEFAULT_WEIGHTS, download=False),
                            "source": WEIGHTS_URL, "model": "YOLO11n COCO (not smoke weights)"}
    report["status"] = "verifying_data"
    atomic_json(output / "baseline_report.json", report)
    print("Checking train/validation source hashes, labels and decoding (test excluded)...", flush=True)
    report["source_verification_before"] = verify_training_files(args.dataset, rows)
    if args.preflight:
        if resume_checkpoint:
            raise ValueError("Cannot resume a hardware preflight")
        build_subset(args.dataset, rows, output / "dataset")
        loader_root, data_yaml = output / "dataset", output / "dataset" / "caucafall_smoke.yaml"
    else:
        if not resume_checkpoint:
            report["training_view"] = write_training_view(args.dataset, rows, output / "dataset")
        else:
            view = report["training_view"]
            for path, digest in [(output / "dataset" / "caucafall_baseline.yaml", view["yaml_sha256"]),
                                 (output / "dataset" / "selected_manifest.csv", view["manifest_sha256"]),
                                 *((output / "dataset" / f"{split}.txt", digest)
                                   for split, digest in view["list_sha256"].items())]:
                if sha256(path) != digest:
                    raise ValueError(f"Resume dataset view changed: {path.name}")
        loader_root, data_yaml = args.dataset, output / "dataset" / "caucafall_baseline.yaml"
    kwargs = training_kwargs(config, data_yaml, output, args.device, preflight=args.preflight)
    atomic_json(output / "planned_train_args.json", kwargs)
    if resume_checkpoint:
        # Only our verified local artifact is deserialized. Never arbitrary downloads.
        checkpoint = torch.load(resume_checkpoint, map_location="cpu", weights_only=False)
        if checkpoint.get("optimizer") is None or checkpoint.get("epoch", -1) + 1 >= config.epochs:
            raise ValueError("Checkpoint is stripped or has completed the planned epochs")
        if Path(checkpoint["train_args"]["project"]).resolve() != output or checkpoint["train_args"]["name"] != "train":
            raise ValueError("Resume checkpoint belongs to another output directory")
        if Path(checkpoint["train_args"]["data"]).resolve() != data_yaml.resolve():
            raise ValueError("Resume checkpoint dataset differs")
        prior_results = read_results(output / "train" / "results.csv", config.epochs, allow_short=True)
        if len(prior_results) != checkpoint["epoch"] + 1:
            raise ValueError("Resume CSV/checkpoint epoch mismatch; preserve artifacts for recovery review")
        del checkpoint
    model = YOLO(str(resume_checkpoint or DEFAULT_WEIGHTS), task="detect")
    epoch_records = []
    progress_file = output / "epoch_progress.json"
    if resume_checkpoint and progress_file.exists():
        epoch_records = json.loads(progress_file.read_text(encoding="utf-8"))
    report["status"] = "training"
    atomic_json(output / "baseline_report.json", report)
    epoch_started = [time.perf_counter()]
    stop_requested = [False]

    def epoch_start(trainer):
        epoch_started[0] = time.perf_counter()

    def loader_ready(trainer):
        report["loader_check"] = {
            "train": verify_loader(trainer.train_loader.dataset, loader_root, rows, "train"),
            "val": verify_loader(trainer.test_loader.dataset, loader_root, rows, "val"),
            "validation_split": "val (Ultralytics variable test_loader is NOT held-out test)",
            "train_batch": trainer.batch_size, "val_batch": trainer.test_loader.batch_size,
        }
        if trainer.data.get("test"):
            raise ValueError("Test must not be configured for this run")
        atomic_json(output / "baseline_report.json", report)

    def saved(trainer):
        epoch = trainer.epoch + 1
        metrics = {k: float(v) for k, v in trainer.metrics.items()}
        losses = [float(v) for v in trainer.tloss]
        if not all(math.isfinite(v) for v in [*metrics.values(), *losses]):
            raise ValueError("Non-finite losses/metrics; stopping baseline")
        # Preserve optimizer state BEFORE final_eval strips best/last for inference.
        temporary = output / "resume_last.pt.tmp"
        shutil.copyfile(trainer.last, temporary)
        os.replace(temporary, output / "resume_last.pt")
        state = {"epoch": epoch, "sha256": sha256(output / "resume_last.pt"),
                 "config": asdict(config), "source_manifest_sha256": report["source_manifest_sha256"]}
        atomic_json(output / "resume_state.json", state)
        record = {"epoch": epoch, "metrics": metrics, "train_losses": losses,
                  "at_utc": datetime.now(timezone.utc).isoformat(),
                  "epoch_seconds": time.perf_counter() - epoch_started[0],
                  "gpu_peak_allocated_bytes": torch.cuda.max_memory_allocated() if args.device != "cpu" else 0}
        epoch_records[:] = [r for r in epoch_records if r["epoch"] < epoch] + [record]
        atomic_json(progress_file, epoch_records)
        report.update(last_completed_epoch=epoch, latest_metrics=metrics, status="training")
        atomic_json(output / "baseline_report.json", report)
        print(f"[Stage 5.4] Saved epoch {epoch}/{kwargs['epochs']}: "
              f"mAP50={metrics.get('metrics/mAP50(B)', 0):.4f}, "
              f"mAP50-95={metrics.get('metrics/mAP50-95(B)', 0):.4f}", flush=True)
        if (output / "STOP_AFTER_EPOCH").exists():
            stop_requested[0] = True
            trainer.stop = True
            print("Stop requested: checkpoint saved; stopping at this epoch boundary.", flush=True)

    model.add_callback("on_pretrain_routine_end", loader_ready)
    model.add_callback("on_train_epoch_start", epoch_start)
    model.add_callback("on_model_save", saved)
    if args.device != "cpu":
        torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    if resume_checkpoint:
        model.train(resume=str(resume_checkpoint), device=args.device)
    else:
        model.train(**kwargs)
    report["training_seconds_this_session"] = time.perf_counter() - started
    trainer = model.trainer
    results = read_results(output / "train" / "results.csv", kwargs["epochs"],
                           allow_short=stop_requested[0] or (bool(trainer.stopper.possible_stop) and not args.preflight))
    report["completed_epochs"] = len(results)
    report["stop_reason"] = ("user_stop_requested" if stop_requested[0] else
                             "early_stopping" if len(results) < kwargs["epochs"] else "planned_epochs_completed")
    report["training_results"] = results
    report["amp_enabled"] = bool(trainer.amp)
    report["gpu_peak_allocated_bytes"] = torch.cuda.max_memory_allocated() if args.device != "cpu" else 0
    report["gpu_peak_reserved_bytes"] = torch.cuda.max_memory_reserved() if args.device != "cpu" else 0
    report["final_validation"] = {k: float(v) for k, v in trainer.metrics.items()}
    atomic_json(output / "final_validation.json", report["final_validation"])
    report["checkpoints"] = {}
    for name in ("best", "last"):
        path = output / "train" / "weights" / f"{name}.pt"
        report["checkpoints"][name] = {"path": str(path), "sha256": sha256(path), "bytes": path.stat().st_size}
    best = YOLO(report["checkpoints"]["best"]["path"], task="detect")
    if best.names != CLASS_NAMES:
        raise ValueError("Best checkpoint has wrong class mapping")
    prediction_dir = output / "reload_predictions"
    prediction_dir.mkdir(exist_ok=True)
    prediction_rows = [r for cls in ("0", "1") for r in rows
                       if r["split"] == "val" and r["class_ids"] == cls]
    # A fixed, small sample is a reload demonstration, NOT a second evaluation set.
    chosen = []
    for cls in ("0", "1"):
        chosen += [r for r in prediction_rows if r["class_ids"] == cls][:3]
    predictions = []
    for row in chosen:
        result = best.predict(str(loader_root / row["processed_image"]), device=args.device,
                              imgsz=config.imgsz, conf=.25, verbose=False)[0]
        if result.boxes is None or not torch.isfinite(result.boxes.data).all():
            raise ValueError("Invalid reloaded prediction output")
        result.save(filename=str(prediction_dir / Path(row["processed_image"]).name))
        predictions.append({"image": row["processed_image"], "ground_truth_class": int(row["class_ids"]),
                            "conf": .25, "boxes_xyxy_conf_class": result.boxes.data.cpu().tolist()})
    atomic_json(prediction_dir / "predictions.json", predictions)
    report["source_verification_after"] = verify_training_files(args.dataset, rows, decode=False)
    if sha256(args.dataset / "prepared_manifest.csv") != report["source_manifest_sha256"]:
        raise ValueError("Prepared manifest changed during baseline")
    report.update(status="interrupted" if stop_requested[0] else "complete", model_classes=best.names, test_images_used=0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--device", default="0")
    parser.add_argument("--dry-run", action="store_true", help="Metadata only; no writes/import model/download")
    parser.add_argument("--preflight", action="store_true", help="2 epochs, 280 train/80 val; NOT full baseline")
    parser.add_argument("--resume-run", type=Path, help="Continue a verified interrupted baseline, not extend a completed one")
    args = parser.parse_args(argv)
    if args.resume_run and (args.output or args.preflight):
        parser.error("--resume-run cannot be combined with --output/--preflight")
    config = load_config(args.config)
    args.dataset = args.dataset.resolve()
    manifest = args.dataset / "prepared_manifest.csv"
    rows = select_baseline_rows(read_csv(manifest, REQUIRED))
    if args.preflight:
        rows = select_subset(rows, SmokeConfig(seed=config.seed))
    phase = "hardware_preflight" if args.preflight else "baseline"
    report = {"stage": "5.4", "phase": phase, "status": "planned", "config": asdict(config),
              "source_manifest_sha256": sha256(manifest), "dataset_root": str(args.dataset),
              "dataset": baseline_summary(rows), "test_images_used": 0,
              "started_at_utc": datetime.now(timezone.utc).isoformat(),
              "purpose": "First full baseline on train/val. Not held-out test or camera/event accuracy."}
    if args.dry_run:
        print(json.dumps(report, indent=2))
        return 0
    output = (args.resume_run or args.output or AI_PIPELINE_ROOT / "runs" /
              f"step5_4_{phase}_{datetime.now():%Y%m%d_%H%M%S}").resolve()
    if (output.is_relative_to(args.dataset) or args.dataset.is_relative_to(output)
            or output.is_relative_to(AI_PIPELINE_ROOT / "data")):
        raise ValueError("Run output must not overlap source dataset/data directories")
    resume_checkpoint = None
    if args.resume_run:
        resume_checkpoint = validate_resume(output, config, report["source_manifest_sha256"])
        old = json.loads((output / "baseline_report.json").read_text(encoding="utf-8"))
        for source in source_files(args.config):
            if sha256(source) != old["source_files_sha256"].get(source.name):
                raise ValueError(f"Source changed since original run: {source.name}; review before resuming")
        report = old
        report.setdefault("resume_sessions", []).append(datetime.now(timezone.utc).isoformat())
    else:
        output.mkdir(parents=True, exist_ok=False)
        snapshot = output / "source_snapshot"
        snapshot.mkdir()
        report["source_files_sha256"] = {}
        for source in source_files(args.config):
            shutil.copyfile(source, snapshot / source.name)
            report["source_files_sha256"][source.name] = sha256(source)
    # Exclusive OS-held lock releases on crash. It prevents two trainers sharing one run.
    lock = (output / "runner.lock").open("a+b")
    if os.name == "nt":
        import msvcrt
        lock.seek(0)
        if lock.read(1) == b"":
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    started, exit_code = time.perf_counter(), 0
    with lock, (output / "console.log").open("a", encoding="utf-8", buffering=1) as logfile:
        with redirect_stdout(Tee(sys.stdout, logfile)), redirect_stderr(Tee(sys.stderr, logfile)):
            try:
                if shutil.disk_usage(output).free < 2 * 1024**3:
                    raise RuntimeError("Need at least 2 GiB free for checkpoints/logs; no dataset deletion")
                if (output / "STOP_AFTER_EPOCH").exists():
                    raise RuntimeError("STOP_AFTER_EPOCH is present; remove it only when ready to continue")
                report.update(process_id=os.getpid(), status="starting")
                atomic_json(output / "baseline_report.json", report)
                print(f"Stage 5.4 {phase}: {output}", flush=True)
                run(args, config, rows, output, report, resume_checkpoint)
            except (Exception, KeyboardInterrupt) as exc:
                report.update(status="interrupted" if isinstance(exc, KeyboardInterrupt) else "failed",
                              error=f"{type(exc).__name__}: {exc}")
                traceback.print_exc()
                exit_code = 1
            finally:
                report["elapsed_seconds_this_session"] = time.perf_counter() - started
                report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
                atomic_json(output / "baseline_report.json", report)
                print(f"Stage 5.4 status: {report['status']}", flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
