"""Verify and summarize stage 5.6 evidence; choose from predeclared candidates."""
from __future__ import annotations
import argparse
import csv
import json
import os
from pathlib import Path

try:
    from .tuning_metrics import VARIANTS, PRIMARY_THRESHOLDS, DIAGNOSTIC_THRESHOLDS, select_candidate
    from .analysis_metrics import summarize, flatten_summary, frame_result, validate_record
    from .baseline_analyze import digest, save_json, install_guard
except ImportError:
    from tuning_metrics import VARIANTS, PRIMARY_THRESHOLDS, DIAGNOSTIC_THRESHOLDS, select_candidate
    from analysis_metrics import summarize, flatten_summary, frame_result, validate_record
    from baseline_analyze import digest, save_json, install_guard


def write_csv(path, rows):
    if rows:
        with path.open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def load_records(path, expected_hash):
    if digest(path) != expected_hash:
        raise ValueError('Prediction artifact changed')
    records = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    if len(records) != 2125 or len({r['processed_image'] for r in records}) != 2125:
        raise ValueError('Incomplete prediction set')
    if [r['validation_index'] for r in records] != list(range(2125)) or any(r['subject_id'] != '8' for r in records):
        raise ValueError('Invalid order/split')
    for r in records:
        validate_record(r)
    return records


def build(args):
    out = args.output.resolve()
    status = json.loads((out / 'status.json').read_text(encoding='utf-8'))
    if status['status'] != 'complete':
        raise ValueError('Capture is not complete')
    if digest(out / 'experiment_plan.json') != status['plan_sha256']:
        raise ValueError('Predeclared plan changed')
    destination = out / 'analysis'
    destination.mkdir(exist_ok=False)
    dataset = Path(status['dataset_root'])
    guard = install_guard(Path(status['baseline_run']).parents[2], dataset)
    os.environ.update(MPLCONFIGDIR=str(args.runtime / 'matplotlib_cache'),
        YOLO_CONFIG_DIR=str(args.runtime / 'ultralytics_settings'), YOLO_OFFLINE='true', YOLO_AUTOINSTALL='false')
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from ultralytics.utils.metrics import ap_per_class
    from PIL import Image, ImageDraw, ImageFont
    groups = {name: load_records(out / name / 'predictions.jsonl', status['prediction_hashes'][name]) for name in VARIANTS}
    direct = {name: {float(t): load_records(out / name / f'predictions_conf_{t}.jsonl', h) for t, h in values.items()}
              for name, values in status['direct_prediction_hashes'].items()}
    summaries, per_activity, errors, aps = [], [], [], []
    for name, records in groups.items():
        for threshold in sorted((*PRIMARY_THRESHOLDS, *DIAGNOSTIC_THRESHOLDS)):
            exact = name in direct and threshold in direct[name]
            group = direct[name][threshold] if exact else records
            result = {'variant': name, 'threshold_source': 'direct_predict' if exact else 'cached_filter',
                      **summarize(group, threshold)}
            summaries.append(result)
            for activity in sorted({r['activity'] for r in group}):
                subset = [r for r in group if r['activity'] == activity]
                per_activity.append({'variant': name, 'activity': activity, **flatten_summary(summarize(subset, threshold))})
            for record in group:
                f = frame_result(record, threshold)
                if f['reason'] != 'correct':
                    errors.append({'variant': name, 'confidence': threshold, 'processed_image': record['processed_image'],
                        'activity': record['activity'], 'frame_id': record['frame_id'], 'gt_class': record['gt_class'],
                        'reason': f['reason'], 'fall_tp': f['tp'][1], 'fall_fp': f['fp'][1], 'fall_fn': f['fn'][1],
                        'nofall_tp': f['tp'][0], 'nofall_fp': f['fp'][0], 'nofall_fn': f['fn'][0],
                        'both_classes': f['both_classes'], 'fall_false_alert_frame': f['fall_false_alert_frame']})
        # Preserve loader order and official network-space flags for the paired validator arms.
        flags, scores, classes = [], [], []
        for r in records:
            predictions = r['predictions']
            matches = []
            for cutoff in np.linspace(.5, .95, 10):
                compatible = [i for i, p in enumerate(predictions) if p['class']==r['gt_class'] and p['iou'] >= cutoff]
                matches.append(max(compatible, key=lambda i: predictions[i]['iou']) if compatible else None)
            for i, p in enumerate(predictions):
                flags.append(p.get('official_tp_iou50_to95', [i==m for m in matches]))
                scores.append(p['confidence'])
                classes.append(p['class'])
        metric = ap_per_class(np.asarray(flags, dtype=bool).reshape(-1, 10), np.asarray(scores), np.asarray(classes),
                              np.asarray([r['gt_class'] for r in records]), plot=False, names={0:'nofall',1:'fall'})
        for i, cls in enumerate(metric[6]):
            aps.append({'variant': name, 'class': ('nofall','fall')[int(cls)], 'ap50': float(metric[5][i,0]),
                        'ap50_95': float(metric[5][i].mean()), 'ap75': float(metric[5][i,5]),
                        'ap90': float(metric[5][i,8]), 'matching_space': 'network' if name.startswith('val_') else 'original_unrounded_label'})
    candidate = select_candidate(summaries)
    save_json(destination / 'summaries.json', summaries)
    write_csv(destination / 'operating_points.csv', [flatten_summary(s) for s in summaries])
    write_csv(destination / 'per_activity.csv', per_activity)
    write_csv(destination / 'errors.csv', errors)
    write_csv(destination / 'ap_comparison.csv', aps)
    save_json(destination / 'selection.json', {'candidate': candidate,
        'rule': 'Predeclared in experiment_plan.json before inference',
        'agnostic_promoted': False, 'candidate_scope': 'Frame-level CUDA/FP16 component; not event policy or camera validation'})
    if candidate:
        config = {'schema': 'fall_detection_inference_v1', 'inference': {
            'checkpoint_sha256': status['checkpoint_sha256'], 'confidence': candidate['confidence'],
            'imgsz': 640, 'nms_iou': .7, 'max_det': 300, 'rect': True, 'half': True, 'agnostic_nms': False, 'seed': 42},
            'provenance': {'stage': '5.6', 'plan_sha256': status['plan_sha256'], 'variant': 'predict_single',
                'ultralytics': '8.3.200', 'torch': '2.7.1', 'nms_backend': 'torchvision.ops.nms',
                'input': 'Original uint8 BGR HWC frame, exactly one letterbox inside predictor',
                'validation_subjects': [8], 'test_used': False, 'temporal_policy': None}}
        save_json(out / 'inference_candidate.json', config)
    labels = {'val_multi': 'Val: multi', 'val_single':'Val: single', 'val_single_agnostic':'Val: single + agnostic',
              'predict_single':'Predict: single', 'predict_single_agnostic':'Predict: single + agnostic'}
    colors = ['#315c89','#3b8b84','#a4b963','#dd8446','#975cb5']
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10})
    fig, axes = plt.subplots(1,3,figsize=(13,4.6))
    for name, color in zip(VARIANTS, colors):
        subset = sorted([s for s in summaries if s['variant']==name and s['confidence'] in PRIMARY_THRESHOLDS], key=lambda s:s['confidence'])
        for ax, metric, title in zip(axes, ('fp','fn','f1'), ('Khung fall báo sai (FP)', 'Khung fall bỏ sót (FN)', 'F1 lớp fall')):
            ax.plot([s['confidence'] for s in subset], [s['fall'][metric] for s in subset], 'o-', color=color, label=labels[name])
            ax.set(xlabel='Confidence', title=title, xticks=PRIMARY_THRESHOLDS)
            ax.grid(alpha=.18)
    axes[2].legend(fontsize=8)
    fig.suptitle('Bước 5.6 — hậu xử lý và chuyển sang predict từng ảnh | validation Subject 8')
    fig.tight_layout()
    fig.savefig(destination/'threshold_comparison.png', dpi=160)
    plt.close(fig)
    fig, axes=plt.subplots(1,2,figsize=(12,4.8))
    for ax, metric, title in zip(axes, ('ap50','ap50_95'), ('AP50', 'AP50–95')):
        x=np.arange(len(VARIANTS))
        for cls, shift, color in [('nofall',-.18,'#315c89'),('fall',.18,'#dd8446')]:
            values=[next(a[metric] for a in aps if a['variant']==n and a['class']==cls) for n in VARIANTS]
            ax.bar(x+shift, values, width=.34, color=color, label=cls)
        ax.set(xticks=x,xticklabels=list(labels.values()),ylim=(0,1.05), title=title)
        ax.tick_params(axis='x', rotation=20, labelsize=8)
        ax.legend()
    fig.suptitle('Chất lượng phát hiện: AP không phải accuracy hoặc tỷ lệ sự kiện ngã')
    fig.tight_layout(); fig.savefig(destination/'ap_comparison.png',dpi=160); plt.close(fig)
    # Concrete error differences at the selected threshold (or .65 if no candidate).
    threshold=candidate['confidence'] if candidate else .65
    reference=groups['val_multi']; chosen=direct['predict_single'][threshold]
    changes=[]
    for a,b in zip(reference,chosen,strict=True):
        if a['processed_image'] != b['processed_image']:
            raise ValueError('Paired comparison order differs')
        fa,fb=frame_result(a,threshold),frame_result(b,threshold)
        if (fa['tp'],fa['fp'],fa['fn']) != (fb['tp'],fb['fp'],fb['fn']):
            changes.append({'processed_image':a['processed_image'],'activity':a['activity'],'frame_id':a['frame_id'],
                'gt_class':a['gt_class'],'old_reason':fa['reason'],'new_reason':fb['reason'],
                'old_fall_fp':fa['fp'][1],'new_fall_fp':fb['fp'][1], 'old_fall_fn':fa['fn'][1],'new_fall_fn':fb['fn'][1]})
    write_csv(destination/'changed_frames.csv',changes)
    # Cover all activities with changed errors, then remaining largest fall-error changes.
    selected=[]
    for activity in sorted({r['activity'] for r in changes}):
        selected.append(next(r for r in changes if r['activity']==activity))
    for item in changes:
        if len(selected)>=12: break
        if item not in selected: selected.append(item)
    font_path=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/arial.ttf'
    font=ImageFont.truetype(str(font_path),17)
    lookup={r['processed_image']:i for i,r in enumerate(reference)}
    gallery_index=[]
    for page,offset in enumerate(range(0,len(selected),4),1):
        subset=selected[offset:offset+4]
        sheet=Image.new('RGB',(1440,len(subset)*530),'#f5f6f8');draw=ImageDraw.Draw(sheet)
        for j,item in enumerate(subset):
            idx=lookup[item['processed_image']]
            for col,record in enumerate((reference[idx],chosen[idx])):
                with Image.open(dataset/record['processed_image']) as im: frame=im.convert('RGB')
                d=ImageDraw.Draw(frame); d.rectangle(record['gt_bbox'],outline='#00ed55',width=3)
                for p in record['predictions']:
                    if p['confidence']>threshold:
                        d.rectangle(p['bbox'],outline='#ff4444' if p['class']==1 else '#35b2ff',width=3)
                        d.text((p['bbox'][0],max(0,p['bbox'][1]-20)),f"{('nofall','fall')[p['class']]} {p['confidence']:.4f}",font=font,fill='white',stroke_width=2,stroke_fill='black')
                x,y=col*720,j*530;sheet.paste(frame,(x,y))
                draw.text((x+8,y+484),f"{'VAL MULTI' if col==0 else 'PREDICT SINGLE'} | {item['activity']} | {item['frame_id']} | conf>{threshold}",font=font,fill='#10253b')
                draw.text((x+8,y+507),f"GT={('nofall','fall')[record['gt_class']]} | {frame_result(record,threshold)['reason']}",font=font,fill='#10253b')
            gallery_index.append({**item,'page':f'changed_frames_{page:02}.jpg'})
        sheet.save(destination/f'changed_frames_{page:02}.jpg',quality=91)
    save_json(destination/'gallery_index.json',gallery_index)
    save_json(destination/'report_verification.json', {'status':'complete', 'variants':len(groups),
        'operating_points':len(summaries),'direct_predict_points':sum(s['threshold_source']=='direct_predict' for s in summaries),
        'changed_frames_at_candidate_threshold':len(changes),'candidate_confidence':threshold if candidate else None,
        'guard':guard})
    print(json.dumps({'candidate':candidate,'ap':aps,'changed_frames':len(changes)},indent=2),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--runtime',type=Path,required=True)
    build(parser.parse_args())


if __name__=='__main__': main()
