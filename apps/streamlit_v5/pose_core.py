"""Geometry and time handling shared by extraction and display; no model imports."""
import math

CONNECTIONS = [(11,12),(11,13),(13,15),(12,14),(14,16),(11,23),(12,24),
               (23,24),(23,25),(25,27),(24,26),(26,28),(27,29),(29,31),(27,31),
               (28,30),(30,32),(28,32),(15,17),(15,19),(15,21),(16,18),(16,20),(16,22),
               (0,1),(1,2),(2,3),(3,7),(0,4),(4,5),(5,6),(6,8),(9,10)]
KEY_JOINTS = (11,12,23,24,25,26,27,28)


def needs_reset(previous_ms, timestamp_ms, previous_size, size, gap_ms):
    return previous_ms is not None and (timestamp_ms-previous_ms > gap_ms or previous_size != size)


class VideoClock:
    def __init__(self, fps):
        if not math.isfinite(fps) or not 0 < fps <= 240:
            raise ValueError('Video FPS không hợp lệ')
        self.fps, self.previous, self.origin = fps, None, None
        self.fallback = False

    def next(self, raw_ms):
        valid = math.isfinite(raw_ms) and raw_ms >= 0
        if self.origin is None:
            self.origin = raw_ms if valid else 0.
        candidate = raw_ms - self.origin if valid else -1
        if not valid or candidate < 0 or (self.previous is not None and candidate <= self.previous):
            self.fallback = True
        if self.fallback:
            candidate = 0. if self.previous is None else self.previous + 1000. / self.fps
        self.previous = candidate
        return candidate, 'nominal_fps_fallback' if self.fallback else 'container_pos_msec'


def summarize_landmarks(landmarks, width, height, config):
    if not landmarks:
        return {'landmarks': [], 'pose_present': False, 'valid_joints': 0,
                'key_joint_fraction': 0., 'quality': 'missing', 'torso_angle_deg': None,
                'hip_y_normalized': None}
    points = []
    for p in landmarks:
        values = {k: getattr(p, k, None) for k in ('x','y','z','visibility','presence')}
        values = {k: float(v) if v is not None and math.isfinite(v) else None for k,v in values.items()}
        valid = (all(values[k] is not None for k in ('x','y','visibility','presence'))
                 and 0 <= values['x'] <= 1 and 0 <= values['y'] <= 1
                 and values['visibility'] >= config['landmark_visibility']
                 and values['presence'] >= config['landmark_presence'])
        points.append(dict(values, valid=valid))
    if len(points) != 33:
        raise ValueError('Expected 33 pose landmarks')
    fraction = sum(points[i]['valid'] for i in KEY_JOINTS) / len(KEY_JOINTS)
    angle, hip_y = None, None
    if all(points[i]['valid'] for i in (11,12,23,24)):
        sx, sy = ((points[11][k]+points[12][k])/2 for k in ('x','y'))
        hx, hy = ((points[23][k]+points[24][k])/2 for k in ('x','y'))
        dx, dy = (sx-hx)*width, (sy-hy)*height
        if math.hypot(dx,dy) > 1e-6:
            angle = math.degrees(math.atan2(abs(dx), abs(dy)))
            hip_y = hy
    return {'landmarks': points, 'pose_present': True,
            'valid_joints': sum(p['valid'] for p in points), 'key_joint_fraction': fraction,
            'quality': 'key_joints_visible' if fraction == 1 else 'partial',
            'torso_angle_deg': angle, 'hip_y_normalized': hip_y}


def draw_pose(frame, record):
    import cv2
    h, w = frame.shape[:2]
    points = record['landmarks']
    def xy(i):
        return min(w-1, round(points[i]['x']*w)), min(h-1, round(points[i]['y']*h))
    for a,b in CONNECTIONS:
        if points and points[a]['valid'] and points[b]['valid']:
            cv2.line(frame, xy(a), xy(b), (235,205,35), 2, cv2.LINE_AA)
    for i,p in enumerate(points):
        if p['valid']:
            cv2.circle(frame, xy(i), 3, (30,240,255), -1, cv2.LINE_AA)
    text = f"POSE: {record['quality']} | {record['valid_joints']}/33 joints"
    cv2.rectangle(frame, (5,38), (min(w-1,610),70), (20,20,20), -1)
    cv2.putText(frame, text, (12,60), cv2.FONT_HERSHEY_SIMPLEX, .55, (255,255,255), 1, cv2.LINE_AA)
    return frame
