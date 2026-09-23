"""Stage 5.3: bounded YOLO11n training, checkpoint reload and validation prediction.

Run from the repository root with ``python -m ai_pipeline.src.detection.smoke_train``.
This does not open the camera, train on the full dataset, or evaluate the test set.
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
import subprocess
import sys
import time
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from ..dataset.caucafall_audit import AI_PIPELINE_ROOT, CLASS_NAMES
from ..dataset.caucafall_prepare import DEFAULT_OUTPUT, sha256
from .smoke_data import REQUIRED, build_subset, load_config, read_csv, select_subset, subset_summary

DEFAULT_CONFIG = AI_PIPELINE_ROOT / "configs" / "caucafall_smoke.yaml"
DEFAULT_WEIGHTS = AI_PIPELINE_ROOT / "models" / "pretrained" / "yolo11n.pt"
WEIGHTS_URL = "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt"
WEIGHTS_SHA256 = "0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1"


def write_json(path: Path, data: dict | list) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def ensure_weights(path: Path, download: bool) -> str:
    """Only load the pinned, official pretrained artifact; never arbitrary pickle."""
    if not path.exists():
        if not download:
            raise FileNotFoundError("Pretrained weights missing. Use --download-weights to fetch the official file.")
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".pt.part")
        with urllib.request.urlopen(WEIGHTS_URL, timeout=30) as response, partial.open("xb") as stream:
            total = 0
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > 50 * 1024 * 1024:
                    raise ValueError("Unexpected model download size")
                stream.write(chunk)
        if sha256(partial) != WEIGHTS_SHA256:
            raise ValueError("Downloaded weights do not match the pinned SHA256; not loading them")
        if path.exists():
            raise FileExistsError("Weights destination appeared during download")
        partial.rename(path)
    digest = sha256(path)
    if digest != WEIGHTS_SHA256:
        raise ValueError("Pretrained weights SHA256 mismatch; refusing to load")
    return digest


def read_training_results(path: Path, epochs: int) -> list[dict[str, float]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = [{k.strip(): float(v) for k, v in row.items()} for row in csv.DictReader(stream)]
    if len(rows) != epochs or [r["epoch"] for r in rows] != list(range(1, epochs + 1)):
        raise ValueError("Training did not complete the requested epochs")
    required = {"train/box_loss", "train/cls_loss", "train/dfl_loss", "val/box_loss",
                "val/cls_loss", "val/dfl_loss", "metrics/mAP50(B)", "metrics/mAP50-95(B)"}
    if any(not required.issubset(row) or not all(math.isfinite(v) for v in row.values()) for row in rows):
        raise ValueError("Missing metrics or non-finite loss/metric in training results")
    return rows


def command_output(args: list[str]) -> str | None:
    try:
        return subprocess.check_output(args, cwd=AI_PIPELINE_ROOT.parent, text=True,
                                       stderr=subprocess.DEVNULL, timeout=15).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def check_table_backend() -> str:
    """Check the dependency used by YOLO checkpoint saving before GPU work."""
    if os.name == "nt" and not platform.machine():
        raise RuntimeError(
            "Windows CPU architecture is missing from this terminal environment. "
            "Open a normal terminal or restore PROCESSOR_ARCHITECTURE from verified OS architecture; "
            "see detection/README.md. Do not disable Polars CPU checks."
        )
    import polars as pl
    if pl.DataFrame({"checkpoint_io_probe": [1]}).to_dict(as_series=False) != {"checkpoint_io_probe": [1]}:
        raise RuntimeError("Polars checkpoint serialization preflight failed")
    return pl.__version__


class Tee:
    def __init__(self, terminal, logfile):
        self.terminal, self.logfile = terminal, logfile

    def write(self, value):
        self.terminal.write(value)
        self.logfile.write(value)
        self.logfile.flush()
        return len(value)

    def flush(self):
        self.terminal.flush()
        self.logfile.flush()

    def isatty(self):
        return False


def run_training(args, config, rows, output: Path, report: dict) -> None:
    # Isolate settings/caches and disable optional network integrations. Do this
    # before importing Ultralytics, which initializes its global settings.
    settings_dir = output / "ultralytics_settings"
    settings_dir.mkdir()
    os.environ.update({"YOLO_CONFIG_DIR": str(settings_dir), "YOLO_OFFLINE": "true",
                       "YOLO_AUTOINSTALL": "false", "MPLCONFIGDIR": str(output / "matplotlib_cache"),
                       "CUBLAS_WORKSPACE_CONFIG": ":4096:8"})
    font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf"
    if font.is_file():
        shutil.copyfile(font, settings_dir / "Arial.ttf")

    polars_version = check_table_backend()
    import torch
    import ultralytics
    from ultralytics import YOLO, settings

    settings.update({key: False for key in ("sync", "clearml", "comet", "dvc", "hub", "mlflow",
                                           "neptune", "raytune", "tensorboard", "wandb")})
    settings.update({"weights_dir": str(args.weights.parent), "runs_dir": str(output),
                     "datasets_dir": str(output / "dataset")})
    if ultralytics.__version__ != "8.3.200" or not torch.__version__.startswith("2.7.1"):
        raise RuntimeError("This smoke entrypoint is verified with ultralytics==8.3.200 and torch==2.7.1.")
    if args.device != "cpu":
        if not args.device.isdecimal() or not torch.cuda.is_available():
            raise RuntimeError("CUDA unavailable. Fix the GPU environment or explicitly select --device cpu.")
        device_index = int(args.device)
        if device_index >= torch.cuda.device_count():
            raise ValueError("Requested CUDA device does not exist")
        torch.cuda.set_device(device_index)
        device_info = {"name": torch.cuda.get_device_name(device_index),
                       "total_memory_bytes": torch.cuda.get_device_properties(device_index).total_memory}
    else:
        device_info = {"name": "CPU", "note": "CPU is supported explicitly but slower; no automatic fallback."}
    torch.set_num_threads(4)
    report["environment"] = {
        "python": platform.python_version(), "platform": platform.platform(),
        "torch": torch.__version__, "cuda_build": torch.version.cuda,
        "cuda_available": torch.cuda.is_available(), "ultralytics": ultralytics.__version__,
        "polars": polars_version, "machine": platform.machine(),
        "device": args.device, "device_info": device_info,
        "nvidia_smi_before": command_output(["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.free",
                                              "--format=csv,noheader"]),
        "git_commit": command_output(["git", "rev-parse", "HEAD"]),
        "git_branch": command_output(["git", "branch", "--show-current"]),
        "working_tree_dirty": bool(command_output(["git", "status", "--porcelain"])),
    }
    write_json(output / "environment.json", report["environment"])
    write_json(output / "package_versions.json", {
        dist.metadata["Name"]: dist.version for dist in importlib.metadata.distributions() if dist.metadata["Name"]
    })
    report["pretrained"] = {"model": "YOLO11n detection", "source": WEIGHTS_URL,
                            "sha256": ensure_weights(args.weights, args.download_weights)}
    report["subset"] = build_subset(args.dataset, rows, output / "dataset")
    report["status"] = "training"
    write_json(output / "smoke_report.json", report)
    model = YOLO(str(args.weights), task="detect")
    parameter_name = "model.0.conv.weight"
    initial_parameter = model.model.state_dict()[parameter_name].detach().float().cpu().clone()
    progress = {}

    def epoch_end(trainer):
        record = {"epoch": trainer.epoch + 1,
                  "metrics": {k: float(v) for k, v in trainer.metrics.items()}}
        progress[trainer.epoch + 1] = record
        write_json(output / "epoch_progress.json", list(progress.values()))
        print(f"[Stage 5.3] Epoch {trainer.epoch + 1}/{config.epochs}; validation/save callback", flush=True)

    model.add_callback("on_fit_epoch_end", epoch_end)
    if args.device != "cpu":
        torch.cuda.reset_peak_memory_stats()
    train_started = time.perf_counter()
    model.train(
        data=str(output / "dataset" / "caucafall_smoke.yaml"),
        project=str(output), name="train", exist_ok=False, device=args.device,
        epochs=config.epochs, imgsz=config.imgsz, batch=config.batch, workers=config.workers,
        seed=config.seed, deterministic=True, amp=args.device != "cpu", cache=False,
        optimizer="AdamW", lr0=config.lr0, nbs=config.batch, warmup_epochs=0,
        mosaic=0, mixup=0, cutmix=0, close_mosaic=0, fliplr=0, flipud=0,
        hsv_h=0, hsv_s=0, hsv_v=0, translate=0, scale=0, degrees=0, shear=0, perspective=0,
        patience=config.epochs + 1, save=True, save_period=-1, val=True, plots=True,
        resume=False, fraction=1.0, compile=False, verbose=False,
    )
    report["training_seconds"] = time.perf_counter() - train_started
    report["amp_enabled"] = bool(model.trainer.amp)
    report["training_results"] = read_training_results(output / "train" / "results.csv", config.epochs)
    if args.device != "cpu":
        report["gpu_peak_allocated_bytes"] = torch.cuda.max_memory_allocated()
        report["gpu_peak_reserved_bytes"] = torch.cuda.max_memory_reserved()
    report["checkpoints"] = {}
    for name in ("best", "last"):
        checkpoint = output / "train" / "weights" / f"{name}.pt"
        if not checkpoint.is_file():
            raise FileNotFoundError(f"Missing checkpoint: {checkpoint}")
        report["checkpoints"][name] = {"path": str(checkpoint), "sha256": sha256(checkpoint),
                                       "bytes": checkpoint.stat().st_size}
    reloaded = YOLO(report["checkpoints"]["best"]["path"], task="detect")
    if reloaded.names != CLASS_NAMES:
        raise ValueError(f"Reloaded model has unexpected classes: {reloaded.names}")
    changed = (reloaded.model.state_dict()[parameter_name].detach().float().cpu() - initial_parameter).abs()
    # A difference over FP16 serialization error is evidence of an actual update.
    serialization_error = (initial_parameter.half().float() - initial_parameter).abs().max().item()
    report["parameter_update_check"] = {"parameter": parameter_name, "max_abs_change": changed.max().item(),
                                        "fp16_rounding_max_error": serialization_error}
    if changed.max().item() <= serialization_error + 1e-6:
        raise ValueError("No backbone update beyond checkpoint rounding error detected")
    prediction_rows = []
    for cls in ("0", "1"):
        prediction_rows.extend([r for r in rows if r["split"] == "val" and r["class_ids"] == cls][:3])
    prediction_dir = output / "reload_predictions"
    prediction_dir.mkdir()
    predictions = []
    for row in prediction_rows:
        result = reloaded.predict(str(output / "dataset" / row["processed_image"]),
                                  device=args.device, imgsz=config.imgsz, conf=0.25, verbose=False)[0]
        boxes = result.boxes
        if boxes is None or not torch.isfinite(boxes.data).all().item():
            raise ValueError("Invalid prediction output")
        predicted_path = prediction_dir / Path(row["processed_image"]).name
        result.save(filename=str(predicted_path))
        predictions.append({"image": row["processed_image"], "ground_truth_class": CLASS_NAMES[int(row["class_ids"])],
                            "prediction_image": str(predicted_path), "confidence_threshold": 0.25,
                            "boxes_xyxy_conf_class": boxes.data.cpu().tolist(), "speed_ms": result.speed})
    write_json(prediction_dir / "predictions.json", predictions)
    report["reload_prediction"] = {"images": len(predictions), "classes": reloaded.names,
                                    "boxes_per_image": [len(p["boxes_xyxy_conf_class"]) for p in predictions],
                                    "zero_detections_is_valid_smoke_output": True}
    if sha256(args.dataset / "prepared_manifest.csv") != report["source_manifest_sha256"]:
        raise ValueError("Source manifest changed during the smoke run")
    report["status"] = "complete"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--device", default="0", help="One CUDA index, or explicit 'cpu'")
    parser.add_argument("--download-weights", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Inspect subset metadata only; no writes/training/download")
    args = parser.parse_args(argv)
    config = load_config(args.config)
    args.dataset, args.weights = args.dataset.resolve(), args.weights.resolve()
    manifest = args.dataset / "prepared_manifest.csv"
    rows = select_subset(read_csv(manifest, REQUIRED), config)
    report = {"stage": "5.3", "status": "planned", "config": asdict(config),
              "source_manifest_sha256": sha256(manifest), "config_sha256": sha256(args.config),
              "subset": subset_summary(rows), "test_images_used": 0,
              "purpose": "Pipeline smoke test only; metrics are not final research results.",
              "started_at_utc": datetime.now(timezone.utc).isoformat()}
    if args.dry_run:
        print(json.dumps(report, indent=2))
        return 0
    output = (args.output or AI_PIPELINE_ROOT / "runs" / f"step5_3_{datetime.now():%Y%m%d_%H%M%S}").resolve()
    if output.is_relative_to(args.dataset) or output.is_relative_to(AI_PIPELINE_ROOT / "data"):
        raise ValueError("Run output must not be inside dataset/data directories")
    output.mkdir(parents=True, exist_ok=False)
    snapshot = output / "source_snapshot"
    snapshot.mkdir()
    report["source_files_sha256"] = {}
    for source in (Path(__file__), Path(__file__).with_name("smoke_data.py"), args.config):
        shutil.copyfile(source, snapshot / source.name)
        report["source_files_sha256"][source.name] = sha256(source)
    started = time.perf_counter()
    exit_code = 0
    with (output / "console.log").open("w", encoding="utf-8", buffering=1) as logfile:
        with redirect_stdout(Tee(sys.stdout, logfile)), redirect_stderr(Tee(sys.stderr, logfile)):
            try:
                print(f"Stage 5.3 output: {output}", flush=True)
                run_training(args, config, rows, output, report)
            except (Exception, KeyboardInterrupt) as exc:
                import traceback
                report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
                traceback.print_exc()
                exit_code = 1
            finally:
                report["elapsed_seconds"] = time.perf_counter() - started
                report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
                write_json(output / "smoke_report.json", report)
                print(f"Stage 5.3 status: {report['status']}; report: {output / 'smoke_report.json'}", flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
