"""Replay the frozen profile in a fresh process against all saved validation boxes."""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path
import sys
import time

try:
    from .frame_detector import InferenceConfig, FrameDetector
    from .baseline_analyze import digest, install_guard, save_json, verify_pairs
    from .analysis_metrics import select_validation
except ImportError:
    from frame_detector import InferenceConfig, FrameDetector
    from baseline_analyze import digest, install_guard, save_json, verify_pairs
    from analysis_metrics import select_validation


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('repo','baseline','dataset','geometry','profile','output','runtime'):
        p.add_argument('--'+name,required=True,type=Path)
    args=p.parse_args();repo=args.repo.resolve();dataset=args.dataset.resolve()
    if args.output.exists() or args.runtime.exists():p.error('Fresh output/runtime required')
    if any(path.resolve().is_relative_to(repo) for path in (args.output,args.runtime)):p.error('Keep verification output outside repo')
    args.output.mkdir(parents=True)
    guard=install_guard(repo,dataset);sys.path.insert(0,str(repo))
    status=json.loads((args.geometry/'status.json').read_text(encoding='utf-8'))
    if status['status']!='complete' or not status['promoted']:raise ValueError('Geometry experiment is not an accepted complete run')
    config=InferenceConfig.from_file(args.profile)
    if json.loads(args.profile.read_text(encoding='utf-8'))!=json.loads((args.geometry/'inference_frozen.json').read_text(encoding='utf-8')):
        raise ValueError('Profile differs from accepted experiment')
    baseline=json.loads((args.baseline/'baseline_report.json').read_text(encoding='utf-8'))
    if config.checkpoint_sha256!=baseline['checkpoints']['best']['sha256']:raise ValueError('Profile checkpoint mismatch')
    with (dataset/'prepared_manifest.csv').open(encoding='utf-8-sig',newline='') as f:rows=select_validation(csv.DictReader(f))
    before=verify_pairs(dataset,rows)
    reference=args.geometry/f'predictions_conf_{config.confidence}.jsonl'
    if digest(reference)!=status['prediction_hashes'][str(config.confidence)]:raise ValueError('Reference changed')
    records=[json.loads(line) for line in reference.read_text(encoding='utf-8').splitlines()]
    if len(records)!=len(rows) or {r['processed_image'] for r in records}!={r['processed_image'] for r in rows}:raise ValueError('Wrong reference dataset')
    detector=FrameDetector(args.baseline/'train/weights/best.pt',config,runtime_dir=args.runtime,device='0')
    import numpy as np
    import cv2
    latencies=[]
    for i,r in enumerate(records):
        image=cv2.imread(str(dataset/r['processed_image']))
        start=time.perf_counter();result=detector.predict(image);latency=(time.perf_counter()-start)*1000
        actual=np.asarray([[*d.bbox_xyxy,d.confidence,d.class_id] for d in result['detections']]).reshape(-1,6)
        expected=np.asarray([[*d['bbox'],d['confidence'],d['class']] for d in r['predictions']]).reshape(-1,6)
        if actual.shape!=expected.shape or not np.array_equal(actual,expected):
            raise ValueError(f'Frozen wrapper differs from evidence: {r["frame_id"]}')
        if i>=20:latencies.append({'call_ms':latency,**result['speed_ms']})
        if i%500==0:print(f'FROZEN_REPLAY {i+1}/2125',flush=True)
    after=verify_pairs(dataset,rows)
    if digest(args.baseline/'train/weights/best.pt')!=config.checkpoint_sha256:raise ValueError('Checkpoint changed')
    report={'status':'complete','replayed_frames':len(records),'exact_predictions':True,
        'config_sha256':digest(args.profile),'reference_sha256':digest(reference),'checkpoint_sha256':config.checkpoint_sha256,
        'verification_before':before,'verification_after':after,'guard':guard,'test_images_used':0,'train_images_used':0,
        'warmup_frames_excluded':20,'timing_samples':len(latencies),
        'latency_ms':{key:{'median':float(np.median([r[key] for r in latencies])),
                          'p95':float(np.percentile([r[key] for r in latencies],95))} for key in latencies[0]},
        'timing_scope':'Offline original-BGR-frame call; excludes disk decode, RTSP, tracking, pose and events.'}
    save_json(args.output/'verification.json',report)
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':main()
