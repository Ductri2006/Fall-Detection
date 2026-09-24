import unittest

import numpy as np

from multi_pose_tracking import PoseTracker
from multi_observability_v5 import associate_boxes, summarize_observability
from multi_pose_worker_v5 import combine_poses
from multi_temporal_v5 import predict_tracks


def pose(x):
    points = [dict(x=x, y=.5, z=0., visibility=1., presence=1., valid=False)
              for _ in range(33)]
    for index in (11, 12, 23, 24, 25, 26, 27, 28):
        points[index] = dict(x=x + (index % 2) * .01, y=.4 + index * .01,
                             z=0., visibility=1., presence=1., valid=True)
    return dict(landmarks=points, key_joint_fraction=1.)


def colour_pose(offset_y=0., torso_height=.3):
    row = pose(.5)
    row['pose_origin'] = 'full_frame'
    for index, x, y in ((11, .4, .3 + offset_y), (12, .6, .3 + offset_y),
                        (23, .42, .3 + offset_y + torso_height),
                        (24, .58, .3 + offset_y + torso_height)):
        row['landmarks'][index].update(x=x, y=y)
    for index in (25, 26, 27, 28):
        row['landmarks'][index]['y'] += offset_y
    return row


class TrackerTests(unittest.TestCase):
    def test_stable_parallel_people(self):
        tracker = PoseTracker()
        first = tracker.step(0, [pose(.2), pose(.8)])
        second = tracker.step(67, [pose(.22), pose(.78)])
        self.assertEqual([row['track_id'] for row in first], [1, 2])
        self.assertEqual([row['track_id'] for row in second], [1, 2])

    def test_ambiguous_crossing_starts_new_identity(self):
        tracker = PoseTracker()
        tracker.step(0, [pose(.4), pose(.6)])
        rows = tracker.step(67, [pose(.5)])
        self.assertEqual(rows[0]['track_id'], 3)
        self.assertGreaterEqual(tracker.identity_resets, 2)

    def test_gap_never_reuses_old_identity(self):
        tracker = PoseTracker()
        tracker.step(0, [pose(.2)])
        self.assertEqual(tracker.step(600, [pose(.2)])[0]['track_id'], 2)

    def test_duplicate_pose_routes_do_not_create_two_people(self):
        combined = combine_poses([pose(.4)], [{**pose(.48), 'pose_origin': 'person_crop'}])
        self.assertEqual(len(combined), 1)
        self.assertEqual(combined[0]['pose_origin'], 'full_frame')

    def test_colour_change_rejects_stationary_identity_swap(self):
        tracker = PoseTracker()
        first_frame = np.full((200, 200, 3), (20, 20, 180), dtype=np.uint8)
        second_frame = np.full((200, 200, 3), (180, 20, 20), dtype=np.uint8)
        first = tracker.step(0, [colour_pose()], frame=first_frame)
        tracker.step(500, [colour_pose()], frame=first_frame)
        tracker.step(1000, [colour_pose()], frame=first_frame)
        tracker.step(1500, [colour_pose()], frame=first_frame)
        second = tracker.step(1567, [colour_pose()], frame=second_frame)
        self.assertNotEqual(first[0]['track_id'], second[0]['track_id'])
        self.assertEqual(second[0]['track_status'], 'new_after_appearance')

    def test_fast_descent_can_keep_track_despite_colour_shift(self):
        tracker = PoseTracker()
        first_frame = np.full((200, 200, 3), (20, 20, 180), dtype=np.uint8)
        second_frame = np.full((200, 200, 3), (180, 20, 20), dtype=np.uint8)
        first = tracker.step(0, [colour_pose()], frame=first_frame)
        tracker.step(500, [colour_pose()], frame=first_frame)
        tracker.step(1000, [colour_pose()], frame=first_frame)
        tracker.step(1500, [colour_pose()], frame=first_frame)
        second = tracker.step(1567, [colour_pose(.07, .24)], frame=second_frame)
        self.assertEqual(first[0]['track_id'], second[0]['track_id'])


class ObservabilityTests(unittest.TestCase):
    def test_each_detected_person_is_counted_separately(self):
        left, right = pose(.2), pose(.8)
        left['track_id'], right['track_id'] = 1, 2
        boxes = [dict(bbox_xyxy=[.1, .2, .35, .85], confidence=.9),
                 dict(bbox_xyxy=[.7, .2, .95, .85], confidence=.9)]
        rows = associate_boxes(boxes, [left, right], frame=30, source_time_ms=2000)
        self.assertEqual([row['track_id'] for row in rows], [1, 2])
        summary = summarize_observability(rows, [dict(track_id=1, end_ms=2000, quality_ok=True)])
        self.assertEqual(summary['detected_person_box_samples'], 2)
        self.assertEqual(summary['box_samples_with_pose'], 2)
        self.assertEqual(summary['box_samples_with_recent_quality_v5_window'], 1)


class _FakeRuntime:
    policy = {}

    def __init__(self):
        self.calls = []

    def predict(self, rows, source_sha256):
        self.calls.append([row['track_id'] for row in rows])
        first = rows[0]
        window = dict(window_id='same', end_ms=first['source_time_ms'], quality_ok=True)
        return dict(windows=[window], alerts=[dict(window_id='same',
            end_ms=first['source_time_ms'], score=.9)])


class MultiRuntimeTests(unittest.TestCase):
    def test_each_track_has_its_own_inference_and_window_id(self):
        runtime = _FakeRuntime()
        rows = [dict(track_id=2, source_time_ms=10), dict(track_id=1, source_time_ms=5)]
        result = predict_tracks(runtime, rows, 'a' * 64)
        self.assertEqual(runtime.calls, [[1], [2]])
        self.assertEqual(len({row['window_id'] for row in result['windows']}), 2)
        self.assertEqual({row['track_id'] for row in result['alerts']}, {1, 2})


if __name__ == '__main__':
    unittest.main()
