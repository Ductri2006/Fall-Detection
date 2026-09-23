"""Small, testable rules for the stage 5.6 controlled inference experiments."""
from __future__ import annotations

import math


VARIANTS = {
    'val_multi': {'path': 'validator', 'multi_label': True, 'agnostic_nms': False},
    'val_single': {'path': 'validator', 'multi_label': False, 'agnostic_nms': False},
    'val_single_agnostic': {'path': 'validator', 'multi_label': False, 'agnostic_nms': True},
    'predict_single': {'path': 'predict', 'multi_label': False, 'agnostic_nms': False},
    'predict_single_agnostic': {'path': 'predict', 'multi_label': False, 'agnostic_nms': True},
}
PRIMARY_THRESHOLDS = (.50, .65, .70)
DIAGNOSTIC_THRESHOLDS = (.25, .62)


def postprocess_raw(raw, *, multi_label, agnostic_nms, confidence=.001):
    """NMS mutates xywh coordinates in place: each arm MUST own a fresh clone."""
    from ultralytics.utils.nms import non_max_suppression
    tensor = raw[0] if isinstance(raw, (tuple, list)) else raw
    if tensor.ndim != 3 or tensor.shape[1] != 6 or tensor.shape[-1] <= 6:
        raise ValueError('Expected raw YOLO detection output with exactly two classes')
    return non_max_suppression(tensor.clone(), conf_thres=confidence, iou_thres=.7,
                              nc=2, multi_label=multi_label, agnostic=agnostic_nms,
                              max_det=300)


def xyxy_iou(a, b):
    inter = max(0., min(a[2], b[2]) - max(a[0], b[0])) * max(0., min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter
    return inter / union if union > 0 else 0.


def original_label(values, width=720, height=480):
    if len(values) != 5 or values[0] not in (0, 1) or not all(math.isfinite(x) for x in values):
        raise ValueError('Invalid label')
    _, x, y, w, h = values
    if not all(0 <= v <= 1 for v in (x, y, w, h)) or min(w, h) <= 0:
        raise ValueError('Invalid normalized label')
    return [(x-w/2)*width, (y-h/2)*height, (x+w/2)*width, (y+h/2)*height]


def select_candidate(summaries):
    """Predeclared: only normal class-aware predict qualifies for integration.

    Preserve at least 703/704 fall TPs (5.5 candidate), then maximize macro F1
    on the three primary thresholds. Agnostic arms remain diagnostic until
    multi-person occlusion is evaluated. If the recall floor fails, do not freeze.
    """
    eligible = [s for s in summaries if s['variant'] == 'predict_single'
                and s['confidence'] in PRIMARY_THRESHOLDS and s['fall']['tp'] >= 703]
    if not eligible:
        return None
    return max(eligible, key=lambda s: (s['macro_f1'], s['fall']['recall'],
                                       s['fall']['precision'], -s['confidence']))


def select_train_review(rows):
    """Deterministic train-only coverage, not a relabelling or training subset."""
    from collections import defaultdict
    groups = defaultdict(list)
    for row in rows:
        if row['split'] != 'train':
            continue
        if row['subject_id'] not in tuple(str(i) for i in range(1, 8)) or row['valid'].lower() != 'true':
            raise ValueError('Unexpected training manifest row')
        groups[(row['subject_id'], row['activity'])].append(row)
    chosen = {}
    def add(row, reason):
        for key, prefix in [('processed_image', 'images/train/'), ('processed_label', 'labels/train/')]:
            value = row[key].replace('\\', '/')
            if not value.startswith(prefix) or '..' in value.split('/'):
                raise ValueError('Unexpected train path')
        chosen.setdefault(row['processed_image'], {**row, 'review_reason': reason})
    for (_, activity), group in sorted(groups.items()):
        group.sort(key=lambda r: r['frame_id'])
        if activity in ('Kneel', 'Sit down'):
            for fraction in (.25, .50, .75):
                add(group[round((len(group)-1)*fraction)], f'{activity} temporal quartile {fraction}')
        elif activity.startswith('Fall '):
            falls = [r for r in group if r['class_ids'] == '1']
            if not falls:
                continue
            first = group.index(falls[0])
            if first:
                add(group[first-1], 'Frame immediately before first labelled fall')
            add(falls[0], 'First labelled fall')
            add(falls[len(falls)//2], 'Middle of labelled fall portion')
    return list(chosen.values())
