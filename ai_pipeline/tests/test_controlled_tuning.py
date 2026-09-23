import unittest
from copy import deepcopy
import math
import json
import tempfile
from pathlib import Path
from dataclasses import replace
import numpy as np
import torch

try:
    from ai_pipeline.src.detection.tuning_metrics import postprocess_raw, original_label, xyxy_iou, select_candidate, select_train_review
    from ai_pipeline.src.detection.aligned_predictor import validation_geometry, aligned_letterbox, invert_boxes
    from ai_pipeline.src.detection.frame_detector import InferenceConfig, FrameDetector, validate_bgr_frame, parse_detections
except ImportError:
    from tuning_metrics import postprocess_raw, original_label, xyxy_iou, select_candidate, select_train_review
    from aligned_predictor import validation_geometry, aligned_letterbox, invert_boxes
    from frame_detector import InferenceConfig, FrameDetector, validate_bgr_frame, parse_detections


def raw_boxes():
    # Seven candidates avoid the library's special end-to-end (..., 6) path.
    raw = torch.zeros((1, 6, 7))
    raw[0, :4, 0] = torch.tensor([50., 50., 20., 20.])
    raw[0, 4:, 0] = torch.tensor([.80, .75])
    raw[0, :4, 1] = torch.tensor([51., 50., 20., 20.])
    raw[0, 4:, 1] = torch.tensor([.10, .79])
    raw[0, :4, 2] = torch.tensor([150., 50., 20., 20.])
    raw[0, 4:, 2] = torch.tensor([.10, .85])
    return raw


class ControlledTuningTests(unittest.TestCase):
    def test_geometry_matches_known_validation_padding(self):
        g=validation_geometry(480,720)
        self.assertEqual((g.resized_height,g.resized_width),(427,640))
        self.assertEqual((g.target_height,g.target_width,g.pad_top,g.pad_left),(448,672,10,16))

    def test_inverse_geometry_round_trip_landscape_portrait_square_and_small(self):
        for h,w in ((480,720),(1080,1920),(1920,1080),(640,640),(64,80),(1,5)):
            with self.subTest(shape=(h,w)):
                g=validation_geometry(h,w)
                source=torch.tensor([[0.,0.,w,h],[w*.2,h*.3,w*.8,h*.9]])
                network=source.clone()
                network[:,[0,2]]=network[:,[0,2]]*g.resized_width/w+g.pad_left
                network[:,[1,3]]=network[:,[1,3]]*g.resized_height/h+g.pad_top
                before=network.clone()
                torch.testing.assert_close(invert_boxes(network,g),source,atol=1e-3,rtol=0)
                self.assertTrue(torch.equal(network,before))

    def test_letterbox_keeps_bgr_channels_and_114_padding(self):
        frame=np.zeros((480,720,3),dtype=np.uint8);frame[:]=[10,30,200]
        padded,g=aligned_letterbox(frame)
        self.assertEqual(padded.shape,(448,672,3))
        self.assertTrue(np.all(padded[g.pad_top:g.pad_top+g.resized_height,g.pad_left:g.pad_left+g.resized_width]==[10,30,200]))
        self.assertTrue(np.all(padded[0]==114))
        self.assertTrue(np.all(frame==[10,30,200]))

    def test_inverse_clips_out_of_image_predictions(self):
        g=validation_geometry(480,720)
        boxes=invert_boxes(torch.tensor([[-50.,-50.,1000.,1000.]]),g)
        self.assertEqual(boxes.tolist(),[[0.,0.,720.,480.]])

    def test_frame_contract_rejects_float_empty_and_gray_inputs(self):
        for frame in (None,np.zeros((20,30)),np.zeros((0,20,3),dtype=np.uint8),np.zeros((20,30,3),dtype=np.float32)):
            with self.assertRaises(ValueError):validate_bgr_frame(frame)
        validate_bgr_frame(np.zeros((20,30,3),dtype=np.uint8))

    def test_detection_contract_allows_empty_and_multiple_people(self):
        self.assertEqual(parse_detections([],720,480),())
        boxes=parse_detections([[0,0,100,100,.7,0],[120,30,180,140,.8,1]],720,480)
        self.assertEqual([b.label for b in boxes],['nofall','fall'])
        for row in ([0,0,800,100,.9,1],[10,0,0,100,.9,1],[0,0,10,10,.9,2],[0,0,10,10,math.nan,1]):
            with self.assertRaises(ValueError):parse_detections([row],720,480)

    def test_inference_config_rejects_wrong_types_and_unknown_transform(self):
        base=InferenceConfig('a'*64,.65)
        base.validate()
        for delta in ({'confidence':math.nan},{'half':'false'},{'imgsz':639},{'seed':True},{'preprocessing':'unknown'},{'checkpoint_sha256':'bad'}):
            with self.assertRaises(ValueError):replace(base,**delta).validate()

    def test_checkpoint_hash_is_checked_before_loading_or_creating_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'fake.pt';path.write_bytes(b'not a pickle')
            runtime=Path(temp)/'runtime'
            with self.assertRaisesRegex(ValueError,'Checkpoint does not match'):
                FrameDetector(path,InferenceConfig('a'*64,.65),runtime_dir=runtime)
            self.assertFalse(runtime.exists())

    def test_frozen_profile_loads_from_file_and_rejects_unknown_schema_or_option(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'profile.json'
            document = {'schema': 'fall_detection_inference_v1', 'inference':
                        {'checkpoint_sha256': 'a'*64, 'confidence': .65,
                         'preprocessing': 'validation_aligned'}}
            path.write_text(json.dumps(document), encoding='utf-8')
            self.assertEqual(InferenceConfig.from_file(path).confidence, .65)
            document['inference']['unknown_option'] = True
            path.write_text(json.dumps(document), encoding='utf-8')
            with self.assertRaises(TypeError):
                InferenceConfig.from_file(path)
            document['schema'] = 'unsupported'
            path.write_text(json.dumps(document), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'schema'):
                InferenceConfig.from_file(path)

    def test_frozen_fp16_profile_rejects_cpu_before_checkpoint_or_runtime_access(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp) / 'runtime'
            with self.assertRaisesRegex(ValueError, 'FP16 CUDA'):
                FrameDetector(Path(temp) / 'missing.pt', InferenceConfig('a'*64, .65),
                              runtime_dir=runtime, device='cpu')
            self.assertFalse(runtime.exists())

    def test_nms_does_not_mutate_shared_raw_tensor(self):
        raw = raw_boxes()
        before = raw.clone()
        a = postprocess_raw((raw, None), multi_label=True, agnostic_nms=False)
        postprocess_raw(raw, multi_label=False, agnostic_nms=True)
        b = postprocess_raw(raw, multi_label=True, agnostic_nms=False)
        self.assertTrue(torch.equal(raw, before))
        self.assertTrue(torch.equal(a[0], b[0]))

    def test_agnostic_suppresses_conflicting_overlap_but_preserves_separate_person(self):
        raw = raw_boxes()
        aware = postprocess_raw(raw, multi_label=False, agnostic_nms=False)[0]
        agnostic = postprocess_raw(raw, multi_label=False, agnostic_nms=True)[0]
        self.assertEqual(len(aware), 3)
        self.assertEqual(len(agnostic), 2)
        self.assertEqual(set(agnostic[:, 5].tolist()), {0., 1.})
        self.assertTrue(any(b[0] > 100 for b in agnostic))

    def test_multilabel_can_keep_two_labels_from_same_candidate(self):
        raw = raw_boxes()
        raw[0, 4:, 1:] = 0
        self.assertEqual(len(postprocess_raw(raw, multi_label=True, agnostic_nms=False)[0]), 2)
        self.assertEqual(len(postprocess_raw(raw, multi_label=False, agnostic_nms=False)[0]), 1)

    def test_strict_threshold_and_empty_result(self):
        raw = raw_boxes()
        result = postprocess_raw(raw, multi_label=False, agnostic_nms=False, confidence=.85)[0]
        self.assertEqual(len(result), 0)

    def test_unknown_model_head_is_rejected(self):
        with self.assertRaises(ValueError):
            postprocess_raw(torch.zeros((1, 84, 100)), multi_label=False, agnostic_nms=False)

    def test_original_coordinate_geometry(self):
        self.assertEqual(original_label([1, .5, .5, .5, .5]), [180., 120., 540., 360.])
        self.assertAlmostEqual(xyxy_iou([0, 0, 10, 10], [0, 0, 5, 10]), .5)
        self.assertEqual(xyxy_iou([0, 0, 1, 1], [2, 2, 3, 3]), 0.)
        self.assertEqual(xyxy_iou([0, 0, 0, 0], [0, 0, 0, 0]), 0.)

    def test_invalid_labels_fail_closed(self):
        for values in ([2, .5, .5, .5, .5], [1, .5, .5, 0, .5], [1, math.nan, .5, .5, .5]):
            with self.assertRaises(ValueError):
                original_label(values)

    def test_selection_cannot_promote_diagnostic_agnostic_or_unplanned_threshold(self):
        base = {'variant': 'predict_single', 'confidence': .5, 'macro_f1': .97,
                'fall': {'tp': 704, 'recall': 1., 'precision': .95}}
        inputs = [base, {**base, 'variant': 'predict_single_agnostic', 'macro_f1': 1.},
                  {**base, 'confidence': .62, 'macro_f1': 1.}]
        self.assertEqual(select_candidate(inputs), base)

    def test_selection_refuses_candidate_when_recall_floor_fails(self):
        row = {'variant': 'predict_single', 'confidence': .65, 'macro_f1': 1.,
               'fall': {'tp': 702, 'recall': .99, 'precision': 1.}}
        self.assertIsNone(select_candidate([row]))

    def test_selection_tie_prefers_fall_recall(self):
        a = {'variant': 'predict_single', 'confidence': .5, 'macro_f1': .98,
             'fall': {'tp': 704, 'recall': 1., 'precision': .96}}
        b = deepcopy(a)
        b.update(confidence=.65)
        b['fall'].update(tp=703, recall=703/704, precision=.99)
        self.assertEqual(select_candidate([b, a]), a)

    def test_train_review_ignores_test_and_val_before_accessing_fields(self):
        self.assertEqual(select_train_review([{'split': 'test'}, {'split': 'val'}]), [])

    def test_train_review_preserves_boundary_labels_and_never_uses_video_name_as_class(self):
        rows = [{'split': 'train', 'subject_id': '1', 'valid': 'True', 'activity': 'Fall left',
                 'frame_id': f'cis10000{i}', 'class_ids': str(int(i >= 2)),
                 'processed_image': f'images/train/{i}.png', 'processed_label': f'labels/train/{i}.txt'} for i in range(5)]
        result = select_train_review(list(reversed(rows)))
        self.assertEqual([r['frame_id'] for r in result], ['cis100001', 'cis100002', 'cis100003'])
        self.assertEqual(result[0]['class_ids'], '0')

    def test_train_review_blocks_subject_and_path_escape(self):
        row = {'split': 'train', 'subject_id': '9', 'valid': 'True', 'activity': 'Kneel'}
        with self.assertRaises(ValueError):
            select_train_review([row])
        row.update(subject_id='1', frame_id='a', processed_image='images/train/../test/a.png')
        with self.assertRaises(ValueError):
            select_train_review([row])


if __name__ == '__main__':
    unittest.main()
