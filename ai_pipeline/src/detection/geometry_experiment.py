"""Follow-up 5.6 experiment: one explicit geometry change after transfer regression."""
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
    from .aligned_predictor import aligned_letterbox
    from .frame_detector import FrameDetector, InferenceConfig
    from .baseline_analyze import digest, save_json, install_guard, verify_pairs
    from .analysis_metrics import select_validation, summarize, flatten_summary
    from .tuning_metrics import original_label, xyxy_iou, PRIMARY_THRESHOLDS
except ImportError:
    from aligned_predictor import aligned_letterbox
    from frame_detector import FrameDetector, InferenceConfig
    from baseline_analyze import digest, save_json, install_guard, verify_pairs
    from analysis_metrics import select_validation, summarize, flatten_summary
    from tuning_metrics import original_label, xyxy_iou, PRIMARY_THRESHOLDS


def run(args,status):
    root=args.parent.resolve();out=args.output.resolve()
    prior=json.loads((root/'status.json').read_text(encoding='utf-8'))
    if prior['status']!='complete': raise ValueError('Parent experiment not complete')
    repo=Path(prior['baseline_run']).parents[2];dataset=Path(prior['dataset_root'])
    sys.path.insert(0,str(repo))
    guard=install_guard(repo,dataset)
    for p,h in prior['protected_after'].items():
        if digest(p)!=h: raise ValueError('Protected input changed')
    with (dataset/'prepared_manifest.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=select_validation(csv.DictReader(f))
    status['verification_before']=verify_pairs(dataset,rows,decode=True)
    initial=json.loads((root/'inference_candidate.json').read_text(encoding='utf-8'))
    base={**initial['inference'],'preprocessing':'validation_aligned'}
    config=InferenceConfig(**base)
    detector=FrameDetector(Path(prior['baseline_run'])/'train/weights/best.pt',config,runtime_dir=args.runtime,device='0')
    import cv2
    import numpy as np
    import torch
    from ultralytics.models.yolo.detect import DetectionValidator
    from ai_pipeline.src.detection.baseline_train import verify_loader
    validator=DetectionValidator(save_dir=out/'loader_check',
        args={'imgsz':640,'rect':True,'workers':0,'task':'detect','batch':16,'plots':False})
    validator.stride=32;validator.data={'names':{0:'nofall',1:'fall'},'nc':2,'channels':3}
    loader=validator.get_dataloader(str(Path(prior['baseline_run'])/'dataset/val.txt'),16)
    status['loader_verification']=verify_loader(loader.dataset,dataset,rows,'val')
    lookup={str((dataset/r['processed_image']).resolve()).casefold():r for r in rows}
    records={str(t):[] for t in (.001,*PRIMARY_THRESHOLDS)}
    exact_pixels=0;timings=[]
    for i in range(len(loader.dataset)):
        item=loader.dataset[i]
        row=lookup[str(Path(item['im_file']).resolve()).casefold()]
        frame=cv2.imread(str(dataset/row['processed_image']))
        padded,geometry=aligned_letterbox(frame)
        transformed=np.ascontiguousarray(padded[:,:,::-1].transpose(2,0,1))
        if not np.array_equal(transformed,item['img'].numpy()):
            raise ValueError('Aligned transform pixels differ from real validation loader')
        exact_pixels+=1
        values=[float(v) for v in (dataset/row['processed_label']).read_text(encoding='utf-8-sig').split()]
        gt=original_label(values)
        for threshold in (.001,*PRIMARY_THRESHOLDS):
            detector.predictor.args.conf=threshold
            start=time.perf_counter();result=detector.predict(frame);elapsed=(time.perf_counter()-start)*1000
            if threshold==.65 and i>=20:
                timings.append({'frame_index':i,'call_ms':elapsed,**result['speed_ms']})
            record={key:row[key] for key in ('subject_id','activity','frame_id','processed_image','processed_label')}
            record.update(validation_index=i,gt_class=int(values[0]),gt_bbox=gt,
                network_shape=[geometry.target_height,geometry.target_width],predictions=[
                    {'bbox':list(d.bbox_xyxy),'confidence':d.confidence,'class':d.class_id,'iou':xyxy_iou(gt,d.bbox_xyxy)}
                    for d in result['detections']])
            records[str(threshold)].append(record)
        if i%250==0: print(f'ALIGNED_GEOMETRY {i+1}/2125, pixels exact',flush=True)
    metrics=[]
    for t,group in records.items():
        with (out/f'predictions_conf_{t}.jsonl').open('w',encoding='utf-8') as f:
            for r in group: f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n')
        metrics.append({'variant':'predict_validation_aligned',**summarize(group,float(t))})
    eligible=[m for m in metrics if m['confidence'] in PRIMARY_THRESHOLDS and m['fall']['tp']>=703]
    candidate=max(eligible,key=lambda s:(s['macro_f1'],s['fall']['recall'],s['fall']['precision'],-s['confidence'])) if eligible else None
    initial_metrics=json.loads((root/'analysis/selection.json').read_text(encoding='utf-8'))['candidate']
    promoted=candidate is not None and candidate['macro_f1']>=initial_metrics['macro_f1']+.003
    save_json(out/'metrics.json',metrics)
    save_json(out/'decision.json',{'candidate':candidate,'promoted':promoted,'default_predict_reference':initial_metrics,
        'rule':'Require fall TP>=703 and macro F1 improvement >=0.003 over default predict candidate. Select among the same three thresholds.'})
    if promoted:
        initial['inference']={**base,'confidence':candidate['confidence']}
        initial['provenance'].update(variant='predict_validation_aligned',followup_plan_sha256=status['plan_sha256'],
            coordinate_mapping='Exact independent x/y resize factors; clipping to original frame',
            input='Original BGR uint8 frame; ceil linear resize + validation stride padding, once')
        save_json(out/'inference_frozen.json',initial)
    save_json(out/'timing.json',{'warmup_frames_excluded':20,'frames':timings,
        'summary_ms':{key:{'median':float(np.median([t[key] for t in timings])),
                           'p95':float(np.percentile([t[key] for t in timings],95))} for key in timings[0] if key!='frame_index'},
        'note':'Offline frame calls at confidence .65; excludes image decoding, RTSP and events. Other threshold passes interleaved.'})
    status['verification_after']=verify_pairs(dataset,rows)
    for p,h in prior['protected_after'].items():
        if digest(p)!=h: raise ValueError('Frozen input changed')
    status.update(status='complete',pixel_exact_frames=exact_pixels,guard=guard,test_images_used=0,
        train_images_used=0,checkpoint_sha256=prior['checkpoint_sha256'],promoted=promoted,
        prediction_hashes={t:digest(out/f'predictions_conf_{t}.jsonl') for t in records},
        finished_at_utc=datetime.now(timezone.utc).isoformat())
    print(json.dumps({'status':'complete','promoted':promoted,'candidate':candidate}),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('parent','output','runtime'):p.add_argument('--'+name,required=True,type=Path)
    args=p.parse_args()
    prior=json.loads((args.parent/'status.json').read_text(encoding='utf-8'))
    repo=Path(prior['baseline_run']).parents[2]
    if args.output.exists() or args.runtime.exists():p.error('Fresh output/runtime required')
    if any(path.resolve().is_relative_to(repo) for path in (args.output,args.runtime)):p.error('Outputs must be outside repository')
    args.output.mkdir(parents=True)
    plan={'created_at_utc':datetime.now(timezone.utc).isoformat(),'stage':'5.6 geometry follow-up',
        'reason':'Default predict transferred worse than validator; isolate deterministic image geometry before further training.',
        'change':'Only replace batch-one default preprocessing with validation-aligned resize/padding and exact inverse coordinates.',
        'fixed':'Same checkpoint, seed42, FP16, class-aware single-label NMS .7, thresholds .50/.65/.70, validation Subject8.',
        'promotion':'Fall TP>=703 and macro F1 >= initial selected default predict +0.003. No test access.'}
    save_json(args.output/'experiment_plan.json',plan)
    status={'status':'running','plan_sha256':digest(args.output/'experiment_plan.json'),'started_at_utc':plan['created_at_utc']}
    start=time.perf_counter()
    try:run(args,status)
    except Exception:
        status.update(status='failed',traceback=traceback.format_exc());raise
    finally:
        status['elapsed_seconds']=time.perf_counter()-start;save_json(args.output/'status.json',status)


if __name__=='__main__':main()
