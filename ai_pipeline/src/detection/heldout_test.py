"""One frozen CAUCAFall test evaluation; plan first, capture once, no threshold search."""
from __future__ import annotations
import argparse
from collections import Counter
import csv
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback

try:
    from .heldout_metrics import select_test, RawHeadCapture
except ImportError:
    from heldout_metrics import select_test, RawHeadCapture
from ai_pipeline.src.detection.baseline_analyze import digest,save_json,verify_pairs
from ai_pipeline.src.detection.frame_detector import InferenceConfig,FrameDetector
from ai_pipeline.src.detection.aligned_predictor import invert_boxes
from ai_pipeline.src.detection.tuning_metrics import original_label,xyxy_iou,postprocess_raw


def install_test_guard(repo,dataset,allowed_output):
    repo,dataset,allowed_output=map(lambda p:p.resolve(),(repo,dataset,allowed_output))
    counts={'blocked_project_writes':0,'blocked_nontest_data_reads':0}
    def guard(event,args):
        if event=='open':
            path,mode,flags=args
            if not isinstance(path,(str,bytes,os.PathLike)):return
            target=Path(os.fsdecode(path)).resolve()
            writing=(isinstance(mode,str) and any(c in mode for c in 'wax+')) or (
                isinstance(flags,int) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
            if writing and target.is_relative_to(repo):
                counts['blocked_project_writes']+=1;raise PermissionError('Held-out evaluator cannot change project/dataset')
            if target.is_relative_to(repo/'ai_pipeline/data/raw'):
                counts['blocked_nontest_data_reads']+=1;raise PermissionError('Only processed test images allowed')
            if not writing and target.is_relative_to(dataset):
                parts=target.relative_to(dataset).parts
                if len(parts)>1 and parts[0] in ('images','labels') and parts[1]!='test':
                    counts['blocked_nontest_data_reads']+=1;raise PermissionError('Train/validation image and label access blocked')
        elif event in ('os.remove','os.rename','os.rmdir','os.mkdir'):
            for path in args[:2 if event=='os.rename' else 1]:
                if isinstance(path,(str,bytes,os.PathLike)):
                    target=Path(os.fsdecode(path)).resolve()
                    if target.is_relative_to(repo) and not(event=='os.mkdir' and target.is_dir()):
                        counts['blocked_project_writes']+=1;raise PermissionError('Project mutation blocked')
    sys.addaudithook(guard)
    return counts


def frozen_inputs(repo,final56):
    done=json.loads((final56/'completion_verification.json').read_text(encoding='utf-8'))
    if done['status']!='complete' or done['test_images_used']!=0:raise ValueError('Requires complete validation-only stage 5.6')
    protected=dict(done['new_and_updated_project_files'])
    prior=json.loads((final56.parent/'step5_5_20260905/completion_verification.json').read_text(encoding='utf-8'))
    protected.update(prior['frozen_source_files']);protected.update(prior['new_project_files'])
    for relative,h in done['library_source_hashes'].items():protected[str(repo/'.venv/Lib/site-packages/ultralytics'/relative)]=h
    for path in (final56/'completion_verification.json',final56/'final_analysis.json',final56/'inference_frozen.json'):
        protected[str(path)]=digest(path)
    for path,h in protected.items():
        if digest(path)!=h:raise ValueError(f'Frozen input differs: {path}')
    return done,protected


def make_plan(args):
    repo=args.repo.resolve();out=args.output.resolve();final56=args.stage56.resolve()
    if out.exists() or out.is_relative_to(repo):raise ValueError('Plan needs a fresh output folder outside project')
    done,protected=frozen_inputs(repo,final56)
    config_path=repo/'ai_pipeline/configs/caucafall_inference_frozen.json'
    if digest(config_path)!=done['selected_profile_sha256']:raise ValueError('Profile changed')
    config=InferenceConfig.from_file(config_path)
    if config.confidence!=.65 or config.preprocessing!='validation_aligned' or not config.half:
        raise ValueError('Unexpected frozen protocol')
    out.mkdir(parents=True)
    snapshot=out/'source_snapshot';snapshot.mkdir()
    own_files=['heldout_metrics.py','heldout_test.py','heldout_report.py','test_heldout_evaluation.py']
    for name in own_files:
        path=Path(__file__).parent/name
        if not path.exists() and name.startswith('test_'):path=repo/'ai_pipeline/tests'/name
        shutil.copy2(path,snapshot/name)
    plan={'stage':'5.7','created_at_utc':datetime.now(timezone.utc).isoformat(),
        'purpose':'Final held-out frame-detection component evaluation. No camera/event claims.',
        'repo':str(repo),'dataset':str(args.dataset.resolve()),'baseline':str(args.baseline.resolve()),
        'stage56':str(final56),'profile':str(config_path),'profile_sha256':digest(config_path),
        'checkpoint_sha256':config.checkpoint_sha256,'test_subjects':[9,10],'expected_images':4630,
        'expected_class_counts':{'nofall':3088,'fall':1542},
        'primary':{'confidence':.65,'matching_iou':.5,'matching':'class-aware highest IoU, one GT, IoU >= .50',
                   'metrics':['TP','FP','FN','precision','recall','F1','macro_F1','micro_F1'],
                   'groups':['pooled','subject','activity','subject_and_activity']},
        'secondary':{'ap_capture_confidence':.001,'ap_ious':[round(.5+.05*k,2) for k in range(10)],
                     'geometry':'original frame, unrounded normalized YOLO ground truth',
                     'method':'One original forward per test frame; clone raw head before NMS. Auxiliary class-aware single-label NMS for AP; never change frozen predictor args.',
                     'consistency':'Reconstruct primary .65 from raw head and compare exact boxes/classes/confidences on every frame',
                     'confusion':'3x3, predicted rows/true columns, class-agnostic highest IoU >= .50, confidence > .65; background is not TN'},
        'image_order':'numeric subject, activity, frame_id, processed_image; preserve FP16 confidence ties',
        'data_policy':'All 4630 frozen frames including known within-test duplicates; no deduplication or label edits. Validate hashes before/after.',
        'timing':'predict(frame) call excluding first 20 frames; includes raw-head clone instrumentation; excludes disk decode and auxiliary AP postprocessing; not RTSP/event FPS.',
        'visual_review':'For each test subject cover first frame in each noncorrect reason; then first false-fall frame in each activity up to 16 images. Show successes separately if no errors.',
        'selection_forbidden':['threshold search','new checkpoint selection','training','data relabeling','adaptive preprocessing'],
        'completion':'Integrity, complete capture, consistent reconstruction, finite metrics, verified report. No accuracy target used as pass/fail.',
        'limitations':'Two held-out people; temporally correlated frames, staged falls, same dataset environment. No independent-frame confidence intervals or event alarm rates.',
        'protected_hashes':protected,'evaluation_source_hashes':{name:digest(snapshot/name) for name in own_files}}
    save_json(out/'test_plan.json',plan)
    save_json(out/'plan_receipt.json',{'plan_sha256':digest(out/'test_plan.json'),'test_images_opened':0,'status':'planned'})
    print(json.dumps({'status':'planned','plan_sha256':digest(out/'test_plan.json'),'output':str(out)},indent=2),flush=True)


def capture(args):
    out=args.output.resolve();plan_path=out/'test_plan.json';plan=json.loads(plan_path.read_text(encoding='utf-8'))
    receipt=json.loads((out/'plan_receipt.json').read_text(encoding='utf-8'))
    if digest(plan_path)!=receipt['plan_sha256']:raise ValueError('Plan was edited')
    if (out/'capture_status.json').exists():raise ValueError('This test evaluation already started; do not silently rerun')
    repo=Path(plan['repo']);dataset=Path(plan['dataset']);baseline=Path(plan['baseline'])
    for name,h in plan['evaluation_source_hashes'].items():
        live=Path(__file__).parent/name
        if not live.exists() and name.startswith('test_'):live=repo/'ai_pipeline/tests'/name
        if digest(live)!=h:raise ValueError('Evaluator source differs from pre-test plan')
    status={'stage':'5.7','status':'starting','plan_sha256':receipt['plan_sha256'],'started_at_utc':datetime.now(timezone.utc).isoformat(),
            'captured_frames':0,'test_inference_started':False,'train_images_used':0,'validation_images_used':0,'training_performed':False}
    save_json(out/'capture_status.json',status);start=time.perf_counter()
    try:
        guard=install_test_guard(repo,dataset,out)
        for path,h in plan['protected_hashes'].items():
            if digest(path)!=h:raise ValueError('Frozen input changed since plan')
        with (dataset/'prepared_manifest.csv').open(encoding='utf-8-sig',newline='') as stream:rows=select_test(csv.DictReader(stream))
        status['test_metadata']={'images':len(rows),'subjects':dict(Counter(r['subject_id'] for r in rows)),
            'class_counts':dict(Counter(r['class_ids'] for r in rows)),
            'duplicate_hash_groups':sum(n>1 for n in Counter(r['image_sha256'] for r in rows).values()),
            'duplicate_extra_frames':sum(n-1 for n in Counter(r['image_sha256'] for r in rows).values() if n>1)}
        print('Verifying and decoding all 4630 frozen test pairs...',flush=True)
        status['verification_before']=verify_pairs(dataset,rows,decode=True)
        config=InferenceConfig.from_file(plan['profile'])
        detector=FrameDetector(baseline/'train/weights/best.pt',config,runtime_dir=out/'runtime',device='0')
        capture_head=RawHeadCapture(detector.predictor)
        import cv2
        import numpy as np
        import torch
        torch.cuda.reset_peak_memory_stats()
        primary_path=out/'test_predictions_frozen.jsonl';ap_path=out/'test_predictions_ap.jsonl';timing=[]
        with primary_path.open('x',encoding='utf-8') as pf,ap_path.open('x',encoding='utf-8') as af:
            for index,row in enumerate(rows):
                frame=cv2.imread(str(dataset/row['processed_image']))
                if frame is None or frame.shape!=(480,720,3):raise ValueError('Unexpected test frame')
                values=[float(v) for v in (dataset/row['processed_label']).read_text(encoding='utf-8-sig').split()]
                gt=original_label(values)
                status['test_inference_started']=True
                call_start=time.perf_counter();result=detector.predict(frame);elapsed=(time.perf_counter()-call_start)*1000
                if capture_head.calls!=index+1 or detector.predictor.args.conf!=config.confidence:
                    raise ValueError('Forward count or frozen confidence changed')
                geometry=detector.predictor.geometry
                def native_predictions(threshold):
                    boxes=postprocess_raw(capture_head.raw,multi_label=False,agnostic_nms=False,confidence=threshold)[0]
                    mapped=boxes.float().clone();mapped[:,:4]=invert_boxes(boxes[:,:4],geometry)
                    return mapped.cpu().tolist()
                direct=[[ *d.bbox_xyxy,d.confidence,d.class_id] for d in result['detections']]
                reconstructed=native_predictions(.65)
                if not np.array_equal(np.asarray(direct).reshape(-1,6),np.asarray(reconstructed).reshape(-1,6)):
                    raise ValueError(f'Raw instrumentation altered primary contract: {row["frame_id"]}')
                common={k:row[k] for k in ('subject_id','activity','frame_id','processed_image','processed_label')}
                common.update(test_index=index,gt_class=int(values[0]),gt_bbox=gt,network_shape=[geometry.target_height,geometry.target_width])
                for file,boxes in ((pf,direct),(af,native_predictions(.001))):
                    rec={**common,'predictions':[{'bbox':b[:4],'confidence':b[4],'class':int(b[5]),'iou':xyxy_iou(gt,b[:4])} for b in boxes]}
                    file.write(json.dumps(rec,ensure_ascii=False,allow_nan=False)+'\n')
                if index>=20:timing.append({'test_index':index,'call_ms':elapsed,**result['speed_ms']})
                status['captured_frames']=index+1
                if index%500==0:
                    pf.flush();af.flush();status['status']='capturing';save_json(out/'capture_status.json',status)
                    print(f'FROZEN_TEST {index+1}/4630 | exact reconstruction',flush=True)
        save_json(out/'timing.json',{'samples':timing,'excluded_warmup_frames':20,
            'summary_ms':{k:{'median':float(np.median([t[k] for t in timing])),'p95':float(np.percentile([t[k] for t in timing],95))}
                          for k in ('call_ms','preprocess','inference','postprocess')},'scope':plan['timing']})
        status['verification_after']=verify_pairs(dataset,rows)
        for path,h in plan['protected_hashes'].items():
            if digest(path)!=h:raise ValueError('Protected input changed during test')
        status.update(status='complete',test_images_used=len(rows),exact_primary_reconstructions=len(rows),
            forward_calls=capture_head.calls,protected_hashes_unchanged=True,guard=guard,
            primary_prediction_sha256=digest(primary_path),ap_prediction_sha256=digest(ap_path),
            peak_gpu_allocated_mib=torch.cuda.max_memory_allocated()/2**20,
            finished_at_utc=datetime.now(timezone.utc).isoformat())
    except Exception:
        status.update(status='failed',traceback=traceback.format_exc());raise
    finally:
        status['elapsed_seconds']=time.perf_counter()-start;save_json(out/'capture_status.json',status)
    print(json.dumps(status,indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    plan=sub.add_parser('plan')
    for name in ('repo','dataset','baseline','stage56','output'):plan.add_argument('--'+name,type=Path,required=True)
    run=sub.add_parser('capture');run.add_argument('--output',type=Path,required=True)
    args=p.parse_args();make_plan(args) if args.command=='plan' else capture(args)
