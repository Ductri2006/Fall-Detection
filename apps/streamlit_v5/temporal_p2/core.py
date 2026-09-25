"""Causal, mask-aware sequence preparation. No learned transforms or fall model."""
import bisect
import hashlib
import json
import math
from pathlib import Path

KEY = (11, 12, 23, 24, 25, 26, 27, 28)
PHASES = {'background', 'pre_fall', 'falling', 'post_fall', 'uncertain'}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1048576), b''):
            h.update(b)
    return h.hexdigest()


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def load_run(folder):
    folder = Path(folder)
    manifest = json.loads((folder / 'pose_manifest.json').read_text(encoding='utf-8'))
    path = folder / 'pose_frames.jsonl'
    if manifest['status'] != 'complete' or digest(path) != manifest['output_sha256']:
        raise ValueError('Incomplete or modified pose run')
    rows = [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines()]
    if len(rows) != manifest['frames'] or not rows:
        raise ValueError('Pose frame count mismatch')
    if manifest.get('is_resampled_preview'):
        raise ValueError('Use original timestamps, not CFR preview copies')
    return manifest, rows


def checked_rows(rows, config):
    """Revalidate observations; flag rapid motion for review, never erase it."""
    output, previous, segment = [], None, 0
    for row in rows:
        t = row['source_time_ms']
        if not isinstance(t, (int, float)) or not math.isfinite(t) or t < 0:
            raise ValueError('Invalid source timestamp')
        if previous is not None and t <= previous['source_time_ms']:
            raise ValueError('Non-monotonic source timestamps')
        w, h = row['width'], row['height']
        if not all(isinstance(v,(int,float)) and math.isfinite(v) and v > 0 for v in (w,h)):
            raise ValueError('Invalid image dimensions')
        points = row['landmarks']
        if len(points) not in (0, 33):
            raise ValueError('Expected zero or 33 landmarks')
        masks = []
        xy = []
        for p in points:
            finite = all(isinstance(p.get(k), (float, int)) and math.isfinite(p[k]) for k in ('x','y','visibility','presence'))
            valid = finite and p.get('valid') is True and 0 <= p['x'] <= 1 and 0 <= p['y'] <= 1 and config['landmark_visibility'] <= p['visibility'] <= 1 and config['landmark_presence'] <= p['presence'] <= 1
            masks.append(bool(valid))
            xy.append([p['x'] * w, p['y'] * h] if valid else [None, None])
        if not points:
            masks, xy = [False] * 33, [[None, None] for _ in range(33)]
        flags = []
        reset = previous is not None and (
            t - previous['source_time_ms'] > config['gap_reset_ms'] or
            (w,h) != (previous['width'], previous['height']) or
            row.get('segment') != previous.get('original_segment') or
            row.get('track_id') != previous.get('track_id'))
        if reset:
            segment += 1
            flags.append('history_reset')
        hip = scale = angle = None
        norm = [[None, None] for _ in range(33)]
        if all(masks[i] for i in (11,12,23,24)):
            hip = [(xy[23][d]+xy[24][d])/2 for d in (0,1)]
            shoulder = [(xy[11][d]+xy[12][d])/2 for d in (0,1)]
            scale = math.dist(hip, shoulder)
            if scale < config['min_torso_pixels']:
                flags.append('degenerate_torso')
                scale = None
            else:
                norm = [[(p[d]-hip[d])/scale for d in (0,1)] if masks[i] else [None,None] for i,p in enumerate(xy)]
                angle = math.degrees(math.atan2(abs(hip[0]-shoulder[0]), abs(hip[1]-shoulder[1])))
        if not any(masks): flags.append('missing_pose')
        elif not all(masks[i] for i in KEY): flags.append('partial_key_joints')
        velocities = [[None, None] for _ in range(33)]
        hip_velocity = None
        if previous is not None and not reset:
            dt = (t - previous['source_time_ms']) / 1000
            diagonal = math.hypot(w,h)
            # Original image displacement preserves body translation lost by centering.
            for i in range(33):
                if masks[i] and previous['mask'][i]:
                    velocities[i] = [(xy[i][d]-previous['xy_pixels'][i][d])/diagonal/dt for d in (0,1)]
            if any(v[0] is not None and math.hypot(*v) > config['review_joint_speed_diagonals_per_second'] for v in velocities):
                flags.append('rapid_joint_motion_review')
            if hip is not None and previous['hip_pixels'] is not None:
                hip_velocity = [(hip[d]-previous['hip_pixels'][d])/diagonal/dt for d in (0,1)]
            if scale and previous['torso_scale_pixels']:
                ratio = max(scale / previous['torso_scale_pixels'], previous['torso_scale_pixels'] / scale)
                if ratio > config['review_torso_scale_ratio']: flags.append('scale_jump_review')
        record = dict(source_frame=row['frame'], source_frame_number=row.get('source_frame_number'),
            source_time_ms=t, width=w, height=h, segment=segment, original_segment=row.get('segment'),
            track_id=row.get('track_id'), mask=masks, xy_pixels=xy, normalized_xy=norm,
            velocity_image_diagonals_per_second=velocities, hip_pixels=hip,
            hip_velocity_image_diagonals_per_second=hip_velocity, torso_scale_pixels=scale,
            torso_angle_deg=angle, key_coverage=sum(masks[i] for i in KEY)/8,
            flags=flags, timestamp_source=row.get('timestamp_source'),
            identity_status='untracked_single_pose' if row.get('track_id') is None else 'provided_track_unverified')
        output.append(record)
        previous = record
    return output


def validate_annotations(annotation, source_hash, first_ms, last_ms):
    if annotation['source_sha256'] != source_hash:
        raise ValueError('Annotations belong to a different source')
    previous_end = -1
    for interval in annotation['intervals']:
        a,b = interval['start_ms'], interval['end_ms']
        if not all(isinstance(t,(int,float)) and math.isfinite(t) for t in (a,b)) or not first_ms <= a < b <= last_ms + .001:
            raise ValueError('Invalid annotation interval')
        if a < previous_end: raise ValueError('Overlapping annotation intervals')
        previous_end = b
        if interval['phase'] not in PHASES: raise ValueError('Invalid phase')
        if interval.get('reviewed') and (not interval.get('evidence') or not annotation.get('reviewer')):
            raise ValueError('Reviewed labels require evidence and reviewer')
    for event in annotation.get('events', []):
        a,b = event['onset_lower_ms'], event['onset_upper_ms']
        if not first_ms <= a <= b <= last_ms: raise ValueError('Invalid event onset bounds')
        if event.get('reviewed') and (not event.get('evidence') or not annotation.get('reviewer')):
            raise ValueError('Reviewed events require evidence')


def label_window(start, end, annotation):
    """Recent fall onset within [start,end], not lying=fall; uncertainty is explicit.

    Require full reviewed interval coverage. A fall onset uncertainty interval must
    lie wholly inside the context; crossing its boundary returns unknown.
    """
    cursor, phases = start, []
    for interval in annotation['intervals']:
        a,b = interval['start_ms'], interval['end_ms']
        if b <= cursor or a > end: continue
        if a > cursor + .001 or not interval.get('reviewed') or interval['phase'] == 'uncertain':
            return None, 'unreviewed_or_uncertain_interval'
        phases.append(interval['phase'])
        cursor = max(cursor,b)
        if cursor >= end: break
    if cursor < end: return None, 'annotation_gap'
    for event in annotation.get('events', []):
        a,b = event['onset_lower_ms'], event['onset_upper_ms']
        if b < start or a > end: continue
        if not event.get('reviewed'): return None, 'unreviewed_event'
        if start <= a and b <= end: return 1, 'reviewed_recent_fall_onset'
        return None, 'onset_straddles_window_boundary'
    if any(p in {'falling', 'post_fall'} for p in phases):
        return None, 'post_fall_without_onset_context'
    return 0, 'reviewed_background_context'


def build_windows(rows, annotation, config, source_id):
    times = [r['source_time_ms'] for r in rows]
    step = 1000 / config['sample_hz']
    sample_count = round(config['window_ms'] / step)
    if not sample_count or abs(sample_count * step-config['window_ms']) > .001:
        raise ValueError('Window must contain an integer number of sample steps')
    windows = []
    end = times[0] + config['window_ms']
    while end <= times[-1] + .001:
        start = end - config['window_ms']
        # Exactly 30 observations at 15 Hz over a 2-second context: (start,end].
        targets = [start + (i+1)*step for i in range(sample_count)]
        samples = []
        segments = set()
        bad_run = longest = 0
        for t in targets:
            i = bisect.bisect_right(times,t+1e-7)-1
            observed = rows[i] if i >= 0 and t-times[i] <= config['max_sample_age_ms'] else None
            if observed:
                segments.add(observed['segment'])
                samples.append({'target_ms':t, 'observation_ms':times[i], 'source_frame':observed['source_frame'],
                    'age_ms':max(0,t-times[i]), 'mask':observed['mask'], 'normalized_xy':observed['normalized_xy'],
                    'xy_pixels':observed['xy_pixels'], 'velocity':observed['velocity_image_diagonals_per_second'],
                    'hip_pixels':observed['hip_pixels'], 'hip_velocity':observed['hip_velocity_image_diagonals_per_second'],
                    'torso_scale_pixels':observed['torso_scale_pixels'], 'torso_angle_deg':observed['torso_angle_deg'],
                    'key_coverage':observed['key_coverage'], 'flags':observed['flags']})
            else:
                samples.append({'target_ms':t,'observation_ms':None,'source_frame':None,'age_ms':None,
                    'mask':[False]*33,'normalized_xy':[[None,None] for _ in range(33)],
                    'xy_pixels':[[None,None] for _ in range(33)],'velocity':[[None,None] for _ in range(33)],
                    'hip_pixels':None,'hip_velocity':None,'torso_scale_pixels':None,'torso_angle_deg':None,
                    'key_coverage':0.,'flags':['stale_or_absent_observation']})
            bad_run = bad_run+step if samples[-1]['key_coverage'] == 0 else 0
            longest = max(longest,bad_run)
        quality = sum(s['key_coverage'] for s in samples)/sample_count
        reasons = []
        # Check the entire context, including hidden transitions between grid points.
        context = rows[bisect.bisect_left(times,start):bisect.bisect_right(times,end)]
        segments.update(r['segment'] for r in context)
        if len(segments) > 1: reasons.append('crosses_history_reset')
        if quality < config['min_key_coverage_for_candidate']: reasons.append('low_key_coverage')
        if longest > config['max_missing_run_ms_for_candidate']: reasons.append('long_missing_run')
        if any(s['torso_scale_pixels'] is None for s in samples): reasons.append('incomplete_body_normalization')
        if any(r['timestamp_source'] == 'nominal_fps_fallback' for r in context): reasons.append('unverified_timing')
        y, label_reason = label_window(start,end,annotation)
        if y is None: reasons.append(label_reason)
        window_id = hashlib.sha256(f'{source_id}:{start:.6f}:{end:.6f}'.encode()).hexdigest()[:20]
        windows.append(dict(window_id=window_id,source_id=source_id,start_ms=start,end_ms=end,
            label=y,label_reason=label_reason,key_coverage=quality,max_missing_run_ms=longest,
            candidate_for_review=not reasons,reasons=reasons,samples=samples,
            split='development',training_eligible=False))
        end += config['stride_ms']
    return windows
