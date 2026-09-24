"""Experimental V5 ensemble runtime using the exact training-time pose representation."""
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
from safer_temporal_training import window_arrays
from temporal_alert_policy import generate_alerts
from temporal_v2 import windows
from v5_multidomain_training import V5Model, sha256, transform_array

V5 = Path(os.environ.get("V5_MODEL_DIR", str(ROOT / "models/v5")))
CONFIG = TEMPORAL / "config.json"


def read(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


class TemporalV5Runtime:
    def __init__(self, allow_experimental: bool = False):
        self.selection = read(V5 / "selected.json")
        self.verification = read(V5 / "verification.json")
        self.operational_audit = read(V5 / "operational_audit.json")
        if self.verification["status"] != "PASS" or self.verification["checks_failed"]:
            raise ValueError("V5 integrity verification is not valid")
        if self.selection["subject_4_used"] or self.selection["subject_4_evaluated_for_v5"]:
            raise ValueError("V5 Subject 4 exclusion is not valid")
        if self.operational_audit["operational_deployment_gate"] != "PASS" and not allow_experimental:
            raise ValueError("V5 is development-only and failed the operational false-alert gate")
        if self.selection["selected_policy"] is None:
            raise ValueError("V5 has no frozen temporal policy")
        self.policy = self.selection["selected_policy"]["policy"]
        self.config = read(CONFIG)
        self.models = []
        verified = self.verification["artifacts"]
        for row in self.selection["fold_models"]:
            recorded_path = row["checkpoint"]
            portable_path = V5 / "folds" / f"fold_{row['fold']}" / "model.pt"
            path = portable_path if portable_path.is_file() else Path(recorded_path)
            if recorded_path not in verified or sha256(path) != verified[recorded_path]["sha256"]:
                raise ValueError(f"V5 checkpoint is not bound to verification: {path}")
            payload = torch.load(path, map_location="cpu", weights_only=True)
            if payload["subject_4_used"] or payload["fold"] != row["fold"] - 1:
                raise ValueError("Unexpected V5 checkpoint metadata")
            model = V5Model(**payload["architecture"])
            model.load_state_dict(payload["state_dict"]); model.eval()
            self.models.append((model, payload["mean"].numpy(), payload["scale"].numpy()))
        if len(self.models) != 3:
            raise ValueError("V5 requires the three grouped fold models")

    def predict(self, raw_pose: list[dict], source_sha256: str) -> dict:
        if not raw_pose:
            return {"windows": [], "alerts": [], "status": "no_pose_samples", "experimental_only": True}
        checked = checked_rows(raw_pose, self.config)
        blank = {"source_sha256": source_sha256, "intervals": [], "events": []}
        built = windows(checked, blank, self.config, source_sha256)
        if not built:
            return {"windows": [], "alerts": [], "status": "needs_two_seconds", "experimental_only": True}
        arrays = [window_arrays(window) for window in built]
        x = np.asarray([row[0] for row in arrays], dtype=np.float32)
        mask = np.asarray([row[1] for row in arrays], dtype=bool)
        member_scores = []
        with torch.no_grad():
            for model, mean, scale in self.models:
                values = transform_array(x, mask, mean, scale)
                member_scores.append(torch.sigmoid(model(torch.from_numpy(values))).numpy())
        ensemble = np.mean(member_scores, axis=0)
        rows = []
        for index, (window, score) in enumerate(zip(built, ensemble)):
            rows.append({
                "window_id": window["window_id"], "source_sha256": source_sha256,
                "session_key": "label_free_upload", "subject_namespace": "unknown_upload",
                "cohort": "upload", "camera": "upload", "start_ms": window["start_ms"],
                "end_ms": window["end_ms"], "score": float(score),
                "member_scores": [float(member[index]) for member in member_scores],
                "quality_ok": bool(window["quality_ok"]), "key_coverage": float(window["key_coverage"]),
                "quality_reasons": window["quality_reasons"],
            })
        alerts = generate_alerts([row for row in rows if row["quality_ok"]], self.policy)
        alert_ids = {row["window_id"] for row in alerts}
        for row in rows:
            row["decision"] = "fall_alert" if row["window_id"] in alert_ids else (
                "monitoring" if row["quality_ok"] else "insufficient_pose_data")
        return {
            "schema": "temporal_v5_upload_result_v1", "status": "complete",
            "annotation_input_used": False, "training_performed": False,
            "development_only": True, "experimental_only": True,
            "operational_gate": self.operational_audit["operational_deployment_gate"],
            "operational_warning": self.operational_audit["decision"],
            "warmup_ms": self.config["window_ms"], "policy": self.policy,
            "ensemble_members": 3, "windows": rows, "alerts": alerts,
        }
