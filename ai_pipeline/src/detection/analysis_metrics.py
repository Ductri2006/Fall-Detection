"""Offline, one-person-per-frame detection analysis for CAUCAFall validation.

This is deliberately not an event evaluator. Confusion matching is class-agnostic;
TP/FP/FN detection matching is class-aware. Both use the cached validator IoUs.
"""
from __future__ import annotations

from collections import Counter
import math

NAMES = ('nofall', 'fall')


def select_validation(rows, expected_count=2125):
    selected = []
    for row in rows:
        if row['split'] != 'val':
            continue  # Never resolve or open a train/test image or label.
        if (row['subject_id'] != '8' or row['valid'].lower() != 'true'
                or row['object_count'] != '1' or row['class_ids'] not in ('0', '1')):
            raise ValueError('Validation must be valid, single-person Subject 8 frames')
        for key, prefix, suffix in [('processed_image', 'images/val/', '.png'),
                                    ('processed_label', 'labels/val/', '.txt')]:
            value = row[key].replace('\\', '/')
            if not value.startswith(prefix) or '..' in value.split('/') or not value.endswith(suffix):
                raise ValueError('Unexpected validation path')
        selected.append(row)
    paths = [r['processed_image'] for r in selected]
    if len(paths) != len(set(paths)) or len(selected) != expected_count:
        raise ValueError('Duplicate or incomplete validation manifest')
    if expected_count == 2125 and Counter(r['class_ids'] for r in selected) != {'0': 1421, '1': 704}:
        raise ValueError('Validation class counts changed')
    return selected


def validate_record(record):
    if record['gt_class'] not in (0, 1):
        raise ValueError('Unknown ground-truth class')
    for pred in record['predictions']:
        if pred['class'] not in (0, 1):
            raise ValueError('Unknown predicted class')
        if any(not math.isfinite(x) for x in [pred['confidence'], pred['iou'], *pred['bbox']]):
            raise ValueError('Non-finite prediction')
        if not 0 <= pred['confidence'] <= 1 or not 0 <= pred['iou'] <= 1:
            raise ValueError('Invalid confidence/IoU')


def frame_result(record, confidence, iou=.5):
    """Class-aware greedy IoU matching, one GT; conf > cutoff and IoU >= cutoff."""
    predictions = [p for p in record['predictions'] if p['confidence'] > confidence]
    target = record['gt_class']
    compatible = [i for i, p in enumerate(predictions) if p['class'] == target and p['iou'] >= iou]
    matched = max(compatible, key=lambda i: predictions[i]['iou']) if compatible else None
    tp = [int(matched is not None and c == target) for c in (0, 1)]
    fp = [sum(p['class'] == c for p in predictions) - tp[c] for c in (0, 1)]
    fn = [int(c == target) - tp[c] for c in (0, 1)]
    if matched is not None:
        reason = 'matched_with_extra_boxes' if sum(fp) else 'correct'
    elif not predictions:
        reason = 'no_detection'
    elif any(p['class'] != target and p['iou'] >= iou for p in predictions):
        reason = 'wrong_class'
    else:
        reason = 'localization_below_iou'
    fall_any = any(p['class'] == 1 for p in predictions)
    return {'tp': tp, 'fp': fp, 'fn': fn, 'reason': reason,
            'detections': len(predictions), 'fall_any': fall_any,
            'fall_false_alert_frame': target == 0 and fall_any,
            'fall_no_alert_frame': target == 1 and not fall_any,
            'best_same_class_iou': max((p['iou'] for p in predictions if p['class'] == target), default=0.),
            'both_classes': len({p['class'] for p in predictions}) == 2}


def ratios(tp, fp, fn):
    return {'tp': tp, 'fp': fp, 'fn': fn, 'ground_truth': tp + fn,
            'precision': tp / (tp + fp) if tp + fp else None,
            'recall': tp / (tp + fn) if tp + fn else None,
            'f1': 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None}


def summarize(records, confidence, iou=.5):
    frames = [frame_result(r, confidence, iou) for r in records]
    result = {'confidence': confidence, 'matching_iou': iou, 'images': len(records)}
    for c, name in enumerate(NAMES):
        counts = [sum(f[k][c] for f in frames) for k in ('tp', 'fp', 'fn')]
        result[name] = ratios(*counts)
    result['micro'] = ratios(*[sum(result[n][k] for n in NAMES) for k in ('tp', 'fp', 'fn')])
    defined_f1 = [result[n]['f1'] for n in NAMES if result[n]['f1'] is not None]
    result['macro_f1'] = sum(defined_f1) / len(defined_f1) if defined_f1 else None
    result.update(fall_false_alert_frames=sum(f['fall_false_alert_frame'] for f in frames),
                  fall_no_alert_frames=sum(f['fall_no_alert_frame'] for f in frames),
                  both_class_frames=sum(f['both_classes'] for f in frames),
                  error_frames=sum(f['reason'] != 'correct' for f in frames),
                  reasons=dict(Counter(f['reason'] for f in frames)))
    return result


def confusion(records, confidence=.25, iou=.45):
    """Ultralytics-style one-GT confusion: pred rows / true cols, background last.

    Strict IoU > matches ConfusionMatrix.process_batch, unlike AP's IoU >=.
    """
    matrix = [[0] * 3 for _ in range(3)]
    for record in records:
        preds = [p for p in record['predictions'] if p['confidence'] > confidence]
        candidates = [i for i, p in enumerate(preds) if p['iou'] > iou]
        matched = max(candidates, key=lambda i: preds[i]['iou']) if candidates else None
        target = record['gt_class']
        matrix[2 if matched is None else preds[matched]['class']][target] += 1
        for i, pred in enumerate(preds):
            if i != matched:
                matrix[pred['class']][2] += 1
    return matrix


def flatten_summary(summary):
    result = {k: v for k, v in summary.items() if not isinstance(v, dict)}
    for name in (*NAMES, 'micro'):
        result.update({f'{name}_{k}': v for k, v in summary[name].items()})
    return result
