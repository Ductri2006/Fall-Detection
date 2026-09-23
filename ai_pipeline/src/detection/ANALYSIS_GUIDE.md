# Stage 5.5 — reproducible baseline validation analysis

This stage evaluates the frozen best checkpoint from stage 5.4, exports per-class metrics and per-frame predictions, compares confidence thresholds, and inventories errors. It never trains a model or evaluates held-out test Subjects 9–10. It is not a fall-event or camera benchmark.

## Inputs and protection

- Completed stage 5.4 run, with its original report, checkpoint SHA256, source-file hashes, dataset-view hashes and prepared manifest.
- Full validation only: Subject 8, 2,125 images, 1,421 nofall and 704 fall objects, exactly one labelled person per image.
- Pinned baseline runtime: Python 3.11, PyTorch 2.7.1, Ultralytics 8.3.200.
- Capture checks image/label SHA256 before and after evaluation and fully decodes validation images before inference. The actual loader labels are compared with source labels to detect a stale cache.
- A Python audit hook forbids project writes and opening processed train/test image/label files or raw data. It is an additional runtime guard, not an OS sandbox. Source and baseline artifacts are hash-checked afterward.
- Outputs and runtime directories must be outside the project. Existing output/runtime directories are rejected; choose new names for every capture. No checkpoint/source/config is overwritten.

## Run on Windows

From the repository root, with the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.baseline_analyze `
  --repo D:\Topic4-NCKH `
  --run D:\Topic4-NCKH\ai_pipeline\runs\step5_4_20260904_baseline_b8 `
  --dataset D:\Topic4-NCKH\ai_pipeline\data\processed\caucafall_yolo `
  --output C:\path\to\new_analysis_output `
  --runtime C:\path\to\new_analysis_runtime `
  --device 0

.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.analysis_report `
  --output C:\path\to\new_analysis_output `
  --runtime C:\path\to\new_analysis_runtime

.\.venv\Scripts\python.exe -B -X utf8 -m unittest ai_pipeline.tests.test_analysis_metrics -v
```

The paths above are example destinations: replace both `C:\path\to` paths. In a process where `PROCESSOR_ARCHITECTURE` is absent, this project's prior verified workaround is to set it to `AMD64` in that child shell only after verifying Windows is x64. Do not change system settings.

## Reproducible semantics

Capture uses CUDA FP16, image size 640, validation batch 16, workers 0, rectangular batches, confidence > 0.001, class-aware NMS IoU 0.7, multi-label predictions (Ultralytics validator default), max 300 detections/image. No augmentation. The baseline's original validation list and YAML are reused, with no training call. The CPU option is explicit and may produce small numerical differences; it is not an automatic fallback.

Preserve **actual loader order** in `validation_predictions.jsonl`. Numerous FP16 predictions have equal scores; changing their order before AP reconstruction can change how equal-score predictions are sorted. `validation_index` and exact official per-detection TP flags retain this evidence.

- **Official AP:** unrounded AP50 and AP50–95 for each class, evaluated across confidence, with IoU thresholds 0.50, 0.55, …, 0.95. Offline reconstruction must match the validator within 1e-12.
- **Official P/R/F1:** values interpolated at the confidence maximizing the smoothed mean F1 curve. These are not necessarily integer counts at a rounded threshold.
- **Fixed-threshold object metrics:** class-aware matching with IoU ≥ 0.50 and confidence strictly greater than the threshold. Exactly one GT can match at most one prediction. Matching is recomputed after thresholding, so dropping a low-confidence high-IoU box does not incorrectly hide a remaining valid box. Additional boxes are FPs.
- **Confusion matrix:** predicted rows, true columns, background last; class-agnostic highest-IoU matching with strict IoU > 0.45. At confidence 0.25 this must reproduce the official validator matrix exactly. It can disagree with class-aware TP counts when the same person has predictions for both classes.
- **Frame signal:** an image raises a fall signal if any retained box predicts fall, regardless of IoU. Count nofall images with such a signal and fall images without one. This is a diagnostic of a simple rule, not a deployed alarm system.
- **Undefined metrics:** a missing denominator is blank/null, not an invented zero precision or recall. Macro F1 averages defined class F1 values; full-validation macro F1 includes both classes. In an activity with no fall GT and no fall prediction, fall F1 is undefined and excluded from that activity's macro F1.
- **Threshold scenarios:** the grid is 0.001, 0.01–0.99 in 0.01 increments, plus the official interpolated confidence. It reports maximum macro F1 and maximum fall precision subject to fall recall ≥99%. The 99% constraint is an exploratory scenario, not a validated safety target or user-approved operating requirement. Confidence 0.62 is examined as a rounded neighborhood of the official optimum; thresholds remain provisional.
- **Adjacent spans:** consecutive annotated frame IDs within an activity; no conversion to seconds or event counts. Activity metadata describes the source sequence; ground-truth class always comes from the frame label.

## Outputs and review

`analysis_status.json` records capture completion, environment, source integrity and differences from stage 5.4. `official_metrics.json` contains full-precision metrics. `validation_predictions.jsonl` is the immutable source for offline analysis; `official_curves.npz` retains confidence curves.

The `analysis` subdirectory contains threshold and activity tables, all frames and error frames at selected thresholds, adjacent error spans, localization metrics, plots and deterministic galleries. Gallery selection spreads examples across activities and separates nearby frames by at least 10 frame IDs, up to 12 examples/category. It is an illustrative sample; the CSV inventory includes every affected frame at the selected thresholds. Green dashed boxes are GT; red boxes are predictions above the displayed confidence.

After automated checks, visually inspect galleries against annotations and write a human-readable report. Do not silently relabel ambiguous poses. A completed capture alone does not mean the entire stage 5.5 review is finished.

## Interpretation and next steps

Validation contains only one subject and temporally correlated sequences. Do not infer population sensitivity, event false alarms/hour, calibrated probabilities, EZVIZ performance, multi-person behavior, or end-to-end FPS from these metrics. Batch inference speed excludes camera acquisition, network buffering, tracking, time logic and backend delivery.

Use the report to define controlled stage 5.6 experiments: one change at a time, same split/seed, compare fall precision/recall, localization and error cases. Freeze the chosen model and threshold policy before the separately authorized stage 5.7 held-out test. Do not tune using the held-out test.

Metric implementation reference: installed Ultralytics 8.3.200 `models/yolo/detect/val.py`, `engine/validator.py`, and `utils/metrics.py`. The [official validation documentation](https://docs.ultralytics.com/modes/val/) provides general context; current online documentation may describe a newer release.
