"""Stage 5.6: paired postprocessing ablation and actual batch-one predict capture.

No training, test access, source edits, model downloads, or camera access.
Run this module with --help for the reproducible command-line contract.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
import traceback

try:
    from .tuning_metrics import VARIANTS, PRIMARY_THRESHOLDS, DIAGNOSTIC_THRESHOLDS, postprocess_raw, original_label, xyxy_iou
    from .baseline_analyze import digest, save_json, install_guard, verify_pairs
    from .analysis_metrics import select_validation, validate_record
except ImportError:
    from tuning_metrics import VARIANTS, PRIMARY_THRESHOLDS, DIAGNOSTIC_THRESHOLDS, postprocess_raw, original_label, xyxy_iou
    from baseline_analyze import digest, save_json, install_guard, verify_pairs
    from analysis_metrics import select_validation, validate_record


def write_records(path, records):
    with path.open('w', encoding='utf-8') as f:
        for record in records:
            validate_record(record)
            f.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n')


def run(args, status):
    repo, baseline_dir, dataset, previous, out, runtime = [p.resolve() for p in
        (args.repo, args.baseline, args.dataset, args.analysis, args.output, args.runtime)]
    guard = install_guard(repo, dataset)
    status['guard'] = guard
    sys.path.insert(0, str(repo))
    from ai_pipeline.src.detection.baseline_train import initialize_runtime, verify_loader
    prior = json.loads((previous / 'analysis_status.json').read_text(encoding='utf-8'))
    baseline = json.loads((baseline_dir / 'baseline_report.json').read_text(encoding='utf-8'))
    if prior['status'] != 'complete' or baseline['status'] != 'complete' or prior['test_images_used'] != 0:
        raise ValueError('Requires completed intact stages 5.4 and 5.5')
    best = baseline_dir / 'train/weights/best.pt'
    if digest(best) != prior['checkpoint_sha256'] or digest(best) != baseline['checkpoints']['best']['sha256']:
        raise ValueError('Checkpoint mismatch')
    protected = dict(prior['protected_artifact_hashes'])
    protected[str(previous / 'validation_predictions.jsonl')] = prior['prediction_sha256']
    protected[str(previous / 'analysis_status.json')] = digest(previous / 'analysis_status.json')
    for path, expected in protected.items():
        if digest(path) != expected:
            raise ValueError(f'Protected input changed: {Path(path).name}')
    status.update(protected_before=protected, checkpoint_sha256=digest(best), dataset_root=str(dataset),
                  baseline_run=str(baseline_dir), previous_analysis=str(previous),
                  train_images_used=0, test_images_used=0, training_performed=False)
    with (dataset / 'prepared_manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = select_validation(csv.DictReader(f))
    print('Verifying SHA256, labels and decoding all 2125 validation images...', flush=True)
    status['verification_before'] = verify_pairs(dataset, rows, decode=True)
    torch, _ = initialize_runtime(runtime, args.device, status)
    import cv2
    import numpy as np
    import torchvision  # Pin NMS implementation for BOTH validation and predict.
    from ultralytics.models.yolo.detect import DetectionValidator, DetectionPredictor
    from ultralytics.utils import ops
    from ultralytics.utils.metrics import box_iou
    from ultralytics.utils.torch_utils import init_seeds
    init_seeds(42, deterministic=True)
    if args.device != 'cpu':
        torch.cuda.reset_peak_memory_stats()
    lookup = {str((dataset / r['processed_image']).resolve()).casefold(): r for r in rows}
    records = {name: [] for name in VARIANTS}
    shared = dict(imgsz=640, conf=.001, iou=.7, max_det=300, device=args.device,
                  half=args.device != 'cpu', rect=True, augment=False, workers=0,
                  seed=42, deterministic=True, compile=False, verbose=False, save=False,
                  save_txt=False, save_conf=False, show=False)
    for name, spec in VARIANTS.items():
        directory = out / name
        directory.mkdir()
        save_json(directory / 'config.json', {**shared, **spec, 'seed': 42,
            'batch': 16 if spec['path'] == 'validator' else 1, 'checkpoint_sha256': digest(best),
            'primary_thresholds': PRIMARY_THRESHOLDS, 'diagnostic_thresholds': DIAGNOSTIC_THRESHOLDS,
            'nms_backend': 'torchvision.ops.nms', 'postprocessing_raw_clone': True})
    save_json(out / 'status.json', status)

    class PairedValidator(DetectionValidator):
        def get_dataloader(self, dataset_path, batch_size):
            if Path(dataset_path).resolve() != (baseline_dir / 'dataset/val.txt').resolve():
                raise ValueError('Unexpected split')
            loader = super().get_dataloader(dataset_path, batch_size)
            status['loader_verification'] = verify_loader(loader.dataset, dataset, rows, 'val')
            return loader

        def postprocess(self, preds):
            self.arms = {}
            for name in ('val_multi', 'val_single', 'val_single_agnostic'):
                spec = VARIANTS[name]
                outputs = postprocess_raw(preds, multi_label=spec['multi_label'], agnostic_nms=spec['agnostic_nms'])
                self.arms[name] = [{'bboxes': x[:, :4], 'conf': x[:, 4], 'cls': x[:, 5], 'extra': x[:, 6:]} for x in outputs]
            return self.arms['val_multi']

        def update_metrics(self, preds, batch):
            for si in range(len(preds)):
                prepared = self._prepare_batch(si, batch)
                if len(prepared['cls']) != 1:
                    raise ValueError('Requires single-person labels')
                row = lookup[str(Path(prepared['im_file']).resolve()).casefold()]
                gt = ops.scale_boxes(prepared['imgsz'], prepared['bboxes'].clone(), prepared['ori_shape'],
                                     ratio_pad=prepared['ratio_pad']).cpu().tolist()[0]
                for name, arm in self.arms.items():
                    pred = arm[si]
                    ious = box_iou(prepared['bboxes'], pred['bboxes']).reshape(-1).cpu().tolist()
                    boxes = self.scale_preds(pred, prepared)['bboxes'].float().cpu().tolist()
                    flags = self._process_batch(pred, prepared)['tp'].tolist()
                    record = {key: row[key] for key in ('subject_id', 'activity', 'frame_id', 'processed_image', 'processed_label')}
                    record.update(validation_index=len(records[name]), gt_class=int(prepared['cls'].item()), gt_bbox=gt,
                                  network_shape=list(prepared['imgsz']), predictions=[
                        {'bbox': b, 'confidence': float(c), 'class': int(k), 'iou': float(i), 'official_tp_iou50_to95': f}
                        for b, c, k, i, f in zip(boxes, pred['conf'].cpu().tolist(), pred['cls'].cpu().tolist(), ious, flags)])
                    records[name].append(record)
            super().update_metrics(preds, batch)
            if self.batch_i % 25 == 0:
                print(f'PAIRED_VALIDATION {len(records["val_multi"])}/2125', flush=True)

    validator = PairedValidator(save_dir=out / 'val_multi' / 'validator', args={**shared,
        'data': str(baseline_dir / 'dataset/caucafall_baseline.yaml'), 'split': 'val', 'batch': 16,
        'single_cls': False, 'agnostic_nms': False, 'plots': False, 'cache': False})
    stats = validator(model=str(best))
    status['reference_metric_delta'] = {k: float(stats[k]) - v for k, v in baseline['final_validation'].items()}
    if any(abs(v) > 1e-12 for v in status['reference_metric_delta'].values()):
        raise ValueError('Paired reference does not reproduce frozen baseline')
    old = [json.loads(line) for line in (previous / 'validation_predictions.jsonl').read_text(encoding='utf-8').splitlines()]
    for current, expected in zip(records['val_multi'], old, strict=True):
        for key in ('validation_index', 'processed_image', 'gt_class', 'gt_bbox', 'network_shape', 'predictions'):
            if current[key] != expected[key]:
                raise ValueError(f'Reference per-frame capture differs at {key}')
    status['reference_predictions_exact'] = True
    for name in ('val_multi', 'val_single', 'val_single_agnostic'):
        write_records(out / name / 'predictions.jsonl', records[name])
    del validator
    if args.device != 'cpu':
        torch.cuda.empty_cache()
    status['status'] = 'capturing_predict'
    save_json(out / 'status.json', status)

    class PairedPredictor(DetectionPredictor):
        def postprocess(self, preds, img, orig_imgs, **kwargs):
            self.network_shape = list(img.shape[2:])
            # The class-aware output uses the real, unmodified library predict path.
            tensor = preds[0] if isinstance(preds, (tuple, list)) else preds
            diagnostic = postprocess_raw(tensor, multi_label=False, agnostic_nms=True, confidence=self.args.conf)
            self.agnostic_results = self.construct_results(diagnostic, img, orig_imgs)
            return super().postprocess(preds, img, orig_imgs, **kwargs)

    predictor = PairedPredictor(overrides={**shared, 'model': str(best), 'task': 'detect', 'mode': 'predict',
        'batch': 1, 'agnostic_nms': False, 'project': str(runtime), 'name': 'predict'})
    timings = []
    direct_records = {name: {str(t): [] for t in PRIMARY_THRESHOLDS}
                      for name in ('predict_single', 'predict_single_agnostic')}
    threshold_differences = []
    status['direct_threshold_checks'] = 0
    status['timing_warmup_frames_excluded'] = 20
    for i, old_record in enumerate(old):
        row = lookup[str((dataset / old_record['processed_image']).resolve()).casefold()]
        frame = cv2.imread(str(dataset / row['processed_image']))
        if frame is None or frame.shape != (480, 720, 3):
            raise ValueError('Unexpected decoded BGR frame')
        values = [float(v) for v in (dataset / row['processed_label']).read_text(encoding='utf-8-sig').split()]
        gt = original_label(values)
        started = time.perf_counter()
        result = predictor(source=frame, stream=False)[0]
        elapsed = (time.perf_counter() - started) * 1000
        if i >= 20:
            timings.append({'frame_index': i, 'call_ms_including_diagnostic_nms': elapsed, **result.speed})
        for name, output in [('predict_single', result), ('predict_single_agnostic', predictor.agnostic_results[0])]:
            record = {key: row[key] for key in ('subject_id', 'activity', 'frame_id', 'processed_image', 'processed_label')}
            predictions = []
            for b in output.boxes.data.float().cpu().tolist():
                overlap = xyxy_iou(gt, b[:4])
                predictions.append({'bbox': b[:4], 'confidence': b[4], 'class': int(b[5]), 'iou': overlap})
            record.update(validation_index=i, gt_class=int(values[0]), gt_bbox=gt,
                          network_shape=predictor.network_shape, predictions=predictions)
            records[name].append(record)
        # Run every primary cutoff directly, including FP16 cutoff rounding and NMS ties.
        # Do not silently assume filtering the low-confidence cache is identical.
        for threshold in PRIMARY_THRESHOLDS:
            predictor.args.conf = threshold
            direct_result = predictor(source=frame, stream=False)[0]
            for name, output in [('predict_single', direct_result), ('predict_single_agnostic', predictor.agnostic_results[0])]:
                direct = output.boxes.data.float().cpu().numpy()
                cached = records[name][-1]['predictions']
                expected = np.asarray([[*p['bbox'], p['confidence'], p['class']] for p in cached if p['confidence'] > threshold]).reshape(-1, 6)
                equal = direct.shape == expected.shape and np.allclose(direct, expected, atol=1e-5, rtol=0)
                if not equal:
                    threshold_differences.append({'variant': name, 'confidence': threshold,
                        'processed_image': row['processed_image'], 'cached_filtered': expected.tolist(), 'direct': direct.tolist()})
                predictions = [{'bbox': b[:4], 'confidence': b[4], 'class': int(b[5]), 'iou': xyxy_iou(gt, b[:4])}
                               for b in direct.tolist()]
                direct_records[name][str(threshold)].append({**records[name][-1], 'predictions': predictions})
                status['direct_threshold_checks'] += 1
        predictor.args.conf = .001
        if i % 250 == 0:
            print(f'BATCH_ONE_PREDICT {i+1}/2125', flush=True)
    for name in VARIANTS:
        if len(records[name]) != 2125 or len({r['processed_image'] for r in records[name]}) != 2125:
            raise ValueError('Incomplete variant')
        write_records(out / name / 'predictions.jsonl', records[name])
    for name, thresholds in direct_records.items():
        for threshold, group in thresholds.items():
            write_records(out / name / f'predictions_conf_{threshold}.jsonl', group)
    save_json(out / 'direct_vs_cached_threshold_differences.json', threshold_differences)
    save_json(out / 'predict_timing.json', {'samples': len(timings), 'frames': timings,
        'note': 'Offline warm batch-one calls; postprocess includes second diagnostic NMS. Not RTSP/end-to-end FPS.'})
    status['verification_after'] = verify_pairs(dataset, rows)
    after = {path: digest(path) for path in protected}
    if after != protected:
        raise ValueError('Frozen inputs changed during experiments')
    status.update(protected_after=after, status='complete', finished_at_utc=datetime.now(timezone.utc).isoformat(),
        prediction_hashes={name: digest(out / name / 'predictions.jsonl') for name in VARIANTS},
        direct_prediction_hashes={name: {t: digest(out / name / f'predictions_conf_{t}.jsonl') for t in thresholds}
                                  for name, thresholds in direct_records.items()},
        direct_vs_cached_difference_count=len(threshold_differences),
        network_shapes={name: sorted({tuple(r['network_shape']) for r in group}) for name, group in records.items()},
        peak_gpu_allocated_mib=torch.cuda.max_memory_allocated()/2**20 if args.device != 'cpu' else None)
    print(json.dumps({k: status[k] for k in ('status', 'reference_predictions_exact', 'direct_threshold_checks', 'network_shapes', 'guard')}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('repo', 'baseline', 'dataset', 'analysis', 'output', 'runtime'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--device', default='0')
    args = parser.parse_args()
    for path in (args.output, args.runtime):
        if path.resolve().is_relative_to(args.repo.resolve()):
            parser.error('Output and runtime must be outside the protected repository')
        if path.exists():
            parser.error('Choose fresh output/runtime directories')
    args.output.mkdir(parents=True)
    args.runtime.mkdir(parents=True)
    plan = {'stage': '5.6', 'seed': 42, 'variants': VARIANTS,
        'primary_thresholds': PRIMARY_THRESHOLDS, 'diagnostic_thresholds': DIAGNOSTIC_THRESHOLDS,
        'selection_rule': 'Only class-aware predict, fall TP >= 703/704, maximize macro F1; tie recall, precision, lower cutoff. Agnostic diagnostic only.',
        'scope': 'One postprocessing ablation family + transfer to batch-one predict. No optimizer/training tuning.',
        'created_at_utc': datetime.now(timezone.utc).isoformat()}
    save_json(args.output / 'experiment_plan.json', plan)
    status = {'stage': '5.6', 'status': 'validating_inputs', 'started_at_utc': plan['created_at_utc'],
              'plan_sha256': digest(args.output / 'experiment_plan.json')}
    start = time.perf_counter()
    try:
        run(args, status)
    except Exception:
        status.update(status='failed', traceback=traceback.format_exc())
        raise
    finally:
        status['elapsed_seconds'] = time.perf_counter() - start
        save_json(args.output / 'status.json', status)


if __name__ == '__main__':
    main()
