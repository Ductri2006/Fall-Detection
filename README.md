# Fall Detection

Research code for detecting simulated falls in video. The repository contains a Flutter client, data preparation tools, a frame detector baseline, and a local Streamlit demo for the V5 pose sequence model.

## Start here

- [Flutter client](lib/) — mobile user interface.
- [Data preparation](ai_pipeline/src/dataset/README.md) — dataset intake and split checks.
- [Frame detector](ai_pipeline/src/detection/) — frozen CAUCAFall YOLO baseline and evaluation.
- [V5 video demo](apps/streamlit_v5/README.md) — upload a video, inspect per-person pose tracks and alerts, and download the annotated result. Model files must be supplied locally.
- [Research status](docs/research/V5_STATUS_20260924.md) — evaluation results, known limits, and the V5.1 intake gate.

V5 remains a research model. Its measured false-alert rate on the SAFER development background is 18.43 per camera-hour, above the development gate. Do not use it as a safety alarm. Raw participant video, private datasets, and model checkpoints are kept outside this repository.
