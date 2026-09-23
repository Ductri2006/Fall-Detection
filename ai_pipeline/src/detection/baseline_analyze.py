"""Stage 5.5: capture reproducible validation evidence without training or test access.

Run as: python -B -X utf8 -m ai_pipeline.src.detection.baseline_analyze --help
Requires the same pinned runtime as baseline_train.py.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback

try:
    from .analysis_metrics import select_validation, validate_record, confusion
except ImportError:  # Also permits an isolated staging copy before project installation.
    from analysis_metrics import select_validation, validate_record, confusion


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')


def install_guard(repo, dataset):
    counts = {'blocked_project_writes': 0, 'blocked_nonvalidation_data_reads': 0}
    def guard(event, args):
        if event == 'open':
            path, mode, flags = args
            if not isinstance(path, (str, bytes, os.PathLike)):
                return
            target = Path(os.fsdecode(path)).resolve()
            write = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (
                isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
            if write and target.is_relative_to(repo):
                counts['blocked_project_writes'] += 1
                raise PermissionError('Stage 5.5 run forbids project writes')
            if target.is_relative_to(dataset):
                parts = target.relative_to(dataset).parts
                if len(parts) > 1 and parts[0] in ('images', 'labels') and parts[1] != 'val' and parts[1] != 'val.cache':
                    counts['blocked_nonvalidation_data_reads'] += 1
                    raise PermissionError('Stage 5.5 forbids train/test image or label access')
            if target.is_relative_to(repo / 'ai_pipeline/data/raw'):
                counts['blocked_nonvalidation_data_reads'] += 1
                raise PermissionError('Stage 5.5 uses processed validation only')
        elif event in ('os.remove', 'os.rename', 'os.rmdir', 'os.mkdir'):
            for path in args[:2 if event == 'os.rename' else 1]:
                if isinstance(path, (str, bytes, os.PathLike)):
                    target = Path(os.fsdecode(path)).resolve()
                    if target.is_relative_to(repo) and not (event == 'os.mkdir' and target.is_dir()):
                        counts['blocked_project_writes'] += 1
                        raise PermissionError('Stage 5.5 run forbids project mutations')
    sys.addaudithook(guard)
    return counts


def verify_pairs(dataset, rows, decode=False):
    from PIL import Image
    total = 0
    for row in rows:
        if (dataset / row['processed_image']).with_suffix('.npy').exists():
            raise ValueError('A derived .npy image could bypass verified PNG decoding')
        for key, hash_key in [('processed_image', 'image_sha256'), ('processed_label', 'label_sha256')]:
            path = (dataset / row[key]).resolve(strict=True)
            if not path.is_relative_to(dataset) or digest(path) != row[hash_key]:
                raise ValueError(f'Validation source hash/path mismatch: {row[key]}')
            total += path.stat().st_size
        values = [float(x) for x in (dataset / row['processed_label']).read_text(encoding='utf-8-sig').split()]
        if len(values) != 5 or values[0] != int(row['class_ids']) or not all(0 <= x <= 1 for x in values[1:]) or min(values[3:]) <= 0:
            raise ValueError('Invalid single-person label')
        if decode:
            with Image.open(dataset / row['processed_image']) as image:
                image.load()
                if image.size != (720, 480):
                    raise ValueError('Unexpected validation image dimensions')
    return {'verified_image_label_pairs': len(rows), 'bytes_verified': total, 'decoded_images': len(rows) if decode else 0}


def capture(args, report):
    repo, run, dataset, out = args.repo.resolve(), args.run.resolve(), args.dataset.resolve(), args.output.resolve()
    runtime = args.runtime.resolve()
    if out.is_relative_to(repo) or runtime.is_relative_to(repo):
        raise ValueError('Analysis artifacts/runtime must be outside the read-only project')
    runtime.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(repo))
    counts = install_guard(repo, dataset)
    from ai_pipeline.src.detection.baseline_train import initialize_runtime, source_files, DEFAULT_CONFIG, verify_loader
    baseline = json.loads((run / 'baseline_report.json').read_text(encoding='utf-8'))
    if baseline['status'] != 'complete' or baseline['test_images_used'] != 0:
        raise ValueError('Expected a completed validation-only baseline')
    best = run / 'train/weights/best.pt'
    if digest(best) != baseline['checkpoints']['best']['sha256']:
        raise ValueError('Best checkpoint hash mismatch')
    manifest = dataset / 'prepared_manifest.csv'
    if digest(manifest) != baseline['source_manifest_sha256']:
        raise ValueError('Dataset manifest changed')
    with manifest.open(encoding='utf-8-sig', newline='') as stream:
        rows = select_validation(csv.DictReader(stream))
    protected = [best, run / 'baseline_report.json', run / 'train/results.csv', manifest, *source_files(DEFAULT_CONFIG)]
    protected += [run / 'dataset' / name for name in ('caucafall_baseline.yaml', 'val.txt', 'train.txt', 'selected_manifest.csv')]
    before = {str(p): digest(p) for p in protected}
    if any(before[str(p)] != baseline['source_files_sha256'][p.name] for p in source_files(DEFAULT_CONFIG)):
        raise ValueError('Original baseline source/config changed')
    view = baseline['training_view']
    expected_view = {'caucafall_baseline.yaml': view['yaml_sha256'], 'selected_manifest.csv': view['manifest_sha256'],
                     **{f'{k}.txt': v for k, v in view['list_sha256'].items()}}
    if any(before[str(run / 'dataset' / name)] != value for name, value in expected_view.items()):
        raise ValueError('Baseline data view changed')
    print('Verifying and decoding 2,125 validation images; train/test access blocked...', flush=True)
    report['verification_before'] = verify_pairs(dataset, rows, decode=True)
    report.update(checkpoint_sha256=digest(best), source_manifest_sha256=digest(manifest),
                  baseline_run=str(run), dataset_root=str(dataset), train_images_used=0, test_images_used=0)
    torch, _ = initialize_runtime(runtime, args.device, report)
    import numpy as np
    from ultralytics.models.yolo.detect import DetectionValidator
    from ultralytics.utils.metrics import box_iou, smooth
    from ultralytics.utils import ops

    lookup = {str((dataset / r['processed_image']).resolve()).casefold(): r for r in rows}
    records = []
    class CaptureValidator(DetectionValidator):
        def get_dataloader(self, dataset_path, batch_size):
            if Path(dataset_path).resolve() != (run / 'dataset/val.txt').resolve():
                raise ValueError('Only baseline validation list is allowed')
            loader = super().get_dataloader(dataset_path, batch_size)
            report['loader_verification'] = verify_loader(loader.dataset, dataset, rows, 'val')
            return loader

        def update_metrics(self, preds, batch):
            for si, pred in enumerate(preds):
                prepared = self._prepare_batch(si, batch)
                if len(prepared['cls']) != 1:
                    raise ValueError('Analysis requires exactly one GT person per frame')
                row = lookup[str(Path(prepared['im_file']).resolve()).casefold()]
                ious = box_iou(prepared['bboxes'], pred['bboxes']).reshape(-1).cpu().tolist()
                original = self.scale_preds(pred, prepared)['bboxes'].float().cpu().tolist()
                gt_box = ops.scale_boxes(prepared['imgsz'], prepared['bboxes'].clone(), prepared['ori_shape'],
                                         ratio_pad=prepared['ratio_pad']).cpu().tolist()[0]
                tp = self._process_batch(pred, prepared)['tp'].tolist()
                record = {key: row[key] for key in ('subject_id', 'activity', 'activity_group', 'frame_id', 'source_video_path',
                                                    'processed_image', 'processed_label')}
                record.update(validation_index=len(records), gt_class=int(prepared['cls'].item()), gt_bbox=gt_box,
                              network_shape=list(prepared['imgsz']),
                              predictions=[{'bbox': box, 'confidence': float(score), 'class': int(cls), 'iou': float(iou),
                                            'official_tp_iou50_to95': flags}
                                           for box, score, cls, iou, flags in zip(original, pred['conf'].cpu().tolist(),
                                               pred['cls'].cpu().tolist(), ious, tp)])
                validate_record(record)
                records.append(record)
            super().update_metrics(preds, batch)
            if self.batch_i % 25 == 0:
                print(f'CAPTURE_PROGRESS {len(records)}/2125', flush=True)

    kwargs = dict(data=str(run / 'dataset/caucafall_baseline.yaml'), split='val', device=args.device,
                  imgsz=640, batch=16, workers=0, half=args.device != 'cpu', conf=.001, iou=.7,
                  max_det=300, rect=True, augment=False, agnostic_nms=False, single_cls=False,
                  plots=True, save_json=False, save_txt=False, verbose=False, cache=False,
                  seed=42, deterministic=True, compile=False)
    report['validation_args'] = kwargs
    save_json(out / 'analysis_status.json', report)
    validator = CaptureValidator(save_dir=out / 'official_validation', args=kwargs)
    stats = validator(model=str(best))
    if len(records) != 2125 or len({r['processed_image'] for r in records}) != 2125:
        raise ValueError('Incomplete/duplicate captured validation predictions')
    # Keep actual loader order: FP16 confidence ties make AP sorting order-sensitive.
    with (out / 'validation_predictions.jsonl').open('w', encoding='utf-8') as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n')
    metric = validator.metrics.box
    confidence_index = int(smooth(metric.f1_curve.mean(0), .1).argmax())
    official = {'aggregate': {k: float(v) for k, v in stats.items()},
                'pr_operating_confidence_interpolated': float(metric.px[confidence_index]),
                'per_class': [], 'speed_ms_per_image': validator.speed,
                'confusion_confidence': .25, 'confusion_matching_iou_strict': .45,
                'confusion_matrix_pred_rows_true_cols': validator.confusion_matrix.matrix.astype(int).tolist()}
    for i, cls in enumerate(metric.ap_class_index):
        official['per_class'].append({'class_id': int(cls), 'class': validator.names[int(cls)],
            'precision': float(metric.p[i]), 'recall': float(metric.r[i]), 'f1': float(metric.f1[i]),
            'ap50': float(metric.ap50[i]), 'ap50_95': float(metric.ap[i]),
            'ap_by_iou_50_to95': metric.all_ap[i].tolist(),
            'ground_truth': sum(r['gt_class'] == int(cls) for r in records)})
    if confusion(records) != official['confusion_matrix_pred_rows_true_cols']:
        raise ValueError('Offline confusion does not reproduce official validator')
    np.savez_compressed(out / 'official_curves.npz', confidence=metric.px, precision=metric.p_curve,
                        recall=metric.r_curve, f1=metric.f1_curve, ap=metric.all_ap)
    save_json(out / 'official_metrics.json', official)
    report['verification_after'] = verify_pairs(dataset, rows)
    after = {str(p): digest(p) for p in protected}
    if before != after:
        raise ValueError('Protected baseline/source artifacts changed during validation')
    report.update(status='complete', finished_at_utc=datetime.now(timezone.utc).isoformat(),
                  protected_artifact_hashes=after, guard=counts,
                  prediction_sha256=digest(out / 'validation_predictions.jsonl'),
                  official_metrics=official,
                  difference_vs_baseline_final={k: float(stats[k]) - v for k, v in baseline['final_validation'].items()})
    save_json(out / 'analysis_status.json', report)
    print(json.dumps({'status': report['status'], 'official_metrics': official,
                      'difference_vs_baseline': report['difference_vs_baseline_final'], 'guard': counts}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--device', default='0')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'stage': '5.5', 'status': 'capturing_validation', 'started_at_utc': datetime.now(timezone.utc).isoformat()}
    start = time.perf_counter()
    try:
        capture(args, report)
    except Exception:
        report.update(status='failed', traceback=traceback.format_exc())
        raise
    finally:
        report['elapsed_seconds'] = time.perf_counter() - start
        save_json(args.output / 'analysis_status.json', report)


if __name__ == '__main__':
    main()
