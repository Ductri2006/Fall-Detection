"""Train a compact V5 with grouped OOF validation and weak GMD video labels."""
from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import json
import math
import os
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporal_alert_policy import generate_alerts, run_policy


OUT = Path(os.environ.get("V5_MODEL_DIR", str(ROOT / "model_data/v5")))
SAFER = Path(os.environ.get("SAFER_V1_OUTPUT", str(ROOT / "model_data/safer_v1")))
FOLDS = 3
SEEDS = [202609191, 202609192, 202609193]
HYPER = {
    "hidden_size": 48,
    "projection_size": 48,
    "dropout": 0.25,
    "max_epochs": 18,
    "early_stopping_patience": 4,
    "batch_size": 512,
    "learning_rate": 0.0004,
    "weight_decay": 0.002,
    "gradient_clip": 1.0,
    "mil_weight": 0.70,
    "mil_bags_per_class_per_step": 1,
    "mil_top_fraction": 0.20,
    "mirror_probability": 0.50,
    "joint_dropout_probability": 0.035,
    "time_dropout_probability": 0.020,
    "feature_noise_std": 0.025,
}
POLICY_GRID = {
    "immediate_threshold": [0.90, 0.95, 0.98, 0.99, 1.10],
    "sustained_threshold": [0.40, 0.50, 0.60, 0.70, 0.80],
    "consecutive_windows": [2, 3],
    "max_gap_ms": 750.0,
    "cooldown_ms": 5000.0,
}


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def sha256(path: Path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class V5Model(nn.Module):
    """Small causal encoder; no RGB or source identity enters the network."""
    def __init__(self, projection_size=48, hidden_size=48, dropout=0.25):
        super().__init__()
        self.project = nn.Sequential(nn.Linear(64, projection_size), nn.LayerNorm(projection_size), nn.GELU())
        self.rnn = nn.GRU(projection_size, hidden_size, batch_first=True)
        self.head = nn.Sequential(nn.LayerNorm(hidden_size), nn.Dropout(dropout), nn.Linear(hidden_size, 1))

    def forward(self, values):
        projected = self.project(values)
        _, hidden = self.rnn(projected)
        return self.head(hidden[-1]).squeeze(-1)


def balanced_subject_folds(stats: dict[str, dict], folds=FOLDS) -> dict[str, int]:
    """Deterministically balance positive, negative and subject counts without splitting a person."""
    subjects = sorted(stats)
    def negative(row):
        return row.get("negative", row["total"] - row["positive"])
    targets = {
        "positive": sum(row["positive"] for row in stats.values()) / folds,
        "negative": sum(negative(row) for row in stats.values()) / folds,
        "count": len(subjects) / folds,
    }

    def objective(assignment):
        buckets = [{"positive": 0, "negative": 0, "count": 0} for _ in range(folds)]
        for subject, fold in assignment.items():
            buckets[fold]["positive"] += stats[subject]["positive"]
            buckets[fold]["negative"] += negative(stats[subject])
            buckets[fold]["count"] += 1
        return sum(
            ((row["positive"] - targets["positive"]) / max(targets["positive"], 1)) ** 2
            + ((row["negative"] - targets["negative"]) / max(targets["negative"], 1)) ** 2
            + 0.03 * ((row["count"] - targets["count"]) / max(targets["count"], 1)) ** 2
            for row in buckets
        )

    rng = random.Random(20260919)
    best = None
    for _ in range(200):
        order = subjects.copy(); rng.shuffle(order)
        assignment = {}
        for subject in order:
            choices = []
            for fold in range(folds):
                assignment[subject] = fold
                choices.append((objective(assignment), fold))
            assignment[subject] = min(choices)[1]
        for _ in range(10):
            changed = False; baseline = objective(assignment)
            for subject in subjects:
                original = assignment[subject]
                for fold in range(folds):
                    if fold == original:
                        continue
                    assignment[subject] = fold; candidate = objective(assignment)
                    if candidate < baseline - 1e-12:
                        baseline = candidate; original = fold; changed = True
                    else:
                        assignment[subject] = original
            if not changed:
                break
        candidate = objective(assignment)
        if best is None or candidate < best[0]:
            best = (candidate, assignment.copy())
    return best[1]


def load_effective_protocol(output: Path):
    """Apply an auditable pre-training amendment while preserving the original frozen protocol."""
    protocol_path = output / "training_protocol.json"
    protocol = read(protocol_path)
    amendment_path = output / "training_protocol_amendment_01.json"
    if not amendment_path.exists():
        if sha256(Path(__file__)) != protocol["code_sha256"]:
            raise ValueError("V5 training code drift")
        return protocol, None
    amendment = read(amendment_path)
    if amendment["training_protocol_sha256"] != sha256(protocol_path):
        raise ValueError("V5 training protocol amendment does not match the frozen protocol")
    if amendment["accepted_code_sha256"] != sha256(Path(__file__)):
        raise ValueError("V5 amended training code drift")
    if not amendment["before_training"] or amendment["training_or_model_selection_observations"] != 0:
        raise ValueError("Invalid V5 pre-training amendment")
    effective = copy.deepcopy(protocol)
    effective["safer_subject_fold"] = amendment["replacement_safer_subject_fold"]
    return effective, amendment_path


def mil_pool(logits: torch.Tensor, top_fraction: float = HYPER["mil_top_fraction"]):
    if logits.ndim != 1 or not len(logits):
        raise ValueError("MIL pooling requires a non-empty one-dimensional bag")
    count = max(1, int(math.ceil(len(logits) * top_fraction)))
    return torch.topk(logits, count).values.mean()


def auc(labels, scores):
    labels = np.asarray(labels, dtype=np.int64); scores = np.asarray(scores, dtype=np.float64)
    positive = np.flatnonzero(labels == 1); negative = np.flatnonzero(labels == 0)
    if not len(positive) or not len(negative):
        return None
    comparisons = scores[positive, None] - scores[negative]
    return float(((comparisons > 0).sum() + 0.5 * (comparisons == 0).sum()) / comparisons.size)


def binary_metrics(labels, scores, threshold=0.5):
    labels = np.asarray(labels, dtype=np.int64); predicted = np.asarray(scores) >= threshold
    tp = int(((labels == 1) & predicted).sum()); fn = int(((labels == 1) & ~predicted).sum())
    fp = int(((labels == 0) & predicted).sum()); tn = int(((labels == 0) & ~predicted).sum())
    return {"n": len(labels), "tp": tp, "fn": fn, "fp": fp, "tn": tn,
            "recall": tp / (tp + fn) if tp + fn else None,
            "specificity": tn / (tn + fp) if tn + fp else None,
            "balanced_accuracy": .5 * (tp / (tp + fn) + tn / (tn + fp)) if tp + fn and tn + fp else None,
            "auc": auc(labels, scores)}


def transform_array(x, mask, mean, scale):
    z = np.where(mask, (x - mean) / scale, 0)
    z = np.clip(z, -10, 10)
    return np.concatenate((z, mask.astype(np.float32)), axis=-1).reshape(len(x), 30, 64).astype(np.float32)


def augment(values: torch.Tensor, generator: torch.Generator):
    """Pose-only invariance: mirror, small noise, joint and temporal occlusion."""
    shaped = values.view(len(values), 30, 8, 8).clone()
    device = values.device
    mirror = torch.rand(len(values), generator=generator, device=device) < HYPER["mirror_probability"]
    if mirror.any():
        mirrored = shaped[mirror][:, :, [1, 0, 3, 2, 5, 4, 7, 6], :].clone()
        mirrored[..., 0] *= -1; mirrored[..., 2] *= -1
        shaped[mirror] = mirrored
    observed = shaped[..., 4:8] > 0
    noise = torch.randn(shaped[..., :4].shape, generator=generator, device=device) * HYPER["feature_noise_std"]
    shaped[..., :4] += noise * observed
    joint_drop = torch.rand((len(values), 30, 8, 1), generator=generator, device=device) < HYPER["joint_dropout_probability"]
    time_drop = torch.rand((len(values), 30, 1, 1), generator=generator, device=device) < HYPER["time_dropout_probability"]
    shaped = shaped.masked_fill(joint_drop | time_drop, 0)
    return shaped.reshape(len(values), 30, 64)


def sample_weights(labels: np.ndarray, subjects: np.ndarray):
    result = np.zeros(len(labels), dtype=np.float32)
    for label in (0, 1):
        members = np.flatnonzero(labels == label)
        groups = sorted(set(subjects[members]))
        for subject in groups:
            selected = members[subjects[members] == subject]
            result[selected] = .5 / len(groups) / len(selected)
    result /= result.mean()
    return result


def load_safer():
    protocol = read(SAFER / "protocol.json")
    xs, masks, ys, metadata = [], [], [], []
    for shard in protocol["shards"]:
        path = Path(shard["path"]); index_path = Path(shard["index_path"])
        if sha256(path) != shard["shard_sha256"] or sha256(index_path) != shard["index_sha256"]:
            raise ValueError("SAFER shard integrity failure")
        with np.load(path) as data:
            xs.append(data["x"].astype(np.float32)); masks.append(data["mask"].astype(bool)); ys.append(data["y"].astype(np.int64))
        rows = read(index_path)
        if len(rows) != len(ys[-1]):
            raise ValueError("SAFER index alignment failure")
        metadata.extend(rows)
    x = np.concatenate(xs); mask = np.concatenate(masks); y = np.concatenate(ys)
    subjects = np.asarray([row["subject_namespace"] for row in metadata])
    return x, mask, y, subjects, metadata, protocol


def load_gmd(output: Path):
    plan = read(output / "gmd_plan.json")
    bags = []
    for row in plan["records"]:
        if row["subject_id"] == "4":
            raise ValueError("Subject 4 is forbidden")
        folder = output / "gmd_pose" / row["source_id"]
        manifest = read(folder / "v5_source.json")
        array_path = folder / "windows.npz"
        if manifest["subject_4_used"] or sha256(array_path) != manifest["arrays_sha256"]:
            raise ValueError("GMD prepared artifact integrity failure")
        with np.load(array_path) as data:
            x = data["x"].astype(np.float32); mask = data["mask"].astype(bool)
        if len(x) != manifest["quality_windows"]:
            raise ValueError("GMD window count mismatch")
        if not len(x):
            continue
        bags.append({**{key: manifest[key] for key in ("source_id", "source_sha256", "relative_path", "subject_id", "label",
                                                           "window_start_ms", "window_end_ms")}, "x": x, "mask": mask})
    return bags


def scaler(safer_x, safer_mask, safer_indices, gmd_bags):
    total = np.zeros((8, 4), dtype=np.float64); total_sq = np.zeros_like(total); count = np.zeros_like(total)
    def add(x, mask):
        nonlocal total, total_sq, count
        value = x.astype(np.float64); present = mask.astype(bool)
        total += np.where(present, value, 0).sum(axis=(0, 1))
        total_sq += np.where(present, value * value, 0).sum(axis=(0, 1))
        count += present.sum(axis=(0, 1))
    for start in range(0, len(safer_indices), 4096):
        chosen = safer_indices[start:start + 4096]; add(safer_x[chosen], safer_mask[chosen])
    for bag in gmd_bags: add(bag["x"], bag["mask"])
    safe = np.maximum(count, 1); mean = total / safe
    scale = np.maximum(np.sqrt(np.maximum(total_sq / safe - mean * mean, 0)), 1e-3)
    return mean.astype(np.float32), scale.astype(np.float32)


def freeze(output: Path = OUT):
    if not (output / "gmd_preparation_summary.json").is_file():
        raise ValueError("Complete GMD pose preparation first")
    if (output / "training_protocol.json").exists():
        raise ValueError("Training protocol already frozen")
    summary = read(output / "gmd_preparation_summary.json")
    if summary["subject_4_used"] or summary["zero_quality_window_videos"]:
        raise ValueError("GMD preparation is unsafe or incomplete")
    _, _, y, subjects, _, safer_protocol = load_safer()
    stats = {}
    for subject in sorted(set(subjects)):
        selected = subjects == subject
        stats[subject] = {"positive": int(y[selected].sum()), "negative": int((y[selected] == 0).sum()), "total": int(selected.sum())}
    folds = balanced_subject_folds(stats)
    gmd_files = sorted((output / "gmd_pose").glob("*/v5_source.json")) + sorted((output / "gmd_pose").glob("*/windows.npz"))
    protocol = {
        "schema": "temporal_v5_training_protocol_v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "frozen_before_training",
        "architecture": "input projection 64->48, one-layer causal GRU-48, LayerNorm, dropout head",
        "fixed_hyperparameters": HYPER,
        "seeds": SEEDS,
        "folds": FOLDS,
        "safer_subject_fold": folds,
        "safer_subject_stats": stats,
        "gmd_fold": {"1": 0, "2": 1, "3": 2},
        "objective": "strong SAFER onset-window BCE plus balanced GMD video-level top-k MIL BCE",
        "early_stopping": "lowest SAFER validation BCE + GMD held-subject MIL BCE; fold-local only",
        "augmentation": "pose-only mirror with left/right swap, small feature noise, joint dropout and temporal dropout",
        "policy_grid": POLICY_GRID,
        "development_promotion_gate": {
            "minimum_gmd_oof_fall_recall": 0.75,
            "maximum_gmd_oof_adl_false_video_rate": 0.20,
            "minimum_gmd_oof_auc": 0.80,
            "minimum_safer_oof_event_recall": 0.80,
        },
        "source_hashes": {
            str(output / "protocol.json"): sha256(output / "protocol.json"),
            str(output / "protocol_amendment_01.json"): sha256(output / "protocol_amendment_01.json"),
            str(output / "gmd_plan.json"): sha256(output / "gmd_plan.json"),
            str(output / "gmd_preparation_summary.json"): sha256(output / "gmd_preparation_summary.json"),
            str(SAFER / "protocol.json"): sha256(SAFER / "protocol.json"),
            **{str(path): sha256(path) for path in gmd_files},
        },
        "safer_protocol_source_hashes_reused": len(safer_protocol["shards"]),
        "code_sha256": sha256(Path(__file__)),
        "subject_4_used": False,
        "locked_test_evaluated": False,
        "fresh_test_required_after_freeze": True,
    }
    write(output / "training_protocol.json", protocol)
    return protocol


def predict_logits(model, x, mask, mean, scale, device, batch=2048):
    result = []
    model.eval()
    with torch.no_grad():
        for start in range(0, len(x), batch):
            values = transform_array(x[start:start+batch], mask[start:start+batch], mean, scale)
            result.append(model(torch.from_numpy(values).to(device)).cpu().numpy())
    return np.concatenate(result) if result else np.empty(0, dtype=np.float32)


def validate_fold(model, sx, sm, sy, sidx, bags, mean, scale, device):
    logits = predict_logits(model, sx[sidx], sm[sidx], mean, scale, device)
    strong_bce = float(F.binary_cross_entropy_with_logits(torch.from_numpy(logits), torch.from_numpy(sy[sidx].astype(np.float32))).item())
    bag_labels, bag_scores, bag_losses = [], [], []
    for bag in bags:
        values = transform_array(bag["x"], bag["mask"], mean, scale)
        with torch.no_grad(): raw = model(torch.from_numpy(values).to(device))
        pooled = mil_pool(raw)
        label = float(bag["label"] == "fall")
        bag_losses.append(float(F.binary_cross_entropy_with_logits(pooled, torch.tensor(label, device=device)).item()))
        bag_labels.append(int(label)); bag_scores.append(float(torch.sigmoid(pooled).item()))
    gmd_bce = float(np.mean(bag_losses))
    return strong_bce, gmd_bce, logits, bag_labels, bag_scores


def train_fold(fold, safer, gmd_bags, fold_map, output, device):
    sx, sm, sy, subjects, metadata = safer
    train_idx = np.flatnonzero(np.asarray([fold_map[s] != fold for s in subjects]))
    val_idx = np.flatnonzero(np.asarray([fold_map[s] == fold for s in subjects]))
    train_bags = [bag for bag in gmd_bags if int(bag["subject_id"]) - 1 != fold]
    val_bags = [bag for bag in gmd_bags if int(bag["subject_id"]) - 1 == fold]
    if set(subjects[train_idx]) & set(subjects[val_idx]): raise ValueError("SAFER subject leakage")
    if {b["subject_id"] for b in train_bags} & {b["subject_id"] for b in val_bags}: raise ValueError("GMD subject leakage")
    mean, scale = scaler(sx, sm, train_idx, train_bags)
    seed = SEEDS[fold]; random.seed(seed); np.random.seed(seed); torch.manual_seed(seed); torch.cuda.manual_seed_all(seed)
    model = V5Model(HYPER["projection_size"], HYPER["hidden_size"], HYPER["dropout"]).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=HYPER["learning_rate"], weight_decay=HYPER["weight_decay"])
    weights = sample_weights(sy[train_idx], subjects[train_idx])
    rng = np.random.default_rng(seed); generator = torch.Generator(device=device); generator.manual_seed(seed)
    by_label = {label: [bag for bag in train_bags if bag["label"] == label] for label in ("fall", "adl")}
    best = None; patience = 0; history = []
    for epoch in range(1, HYPER["max_epochs"] + 1):
        model.train(); order = rng.permutation(len(train_idx)); losses = []; strong_losses = []; mil_losses = []
        for start in range(0, len(order), HYPER["batch_size"]):
            local = order[start:start + HYPER["batch_size"]]; chosen = train_idx[local]
            values = transform_array(sx[chosen], sm[chosen], mean, scale)
            tensor = augment(torch.from_numpy(values).to(device), generator)
            labels = torch.from_numpy(sy[chosen].astype(np.float32)).to(device)
            sample_w = torch.from_numpy(weights[local]).to(device)
            logits = model(tensor)
            strong = (F.binary_cross_entropy_with_logits(logits, labels, reduction="none") * sample_w).mean()
            bag_terms = []
            for label in ("fall", "adl"):
                bag = by_label[label][int(rng.integers(len(by_label[label])))]
                bag_values = transform_array(bag["x"], bag["mask"], mean, scale)
                bag_logits = model(augment(torch.from_numpy(bag_values).to(device), generator))
                target = torch.tensor(float(label == "fall"), device=device)
                bag_terms.append(F.binary_cross_entropy_with_logits(mil_pool(bag_logits), target))
            mil = torch.stack(bag_terms).mean(); loss = strong + HYPER["mil_weight"] * mil
            optimizer.zero_grad(set_to_none=True); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), HYPER["gradient_clip"]); optimizer.step()
            losses.append(float(loss.item())); strong_losses.append(float(strong.item())); mil_losses.append(float(mil.item()))
        strong_bce, gmd_bce, _, bag_labels, bag_scores = validate_fold(model, sx, sm, sy, val_idx, val_bags, mean, scale, device)
        objective = strong_bce + gmd_bce
        row = {"epoch": epoch, "train_loss": float(np.mean(losses)), "train_strong_loss": float(np.mean(strong_losses)),
               "train_mil_loss": float(np.mean(mil_losses)), "validation_safer_bce": strong_bce,
               "validation_gmd_bce": gmd_bce, "validation_objective": objective,
               "validation_gmd_auc": auc(bag_labels, bag_scores)}
        history.append(row); print(json.dumps({"fold": fold, **row}), flush=True)
        if best is None or objective < best[0] - 1e-7:
            best = (objective, epoch, copy.deepcopy({key: value.detach().cpu() for key, value in model.state_dict().items()}))
            patience = 0
        else:
            patience += 1
            if patience >= HYPER["early_stopping_patience"]: break
    model.load_state_dict(best[2]); model.to(device)
    strong_bce, gmd_bce, val_logits, bag_labels, bag_scores = validate_fold(model, sx, sm, sy, val_idx, val_bags, mean, scale, device)
    fold_dir = output / "folds" / f"fold_{fold+1}"
    fold_dir.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": best[2], "mean": torch.from_numpy(mean), "scale": torch.from_numpy(scale),
                "architecture": {k: HYPER[k] for k in ("projection_size", "hidden_size", "dropout")},
                "fold": fold, "seed": seed, "selected_epoch": best[1], "subject_4_used": False}, fold_dir / "model.pt")
    write(fold_dir / "history.json", history)
    return {"fold": fold, "selected_epoch": best[1], "validation_safer_bce": strong_bce,
            "validation_gmd_bce": gmd_bce, "safer_indices": val_idx.tolist(), "safer_logits": val_logits.tolist(),
            "gmd_predictions": [{"source_id": bag["source_id"], "source_sha256": bag["source_sha256"],
                "subject_id": bag["subject_id"], "label": bag["label"], "score": score,
                "window_logits": predict_logits(model, bag["x"], bag["mask"], mean, scale, device).tolist(),
                "window_start_ms": bag["window_start_ms"], "window_end_ms": bag["window_end_ms"]}
                for bag, score in zip(val_bags, bag_scores)]}


def safer_oof_rows(fold_results, metadata):
    rows = []
    for result in fold_results:
        for index, logit in zip(result["safer_indices"], result["safer_logits"]):
            row = metadata[index]
            rows.append({**row, "score": float(1 / (1 + math.exp(-logit)))})
    if len(rows) != len(metadata) or len({row["window_id"] for row in rows}) != len(rows):
        raise ValueError("Incomplete or duplicate SAFER OOF predictions")
    return rows


def gmd_policy_metrics(predictions, policy):
    rows = []
    labels = {}
    for bag in predictions:
        labels[bag["source_sha256"]] = bag["label"]
        for number, (logit, start, end) in enumerate(zip(bag["window_logits"], bag["window_start_ms"], bag["window_end_ms"])):
            rows.append({"window_id": f"{bag['source_id']}-{number}", "source_sha256": bag["source_sha256"],
                         "session_key": bag["source_sha256"], "subject_namespace": f"gmd:{bag['subject_id']}",
                         "cohort": "gmd", "camera": "single", "start_ms": start, "end_ms": end,
                         "score": float(1 / (1 + math.exp(-logit))), "quality_ok": True})
    alerts = generate_alerts(rows, policy); alerted = Counter(alert["source_sha256"] for alert in alerts)
    fall = [source for source, label in labels.items() if label == "fall"]
    adl = [source for source, label in labels.items() if label == "adl"]
    detected = sum(alerted[source] > 0 for source in fall); false_videos = sum(alerted[source] > 0 for source in adl)
    return {"fall_videos": len(fall), "detected_fall_videos": detected, "fall_recall": detected / len(fall),
            "adl_videos": len(adl), "adl_false_videos": false_videos, "adl_false_video_rate": false_videos / len(adl),
            "false_alerts": sum(alerted[source] for source in adl), "alerts": len(alerts)}


def policy_candidates():
    for immediate in POLICY_GRID["immediate_threshold"]:
        for sustained in POLICY_GRID["sustained_threshold"]:
            if sustained >= immediate: continue
            for consecutive in POLICY_GRID["consecutive_windows"]:
                yield {"immediate_threshold": immediate, "sustained_threshold": sustained,
                       "consecutive_windows": consecutive, "max_gap_ms": POLICY_GRID["max_gap_ms"],
                       "cooldown_ms": POLICY_GRID["cooldown_ms"]}


def train(output: Path = OUT):
    protocol, amendment_path = load_effective_protocol(output)
    for path, digest in protocol["source_hashes"].items():
        if sha256(Path(path)) != digest: raise ValueError(f"Frozen V5 source drift: {path}")
    if (output / "selected.json").exists(): raise ValueError("V5 training already complete")
    sx, sm, sy, subjects, metadata, _ = load_safer(); gmd_bags = load_gmd(output)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    fold_results = []
    for fold in range(FOLDS):
        fold_results.append(train_fold(fold, (sx, sm, sy, subjects, metadata), gmd_bags,
                                       protocol["safer_subject_fold"], output, device))
    safer_rows = safer_oof_rows(fold_results, metadata)
    gmd_predictions = [row for result in fold_results for row in result["gmd_predictions"]]
    gmd_bag_labels = [int(row["label"] == "fall") for row in gmd_predictions]
    gmd_bag_scores = [row["score"] for row in gmd_predictions]
    bag_metrics = binary_metrics(gmd_bag_labels, gmd_bag_scores, .5)
    candidates = []
    gate = protocol["development_promotion_gate"]
    for policy in policy_candidates():
        gm = gmd_policy_metrics(gmd_predictions, policy)
        smetrics = run_policy(safer_rows, policy)
        eligible = (gm["fall_recall"] >= gate["minimum_gmd_oof_fall_recall"]
                    and gm["adl_false_video_rate"] <= gate["maximum_gmd_oof_adl_false_video_rate"]
                    and smetrics["event_recall"] >= gate["minimum_safer_oof_event_recall"])
        row = {"policy": policy, "gmd": gm, "safer": {k: smetrics[k] for k in (
            "event_count", "detected_events", "event_recall", "view_event_count", "detected_view_events",
            "view_event_recall", "alerts", "false_alerts", "scored_background_hours", "false_alerts_per_hour")},
               "eligible": eligible}
        candidates.append(row)
    eligible = [row for row in candidates if row["eligible"]]
    eligible.sort(key=lambda row: (row["gmd"]["false_alerts"], row["safer"]["false_alerts"],
                                   -row["gmd"]["detected_fall_videos"], -row["safer"]["detected_events"],
                                   row["policy"]["sustained_threshold"], row["policy"]["immediate_threshold"]))
    selected_policy = eligible[0] if eligible else None
    promoted = bool(selected_policy and bag_metrics["auc"] >= gate["minimum_gmd_oof_auc"])
    result = {
        "schema": "temporal_v5_multidomain_selected_v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "frozen_for_new_external_test" if promoted else "development_gate_failed",
        "development_only": True,
        "architecture": protocol["architecture"],
        "fold_models": [{"fold": row["fold"] + 1, "selected_epoch": row["selected_epoch"],
                         "validation_safer_bce": row["validation_safer_bce"], "validation_gmd_bce": row["validation_gmd_bce"],
                         "checkpoint": str(output / "folds" / f"fold_{row['fold']+1}" / "model.pt")}
                        for row in fold_results],
        "gmd_oof_bag_metrics_at_0_5": bag_metrics,
        "selected_policy": selected_policy,
        "eligible_policy_count": len(eligible),
        "promotion_gate_passed": promoted,
        "subject_4_used": False,
        "subject_4_evaluated_for_v5": False,
        "fresh_test_required": True,
        "quality_claim_permitted": False,
        "training_protocol_sha256": sha256(output / "training_protocol.json"),
        "training_protocol_amendment_sha256": sha256(amendment_path) if amendment_path else None,
    }
    write(output / "policy_search.json", {"candidate_count": len(candidates), "candidates": candidates})
    with gzip.open(output / "oof_predictions.json.gz", "wt", encoding="utf-8") as stream:
        json.dump({"gmd": gmd_predictions, "safer": safer_rows}, stream, ensure_ascii=False)
    write(output / "selected.json", result)
    print(json.dumps({"status": result["status"], "device": str(device), "gmd_oof": bag_metrics,
                      "eligible_policies": len(eligible), "selected_policy": selected_policy}, ensure_ascii=False, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("action", choices=["freeze", "train"])
    parser.add_argument("--output", type=Path, default=OUT); args = parser.parse_args()
    value = {"freeze": freeze, "train": train}[args.action](args.output.resolve())
    if args.action == "freeze": print(json.dumps(value, ensure_ascii=False, indent=2))
