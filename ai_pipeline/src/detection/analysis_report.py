"""Build threshold tables, error inventories and evidence plots from a frozen capture."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import json
import os
from pathlib import Path
import re
import sys

try:
    from .analysis_metrics import NAMES, confusion, flatten_summary, frame_result, summarize, validate_record
    from .baseline_analyze import digest, install_guard, save_json
except ImportError:
    from analysis_metrics import NAMES, confusion, flatten_summary, frame_result, summarize, validate_record
    from baseline_analyze import digest, install_guard, save_json


def write_csv(path, rows):
    if not rows:
        return
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def frame_number(record):
    return int(re.search(r'(\d+)$', record['frame_id']).group(1))


def build(args):
    out = args.output.resolve()
    status = json.loads((out / 'analysis_status.json').read_text(encoding='utf-8'))
    if status['status'] != 'complete' or digest(out / 'validation_predictions.jsonl') != status['prediction_sha256']:
        raise ValueError('Requires an intact completed capture')
    destination = out / 'analysis'
    destination.mkdir(exist_ok=False)
    dataset = Path(status['dataset_root']).resolve()
    run = Path(status['baseline_run'])
    repo = run.parents[2]
    guard = install_guard(repo, dataset)
    os.environ.update(MPLCONFIGDIR=str(args.runtime / 'matplotlib_cache'),
                      YOLO_CONFIG_DIR=str(args.runtime / 'ultralytics_settings'), YOLO_OFFLINE='true', YOLO_AUTOINSTALL='false')
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from PIL import Image
    from ultralytics.utils.metrics import ap_per_class

    records = [json.loads(line) for line in (out / 'validation_predictions.jsonl').read_text(encoding='utf-8').splitlines()]
    if len(records) != 2125 or any(r['subject_id'] != '8' for r in records):
        raise ValueError('Unexpected prediction dataset')
    for record in records:
        validate_record(record)
        if not (dataset / record['processed_image']).resolve().is_relative_to(dataset / 'images/val'):
            raise ValueError('Only validation image renders are allowed')
    official = json.loads((out / 'official_metrics.json').read_text(encoding='utf-8'))
    if official != status['official_metrics']:
        raise ValueError('Official metric artifact changed since capture')
    # Rebuild official AP using saved per-detection matching flags, without inference.
    preds = [p for r in records for p in r['predictions']]
    rebuilt = ap_per_class(np.array([p['official_tp_iou50_to95'] for p in preds], dtype=bool),
                           np.array([p['confidence'] for p in preds]), np.array([p['class'] for p in preds]),
                           np.array([r['gt_class'] for r in records]), plot=False, names=dict(enumerate(NAMES)))
    # Equal-confidence predictions must retain original loader order to reproduce AP.
    if [r['validation_index'] for r in records] != list(range(len(records))):
        raise ValueError('Prediction capture lost the original validation loader order')
    for i, item in enumerate(official['per_class']):
        if not np.allclose(rebuilt[5][i], item['ap_by_iou_50_to95'], atol=1e-12, rtol=0):
            raise ValueError('AP reconstruction differs: preserve loader order in capture')
        if not np.allclose([rebuilt[j][i] for j in (2, 3, 4)],
                           [item[k] for k in ('precision', 'recall', 'f1')], atol=1e-12, rtol=0):
            raise ValueError('Official P/R/F1 reconstruction differs')
    for record in records:
        counts = frame_result(record, .001)
        if sum(counts['tp']) != sum(p['official_tp_iou50_to95'][0] for p in record['predictions']):
            raise ValueError('Offline TP matching differs from official validator at IoU .5')
    grid = sorted(set([.001, *[round(i / 100, 2) for i in range(1, 100)],
                       official['pr_operating_confidence_interpolated']]))
    sweep = [summarize(records, t) for t in grid]
    balanced = max(sweep, key=lambda r: (r['macro_f1'], -r['confidence']))
    # Exploratory recall constraint is a stated analysis scenario, not a product requirement.
    recall_first = max((s for s in sweep if s['fall']['recall'] >= .99),
                       key=lambda s: (s['fall']['precision'], s['fall']['recall'], -s['confidence']))
    selected = sorted(set([.25, .5, .62, .7, .8, .9, balanced['confidence'], recall_first['confidence']]))
    operating = [summarize(records, t) for t in selected]
    write_csv(destination / 'threshold_sweep.csv', [flatten_summary(s) for s in sweep])
    write_csv(destination / 'operating_points.csv', [flatten_summary(s) for s in operating])
    per_class = [{k: v for k, v in c.items() if k != 'ap_by_iou_50_to95'} for c in official['per_class']]
    write_csv(destination / 'per_class_official.csv', per_class)
    write_csv(destination / 'ap_by_iou.csv', [{'class': c['class'], 'matching_iou': round(.5 + i * .05, 2), 'ap': ap}
                                            for c in official['per_class'] for i, ap in enumerate(c['ap_by_iou_50_to95'])])
    activities = sorted({r['activity'] for r in records})
    activity_rows = []
    frame_rows, error_rows, cluster_rows = [], [], []
    for t in selected:
        for activity in activities:
            subset = [r for r in records if r['activity'] == activity]
            activity_rows.append({'activity': activity, **flatten_summary(summarize(subset, t))})
        for record in records:
            f = frame_result(record, t)
            row = {k: record[k] for k in ('processed_image', 'processed_label', 'activity', 'frame_id')}
            row.update(confidence=t, gt_class=NAMES[record['gt_class']], reason=f['reason'], detections=f['detections'],
                       both_classes=f['both_classes'], best_same_class_iou=f['best_same_class_iou'],
                       fall_false_alert_frame=f['fall_false_alert_frame'], fall_no_alert_frame=f['fall_no_alert_frame'])
            for c, name in enumerate(NAMES):
                row.update({f'{name}_{k}': f[k][c] for k in ('tp', 'fp', 'fn')})
            frame_rows.append(row)
            if f['reason'] != 'correct':
                error_rows.append(row)
        for activity in activities:
            subset = sorted([r for r in records if r['activity'] == activity], key=frame_number)
            for mode in ('fall_false_alert_frame', 'fall_no_alert_frame'):
                groups = []
                for record in subset:
                    if not frame_result(record, t)[mode]:
                        continue
                    if not groups or frame_number(record) != frame_number(groups[-1][-1]) + 1:
                        groups.append([])
                    groups[-1].append(record)
                for group in groups:
                    cluster_rows.append({'confidence': t, 'activity': activity, 'type': mode,
                        'first_frame': group[0]['frame_id'], 'last_frame': group[-1]['frame_id'], 'frames': len(group),
                        'note': 'Adjacent annotated frame IDs, not fall events or seconds'})
    write_csv(destination / 'per_activity.csv', activity_rows)
    write_csv(destination / 'all_frames_selected_thresholds.csv', frame_rows)
    write_csv(destination / 'errors_selected_thresholds.csv', error_rows)
    write_csv(destination / 'adjacent_error_spans.csv', cluster_rows)

    transition_rows = []
    for record in records:
        f = frame_result(record, .62)
        if not f['fall_false_alert_frame'] and not f['fn'][1]:
            continue
        activity_records = sorted([r for r in records if r['activity'] == record['activity']], key=frame_number)
        first_fall = next((r for r in activity_records if r['gt_class'] == 1), None)
        fall_scores = [p['confidence'] for p in record['predictions'] if p['class'] == 1]
        transition_rows.append({'activity': record['activity'], 'frame_id': record['frame_id'],
            'gt_class': NAMES[record['gt_class']], 'error': 'false_alert' if f['fall_false_alert_frame'] else 'missed_fall',
            'max_fall_confidence': max(fall_scores, default=0.),
            'first_labelled_fall_frame': first_fall['frame_id'] if first_fall else None,
            'frame_id_offset_from_first_fall': frame_number(record) - frame_number(first_fall) if first_fall else None})
    write_csv(destination / 'errors_near_label_transition.csv', transition_rows)

    primary = .62  # Rounded neighborhood of official optimum, explicitly exploratory.
    localization = []
    for c, name in enumerate(NAMES):
        values = [frame_result(r, primary)['best_same_class_iou'] for r in records if r['gt_class'] == c]
        localization.append({'class': name, 'confidence': primary, 'ground_truth': len(values),
            'median_best_same_class_iou': float(np.median(values)),
            'p10_best_same_class_iou': float(np.percentile(values, 10)),
            'gt_matched_at_iou50': sum(x >= .5 for x in values),
            'gt_matched_at_iou75': sum(x >= .75 for x in values),
            'gt_matched_at_iou90': sum(x >= .9 for x in values)})
    write_csv(destination / 'localization.csv', localization)
    with (run / 'train/results.csv').open(encoding='utf-8-sig', newline='') as stream:
        epochs = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(stream)]
    best = max(epochs, key=lambda r: r['metrics/mAP50-95(B)'])
    learning = {'completed_epochs': len(epochs), 'best_epoch': int(best['epoch']),
                'map50_95_best': best['metrics/mAP50-95(B)'], 'map50_95_last': epochs[-1]['metrics/mAP50-95(B)'],
                'changes_best_to_last_percent': {k: (epochs[-1][k] / best[k] - 1) * 100 for k in
                    ('train/box_loss', 'train/cls_loss', 'train/dfl_loss', 'val/box_loss', 'val/cls_loss', 'val/dfl_loss')}}
    summary = {'grid_points': len(grid), 'matching': 'class-aware, one GT; confidence > cutoff; IoU >= .5',
               'ap_reconstruction': 'PASS', 'tp_matching_reconstruction_at_conf001': 'PASS',
               'balanced_grid_candidate': balanced, 'recall99_grid_candidate': recall_first,
               'operating_points': operating, 'localization': localization, 'learning': learning,
               'activities': activities, 'analysis_guard': guard}
    save_json(destination / 'summary.json', summary)
    save_json(destination / 'confusion_matrices.json', {str(t): {'matching_iou_strict': .45,
              'pred_rows_true_cols': confusion(records, t)} for t in selected})

    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False})
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), layout='constrained')
    for key, color in [('precision', '#246b9c'), ('recall', '#c55b25'), ('f1', '#33835d')]:
        axes[0].plot(grid, [s['fall'][key] if s['fall'][key] is not None else np.nan for s in sweep], label=key.capitalize(), color=color)
    axes[0].axvline(primary, ls='--', color='#555', label='Confidence 0.62')
    axes[0].set(xlabel='Confidence', ylabel='Tỷ lệ (phóng đại vùng 0,8–1)', title='Lớp té ngã · IoU ≥ 0,50', ylim=(.8, 1.005))
    axes[0].legend()
    axes[1].plot(grid, [s['fall_false_alert_frames'] for s in sweep], label='Ảnh nofall có dự đoán fall', color='#c55b25')
    axes[1].plot(grid, [s['fall_no_alert_frames'] for s in sweep], label='Ảnh fall không có dự đoán fall', color='#246b9c')
    axes[1].set(xlabel='Confidence', ylabel='Số ảnh', title='Đếm tín hiệu trên từng ảnh; chưa phải sự kiện')
    axes[1].legend(fontsize=8)
    for ax in axes:
        ax.grid(alpha=.2)
        ax.set_xlim(.01, .99)
    fig.suptitle('Bước 5.5 · 2.125 ảnh validation của Subject 8', fontsize=15)
    fig.savefig(destination / 'threshold_tradeoff.png', dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.2, 4.7), layout='constrained')
    for c in official['per_class']:
        ax.plot(np.arange(.5, 1, .05), c['ap_by_iou_50_to95'], '-o', label=c['class'])
    ax.set(xlabel='IoU yêu cầu khi ghép khung', ylabel='AP', ylim=(0, 1.03), title='Khung té ngã kém chính xác hơn khi yêu cầu IoU cao')
    ax.legend(); ax.grid(alpha=.2)
    fig.savefig(destination / 'localization_ap.png', dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5), layout='constrained')
    primary_rows = [r for r in activity_rows if r['confidence'] == primary]
    y = np.arange(len(primary_rows))
    for ax, key, title, color in [(axes[0], 'fall_false_alert_frames', 'Ảnh nofall có dự đoán fall', '#c55b25'),
                                 (axes[1], 'fall_fn', 'Khung fall bỏ sót theo IoU ≥ 0,50', '#246b9c')]:
        values = [r[key] for r in primary_rows]
        ax.barh(y, values, color=color)
        ax.set_yticks(y, [r['activity'] for r in primary_rows]); ax.invert_yaxis()
        for i, v in enumerate(values):
            ax.text(v + .1, i, str(v), va='center')
        ax.set(title=title, xlabel='Số ảnh / khung', xlim=(0, max(values + [1]) + 3))
    fig.suptitle('Vị trí lỗi trên validation · confidence > 0,62', fontsize=15)
    fig.savefig(destination / 'errors_by_activity.png', dpi=160)
    plt.close(fig)

    # Deterministic, temporally separated evidence panels. No image/label modification.
    galleries = []
    categories = [
        ('false_alert_062', .62, lambda r, f: f['fall_false_alert_frame']),
        ('missed_fall_062', .62, lambda r, f: bool(f['fn'][1])),
        ('missed_nofall_062', .62, lambda r, f: bool(f['fn'][0])),
        ('extra_boxes_025', .25, lambda r, f: bool(sum(f['fp']))),
        ('weak_fall_localization_062', .62, lambda r, f: r['gt_class'] == 1 and .5 <= f['best_same_class_iou'] < .7),
    ]
    for category, cutoff, predicate in categories:
        candidates = [r for r in records if predicate(r, frame_result(r, cutoff))]
        chosen = []
        grouped = {a: sorted([r for r in candidates if r['activity'] == a], key=frame_number) for a in activities}
        # First use one example per activity; then allow separated frames up to 12 panels.
        for pass_i in range(3):
            for activity in activities:
                for record in grouped[activity]:
                    if any(c['processed_image'] == record['processed_image'] or
                           (c['activity'] == activity and abs(frame_number(c) - frame_number(record)) < 10) for c in chosen):
                        continue
                    chosen.append(record)
                    break
                if len(chosen) >= 12:
                    break
            if len(chosen) >= 12:
                break
        if not chosen:
            galleries.append({'category': category, 'confidence': cutoff, 'candidate_frames': 0, 'panels': []})
            continue
        for page in range((len(chosen) + 5) // 6):
            subset = chosen[page * 6:page * 6 + 6]
            nrows = (len(subset) + 1) // 2
            fig, axes = plt.subplots(nrows, 2, figsize=(12, 4.25 * nrows + .5), layout='constrained', squeeze=False)
            for ax in axes.flat:
                ax.axis('off')
            panel_meta = []
            for ax, record in zip(axes.flat, subset):
                with Image.open(dataset / record['processed_image']) as im:
                    ax.imshow(im.copy())
                def draw(box, label, color, style, legend_index):
                    x1, y1, x2, y2 = box
                    ax.add_patch(plt.Rectangle((x1, y1), x2-x1, y2-y1, fill=False, color=color, linewidth=2, linestyle=style))
                    ax.text(6, 18 + 20 * legend_index, label, color='white', fontsize=8,
                            bbox={'facecolor': color, 'alpha': .85, 'pad': 1, 'edgecolor': 'none'})
                draw(record['gt_bbox'], 'GT ' + NAMES[record['gt_class']], '#198a42', '--', 0)
                visible = [p for p in record['predictions'] if p['confidence'] > cutoff]
                for pred_index, p in enumerate(sorted(visible, key=lambda p: p['confidence'], reverse=True), 1):
                    draw(p['bbox'], f"{NAMES[p['class']]} {p['confidence']:.3f} / IoU {p['iou']:.3f}", '#ba3c35', '-', pred_index)
                ax.set_title(f"{record['activity']} · {record['frame_id']}\n{frame_result(record, cutoff)['reason']}", fontsize=10)
                panel_meta.append({'image': record['processed_image'], 'gt_class': NAMES[record['gt_class']],
                                   'reason': frame_result(record, cutoff)['reason'], 'predictions_above_cutoff': visible})
            name = f'gallery_{category}_{page+1}.jpg'
            fig.suptitle(f'{category} · confidence > {cutoff:.2f}\nGT: xanh lá nét đứt | Dự đoán: đỏ nét liền', fontsize=14)
            fig.savefig(destination / name, dpi=120)
            plt.close(fig)
            galleries.append({'category': category, 'confidence': cutoff, 'candidate_frames': len(candidates),
                              'file': name, 'panels': panel_meta})
    save_json(destination / 'gallery_index.json', galleries)
    save_json(destination / 'summary.json', summary)
    print(json.dumps({'summary': summary, 'per_activity_at_062': primary_rows,
                      'gallery_pages': len([g for g in galleries if 'file' in g]), 'guard': guard}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    build(parser.parse_args())


if __name__ == '__main__':
    main()
