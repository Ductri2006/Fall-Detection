"""Hard-negative SAFER temporal model v2 with a sealed development evaluation step."""
from __future__ import annotations

import argparse
import copy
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
from safer_temporal_training import TemporalModel, _load_split, binary_metrics, sha256, transform, write_json
from temporal_alert_policy import run_policy

V1 = Path(os.environ.get("SAFER_V1_OUTPUT", str(ROOT / "model_data/safer_v1")))
OUTPUT = Path(os.environ.get("SAFER_V2_OUTPUT", str(ROOT / "model_data/safer_v2")))
ALERT_V1 = ROOT / "outputs/safer_alert_policy_v1_20260915"
CALIBRATION_SUBJECTS = {"inlab:p011", "inlab:p015", "inlab:p030", "inlab:p039"}
EVALUATION_SUBJECTS = {"inlab:p003", "inlab:p014", "inlab:p033"}
TARGET_ACTIONS = {
    "adjust_posture", "bend", "getting_up", "sit", "sit_floor", "sitting_down",
    "transfer", "walk", "walk_cane",
}
BASELINE_POLICY = {
    "immediate_threshold": 1.1, "sustained_threshold": 0.5,
    "consecutive_windows": 1, "max_gap_ms": 750.0, "cooldown_ms": 5000.0,
}
IMMEDIATE_GRID = [0.95, 0.975, 0.99, 0.995, 1.1]
SUSTAINED_GRID = [0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.825, 0.85, 0.875, 0.9]
FIXED_POLICY = {"consecutive_windows": 2, "max_gap_ms": 750.0, "cooldown_ms": 5000.0}


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def public_metrics(result: dict) -> dict:
    return {key: value for key, value in result.items() if key != "annotated_alerts"}


def infer_raw(model: nn.Module, x: np.ndarray, mask: np.ndarray, mean: np.ndarray, scale: np.ndarray,
              device: torch.device, batch_size: int = 2048) -> np.ndarray:
    model.eval()
    outputs = []
    with torch.no_grad():
        for start in range(0, len(x), batch_size):
            z = transform(x[start:start + batch_size], mask[start:start + batch_size], mean, scale)
            tensor = torch.from_numpy(z).to(device)
            outputs.append(torch.sigmoid(model(tensor)).cpu().numpy())
    return np.concatenate(outputs) if outputs else np.empty(0, dtype=np.float32)


def fit_array_scaler(x: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    values = x.astype(np.float64)
    valid = mask.astype(bool)
    count = valid.sum(axis=(0, 1))
    safe = np.maximum(count, 1)
    total = np.where(valid, values, 0).sum(axis=(0, 1))
    total_sq = np.where(valid, values * values, 0).sum(axis=(0, 1))
    mean = total / safe
    variance = np.maximum(total_sq / safe - mean * mean, 0)
    return mean.astype(np.float32), np.maximum(np.sqrt(variance), 1e-3).astype(np.float32)


def action_lookup(metadata: list[dict]) -> list[str]:
    cache = {}
    actions = []
    for row in metadata:
        session = row["session_key"]
        if session not in cache:
            cache[session] = read(Path(session)).get("intervals", [])
        timestamp = float(row["end_ms"])
        candidates = [item for item in cache[session]
                      if float(item["start_ms"]) <= timestamp < float(item["end_ms"])]
        actions.append(candidates[0]["action"] if candidates else "unannotated_or_gap")
    return actions


def hard_negative_weights(labels: np.ndarray, sessions: list[str], hard_mask: np.ndarray,
                          actions: list[str], hard_share_of_negative: float = 0.30) -> np.ndarray:
    """Balance classes while reserving part of negative mass for hard actions."""
    labels = np.asarray(labels, dtype=np.int64)
    hard_mask = np.asarray(hard_mask, dtype=bool)
    if len(labels) != len(sessions) or len(labels) != len(actions) or hard_mask.shape != labels.shape:
        raise ValueError("Hard-negative inputs are not aligned")
    if set(np.unique(labels)) != {0, 1} or np.any(hard_mask & (labels != 0)):
        raise ValueError("Hard negatives must be a subset of the negative class")
    if not hard_mask.any() or not 0 < hard_share_of_negative < 1:
        raise ValueError("A nonempty hard pool and bounded share are required")
    weights = np.zeros(len(labels), dtype=np.float64)

    def distribute(indices: np.ndarray, total_mass: float, group_values: list[str]) -> None:
        groups = sorted({group_values[index] for index in indices})
        for group in groups:
            group_indices = np.asarray([index for index in indices if group_values[index] == group])
            weights[group_indices] += total_mass / len(groups) / len(group_indices)

    positive = np.flatnonzero(labels == 1)
    negative = np.flatnonzero(labels == 0)
    hard = np.flatnonzero(hard_mask)
    distribute(positive, 0.5, sessions)
    distribute(negative, 0.5 * (1 - hard_share_of_negative), sessions)
    # Equal action mass prevents the most common posture from swallowing the hard pool.
    action_session = [f"{action}|{session}" for action, session in zip(actions, sessions)]
    distribute(hard, 0.5 * hard_share_of_negative, action_session)
    weights *= len(labels) / weights.sum()
    return weights.astype(np.float32)


def save_split(folder: Path, name: str, x, mask, y, metadata, extra=None) -> dict:
    path, index_path = folder / f"{name}.npz", folder / f"{name}_index.json"
    arrays = {"x": x, "mask": mask, "y": y}
    if extra:
        arrays.update(extra)
    np.savez_compressed(path, **arrays)
    write_json(index_path, metadata)
    return {
        "name": name, "path": path.name, "index_path": index_path.name, "n": len(y),
        "positive": int((y == 1).sum()), "negative": int((y == 0).sum()),
        "array_sha256": sha256(path), "index_sha256": sha256(index_path),
    }


def load_prepared(output: Path, name: str, prepared: dict):
    info = next(item for item in prepared["splits"] if item["name"] == name)
    path, index_path = output / info["path"], output / info["index_path"]
    if sha256(path) != info["array_sha256"] or sha256(index_path) != info["index_sha256"]:
        raise ValueError(f"Prepared {name} split changed")
    data = dict(np.load(path))
    metadata = read(index_path)
    if len(metadata) != len(data["y"]):
        raise ValueError(f"Prepared {name} index differs")
    return data, metadata


def prepare(output: Path = OUTPUT) -> dict:
    if output.exists():
        raise ValueError("V2 output already exists; completed or partial data must be reviewed")
    staging = output.with_name(output.name + ".staging")
    if staging.exists():
        raise ValueError("V2 staging already exists")
    staging.mkdir(parents=True)
    try:
        v1_protocol_path = V1 / "protocol.json"
        v1_results_path = V1 / "results.json"
        v1_checkpoint_path = V1 / "gru.pt"
        alert_protocol_path = ALERT_V1 / "analysis_protocol.json"
        alert_errors_path = ALERT_V1 / "error_analysis.json"
        alert_selected_path = ALERT_V1 / "selected_policy.json"
        v1_protocol, v1_results = read(v1_protocol_path), read(v1_results_path)
        alert_protocol, alert_errors = read(alert_protocol_path), read(alert_errors_path)
        if v1_results["locked_test_evaluated"] or v1_protocol["locked_test_processed"]:
            raise ValueError("Unsafe v1 input")
        if alert_protocol["locked_test_evaluated"] or set(alert_errors["by_action"]) != TARGET_ACTIONS:
            raise ValueError("Alert-analysis input differs from the preregistered target actions")

        train_x, train_mask, train_y, train_meta = _load_split(v1_protocol, "train")
        val_x, val_mask, val_y, val_meta = _load_split(v1_protocol, "validation")
        subjects = {row["subject_namespace"] for row in val_meta}
        if CALIBRATION_SUBJECTS | EVALUATION_SUBJECTS != subjects or CALIBRATION_SUBJECTS & EVALUATION_SUBJECTS:
            raise ValueError("V2 partitions are not exact and subject-disjoint")

        checkpoint = torch.load(v1_checkpoint_path, map_location="cpu", weights_only=True)
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = TemporalModel(hidden_size=int(checkpoint["hidden_size"])).to(device)
        model.load_state_dict(checkpoint["state_dict"])
        v1_train_scores = infer_raw(
            model, train_x, train_mask, checkpoint["mean"].numpy(), checkpoint["scale"].numpy(), device
        )
        actions = action_lookup(train_meta)
        hard_mask = (train_y == 0) & (v1_train_scores >= 0.5)
        if int(hard_mask.sum()) < 100:
            raise ValueError("Unexpectedly small hard-negative pool")
        action_counts = Counter(action for action, hard in zip(actions, hard_mask) if hard)
        target_counts = {action: int(action_counts.get(action, 0)) for action in sorted(TARGET_ACTIONS)}
        weights = hard_negative_weights(train_y, [row["session_key"] for row in train_meta], hard_mask, actions)
        negative_mass = float(weights[train_y == 0].sum() / weights.sum())
        positive_mass = float(weights[train_y == 1].sum() / weights.sum())
        hard_bonus_target = 0.15
        if abs(negative_mass - 0.5) > 1e-6 or abs(positive_mass - 0.5) > 1e-6:
            raise ValueError("Class mass drifted")

        calibration_indices = np.asarray([row["subject_namespace"] in CALIBRATION_SUBJECTS for row in val_meta])
        evaluation_indices = np.asarray([row["subject_namespace"] in EVALUATION_SUBJECTS for row in val_meta])
        if np.any(calibration_indices & evaluation_indices) or not np.all(calibration_indices | evaluation_indices):
            raise ValueError("Partition mask failure")
        split_info = [
            save_split(staging, "train", train_x, train_mask, train_y, train_meta,
                       {"hard_negative": hard_mask, "sample_weight": weights, "v1_score": v1_train_scores}),
            save_split(staging, "calibration", val_x[calibration_indices], val_mask[calibration_indices],
                       val_y[calibration_indices], [row for row, keep in zip(val_meta, calibration_indices) if keep]),
            save_split(staging, "evaluation", val_x[evaluation_indices], val_mask[evaluation_indices],
                       val_y[evaluation_indices], [row for row, keep in zip(val_meta, evaluation_indices) if keep]),
        ]
        mining = {
            "schema": "safer_hard_negative_mining_v2",
            "definition": "training negative window with v1 score >= 0.5",
            "hard_negative_windows": int(hard_mask.sum()),
            "all_training_negatives": int((train_y == 0).sum()),
            "by_action": dict(sorted(action_counts.items())),
            "evaluation_error_target_actions": sorted(TARGET_ACTIONS),
            "target_action_hard_counts": target_counts,
            "v1_score_summary": {
                "hard_min": float(v1_train_scores[hard_mask].min()),
                "hard_median": float(np.median(v1_train_scores[hard_mask])),
                "hard_max": float(v1_train_scores[hard_mask].max()),
            },
            "source_scope": "train only",
            "evaluation_windows_used_for_training": 0,
        }
        write_json(staging / "hard_negative_mining.json", mining)
        protocol = {
            "schema": "temporal_safer_protocol_v2",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "status": "frozen_before_training",
            "purpose": "From-scratch GRU with train-only hard-negative emphasis",
            "architecture": "same v1 single-layer unidirectional GRU; hidden 32; 8 joints; xy, velocity and masks",
            "seed": 20260915,
            "max_epochs": 30,
            "early_stopping_patience": 8,
            "batch_size": 256,
            "learning_rate": 0.001,
            "weight_decay": 0.01,
            "gradient_clip": 1.0,
            "checkpoint_selection": "lowest unweighted calibration BCE; first minimum wins",
            "scaler_fit": "train only",
            "hard_negative_definition": mining["definition"],
            "loss_mass": {
                "fall": 0.5, "no_fall": 0.5,
                "hard_negative_bonus_within_no_fall": 0.30,
                "hard_negative_bonus_total": hard_bonus_target,
                "base_mass_equal_by_session": True,
                "hard_bonus_equal_by_action_and_session": True,
            },
            "calibration_subjects": sorted(CALIBRATION_SUBJECTS),
            "evaluation_subjects": sorted(EVALUATION_SUBJECTS),
            "evaluation_access_policy": "train action must not open evaluation.npz or evaluation_index.json",
            "policy_grid": {"immediate_threshold": IMMEDIATE_GRID, "sustained_threshold": SUSTAINED_GRID, **FIXED_POLICY},
            "policy_selection": "event recall >= 0.9302 and camera-event recall >= 0.80 on calibration; minimize false alerts/hour",
            "v1_inputs": {
                str(path): sha256(path) for path in (
                    v1_protocol_path, v1_results_path, v1_checkpoint_path,
                    alert_protocol_path, alert_errors_path, alert_selected_path,
                )
            },
            "code_sha256": sha256(Path(__file__)),
            "locked_test_processed": False,
            "locked_test_evaluated": False,
            "limitations": [
                "Evaluation subjects were previously inspected in the v1 development analysis, so they are not an untouched test.",
                "No new long continuous ADL source was added in this isolated hard-negative experiment.",
                "Hard negatives are errors on training subjects and may not generalize to new people or cameras.",
            ],
        }
        write_json(staging / "protocol.json", protocol)
        prepared = {
            "schema": "temporal_safer_prepared_v2",
            "created_utc": protocol["created_utc"],
            "protocol_sha256": sha256(staging / "protocol.json"),
            "hard_negative_mining_sha256": sha256(staging / "hard_negative_mining.json"),
            "splits": split_info,
            "class_mass_check": {"fall": positive_mass, "no_fall": negative_mass},
            "locked_test_processed": False,
        }
        write_json(staging / "prepared.json", prepared)
        staging.rename(output)
        return read(output / "prepared.json")
    except Exception:
        raise


def select_policy(rows: list[dict]) -> tuple[dict | None, list[dict]]:
    sweep = []
    for immediate in IMMEDIATE_GRID:
        for sustained in SUSTAINED_GRID:
            if immediate <= sustained:
                continue
            policy = {"immediate_threshold": immediate, "sustained_threshold": sustained, **FIXED_POLICY}
            metrics = public_metrics(run_policy(rows, policy))
            eligible = metrics["event_recall"] >= 0.9302 and metrics["view_event_recall"] >= 0.80
            sweep.append({"policy": policy, "calibration": metrics, "eligible": eligible})
    eligible_rows = [row for row in sweep if row["eligible"]]
    if not eligible_rows:
        return None, sweep
    chosen = min(eligible_rows, key=lambda row: (
        row["calibration"]["false_alerts_per_hour"],
        -row["calibration"]["view_event_recall"], -row["calibration"]["event_recall"],
        row["policy"]["immediate_threshold"], row["policy"]["sustained_threshold"],
    ))
    return chosen, sweep


def train(output: Path = OUTPUT) -> dict:
    protocol_path, prepared_path = output / "protocol.json", output / "prepared.json"
    protocol, prepared = read(protocol_path), read(prepared_path)
    if (output / "training_results.json").exists():
        raise ValueError("V2 training is immutable and already complete")
    if sha256(protocol_path) != prepared["protocol_sha256"] or protocol["code_sha256"] != sha256(Path(__file__)):
        raise ValueError("Frozen v2 protocol or code changed")
    for path, digest in protocol["v1_inputs"].items():
        if sha256(Path(path)) != digest:
            raise ValueError(f"V1 input changed: {path}")
    if protocol["locked_test_processed"]:
        raise ValueError("Locked test entered v2")
    # Evaluation files are deliberately not opened in this function.
    train_data, train_meta = load_prepared(output, "train", prepared)
    calibration_data, calibration_meta = load_prepared(output, "calibration", prepared)
    mean, scale = fit_array_scaler(train_data["x"], train_data["mask"])
    np.savez(output / "scaler.npz", mean=mean, scale=scale)
    train_x = transform(train_data["x"], train_data["mask"], mean, scale)
    calibration_x = transform(calibration_data["x"], calibration_data["mask"], mean, scale)
    train_y = train_data["y"].astype(np.int64)
    calibration_y = calibration_data["y"].astype(np.int64)

    seed = protocol["seed"]
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cuda":
        torch.cuda.manual_seed_all(seed)
    loader = DataLoader(
        TensorDataset(torch.from_numpy(train_x), torch.from_numpy(train_y.astype(np.float32)),
                      torch.from_numpy(train_data["sample_weight"].astype(np.float32))),
        batch_size=protocol["batch_size"], shuffle=True, generator=torch.Generator().manual_seed(seed),
    )
    calibration_tensor = torch.from_numpy(calibration_x).to(device)
    calibration_labels = torch.from_numpy(calibration_y.astype(np.float32)).to(device)
    model = TemporalModel(hidden_size=32).to(device)
    initial = copy.deepcopy(model.state_dict())
    optimizer = torch.optim.AdamW(model.parameters(), lr=protocol["learning_rate"], weight_decay=protocol["weight_decay"])
    best_loss, best_epoch, best_state, stale = math.inf, 0, None, 0
    history = []
    for epoch in range(1, protocol["max_epochs"] + 1):
        model.train(); total_loss = 0.0; count = 0
        for xb, yb, wb in loader:
            xb, yb, wb = xb.to(device), yb.to(device), wb.to(device)
            optimizer.zero_grad()
            loss_each = nn.functional.binary_cross_entropy_with_logits(model(xb), yb, reduction="none")
            loss = (loss_each * wb).mean()
            loss.backward(); nn.utils.clip_grad_norm_(model.parameters(), protocol["gradient_clip"]); optimizer.step()
            total_loss += float(loss.detach()) * len(xb); count += len(xb)
        model.eval()
        with torch.no_grad():
            calibration_bce = float(nn.functional.binary_cross_entropy_with_logits(model(calibration_tensor), calibration_labels))
        row = {"epoch": epoch, "weighted_train_bce": total_loss / count, "calibration_bce": calibration_bce}
        history.append(row); print(json.dumps(row), flush=True)
        if calibration_bce < best_loss - 1e-8:
            best_loss, best_epoch, best_state, stale = calibration_bce, epoch, copy.deepcopy(model.state_dict()), 0
        else:
            stale += 1
            if stale >= protocol["early_stopping_patience"]:
                break
    if best_state is None or not any(not torch.equal(best_state[key].cpu(), initial[key].cpu()) for key in best_state):
        raise ValueError("V2 did not learn")
    model.load_state_dict(best_state); model.eval()
    with torch.no_grad():
        train_scores = np.concatenate([torch.sigmoid(model(part.to(device))).cpu().numpy() for part in torch.from_numpy(train_x).split(2048)])
        calibration_scores = np.concatenate([torch.sigmoid(model(part.to(device))).cpu().numpy() for part in torch.from_numpy(calibration_x).split(2048)])
    checkpoint_path = output / "gru.pt"
    torch.save({
        "state_dict": {key: value.cpu() for key, value in best_state.items()}, "hidden_size": 32,
        "mean": torch.from_numpy(mean), "scale": torch.from_numpy(scale), "selected_epoch": best_epoch,
        "protocol_sha256": prepared["protocol_sha256"], "development_only": True,
        "locked_test_evaluated": False,
    }, checkpoint_path)
    replay = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    replay_model = TemporalModel(hidden_size=32); replay_model.load_state_dict(replay["state_dict"]); replay_model.eval()
    with torch.no_grad():
        cpu_scores = np.concatenate([torch.sigmoid(replay_model(part)).numpy() for part in torch.from_numpy(calibration_x).split(2048)])
    cpu_error = float(np.max(np.abs(cpu_scores - calibration_scores)))
    if cpu_error > 5e-3:
        raise ValueError("V2 CPU replay error")

    calibration_rows = [{**row, "score": float(score)} for row, score in zip(calibration_meta, calibration_scores)]
    selected, sweep = select_policy(calibration_rows)
    write_json(output / "history.json", history)
    write_json(output / "calibration_predictions.json", calibration_rows)
    write_json(output / "policy_sweep.json", {"schema": "temporal_safer_policy_sweep_v2", "rows": sweep})
    policy_record = {
        "schema": "temporal_safer_selected_policy_v2", "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "frozen_before_evaluation", "selected": selected is not None,
        "policy": selected["policy"] if selected else None,
        "calibration_metrics": selected["calibration"] if selected else None,
        "selection_constraints": {"event_recall_min": 0.9302, "view_event_recall_min": 0.80},
        "evaluation_opened": False, "locked_test_evaluated": False,
    }
    write_json(output / "selected_policy.json", policy_record)
    result = {
        "schema": "temporal_safer_training_results_v2", "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "training_complete_evaluation_sealed", "device": str(device),
        "selected_epoch": best_epoch, "epochs_run": len(history), "best_calibration_bce": best_loss,
        "train": binary_metrics(train_y, train_scores),
        "calibration": binary_metrics(calibration_y, calibration_scores),
        "selected_policy_available": selected is not None,
        "checkpoint_sha256": sha256(checkpoint_path), "scaler_sha256": sha256(output / "scaler.npz"),
        "cpu_calibration_max_error": cpu_error, "evaluation_opened": False,
        "locked_test_evaluated": False,
    }
    write_json(output / "training_results.json", result)
    return result


def evaluate(output: Path = OUTPUT) -> dict:
    if (output / "final_results.json").exists():
        raise ValueError("V2 evaluation is immutable and already complete")
    protocol, prepared = read(output / "protocol.json"), read(output / "prepared.json")
    training_result, policy_record = read(output / "training_results.json"), read(output / "selected_policy.json")
    if training_result["status"] != "training_complete_evaluation_sealed" or not policy_record["selected"]:
        raise ValueError("V2 has no frozen candidate policy")
    if policy_record["evaluation_opened"] or protocol["locked_test_evaluated"]:
        raise ValueError("Unsafe evaluation state")
    # First and only model-scoring access to the prepared evaluation split.
    data, metadata = load_prepared(output, "evaluation", prepared)
    checkpoint = torch.load(output / "gru.pt", map_location="cpu", weights_only=True)
    model = TemporalModel(hidden_size=int(checkpoint["hidden_size"])); model.load_state_dict(checkpoint["state_dict"])
    scores = infer_raw(model, data["x"], data["mask"], checkpoint["mean"].numpy(), checkpoint["scale"].numpy(), torch.device("cpu"))
    rows = [{**row, "score": float(score)} for row, score in zip(metadata, scores)]
    v2_metrics = public_metrics(run_policy(rows, policy_record["policy"]))
    v2_baseline = public_metrics(run_policy(rows, BASELINE_POLICY))

    v1_rows_all = read(V1 / "validation_predictions.json")
    v1_rows = [row for row in v1_rows_all if row["subject_namespace"] in EVALUATION_SUBJECTS]
    if [row["window_id"] for row in v1_rows] != [row["window_id"] for row in rows]:
        raise ValueError("V1/V2 evaluation windows differ")
    v1_policy = read(ALERT_V1 / "selected_policy.json")["selected_policy"]
    v1_metrics = public_metrics(run_policy(v1_rows, v1_policy))
    result = {
        "schema": "temporal_safer_final_results_v2", "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "complete_development_only", "evaluation_subjects": sorted(EVALUATION_SUBJECTS),
        "evaluation_windows": len(rows), "v1_selected_policy": v1_policy, "v2_selected_policy": policy_record["policy"],
        "v1": v1_metrics, "v2_baseline": v2_baseline, "v2": v2_metrics,
        "window_metrics_v2_at_0_5": binary_metrics(data["y"].astype(np.int64), scores),
        "checkpoint_sha256": sha256(output / "gru.pt"),
        "evaluation_opened_after_policy_frozen": True,
        "locked_test_evaluated": False,
        "claims": "Development comparison only; not an untouched test or field-quality estimate.",
    }
    write_json(output / "evaluation_predictions.json", rows)
    write_json(output / "final_results.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "train", "evaluate"))
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    operation = {"prepare": prepare, "train": train, "evaluate": evaluate}[args.action]
    print(json.dumps(operation(args.output.resolve()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
