"""Causal alert state machine and event-level evaluation for temporal scores."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import json


def validate_policy(policy: dict) -> None:
    required = {
        "immediate_threshold",
        "sustained_threshold",
        "consecutive_windows",
        "max_gap_ms",
        "cooldown_ms",
    }
    if set(policy) != required:
        raise ValueError(f"Policy fields differ: {sorted(set(policy) ^ required)}")
    immediate = float(policy["immediate_threshold"])
    sustained = float(policy["sustained_threshold"])
    if not 0 <= sustained <= 1 or not 0 <= immediate <= 1.1:
        raise ValueError("Thresholds are outside the allowed range")
    if int(policy["consecutive_windows"]) < 1:
        raise ValueError("consecutive_windows must be positive")
    if float(policy["max_gap_ms"]) <= 0 or float(policy["cooldown_ms"]) < 0:
        raise ValueError("Timing parameters are invalid")


def generate_alerts(rows: list[dict], policy: dict) -> list[dict]:
    """Generate alerts without consulting labels or annotations.

    State is isolated per source video. Gaps reset persistence. An alert can fire
    immediately at an extreme score, or after a fixed number of consecutive
    sustained scores. Cooldown suppresses duplicate notifications.
    """
    validate_policy(policy)
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["source_sha256"]].append(row)
    alerts = []
    for source, sequence in sorted(grouped.items()):
        sequence.sort(key=lambda row: (float(row["end_ms"]), row["window_id"]))
        streak = 0
        previous_ms = None
        last_alert_ms = float("-inf")
        for row in sequence:
            end_ms = float(row["end_ms"])
            if previous_ms is not None and end_ms - previous_ms > policy["max_gap_ms"]:
                streak = 0
            score = float(row["score"])
            streak = streak + 1 if score >= policy["sustained_threshold"] else 0
            immediate = score >= policy["immediate_threshold"]
            sustained = streak >= policy["consecutive_windows"]
            cooled_down = end_ms - last_alert_ms >= policy["cooldown_ms"]
            if cooled_down and (immediate or sustained):
                alerts.append(
                    {
                        **{key: row[key] for key in (
                            "window_id", "source_sha256", "session_key", "subject_namespace",
                            "cohort", "camera", "start_ms", "end_ms"
                        )},
                        "score": score,
                        "trigger": "immediate" if immediate else "sustained",
                    }
                )
                last_alert_ms = end_ms
                streak = 0
            previous_ms = end_ms
    return alerts


def load_events(session_key: str) -> list[dict]:
    timeline = json.loads(Path(session_key).read_text(encoding="utf-8"))
    return [
        {"event_id": event["event_id"], "onset_ms": float(event["onset_ms"])}
        for event in timeline.get("events", [])
    ]


def evaluate_alerts(rows: list[dict], alerts: list[dict], stride_ms: float = 500.0) -> dict:
    """Measure distinct falls, camera-event coverage, and false alert rate."""
    source_session = {}
    for row in rows:
        source_session[row["source_sha256"]] = row["session_key"]
    events_by_session = {session: load_events(session) for session in sorted(set(source_session.values()))}
    all_events = {
        (session, event["event_id"])
        for session, events in events_by_session.items()
        for event in events
    }
    all_view_events = {
        (source, event["event_id"])
        for source, session in source_session.items()
        for event in events_by_session[session]
    }
    detected_events = set()
    detected_view_events = set()
    annotated_alerts = []
    for alert in alerts:
        events = events_by_session[alert["session_key"]]
        matched = [
            event["event_id"]
            for event in events
            if float(alert["start_ms"]) <= event["onset_ms"] <= float(alert["end_ms"])
        ]
        for event_id in matched:
            detected_events.add((alert["session_key"], event_id))
            detected_view_events.add((alert["source_sha256"], event_id))
        annotated_alerts.append({**alert, "matched_event_ids": matched, "is_false_alert": not matched})
    negative_hours = sum(int(row["label"]) == 0 for row in rows) * stride_ms / 3_600_000
    false_alerts = sum(alert["is_false_alert"] for alert in annotated_alerts)
    return {
        "annotated_alerts": annotated_alerts,
        "event_count": len(all_events),
        "detected_events": len(detected_events),
        "event_recall": len(detected_events) / len(all_events) if all_events else None,
        "view_event_count": len(all_view_events),
        "detected_view_events": len(detected_view_events),
        "view_event_recall": len(detected_view_events) / len(all_view_events) if all_view_events else None,
        "alerts": len(alerts),
        "false_alerts": false_alerts,
        "scored_background_hours": negative_hours,
        "false_alerts_per_hour": false_alerts / negative_hours if negative_hours else None,
    }


def run_policy(rows: list[dict], policy: dict) -> dict:
    return evaluate_alerts(rows, generate_alerts(rows, policy))
