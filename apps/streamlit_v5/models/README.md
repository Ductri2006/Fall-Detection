# Model files stay local

This folder is ignored by Git except for this README. The V5 demo expects:

- `pose_landmarker_full.task` (SHA-256 in `../pose_config_v2.json`). The model URL is recorded in `../pose_config.json`.
- `yolo11n_coco.pt` (SHA-256 fixed in `../multi_pose_worker_v5.py`), or set `V5_PERSON_DETECTOR_FILE` to the verified local file.
- `v5/selected.json`, `v5/verification.json`, `v5/operational_audit.json`, and `v5/folds/fold_1/model.pt` through `fold_3/model.pt`, or set `V5_MODEL_DIR` to the private bundle directory.

The original verification manifest records the training machine's checkpoint paths. The demo verifies each relocated fold file against the hash recorded for that original path. Keep the original manifest and fold files together; do not edit hashes.

The frame detector baseline checkpoint is separate. Set `V5_FRAME_DETECTOR_FILE` to its local `best.pt`. Do not commit checkpoints, source videos, or private participant media.
