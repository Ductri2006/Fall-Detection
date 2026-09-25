"""Run frozen V5 independently for every anonymous person track."""
from __future__ import annotations

from collections import defaultdict


def predict_tracks(runtime, records: list[dict], source_sha256: str) -> dict:
    grouped = defaultdict(list)
    for record in records:
        tid = record.get("track_id")
        if not isinstance(tid, int) or tid < 1:
            raise ValueError("Every multi-person pose needs a positive track ID")
        grouped[tid].append(record)

    all_windows, all_alerts, tracks = [], [], []
    for tid, rows in sorted(grouped.items()):
        rows.sort(key=lambda row: row["source_time_ms"])
        result = runtime.predict(rows, source_sha256)
        prefix = f"person_{tid}_"
        for window in result["windows"]:
            all_windows.append({**window, "window_id": prefix + window["window_id"], "track_id": tid})
        for alert in result["alerts"]:
            all_alerts.append({**alert, "window_id": prefix + alert["window_id"], "track_id": tid})
        tracks.append({
            "track_id": tid,
            "observations": len(rows),
            "start_ms": rows[0]["source_time_ms"],
            "end_ms": rows[-1]["source_time_ms"],
            "scorable_windows": sum(window["quality_ok"] for window in result["windows"]),
            "total_windows": len(result["windows"]),
            "alerts": len(result["alerts"]),
        })
    all_windows.sort(key=lambda row: (row["end_ms"], row["track_id"]))
    all_alerts.sort(key=lambda row: (row["end_ms"], row["track_id"]))
    return {
        "schema": "temporal_v5_multi_person_pilot_v1",
        "status": "complete" if grouped else "no_tracks",
        "source_sha256": source_sha256,
        "annotation_input_used": False,
        "training_performed": False,
        "development_only": True,
        "experimental_only": True,
        "identity_method": "conservative_anonymous_geometry_and_torso_colour",
        "ensemble_members": 3,
        "policy": runtime.policy,
        "tracks": tracks,
        "windows": all_windows,
        "alerts": all_alerts,
    }
