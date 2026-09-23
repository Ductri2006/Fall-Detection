import unittest
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap

try:
    from ai_pipeline.src.detection.analysis_metrics import (confusion, frame_result, ratios, select_validation, summarize, validate_record)
except ImportError:
    from analysis_metrics import (confusion, frame_result, ratios, select_validation, summarize, validate_record)


def frame(cls=1, preds=()):
    return {'gt_class': cls, 'predictions': [
        {'class': c, 'confidence': conf, 'iou': iou, 'bbox': [0., 0., 10., 10.]}
        for c, conf, iou in preds]}


class DetectionAnalysisTests(unittest.TestCase):
    def test_perfect_detection(self):
        result = frame_result(frame(preds=[(1, .9, .8)]), .5)
        self.assertEqual((result['tp'], result['fp'], result['fn']), ([0, 1], [0, 0], [0, 0]))

    def test_missed_person(self):
        result = frame_result(frame(), .5)
        self.assertEqual(result['fn'], [0, 1])
        self.assertTrue(result['fall_no_alert_frame'])

    def test_wrong_class_is_fp_and_fn(self):
        result = frame_result(frame(preds=[(0, .9, .8)]), .5)
        self.assertEqual(result['reason'], 'wrong_class')
        self.assertEqual((result['fp'], result['fn']), ([1, 0], [0, 1]))

    def test_duplicate_detections_cannot_inflate_recall(self):
        result = frame_result(frame(preds=[(1, .9, .8), (1, .8, .7)]), .5)
        self.assertEqual((result['tp'][1], result['fp'][1]), (1, 1))

    def test_wrong_class_extra_box_does_not_hide_valid_detection(self):
        item = frame(0, [(0, .9, .8), (1, .85, .9)])
        result = frame_result(item, .5)
        self.assertEqual((result['tp'], result['fp']), ([1, 0], [0, 1]))
        self.assertEqual(confusion([item], .5)[1][0], 1)
        self.assertTrue(result['both_classes'])

    def test_iou_and_confidence_boundary_conventions(self):
        self.assertEqual(frame_result(frame(preds=[(1, .5, .8)]), .5)['tp'][1], 0)
        item = frame(preds=[(1, .9, .5)])
        self.assertEqual(frame_result(item, .5, .5)['tp'][1], 1)
        self.assertEqual(confusion([item], .5, .5)[2][1], 1)

    def test_rematch_after_low_confidence_best_iou_is_removed(self):
        item = frame(preds=[(1, .2, .95), (1, .9, .7)])
        self.assertEqual(frame_result(item, .5)['tp'][1], 1)

    def test_localization_failure_is_not_no_alert(self):
        result = frame_result(frame(preds=[(1, .9, .3)]), .5)
        self.assertEqual(result['reason'], 'localization_below_iou')
        self.assertEqual((result['fp'][1], result['fn'][1]), (1, 1))
        self.assertFalse(result['fall_no_alert_frame'])

    def test_box_false_positives_and_frame_alerts_have_different_units(self):
        result = summarize([frame(0, [(1, .9, .8), (1, .8, .7)])], .5)
        self.assertEqual(result['fall']['fp'], 2)
        self.assertEqual(result['fall_false_alert_frames'], 1)

    def test_undefined_precision_is_null(self):
        self.assertIsNone(ratios(0, 0, 1)['precision'])
        self.assertEqual(ratios(0, 0, 1)['recall'], 0)
        self.assertIsNone(ratios(0, 0, 0)['f1'])

    def test_activity_macro_excludes_undefined_class_f1(self):
        result = summarize([frame(0, [(0, .9, .8)])], .5)
        self.assertIsNone(result['fall']['f1'])
        self.assertEqual(result['macro_f1'], 1.)

    def test_selection_ignores_test_before_path_resolution(self):
        self.assertEqual(select_validation([{'split': 'test'}, {'split': 'train'}], 0), [])

    def test_selection_blocks_traversal_wrong_subject_and_duplicates(self):
        base = {'split': 'val', 'subject_id': '8', 'valid': 'True', 'object_count': '1', 'class_ids': '1',
                'processed_image': 'images/val/a.png', 'processed_label': 'labels/val/a.txt'}
        self.assertEqual(len(select_validation([base], 1)), 1)
        for change in ({'processed_image': 'images/val/../test/a.png'}, {'subject_id': '9'}, {'object_count': '2'}):
            with self.assertRaises(ValueError):
                select_validation([{**base, **change}], 1)
        with self.assertRaises(ValueError):
            select_validation([base, base], 2)

    def test_nonfinite_output_rejected(self):
        with self.assertRaises(ValueError):
            validate_record(frame(preds=[(1, float('nan'), .9)]))

    def test_read_only_and_split_guard_in_isolated_process(self):
        try:
            from ai_pipeline.src.detection import baseline_analyze
        except ImportError:
            import baseline_analyze
        with tempfile.TemporaryDirectory() as temp:
            program = textwrap.dedent(f'''
                import sys
                from pathlib import Path
                sys.path.insert(0, {str(Path(baseline_analyze.__file__).parent)!r})
                from baseline_analyze import install_guard
                repo = Path({temp!r}) / 'repo'
                dataset = repo / 'data'
                for split in ('train', 'val', 'test'):
                    path = dataset / 'images' / split / 'frame.png'
                    path.parent.mkdir(parents=True)
                    path.write_bytes(b'fixture')
                counts = install_guard(repo.resolve(), dataset.resolve())
                assert (dataset / 'images/val/frame.png').read_bytes() == b'fixture'
                for split in ('train', 'test'):
                    try:
                        (dataset / 'images' / split / 'frame.png').read_bytes()
                    except PermissionError:
                        pass
                    else:
                        raise AssertionError('Non-validation read was allowed')
                for action in (
                    lambda: (repo / 'new.txt').write_text('forbidden'),
                    lambda: (dataset / 'images/val/frame.png').rename(repo / 'moved.png'),
                ):
                    try:
                        action()
                    except PermissionError:
                        pass
                    else:
                        raise AssertionError('Project mutation was allowed')
                assert counts == {{'blocked_project_writes': 2, 'blocked_nonvalidation_data_reads': 2}}, counts
            ''')
            result = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', program], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
