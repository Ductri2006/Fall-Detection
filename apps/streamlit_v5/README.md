# V5 video demo (research only)

This Streamlit app runs the frozen V5 temporal model on uploaded videos. The multi-person mode assigns anonymous pose tracks, scores each track independently, and reports how many YOLO-detected person boxes had a usable pose and V5 window. V5 has not passed the operational false-alert gate; the tracker is still experimental.

## Install and run

Use CPython 3.11 in a virtual environment from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r apps/streamlit_v5/requirements.txt
.\.venv\Scripts\python.exe apps/streamlit_v5/launch.py
```

The app listens on `127.0.0.1:8501` by default. Set `V5_DEMO_PORT` to choose another local port. Uploaded videos and results are written to `apps/streamlit_v5/runtime/`, which is ignored by Git. Video output has no audio.

**Model files are not in this repository.** See [models/README.md](models/README.md) for the required pose, person detector, frame detector and V5 ensemble assets. Set `V5_MODEL_DIR`, `V5_PERSON_DETECTOR_FILE`, and `V5_FRAME_DETECTOR_FILE` before processing a V5 upload, or put assets under `models/` as described there. V4 is a legacy mode and requires separate `V4_MODEL_DIR`, `V4_V1_CHECKPOINT`, and `V4_V3_CHECKPOINT` assets. Optional UR Fall samples stay in `samples/` or the directory named by `V5_SAMPLE_DIR`.

The app refuses a missing or modified pose/person model and verifies the V5 fold checkpoints against the original verification manifest. The frozen frame detector profile is `../../ai_pipeline/configs/caucafall_inference_frozen.json`. Model weights and raw datasets require separate storage and applicable redistribution rights.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest apps/streamlit_v5/test_*.py -q
```

Asset-dependent V4/V5 loading tests skip unless the corresponding model directory variables are set. The pure tracking, pose quality and observability tests run without weights. The person-box denominator is capped at eight detector boxes per sampled frame; crop pose is limited to four people. It is a proxy, not recall against manually labeled people.

See [pose notes](README_POSE.md) and [research status](../../docs/research/V5_STATUS_20260924.md) for limits of the pilot.
