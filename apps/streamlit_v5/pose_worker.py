"""Run under the project's Python with -I, isolated from Streamlit packages."""
import argparse
from pathlib import Path
import sys
import os
import json
import time
import zipfile
import shutil
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ['PROCESSOR_ARCHITECTURE'] = 'AMD64'
from data_policy import sha256, write_json, development_lineage
from pose_core import VideoClock, summarize_landmarks, needs_reset


def extract(source, output_dir, seconds=60, sequence=None, update=None):
    import cv2
    import numpy as np
    import mediapipe as mp
    import google.protobuf
    config_path = ROOT / 'pose_config.json'
    config = json.loads(config_path.read_text(encoding='utf-8'))
    model_path = ROOT / config['model_file']
    if mp.__version__ != config['mediapipe_version'] or sha256(model_path) != config['model_sha256']:
        raise ValueError('Pose model/version differs from frozen pilot configuration')
    if not 1 <= seconds <= 600:
        raise ValueError('Duration must be 1..600 seconds')
    source = Path(source).resolve()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if (output_dir / 'pose_manifest.json').exists():
        raise ValueError('Use a fresh output directory; do not overwrite an audited run')
    source_hash = sha256(source)
    lineage = development_lineage(source_hash)
    preview_mapping = None
    if lineage['is_resampled_preview']:
        sample_dir = Path(os.environ.get('V5_SAMPLE_DIR', str(ROOT / 'samples')))
        preview_mapping = json.loads((sample_dir/f"{lineage['event_group']}-preview_mapping.json").read_text(encoding='utf-8'))
    manifest = {'schema':'pose_run_v1', 'status':'started', 'created_utc':datetime.now(timezone.utc).isoformat(),
                'data_role':'development_only', 'used_for_development':True,
                'source_sha256':source_hash, 'source_name':source.name,
                'subject_id':None, 'session_id':None, 'event_group':sequence or 'upload_'+source_hash,
                'identity_verified':False, 'training_performed':False, 'fresh_test_eligible':False,
                'config':config, 'config_sha256':sha256(config_path), 'worker_sha256':sha256(__file__),
                'core_sha256':sha256(ROOT/'pose_core.py'), 'mediapipe':mp.__version__,
                'protobuf':google.protobuf.__version__, 'opencv':cv2.__version__,
                'input_kind':'original_rgb_zip' if sequence else 'video', 'limit_seconds':seconds,
                'track_id':None, 'num_poses':1, 'pose_dependency_on_yolo':False, **lineage}
    write_json(output_dir/'pose_manifest.json', manifest)
    snapshot = output_dir/'implementation'
    snapshot.mkdir(exist_ok=True)
    for name in ('pose_worker.py','pose_core.py','data_policy.py','pose_config.json'):
        shutil.copyfile(ROOT/name,snapshot/name)
    cap, archive, landmarker = None, None, None
    rows = []
    try:
        if sequence:
            if sequence not in {'fall-01','adl-01'}:
                raise ValueError('Only previously inspected development pilot sequences are allowed')
            if lineage['event_group'] != sequence or lineage['is_resampled_preview']:
                raise ValueError('Original ZIP does not match the audited pilot sequence')
            reference = Path(os.environ.get('V5_SAMPLE_DIR', str(ROOT / 'samples')))/f'{sequence}-source_frames.json'
            entries = json.loads(reference.read_text(encoding='utf-8'))
            archive = zipfile.ZipFile(source)
            def frames():
                for i,e in enumerate(entries):
                    frame = cv2.imdecode(np.frombuffer(archive.read(e['png_name']),np.uint8),cv2.IMREAD_COLOR)
                    if frame is None:
                        raise ValueError('Cannot decode source PNG')
                    yield i, frame, e['source_time_ms'], 'original_rgb_sync', e['frame_number']
            manifest['timestamp_reference_sha256'] = sha256(reference)
            manifest['nominal_fps'] = None
        else:
            cap = cv2.VideoCapture(str(source))
            if not cap.isOpened():
                raise ValueError('Không mở được video')
            fps = cap.get(cv2.CAP_PROP_FPS)
            clock = VideoClock(fps)
            manifest['nominal_fps'] = fps
            def frames():
                i = 0
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    timestamp, provenance = clock.next(cap.get(cv2.CAP_PROP_POS_MSEC))
                    yield i, frame, timestamp, provenance, None
                    i += 1
        def create():
            return mp.tasks.vision.PoseLandmarker.create_from_options(mp.tasks.vision.PoseLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
                running_mode=mp.tasks.vision.RunningMode.VIDEO, num_poses=config['num_poses'],
                min_pose_detection_confidence=config['min_pose_detection_confidence'],
                min_pose_presence_confidence=config['min_pose_presence_confidence'],
                min_tracking_confidence=config['min_tracking_confidence'], output_segmentation_masks=False))
        landmarker = create()
        previous_ms, previous_size, segment = None, None, 0
        with (output_dir/'pose_frames.jsonl').open('w',encoding='utf-8') as stream:
            for i,frame,ms,provenance,source_frame in frames():
                if ms >= seconds*1000:
                    break
                timestamp_ms = round(ms)
                if previous_ms is not None and timestamp_ms <= previous_ms:
                    raise ValueError('Non-monotonic timestamp; refusing to join ambiguous history')
                h,w = frame.shape[:2]
                reset = needs_reset(previous_ms,timestamp_ms,previous_size,(w,h),config['gap_reset_ms'])
                if reset:
                    landmarker.close()
                    landmarker = create()
                    segment += 1
                started = time.perf_counter()
                result = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                    data=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)), timestamp_ms)
                elapsed = (time.perf_counter()-started)*1000
                info = summarize_landmarks(result.pose_landmarks[0] if result.pose_landmarks else [],w,h,config)
                row = dict(frame=i, timestamp_ms=timestamp_ms, source_time_ms=ms, timestamp_source=provenance,
                           source_frame_number=source_frame, width=w,height=h, segment=segment,
                           gap_reset=reset, track_id=None, pose_ms=elapsed, **info)
                if preview_mapping is not None:
                    mapping = preview_mapping[i]
                    row.update(original_frame_number=mapping['source_frame_number'],original_time_ms=mapping['source_time_ms'])
                stream.write(json.dumps(row,allow_nan=False)+'\n')
                rows.append({k:v for k,v in row.items() if k != 'landmarks'})
                if update and i%10 == 0:
                    update(i+1)
                previous_ms, previous_size = timestamp_ms, (w,h)
        if not rows:
            raise ValueError('Không có khung hình nào giải mã được')
        times = np.array([r['pose_ms'] for r in rows])
        manifest.update(status='complete', frames=len(rows), frames_with_pose=sum(r['pose_present'] for r in rows),
                        frames_key_joints_visible=sum(r['quality']=='key_joints_visible' for r in rows),
                        missing_frames=sum(r['quality']=='missing' for r in rows),
                        partial_frames=sum(r['quality']=='partial' for r in rows),
                        fallback_frames=sum(r['timestamp_source']=='nominal_fps_fallback' for r in rows),
                        pose_ms_median=float(np.median(times)),pose_ms_p95=float(np.percentile(times,95)),
                        output_sha256=sha256(output_dir/'pose_frames.jsonl'),
                        accuracy_measured=False, note='Coverage is not accuracy; no keypoint ground truth. Pretraining overlap is unverified.')
        write_json(output_dir/'pose_manifest.json',manifest)
        return manifest
    except Exception as exc:
        manifest.update(status='failed',error=str(exc))
        write_json(output_dir/'pose_manifest.json',manifest)
        raise
    finally:
        if landmarker is not None: landmarker.close()
        if cap is not None: cap.release()
        if archive is not None: archive.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--seconds',type=int,default=60)
    parser.add_argument('--sequence',choices=['fall-01','adl-01'])
    args = parser.parse_args()
    print(json.dumps(extract(args.source,args.output,args.seconds,args.sequence,
          lambda n: print(json.dumps({'frames_processed':n}),flush=True)),ensure_ascii=True),flush=True)
