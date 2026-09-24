# CAUCAFall dataset audit

This module audits the extracted CAUCAFall dataset without modifying raw
files. It creates a portable CSV manifest and a JSON quality report.

The split is subject-disjoint to prevent adjacent frames or the same person
from leaking across training and evaluation:

- train: Subject 1-7
- validation: Subject 8
- test: Subject 9-10

From the repository root, run the full audit:

```powershell
.\.venv\Scripts\python.exe -m ai_pipeline.src.dataset.caucafall_audit `
  --check-images
```

Default outputs:

```text
ai_pipeline/data/metadata/caucafall_manifest.csv
ai_pipeline/data/metadata/caucafall_audit.json
```

`--check-images` decodes all PNG files with OpenCV and therefore takes longer
than the structural-only audit. Add `--fail-on-invalid` in CI or before model
training when the processed dataset is expected to have no remaining issues.

The original CAUCAFall release contains a small number of filename anomalies.
The audit pairs unambiguous variants in the manifest and records each repair in
the JSON report. It never renames the source files.

## Stage 5.2 - Prepare the YOLO dataset

The completed local run and its data-quality caveats are recorded in
[`STAGE_5_2_REPORT.md`](STAGE_5_2_REPORT.md).

`caucafall_prepare.py` consumes the Stage 5.1 manifest. It does not re-split
frames, modify raw data, download models or train anything. The official format
is documented at https://docs.ultralytics.com/datasets/detect/.

Run from the repository root using the existing Python environment:

```powershell
# Validate the manifest, label pairs and available disk space; no output writes.
.\.venv\Scripts\python.exe -m ai_pipeline.src.dataset.caucafall_prepare --dry-run

# Build independent copies, then verify every pair before publishing the output.
.\.venv\Scripts\python.exe -m ai_pipeline.src.dataset.caucafall_prepare

# Read-only integrity check of an existing prepared dataset.
.\.venv\Scripts\python.exe -m ai_pipeline.src.dataset.caucafall_prepare --verify-only

# Check installed Ultralytics can load every split and form a 2 x 3 x 640 x 640 batch.
# This writes label caches/report only, not model weights or a training run.
.\.venv\Scripts\python.exe -m ai_pipeline.src.dataset.caucafall_loader_check
```

Default output: `ai_pipeline/data/processed/caucafall_yolo/`.

- `images/train`, `images/val`, `images/test`: unchanged PNG copies.
- `labels/train`, `labels/val`, `labels/test`: matching UTF-8 YOLO text files.
- `caucafall.yaml`: absolute local dataset root, split paths and class names.
- `prepared_manifest.csv`: source/output mapping and SHA-256 hashes.
- `prepare_report.json`: exclusions, repaired pairs, split/class counts and checks.
- `loader_check_report.json`: installed YOLO loader results (after loader check).
- `previews/*_labels.jpg`: deterministic annotated samples for human QA.

Rules and safety:

- Only rows with `valid=True` are eligible; excluded raw files remain untouched.
  The raw audit still reports its original missing-label rows; those exclusions
  do not mean the prepared dataset failed verification.
- Train uses Subjects 1-7, val Subject 8, test Subjects 9-10. This is our local
  subject-disjoint baseline protocol, not a claim of an official benchmark split.
- Names include subject and activity. Case-insensitive output collisions, unsafe
  paths, reused labels, split violations and invalid labels stop the operation.
- Raw images are copied byte-for-byte, not resized. Labels only have BOM,
  whitespace and newlines normalized; class IDs and coordinates are unchanged.
- Class IDs come from each frame's label, not its activity folder: a fall
  sequence can contain upright `nofall` frames before the fall occurs.
- Independent copies are deliberate: hard links would allow an accidental edit
  in processed data to alter raw data. Videos and `classes.txt` are not copied.
- Disk preflight reserves at least 1 GiB beyond the copy estimate.
- Every processed image is decoded, hashes are compared with raw inputs, and
  exact-byte image duplicates across splits are rejected. This does not detect
  all near-duplicates or prove generalization to other cameras.
- Preview sheets are samples, not an exhaustive semantic review of all labels.
- No destination is overwritten. A failed run retains an `.incomplete-*` folder
  with `FAILED.txt`; it is not a ready dataset. Inspect it before manual removal.
- Use `--verify-only` for an existing output, or a new `--output` for a new build.
- `--dataset-root` and `--manifest` override the defaults. If you move the dataset
  to another machine/location, update `path` in the YAML or rebuild at that path.
- Generated data and previews stay ignored by Git. Commit source/tests/docs only.

Stage 5.2 finishes at dataset readiness. The next milestone is a small training
smoke test, then baseline training/evaluation; real-time fall alerts require
additional temporal logic and camera evaluation.
