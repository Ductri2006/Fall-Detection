"""Behavioral checks for identity/time/quality guards; no accuracy assertions."""
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pose_core import VideoClock, summarize_landmarks, needs_reset
from data_policy import development_lineage, validate_splits

CONFIG = {'landmark_visibility':.5,'landmark_presence':.5}


class UploadLineageTests(unittest.TestCase):
    def test_upload_without_private_pilot_audit_is_development_only(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
                os.environ, {'V5_SAMPLE_DIR': folder}):
            lineage = development_lineage('a' * 64)
        self.assertEqual(lineage['event_group'], 'upload_' + 'a' * 64)
        self.assertFalse(lineage['is_resampled_preview'])


class QualityTests(unittest.TestCase):
    def test_missing_is_not_safe_or_zero_coordinates(self):
        r = summarize_landmarks([],640,480,CONFIG)
        self.assertEqual(r['quality'],'missing')
        self.assertEqual(r['landmarks'],[])
        self.assertIsNone(r['torso_angle_deg'])

    def test_occluded_and_offscreen_joints_are_masked(self):
        p = [SimpleNamespace(x=.5,y=.5,z=0,visibility=1,presence=1) for _ in range(33)]
        p[11].visibility = .1
        p[24].x = 1.1
        p[28].presence = .1
        r = summarize_landmarks(p,640,480,CONFIG)
        self.assertEqual(r['valid_joints'],30)
        self.assertIsNone(r['torso_angle_deg'])
        self.assertAlmostEqual(r['key_joint_fraction'],5/8)
        self.assertEqual(r['landmarks'][24]['x'],1.1)

    def test_angle_uses_pixel_aspect_ratio(self):
        p = [SimpleNamespace(x=.5,y=.6,z=0,visibility=1,presence=1) for _ in range(33)]
        for i in (11,12): p[i].x,p[i].y = .65,.4
        r = summarize_landmarks(p,640,480,CONFIG)
        self.assertAlmostEqual(r['torso_angle_deg'],45)


class ClockTests(unittest.TestCase):
    def test_gap_or_geometry_change_resets_history(self):
        self.assertFalse(needs_reset(None,0,None,(640,480),500))
        self.assertFalse(needs_reset(0,33,(640,480),(640,480),500))
        self.assertTrue(needs_reset(0,600,(640,480),(640,480),500))
        self.assertTrue(needs_reset(0,33,(640,480),(480,640),500))
    def test_variable_timestamps_preserved(self):
        c = VideoClock(30)
        self.assertEqual([c.next(t)[0] for t in (500,533,590,625)],[0,33,90,125])

    def test_broken_clock_fallback_is_sticky_and_flagged(self):
        c = VideoClock(25)
        rows = [c.next(t) for t in (0,40,40,120,160)]
        self.assertEqual([r[0] for r in rows],[0,40,80,120,160])
        self.assertTrue(all(r[1]=='nominal_fps_fallback' for r in rows[2:]))

    def test_invalid_fps_rejected(self):
        for v in (0,float('nan'),float('inf'),300):
            with self.assertRaises(ValueError): VideoClock(v)


class LeakageTests(unittest.TestCase):
    def records(self):
        return [dict(split=s,subject_id='person'+str(i),session_id='session'+str(i),
                     event_id='event'+str(i),sha256='hash'+str(i),source_sha256='source'+str(i))
                for i,s in enumerate(('train','validation','test'))]

    def test_disjoint_groups_pass(self):
        self.assertTrue(validate_splits(self.records()))

    def test_cross_camera_and_subject_and_session_and_bytes_rejected(self):
        for field in ('subject_id','session_id','event_id','sha256','source_sha256'):
            with self.subTest(field=field):
                rows = self.records()
                rows[2][field] = rows[0][field]
                with self.assertRaises(ValueError): validate_splits(rows)

    def test_original_cannot_leak_through_derived_video(self):
        rows = self.records()
        rows[2]['source_sha256'] = rows[0]['sha256']
        with self.assertRaises(ValueError): validate_splits(rows)

    def test_unknown_identity_blocks_final_split(self):
        rows = self.records()
        rows[2]['subject_id'] = None
        with self.assertRaises(ValueError): validate_splits(rows)

    def test_development_cannot_become_fresh_test(self):
        rows = self.records()
        rows[2]['used_for_development'] = True
        with self.assertRaises(ValueError): validate_splits(rows)


if __name__ == '__main__': unittest.main(verbosity=2)
