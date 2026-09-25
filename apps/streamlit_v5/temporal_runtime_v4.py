"""Frozen v4 temporal ensemble runtime for label-free uploaded-video inference."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parent
TEMPORAL = ROOT / "temporal_p2"
sys.path.insert(0, str(TEMPORAL))
from core import checked_rows
from safer_temporal_training import TemporalModel, sha256, transform, window_arrays
from safer_temporal_v3_search import MultiTaskGRU
from temporal_alert_policy import generate_alerts
from temporal_v2 import windows

V1 = Path(os.environ.get("V4_V1_CHECKPOINT", str(ROOT / "models/v4/v1/gru.pt")))
V3 = Path(os.environ.get("V4_V3_CHECKPOINT", str(ROOT / "models/v4/v3/gru.pt")))
V4 = Path(os.environ.get("V4_MODEL_DIR", str(ROOT / "models/v4")))
CONFIG = TEMPORAL / "config.json"


def read(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class TemporalV4Runtime:
    def __init__(self):
        self.protocol = read(V4 / "protocol.json"); self.selection = read(V4 / "selected.json")
        selected = self.selection["selected"]
        expected = {"id": "linear_v1_hard05_phase10_a05", "kind": "linear",
                    "members": ["v1", "hard05_phase10"], "alpha": .5}
        if selected["recipe"] != expected or self.selection["status"] != "frozen_for_locked_test":
            raise ValueError("Unexpected V4 candidate")
        if sha256(V4 / "protocol.json") != self.selection["protocol_sha256"]:
            raise ValueError("V4 protocol changed")
        for path, digest in self.protocol["source_hashes"].items():
            if sha256(Path(path)) != digest:
                raise ValueError(f"Frozen V4 source changed: {path}")
        self.policy = selected["policy"]; self.config = read(CONFIG)
        self.v1_checkpoint = torch.load(V1, map_location="cpu", weights_only=True)
        self.v3_checkpoint = torch.load(V3, map_location="cpu", weights_only=True)
        self.v1 = TemporalModel(hidden_size=int(self.v1_checkpoint["hidden_size"]))
        self.v1.load_state_dict(self.v1_checkpoint["state_dict"]); self.v1.eval()
        self.v3 = MultiTaskGRU(); self.v3.load_state_dict(self.v3_checkpoint["state_dict"]); self.v3.eval()

    def predict(self, raw_pose: list[dict], source_sha256: str) -> dict:
        if not raw_pose:
            return {"windows": [], "alerts": [], "status": "no_pose_samples"}
        checked = checked_rows(raw_pose, self.config)
        blank = {"source_sha256": source_sha256, "intervals": [], "events": []}
        built = windows(checked, blank, self.config, source_sha256)
        if not built:
            return {"windows": [], "alerts": [], "status": "needs_two_seconds"}
        arrays = [window_arrays(window) for window in built]
        x = np.asarray([a[0] for a in arrays], dtype=np.float32)
        mask = np.asarray([a[1] for a in arrays], dtype=bool)
        v1x = transform(x, mask, self.v1_checkpoint["mean"].numpy(), self.v1_checkpoint["scale"].numpy())
        v3x = transform(x, mask, self.v3_checkpoint["mean"].numpy(), self.v3_checkpoint["scale"].numpy())
        with torch.no_grad():
            v1_score = torch.sigmoid(self.v1(torch.from_numpy(v1x))).numpy()
            v3_logits, _ = self.v3(torch.from_numpy(v3x)); v3_score = torch.sigmoid(v3_logits).numpy()
        score = .5 * v1_score + .5 * v3_score
        rows = []
        for window, a, b, combined in zip(built, v1_score, v3_score, score):
            rows.append({
                "window_id": window["window_id"], "source_sha256": source_sha256,
                "session_key": "label_free_upload", "subject_namespace": "unknown_upload",
                "cohort": "upload", "camera": "upload", "start_ms": window["start_ms"],
                "end_ms": window["end_ms"], "score": float(combined), "v1_score": float(a),
                "phase10_score": float(b), "quality_ok": bool(window["quality_ok"]),
                "key_coverage": float(window["key_coverage"]),
                "quality_reasons": window["quality_reasons"],
            })
        decision_rows = [row for row in rows if row["quality_ok"]]
        alerts = generate_alerts(decision_rows, self.policy)
        alert_ids = {row["window_id"] for row in alerts}
        for row in rows:
            row["decision"] = "fall_alert" if row["window_id"] in alert_ids else (
                "monitoring" if row["quality_ok"] else "insufficient_pose_data")
        return {
            "schema": "temporal_v4_upload_result", "status": "complete", "annotation_input_used": False,
            "training_performed": False, "development_only": True, "warmup_ms": self.config["window_ms"],
            "policy": self.policy, "recipe": self.selection["selected"]["recipe"],
            "windows": rows, "alerts": alerts,
        }
