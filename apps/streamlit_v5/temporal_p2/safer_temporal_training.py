"""Prepare and train the SAFER skeleton-sequence development model.

The program is deliberately gated: preparation cannot run until the pose audit
verifies every train/validation video, and training cannot run until the frozen
protocol and every derived shard still match their recorded SHA-256 hashes.
No locked test source is accepted by this module.
"""
from __future__ import annotations

import argparse
import copy
import gzip
import json
import math
import os
import random
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

os.environ["PROCESSOR_ARCHITECTURE"] = "AMD64"
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from aggregate_safer_pose import sha256, write_json
from core import KEY

DEFAULT_AUDIT_DIR = ROOT / "outputs/safer_pose_aggregate_v1_20260914"
DEFAULT_OUTPUT = Path(os.environ.get("SAFER_V1_OUTPUT", str(ROOT / "model_data/safer_v1")))


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def window_arrays(window: dict) -> tuple[np.ndarray, np.ndarray]:
    values = [
        [sample["normalized_xy"][joint] + sample["velocity"][joint] for joint in KEY]
        for sample in window["samples"]
    ]
    array = np.asarray(values, dtype=np.float32)
    if array.shape != (30, len(KEY), 4):
        raise ValueError(f"Unexpected temporal feature shape: {array.shape}")
    mask = np.isfinite(array)
    return np.where(mask, array, 0).astype(np.float32), mask


def class_session_weights(labels: np.ndarray, sessions: list[str]) -> np.ndarray:
    """Give each class equal mass, then each session equal mass within class."""
    if len(labels) != len(sessions) or set(np.unique(labels)) != {0, 1}:
        raise ValueError("Weights require aligned binary labels with both classes")
    weights = np.zeros(len(labels), dtype=np.float32)
    for label in (0, 1):
        indices = np.flatnonzero(labels == label)
        groups = sorted({sessions[index] for index in indices})
        for group in groups:
            members = [index for index in indices if sessions[index] == group]
            weights[members] = 0.5 / len(groups) / len(members)
    weights /= weights.mean()
    return weights


def fit_scaler(shards: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    total = np.zeros((len(KEY), 4), dtype=np.float64)
    total_sq = np.zeros_like(total)
    count = np.zeros_like(total)
    for shard in shards:
        with np.load(shard["path"]) as data:
            x = data["x"].astype(np.float64)
            mask = data["mask"].astype(bool)
        total += np.where(mask, x, 0).sum(axis=(0, 1))
        total_sq += np.where(mask, x * x, 0).sum(axis=(0, 1))
        count += mask.sum(axis=(0, 1))
    safe = np.maximum(count, 1)
    mean = total / safe
    variance = np.maximum(total_sq / safe - mean * mean, 0)
    scale = np.maximum(np.sqrt(variance), 1e-3)
    return mean.astype(np.float32), scale.astype(np.float32)


def transform(x: np.ndarray, mask: np.ndarray, mean: np.ndarray, scale: np.ndarray) -> np.ndarray:
    z = np.where(mask, (x - mean) / scale, 0)
    z = np.clip(z, -10, 10)
    combined = np.concatenate((z, mask.astype(np.float32)), axis=-1)
    return combined.reshape(len(combined), combined.shape[1], -1).astype(np.float32)


class TemporalModel(nn.Module):
    def __init__(self, hidden_size: int = 32):
        super().__init__()
        self.rnn = nn.GRU(len(KEY) * 8, hidden_size, batch_first=True)
        self.head = nn.Sequential(nn.LayerNorm(hidden_size), nn.Linear(hidden_size, 1))

    def forward(self, values):
        _, hidden = self.rnn(values)
        return self.head(hidden[-1]).squeeze(-1)


def binary_metrics(labels, scores, threshold=0.5):
    labels = np.asarray(labels, dtype=np.int64)
    predicted = np.asarray(scores) >= threshold
    tp = int(((labels == 1) & predicted).sum())
    fn = int(((labels == 1) & ~predicted).sum())
    fp = int(((labels == 0) & predicted).sum())
    tn = int(((labels == 0) & ~predicted).sum())
    return {
        "n": int(len(labels)),
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "tn": tn,
        "accuracy": (tp + tn) / len(labels) if len(labels) else None,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "specificity": tn / (tn + fp) if tn + fp else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
    }


def _metadata(window: dict, source: dict) -> dict:
    return {
        "window_id": window["window_id"],
        "source_sha256": source["source_sha256"],
        "session_key": source["session_key"],
        "subject_namespace": source["subject_namespace"],
        "split": source["split"],
        "cohort": source["cohort"],
        "camera": source["camera"],
        "start_ms": window["start_ms"],
        "end_ms": window["end_ms"],
        "label": window["label"],
        "label_reason": window["label_reason"],
        "quality_ok": window["quality_ok"],
    }


def prepare(audit_dir: Path, output: Path) -> dict:
    gate_path = audit_dir / "training_gate.json"
    audit_path = audit_dir / "progress_audit.json"
    gate, audit = read_json(gate_path), read_json(audit_path)
    if not gate["ready"] or not audit["ready_for_training"]:
        raise ValueError("Pose extraction/integrity gate is not ready")
    if gate["audit_sha256"] != sha256(audit_path):
        raise ValueError("Pose audit changed after the gate was written")
    if audit["locked_test_processed"] or audit["errors"] or audit["incomplete"]:
        raise ValueError("Unsafe or incomplete pose audit")
    if output.exists():
        raise ValueError("Temporal output already exists; use a new version")
    staging = output.with_name(output.name + ".staging")
    if staging.exists():
        raise ValueError(f"Staging output already exists and needs review: {staging}")
    staging.mkdir(parents=True)
    try:
        shards = []
        totals = defaultdict(Counter)
        split_subjects = defaultdict(set)
        split_sessions = defaultdict(set)
        for source in audit["verified"]:
            if source["split"] not in {"train", "validation"}:
                raise ValueError("Locked test source entered temporal preparation")
            folder = Path(source["folder"])
            windows_path = folder / "windows.jsonl.gz"
            if sha256(windows_path) != source["windows_sha256"]:
                raise ValueError("Window source changed after pose audit")
            features, masks, labels, index = [], [], [], []
            with gzip.open(windows_path, "rt", encoding="utf-8") as stream:
                for line in stream:
                    window = json.loads(line)
                    if not window["supervised_eligible"]:
                        continue
                    if window["label"] not in (0, 1) or not window["quality_ok"]:
                        raise ValueError("Invalid supervised window")
                    if window["split"] != source["split"] or window["fresh_test_eligible"]:
                        raise ValueError("Window role mismatch")
                    if window["training_eligible"] != (source["split"] == "train"):
                        raise ValueError("Window training eligibility mismatch")
                    x, mask = window_arrays(window)
                    features.append(x)
                    masks.append(mask)
                    labels.append(window["label"])
                    index.append(_metadata(window, source))
            if len(index) != source["supervised_eligible"]:
                raise ValueError("Eligible window count differs from audited manifest")
            if not index:
                continue
            shard_dir = staging / "shards" / source["split"]
            shard_dir.mkdir(parents=True, exist_ok=True)
            shard_path = shard_dir / f"{source['source_sha256'][:16]}.npz"
            index_path = shard_dir / f"{source['source_sha256'][:16]}.index.json"
            np.savez_compressed(
                shard_path,
                x=np.asarray(features, dtype=np.float32),
                mask=np.asarray(masks, dtype=bool),
                y=np.asarray(labels, dtype=np.int8),
            )
            write_json(index_path, index)
            relative_shard = shard_path.relative_to(staging)
            relative_index = index_path.relative_to(staging)
            record = {
                **{key: source[key] for key in (
                    "source_sha256", "session_key", "subject_namespace", "split", "cohort", "camera"
                )},
                "path": str(output / relative_shard),
                "index_path": str(output / relative_index),
                "windows_sha256": source["windows_sha256"],
                "shard_sha256": sha256(shard_path),
                "index_sha256": sha256(index_path),
                "eligible": len(labels),
                "positive": int(sum(label == 1 for label in labels)),
                "negative": int(sum(label == 0 for label in labels)),
            }
            shards.append(record)
            totals[source["split"]].update(
                videos=1,
                eligible=record["eligible"],
                positive=record["positive"],
                negative=record["negative"],
            )
            split_subjects[source["split"]].add(source["subject_namespace"])
            split_sessions[source["split"]].add(source["session_key"])
        if split_subjects["train"] & split_subjects["validation"]:
            raise ValueError("Train/validation subject leakage after sharding")
        if split_sessions["train"] & split_sessions["validation"]:
            raise ValueError("Train/validation session leakage after sharding")
        for split in ("train", "validation"):
            if totals[split]["positive"] == 0 or totals[split]["negative"] == 0:
                raise ValueError(f"{split} lacks one class after quality filtering")

        protocol = {
            "schema": "temporal_safer_protocol_v1",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "status": "frozen_before_training",
            "purpose": "Development model selection from subject-disjoint SAFER train/validation pose sequences",
            "target": "fall onset occurred inside the causal previous two-second skeleton window",
            "architecture": "single-layer unidirectional GRU; hidden 32; 8 joints; xy, velocity and masks",
            "sample_hz": 15,
            "window_samples": 30,
            "seed": 20260914,
            "max_epochs": 30,
            "early_stopping_patience": 6,
            "batch_size": 256,
            "learning_rate": 0.001,
            "weight_decay": 0.01,
            "gradient_clip": 1.0,
            "loss_weighting": "equal class mass; equal session mass within each class; camera views share session mass",
            "scaler_fit": "eligible train shards only; validation excluded",
            "checkpoint_selection": "lowest unweighted eligible validation BCE; first minimum wins",
            "primary_threshold": 0.5,
            "pose_audit": str(audit_path),
            "pose_audit_sha256": sha256(audit_path),
            "training_gate": str(gate_path),
            "training_gate_sha256": sha256(gate_path),
            "code_sha256": sha256(Path(__file__)),
            "key_joints": list(KEY),
            "shards": shards,
            "counts": {key: dict(value) for key, value in totals.items()},
            "locked_test_processed": False,
            "limitations": [
                "Validation is used for checkpoint selection and is not an independent final test.",
                "Pose coverage does not prove landmark accuracy under every occlusion.",
                "Overlapping windows are correlated; event and false-alert-burst metrics are also required.",
                "No real-world quality claim may be made before the separate locked tests are approved and run once.",
            ],
        }
        write_json(staging / "protocol.json", protocol)
        write_json(
            staging / "prepared.json",
            {
                "schema": "temporal_safer_prepared_v1",
                "created_utc": protocol["created_utc"],
                "protocol_sha256": sha256(staging / "protocol.json"),
                "counts": protocol["counts"],
                "training_performed": False,
                "locked_test_processed": False,
            },
        )
        staging.rename(output)
        return read_json(output / "prepared.json")
    except Exception:
        # Keep the failed staging directory as evidence for diagnosis.
        raise


def _load_split(protocol: dict, split: str):
    xs, masks, ys, metadata = [], [], [], []
    for shard in protocol["shards"]:
        if shard["split"] != split:
            continue
        path, index_path = Path(shard["path"]), Path(shard["index_path"])
        if sha256(path) != shard["shard_sha256"] or sha256(index_path) != shard["index_sha256"]:
            raise ValueError("Prepared shard changed after protocol freeze")
        with np.load(path) as data:
            xs.append(data["x"])
            masks.append(data["mask"])
            ys.append(data["y"])
        metadata.extend(read_json(index_path))
    x, mask, y = np.concatenate(xs), np.concatenate(masks), np.concatenate(ys).astype(np.int64)
    if len(metadata) != len(y):
        raise ValueError("Index and tensor lengths differ")
    return x, mask, y, metadata


def _alarm_bursts(metadata, labels, scores, threshold=0.5):
    grouped = defaultdict(list)
    for item, label, score in zip(metadata, labels, scores):
        grouped[item["source_sha256"]].append((item["end_ms"], int(label), float(score)))
    bursts = 0
    negative_ms = 0.0
    detected_sessions = set()
    positive_sessions = set()
    for item, label, score in zip(metadata, labels, scores):
        if label == 1:
            positive_sessions.add(item["session_key"])
            if score >= threshold:
                detected_sessions.add(item["session_key"])
    for rows in grouped.values():
        rows.sort()
        active = False
        previous_time = None
        for end_ms, label, score in rows:
            if label == 0:
                negative_ms += 500.0
                alarm = score >= threshold
                if alarm and (not active or previous_time is None or end_ms - previous_time > 750):
                    bursts += 1
                active = alarm
                previous_time = end_ms
            else:
                active = False
                previous_time = None
    return {
        "fall_sessions": len(positive_sessions),
        "detected_fall_sessions": len(detected_sessions),
        "session_recall": len(detected_sessions) / len(positive_sessions) if positive_sessions else None,
        "background_alarm_bursts": bursts,
        "scored_background_hours": negative_ms / 3_600_000,
        "alarm_bursts_per_scored_background_hour": bursts / (negative_ms / 3_600_000) if negative_ms else None,
        "note": "Background exposure uses 0.5 s stride per eligible negative window; correlated-window bursts are merged per camera video.",
    }


def train(output: Path) -> dict:
    protocol_path, prepared_path = output / "protocol.json", output / "prepared.json"
    protocol, prepared = read_json(protocol_path), read_json(prepared_path)
    if (output / "results.json").exists():
        raise ValueError("Completed temporal experiment is immutable")
    if sha256(protocol_path) != prepared["protocol_sha256"]:
        raise ValueError("Protocol changed after preparation")
    if protocol["code_sha256"] != sha256(Path(__file__)):
        raise ValueError("Training code changed after protocol freeze")
    if sha256(Path(protocol["pose_audit"])) != protocol["pose_audit_sha256"]:
        raise ValueError("Pose audit changed after protocol freeze")
    if sha256(Path(protocol["training_gate"])) != protocol["training_gate_sha256"]:
        raise ValueError("Training gate changed after protocol freeze")
    if protocol["locked_test_processed"]:
        raise ValueError("Locked test entered development protocol")

    train_shards = [row for row in protocol["shards"] if row["split"] == "train"]
    mean, scale = fit_scaler(train_shards)
    np.savez(output / "scaler.npz", mean=mean, scale=scale)
    data = {}
    for split in ("train", "validation"):
        x, mask, y, metadata = _load_split(protocol, split)
        data[split] = (transform(x, mask, mean, scale), y, metadata)
        del x, mask

    seed = protocol["seed"]
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cuda":
        torch.cuda.manual_seed_all(seed)
    train_x, train_y, train_meta = data["train"]
    val_x, val_y, val_meta = data["validation"]
    weights = class_session_weights(train_y, [row["session_key"] for row in train_meta])
    dataset = TensorDataset(
        torch.from_numpy(train_x), torch.from_numpy(train_y.astype(np.float32)), torch.from_numpy(weights)
    )
    generator = torch.Generator().manual_seed(seed)
    loader = DataLoader(dataset, batch_size=protocol["batch_size"], shuffle=True, generator=generator)
    val_tensor = torch.from_numpy(val_x).to(device)
    val_labels = torch.from_numpy(val_y.astype(np.float32)).to(device)
    model = TemporalModel(hidden_size=32).to(device)
    initial = copy.deepcopy(model.state_dict())
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=protocol["learning_rate"], weight_decay=protocol["weight_decay"]
    )
    best_loss, best_epoch, best_state, stale = math.inf, 0, None, 0
    history = []
    for epoch in range(1, protocol["max_epochs"] + 1):
        model.train()
        loss_sum, count = 0.0, 0
        for xb, yb, wb in loader:
            xb, yb, wb = xb.to(device), yb.to(device), wb.to(device)
            optimizer.zero_grad()
            individual = nn.functional.binary_cross_entropy_with_logits(model(xb), yb, reduction="none")
            loss = (individual * wb).mean()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), protocol["gradient_clip"])
            optimizer.step()
            loss_sum += float(loss.detach()) * len(xb)
            count += len(xb)
        model.eval()
        with torch.no_grad():
            val_loss = float(nn.functional.binary_cross_entropy_with_logits(model(val_tensor), val_labels))
        history.append({"epoch": epoch, "weighted_train_bce": loss_sum / count, "validation_bce": val_loss})
        print(json.dumps(history[-1]), flush=True)
        if val_loss < best_loss - 1e-8:
            best_loss, best_epoch = val_loss, epoch
            best_state = copy.deepcopy(model.state_dict())
            stale = 0
        else:
            stale += 1
            if stale >= protocol["early_stopping_patience"]:
                break
    if best_state is None or not any(not torch.equal(best_state[key].cpu(), initial[key].cpu()) for key in best_state):
        raise ValueError("Model weights did not learn")
    model.load_state_dict(best_state)
    model.eval()
    scores = {}
    with torch.no_grad():
        for split, (x, _, _) in data.items():
            tensor = torch.from_numpy(x).to(device)
            chunks = [torch.sigmoid(model(part)).cpu().numpy() for part in tensor.split(2048)]
            scores[split] = np.concatenate(chunks)
    checkpoint = output / "gru.pt"
    torch.save(
        {
            "state_dict": {key: value.cpu() for key, value in best_state.items()},
            "hidden_size": 32,
            "key_joints": list(KEY),
            "mean": torch.from_numpy(mean),
            "scale": torch.from_numpy(scale),
            "threshold": protocol["primary_threshold"],
            "selected_epoch": best_epoch,
            "protocol_sha256": prepared["protocol_sha256"],
            "development_only": True,
            "locked_test_evaluated": False,
        },
        checkpoint,
    )
    saved = torch.load(checkpoint, map_location="cpu", weights_only=True)
    replay_model = TemporalModel(hidden_size=32).to(device)
    replay_model.load_state_dict(saved["state_dict"])
    replay_model.eval()
    with torch.no_grad():
        replay_tensor = torch.from_numpy(val_x).to(device)
        replay_chunks = [torch.sigmoid(replay_model(part)).cpu().numpy() for part in replay_tensor.split(2048)]
        replay = np.concatenate(replay_chunks)
    replay_error = float(np.max(np.abs(replay - scores["validation"])))
    if replay_error > 1e-6:
        raise ValueError("Saved checkpoint replay differs")

    # The saved artifact is intended to be portable to CPU inference.  Compare
    # CPU and training-device scores separately with a numerical tolerance;
    # cross-device GRU kernels need not be bit-identical.
    cpu_replay_model = TemporalModel(hidden_size=32)
    cpu_replay_model.load_state_dict(saved["state_dict"])
    cpu_replay_model.eval()
    with torch.no_grad():
        cpu_tensor = torch.from_numpy(val_x)
        cpu_chunks = [torch.sigmoid(cpu_replay_model(part)).numpy() for part in cpu_tensor.split(2048)]
        cpu_replay = np.concatenate(cpu_chunks)
    cpu_parity_error = float(np.max(np.abs(cpu_replay - scores["validation"])))
    cpu_threshold_disagreements = int(np.sum(
        (cpu_replay >= protocol["primary_threshold"])
        != (scores["validation"] >= protocol["primary_threshold"])
    ))
    if cpu_parity_error > 5e-3 or cpu_threshold_disagreements:
        raise ValueError("CPU checkpoint replay exceeds numerical tolerance")

    result = {
        "schema": "temporal_safer_results_v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "complete_development_only",
        "training_performed": True,
        "locked_test_evaluated": False,
        "device": str(device),
        "selected_epoch": best_epoch,
        "epochs_run": len(history),
        "best_validation_bce": best_loss,
        "parameters": sum(parameter.numel() for parameter in model.parameters()),
        "threshold": protocol["primary_threshold"],
        "train": binary_metrics(train_y, scores["train"], protocol["primary_threshold"]),
        "validation": binary_metrics(val_y, scores["validation"], protocol["primary_threshold"]),
        "validation_event_and_alarm": _alarm_bursts(
            val_meta, val_y, scores["validation"], protocol["primary_threshold"]
        ),
        "checkpoint_sha256": sha256(checkpoint),
        "checkpoint_replay_max_error": replay_error,
        "checkpoint_cpu_parity_max_error": cpu_parity_error,
        "checkpoint_cpu_threshold_disagreements": cpu_threshold_disagreements,
        "scaler_sha256": sha256(output / "scaler.npz"),
        "claims": "Development validation only; no independent real-world quality claim.",
    }
    write_json(output / "history.json", history)
    write_json(
        output / "validation_predictions.json",
        [{**row, "score": float(score)} for row, score in zip(val_meta, scores["validation"])],
    )
    write_json(output / "results.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "train"))
    parser.add_argument("--audit-dir", type=Path, default=DEFAULT_AUDIT_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = prepare(args.audit_dir.resolve(), args.output.resolve()) if args.action == "prepare" else train(args.output.resolve())
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
