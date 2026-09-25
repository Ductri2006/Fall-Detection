# Pose and tracking notes

The [video demo](README.md) can draw a full-frame MediaPipe pose or run the experimental multi-person path. Multi-person mode detects up to eight person boxes per sampled frame, attempts pose crops for at most four people, assigns anonymous track IDs, and scores each usable track with the frozen V5 ensemble. It exports the annotated video, per-track pose records, alert table, and a count of boxes with a usable pose and V5 window.

The box-level pose rate is conditional on YOLO detections and the four-crop limit. It is not recall over all visible people. Track IDs are provisional: occlusion, entry and exit, and interrupted pose can split a person into multiple tracks or cause an identity switch. No ground-truth person IDs or boxes have been scored for this demo. See the [research status](../../docs/research/V5_STATUS_20260924.md) for measured diagnostics and pending evaluation.

The original single-person pose path uses MediaPipe Pose Landmarker in video mode. It records 33 joints, visibility and presence, source timestamps, and whether each joint passed the display validity filter. A valid flag means the coordinates met that filter; it is not a human-reviewed correctness label. Pose state resets between videos, and missing joints are not interpolated.

Results are stored under the ignored `runtime/` directory on the local machine. The output video has no audio and uses a nominal frame rate. The uploaded video and all derived records are development material and must not be treated as a sealed test set.
