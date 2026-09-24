"""Isolated pose process; no import of MediaPipe into Streamlit."""
from pathlib import Path
import subprocess
import sys
import time
import json
from data_policy import sha256
import gzip

ROOT = Path(__file__).resolve().parent


def run_pose(source, folder, seconds, progress=None):
    folder = Path(folder)
    output = folder / 'pose'
    log_path = folder / 'pose_worker.log'
    started = time.monotonic()
    with log_path.open('w',encoding='utf-8') as log:
        process = subprocess.Popen([sys.executable,'-I',str(ROOT/'pose_worker.py'),
            '--source',str(source),'--output',str(output),'--seconds',str(int(seconds))],
            stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            last_update = 0.
            while process.poll() is None:
                now = time.monotonic()
                if now-started > 1800:
                    raise TimeoutError('Trích xuất khung xương vượt quá 30 phút')
                if progress and now-last_update >= 1:
                    count = 0
                    for line in log_path.read_text(encoding='utf-8',errors='replace').splitlines():
                        if line.startswith('{"frames_processed":'):
                            count = json.loads(line)['frames_processed']
                    progress(count)
                    last_update = now
                time.sleep(.2)
            if process.returncode:
                raise RuntimeError('Tiến trình khung xương thất bại. Chi tiết: '+str(log_path))
        finally:
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
    manifest_path = output/'pose_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    records_path = output/'pose_frames.jsonl'
    if manifest['status'] != 'complete' or manifest['source_sha256'] != sha256(source) or manifest['output_sha256'] != sha256(records_path):
        raise ValueError('Pose output does not match this video/run')
    records = [json.loads(line) for line in records_path.read_text(encoding='utf-8').splitlines()]
    if len(records) != manifest['frames']:
        raise ValueError('Incomplete pose records')
    return records, str(manifest_path), str(records_path)


def run_pose_v2(source, folder, seconds, progress=None):
    """Run the exact 15 Hz V2 pose path used to build temporal training data."""
    folder = Path(folder); output = folder / 'pose_v2'; log_path = folder / 'pose_v2_worker.log'
    started = time.monotonic()
    with log_path.open('w', encoding='utf-8') as log:
        process = subprocess.Popen([sys.executable, '-I', str(ROOT/'pose_inference_worker_v2.py'),
            '--source', str(source), '--output', str(output), '--seconds', str(int(seconds))],
            stdout=log, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            last_update = 0.
            while process.poll() is None:
                now = time.monotonic()
                if now-started > 1800:
                    raise TimeoutError('Trích xuất khung xương vượt quá 30 phút')
                if progress and now-last_update >= 1:
                    count = 0
                    for line in log_path.read_text(encoding='utf-8', errors='replace').splitlines():
                        if line.startswith('{"frames_processed":'):
                            count = json.loads(line)['frames_processed']
                    progress(count); last_update = now
                time.sleep(.2)
            if process.returncode:
                raise RuntimeError('Tiến trình khung xương V2 thất bại. Chi tiết: '+str(log_path))
        finally:
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=10)
    manifest_path = output/'pose_manifest.json'; manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    records_path = output/'pose_frames.jsonl.gz'
    if manifest['status'] != 'complete' or manifest['source_sha256'] != sha256(source) or manifest['output_sha256'] != sha256(records_path):
        raise ValueError('Pose V2 output does not match this video/run')
    with gzip.open(records_path, 'rt', encoding='utf-8') as stream:
        records = [json.loads(line) for line in stream]
    if len(records) != manifest['pose_frames']:
        raise ValueError('Incomplete pose V2 records')
    return records, str(manifest_path), str(records_path)


def run_pose_v5_multi(source, folder, seconds, progress=None):
    """Extract anonymous person tracks while retaining the frozen V2 pose features."""
    folder = Path(folder)
    output = folder / 'pose_v5_multi'
    log_path = folder / 'pose_v5_multi_worker.log'
    started = time.monotonic()
    with log_path.open('w', encoding='utf-8') as log:
        process = subprocess.Popen([sys.executable, '-I', str(ROOT / 'multi_pose_worker_v5.py'),
            '--source', str(source), '--output', str(output), '--seconds', str(int(seconds))],
            stdout=log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            last_update = 0.
            while process.poll() is None:
                now = time.monotonic()
                if now - started > 1800:
                    raise TimeoutError('Trích xuất khung xương nhiều người vượt quá 30 phút')
                if progress and now - last_update >= 1:
                    count = 0
                    for line in log_path.read_text(encoding='utf-8', errors='replace').splitlines():
                        if line.startswith('{"frames_processed":'):
                            count = json.loads(line)['frames_processed']
                    progress(count)
                    last_update = now
                time.sleep(.2)
            if process.returncode:
                raise RuntimeError('Tiến trình khung xương nhiều người thất bại. Chi tiết: ' + str(log_path))
        finally:
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=10)
    manifest_path = output / 'pose_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    records_path = output / 'pose_tracks.jsonl.gz'
    if (manifest['status'] != 'complete' or manifest['source_sha256'] != sha256(source)
            or manifest['output_sha256'] != sha256(records_path)):
        raise ValueError('Pose nhiều người không khớp với video/lượt chạy')
    observation_name = manifest.get('person_observations_file')
    if observation_name:
        observation_path = output / observation_name
        if (not observation_path.is_file() or
                sha256(observation_path) != manifest['person_observations_sha256']):
            raise ValueError('Bảng quan sát ô người không khớp với lượt chạy')
    with gzip.open(records_path, 'rt', encoding='utf-8') as stream:
        records = [json.loads(line) for line in stream]
    if len(records) != manifest['tracked_observations']:
        raise ValueError('Thiếu bản ghi theo dõi người')
    return records, str(manifest_path), str(records_path)
