"""Audit SAFER pose/window outputs and decide whether temporal training may start.

The locked subject test and OOD test are intentionally absent from every input to
this program.  A progress audit can be written while extraction is still running,
but ``ready_for_training`` only becomes true after every expected development
video is complete and all integrity/leakage checks pass.
"""
from __future__ import annotations

import argparse
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PREPARATION = ROOT / "outputs/safer_preparation_v2_20260914"
DEFAULT_POSE_ROOT = Path(os.environ.get("SAFER_POSE_ROOT", str(ROOT / "model_data/pose_mediapipe_v2")))
DEFAULT_OUTPUT = ROOT / "outputs/safer_pose_aggregate_v1_20260914"


def sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _expected(preparation: Path) -> tuple[dict, list[dict]]:
    summary_path = preparation / "preparation_summary.json"
    manifest_path = preparation / "prepared_video_manifest.json"
    summary = read_json(summary_path)
    if not summary["leakage_audit"]["passed"]:
        raise ValueError("Upstream leakage audit did not pass")
    if summary["locked_test_video_content_opened"]:
        raise ValueError("Locked test content was opened upstream")
    if sha256(manifest_path) != summary["manifest_sha256"]:
        raise ValueError("Prepared manifest changed after its audit")
    records = read_json(manifest_path)
    expected = [
        row
        for row in records
        if row["split"] in {"train", "validation"}
        and row["pose_extraction_eligible"] is True
    ]
    if len(expected) != summary["pose_extraction_eligible_videos"]:
        raise ValueError("Expected development count does not match preparation summary")
    return summary, expected


def _scan_pose_folders(pose_root: Path) -> tuple[dict[str, Path], list[str]]:
    by_hash: dict[str, Path] = {}
    duplicate_hashes: list[str] = []
    if not pose_root.exists():
        return by_hash, duplicate_hashes
    for folder in sorted(path for path in pose_root.iterdir() if path.is_dir()):
        manifest_path = folder / "pose_manifest.json"
        if not manifest_path.exists():
            continue
        manifest = read_json(manifest_path)
        source_hash = manifest.get("source_sha256")
        if not source_hash:
            continue
        if source_hash in by_hash:
            duplicate_hashes.append(source_hash)
        else:
            by_hash[source_hash] = folder
    return by_hash, duplicate_hashes


def _count_key(split: str, cohort: str, camera: str) -> str:
    return f"{split}/{cohort}/{camera}"


def audit(preparation: Path, pose_root: Path, output: Path, verify_hashes: bool = True) -> dict:
    summary, expected = _expected(preparation)
    expected_by_hash = {row["sha256"]: row for row in expected}
    if len(expected_by_hash) != len(expected):
        raise ValueError("Duplicate source hash in prepared development manifest")

    found, duplicate_pose_hashes = _scan_pose_folders(pose_root)
    unexpected_complete = []
    for source_hash, folder in found.items():
        manifest = read_json(folder / "pose_manifest.json")
        if manifest.get("status") == "complete" and source_hash not in expected_by_hash:
            unexpected_complete.append(source_hash)

    errors: list[dict] = []
    incomplete: list[dict] = []
    verified: list[dict] = []
    counts = Counter()
    grouped = defaultdict(Counter)
    subjects_by_split = defaultdict(set)
    sessions_by_split = defaultdict(set)
    source_hashes_by_split = defaultdict(set)
    runtime_hashes = defaultdict(set)
    expected_runtime_hashes = {
        "config_sha256": sha256(ROOT / "video_demo/pose_config_v2.json"),
        "worker_sha256": sha256(ROOT / "video_demo/pose_worker_v2.py"),
        "engine_sha256": sha256(ROOT / "video_demo/pose_engine_v2.py"),
        "core_sha256": sha256(ROOT / "video_demo/pose_core.py"),
    }
    expected_window_config_hash = sha256(ROOT / "temporal_p2/config.json")

    for item in expected:
        source_hash = item["sha256"]
        identity = {
            "source_sha256": source_hash,
            "source": Path(item["source_path"]).name,
            "split": item["split"],
            "subject_namespace": item["subject_namespace"],
            "cohort": item["cohort"],
            "camera": item["camera"],
        }
        folder = found.get(source_hash)
        if folder is None:
            incomplete.append({**identity, "reason": "pose_folder_missing"})
            continue
        pose_path = folder / "pose_frames.jsonl.gz"
        window_path = folder / "windows.jsonl.gz"
        pose_manifest_path = folder / "pose_manifest.json"
        window_manifest_path = folder / "window_manifest.json"
        if not all(path.exists() for path in (pose_path, window_path, pose_manifest_path, window_manifest_path)):
            incomplete.append({**identity, "reason": "required_output_missing"})
            continue
        pose = read_json(pose_manifest_path)
        windows = read_json(window_manifest_path)
        if pose.get("status") != "complete":
            incomplete.append({**identity, "reason": f"pose_status_{pose.get('status')}"})
            continue

        item_errors = []
        expected_fields = {
            "source_sha256": source_hash,
            "split": item["split"],
            "subject_namespace": item["subject_namespace"],
            "cohort": item["cohort"],
            "camera": item["camera"],
        }
        for field, expected_value in expected_fields.items():
            if pose.get(field) != expected_value:
                item_errors.append(f"pose_{field}_mismatch")
        if pose.get("timeline_sha256") != sha256(Path(item["timeline_path"])):
            item_errors.append("timeline_hash_mismatch")
        if pose.get("max_seconds") is not None:
            item_errors.append("truncated_pilot_output")
        if pose.get("timestamp_fallback_used") is not False:
            item_errors.append("timestamp_fallback_or_unknown")
        if pose.get("timestamp_original_decoder_fallback_used") is True:
            evidence_value = pose.get("timestamp_verification_path")
            evidence_path = Path(evidence_value) if evidence_value else None
            if evidence_path is None or not evidence_path.exists():
                item_errors.append("timestamp_verification_evidence_missing")
            elif pose.get("timestamp_verification_sha256") != sha256(evidence_path):
                item_errors.append("timestamp_verification_evidence_hash_mismatch")
            else:
                evidence = read_json(evidence_path)
                if evidence.get("schema") != "safer_cfr_pts_verification_v1":
                    item_errors.append("timestamp_verification_schema_mismatch")
                if evidence.get("source_sha256") != source_hash:
                    item_errors.append("timestamp_verification_source_mismatch")
                if evidence.get("validated") is not True:
                    item_errors.append("timestamp_verification_not_validated")
                if evidence.get("packet_count") != pose.get("decoded_frames"):
                    item_errors.append("timestamp_verification_frame_count_mismatch")
                if float(evidence.get("max_saved_time_error_ms", float("inf"))) > 0.001:
                    item_errors.append("timestamp_verification_time_error")
        if pose.get("training_eligible") is not False or pose.get("fresh_test_eligible") is not False:
            item_errors.append("unsafe_pose_eligibility_flag")
        for field, expected_value in expected_runtime_hashes.items():
            if pose.get(field) != expected_value:
                item_errors.append(f"{field}_does_not_match_frozen_source")
        for field in ("source_sha256", "split", "pose_sha256", "timeline_sha256"):
            expected_value = pose.get("output_sha256") if field == "pose_sha256" else pose.get(field)
            if windows.get(field) != expected_value:
                item_errors.append(f"window_{field}_mismatch")
        if windows.get("locked_test_processed") is not False or windows.get("training_performed") is not False:
            item_errors.append("unsafe_window_state")
        if windows.get("config_sha256") != expected_window_config_hash:
            item_errors.append("window_config_does_not_match_frozen_source")
        if windows.get("positive", 0) + windows.get("negative", 0) != windows.get("supervised_eligible"):
            item_errors.append("eligible_class_count_mismatch")
        if windows.get("supervised_eligible", 0) > windows.get("windows", 0):
            item_errors.append("eligible_exceeds_total")
        if verify_hashes:
            if sha256(Path(item["source_path"])) != source_hash:
                item_errors.append("raw_source_hash_mismatch")
            if sha256(pose_path) != pose.get("output_sha256"):
                item_errors.append("pose_output_hash_mismatch")
            if sha256(window_path) != windows.get("output_sha256"):
                item_errors.append("window_output_hash_mismatch")
        if item_errors:
            errors.append({**identity, "folder": str(folder), "errors": item_errors})
            continue

        split = item["split"]
        session = str(Path(item["timeline_path"]).resolve())
        subjects_by_split[split].add(item["subject_namespace"])
        sessions_by_split[split].add(session)
        source_hashes_by_split[split].add(source_hash)
        for key in ("config_sha256", "worker_sha256", "engine_sha256", "core_sha256"):
            runtime_hashes[key].add(pose.get(key))
        counts.update(
            videos=1,
            pose_frames=pose["pose_frames"],
            frames_with_pose=pose["frames_with_pose"],
            key_visible_frames=pose["frames_key_joints_visible"],
            windows=windows["windows"],
            supervised_eligible=windows["supervised_eligible"],
            positive=windows["positive"],
            negative=windows["negative"],
            unknown_label=windows["unknown_label"],
            quality_rejected=windows["quality_rejected"],
        )
        group = grouped[_count_key(split, item["cohort"], item["camera"])]
        group.update(
            videos=1,
            pose_frames=pose["pose_frames"],
            frames_with_pose=pose["frames_with_pose"],
            key_visible_frames=pose["frames_key_joints_visible"],
            windows=windows["windows"],
            supervised_eligible=windows["supervised_eligible"],
            positive=windows["positive"],
            negative=windows["negative"],
        )
        verified.append(
            {
                **identity,
                "session_key": session,
                "folder": str(folder),
                "pose_sha256": pose["output_sha256"],
                "windows_sha256": windows["output_sha256"],
                "pose_frames": pose["pose_frames"],
                "frames_with_pose": pose["frames_with_pose"],
                "key_visible_frames": pose["frames_key_joints_visible"],
                "windows": windows["windows"],
                "supervised_eligible": windows["supervised_eligible"],
                "positive": windows["positive"],
                "negative": windows["negative"],
            }
        )

    subject_overlap = sorted(subjects_by_split["train"] & subjects_by_split["validation"])
    session_overlap = sorted(sessions_by_split["train"] & sessions_by_split["validation"])
    hash_overlap = sorted(source_hashes_by_split["train"] & source_hashes_by_split["validation"])
    runtime_drift = {key: sorted(values, key=str) for key, values in runtime_hashes.items() if len(values) != 1}
    blockers = []
    if len(verified) != len(expected):
        blockers.append("not_all_expected_development_videos_verified")
    if incomplete:
        blockers.append("pose_or_window_outputs_incomplete")
    if errors:
        blockers.append("integrity_or_metadata_errors")
    if duplicate_pose_hashes:
        blockers.append("duplicate_pose_source_hash")
    if unexpected_complete:
        blockers.append("unexpected_or_locked_source_in_pose_root")
    if subject_overlap:
        blockers.append("train_validation_subject_overlap")
    if session_overlap:
        blockers.append("train_validation_session_overlap")
    if hash_overlap:
        blockers.append("train_validation_source_hash_overlap")
    if runtime_drift:
        blockers.append("pose_runtime_drift")
    if not ({"train", "validation"} <= set(subjects_by_split)):
        blockers.append("missing_train_or_validation_split")

    eligible_by_split = defaultdict(Counter)
    for row in verified:
        eligible_by_split[row["split"]].update(
            positive=row["positive"], negative=row["negative"], total=row["supervised_eligible"]
        )
    for split in ("train", "validation"):
        if eligible_by_split[split]["positive"] == 0 or eligible_by_split[split]["negative"] == 0:
            blockers.append(f"{split}_missing_positive_or_negative_class")

    ready = not blockers
    result = {
        "schema": "safer_pose_aggregate_audit_v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "ready_for_training" if ready else "extraction_or_review_in_progress",
        "ready_for_training": ready,
        "training_performed": False,
        "locked_test_processed": False,
        "hash_verification_performed": verify_hashes,
        "source_revision": summary["source_revision"],
        "preparation_summary": str(preparation / "preparation_summary.json"),
        "preparation_summary_sha256": sha256(preparation / "preparation_summary.json"),
        "prepared_manifest_sha256": summary["manifest_sha256"],
        "pose_root": str(pose_root),
        "expected_videos": len(expected),
        "verified_videos": len(verified),
        "remaining_videos": len(expected) - len(verified),
        "counts": dict(counts),
        "eligible_by_split": {key: dict(value) for key, value in sorted(eligible_by_split.items())},
        "counts_by_split_cohort_camera": {key: dict(value) for key, value in sorted(grouped.items())},
        "leakage_checks": {
            "train_validation_subject_overlap": subject_overlap,
            "train_validation_session_overlap": session_overlap,
            "train_validation_source_hash_overlap": hash_overlap,
            "unexpected_complete_sources": sorted(unexpected_complete),
            "locked_test_processed": False,
            "passed": not any(
                (subject_overlap, session_overlap, hash_overlap, unexpected_complete, duplicate_pose_hashes)
            ),
        },
        "runtime_hash_sets": {key: sorted(value, key=str) for key, value in sorted(runtime_hashes.items())},
        "runtime_drift": runtime_drift,
        "blockers": blockers,
        "incomplete": incomplete,
        "errors": errors,
        "verified": verified,
        "policy": {
            "fit": "eligible train windows only",
            "model_selection": "eligible validation windows only",
            "locked_global_subject_test": "not opened, not posed, not used",
            "locked_ood_test": "not opened, not posed, not used",
            "release_claim": "forbidden until a later locked-test protocol is independently approved",
        },
    }
    write_json(output / "progress_audit.json", result)
    write_json(
        output / "training_gate.json",
        {
            "schema": "safer_temporal_training_gate_v1",
            "created_utc": result["created_utc"],
            "ready": ready,
            "audit_sha256": sha256(output / "progress_audit.json"),
            "blockers": blockers,
            "expected_videos": len(expected),
            "verified_videos": len(verified),
            "locked_test_processed": False,
        },
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preparation", type=Path, default=DEFAULT_PREPARATION)
    parser.add_argument("--pose-root", type=Path, default=DEFAULT_POSE_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--skip-output-hashes", action="store_true")
    parser.add_argument("--require-ready", action="store_true")
    args = parser.parse_args()
    result = audit(
        args.preparation.resolve(),
        args.pose_root.resolve(),
        args.output.resolve(),
        verify_hashes=not args.skip_output_hashes,
    )
    print(
        json.dumps(
            {
                "status": result["status"],
                "verified_videos": result["verified_videos"],
                "expected_videos": result["expected_videos"],
                "blockers": result["blockers"],
            },
            ensure_ascii=False,
        )
    )
    if args.require_ready and not result["ready_for_training"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
