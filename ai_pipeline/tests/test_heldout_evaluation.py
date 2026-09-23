from copy import deepcopy
import unittest
import numpy as np
import torch

try:
    from ai_pipeline.src.detection.heldout_metrics import select_test,ap_inputs,calculate_ap,detection_confusion,RawHeadCapture
except ImportError:
    from heldout_metrics import select_test,ap_inputs,calculate_ap,detection_confusion,RawHeadCapture


def row(subject='9',frame='a',label='0'):
    return {'split':'test','subject_id':subject,'valid':'True','object_count':'1','class_ids':label,
            'activity':'Fall left','frame_id':frame,'processed_image':f'images/test/{subject}_{frame}.png',
            'processed_label':f'labels/test/{subject}_{frame}.txt'}


def record(cls=1,predictions=None):
    return {'gt_class':cls,'predictions':[] if predictions is None else predictions}


def pred(cls=1,score=.8,iou=.9):
    return {'class':cls,'confidence':score,'iou':iou,'bbox':[0,0,100,100]}


class HeldOutEvaluationTests(unittest.TestCase):
    def test_non_test_rows_ignored_before_other_fields(self):
        self.assertEqual(select_test([{'split':'train'},{'split':'val'}],0),[])

    def test_subject_order_is_numeric_and_deterministic(self):
        rows=[row('10','b'),row('9','b'),row('9','a')]
        selected=select_test(rows,3)
        self.assertEqual([(r['subject_id'],r['frame_id']) for r in selected],[('9','a'),('9','b'),('10','b')])
        self.assertEqual(selected,select_test(list(reversed(rows)),3))

    def test_activity_name_never_overrides_frame_label(self):
        self.assertEqual(select_test([row(label='0')],1)[0]['class_ids'],'0')

    def test_wrong_subject_class_and_multi_object_rejected(self):
        for delta in ({'subject_id':'8'},{'valid':'False'},{'class_ids':'2'},{'object_count':'2'}):
            with self.subTest(delta=delta),self.assertRaises(ValueError):select_test([{**row(),**delta}],1)

    def test_path_escape_or_split_leak_rejected(self):
        for path in ('images/val/a.png','images/test/../val/a.png','D:/images/test/a.png','images/test/a.jpg','images/test/a:bad.png'):
            with self.subTest(path=path),self.assertRaises(ValueError):select_test([{**row(),'processed_image':path}],1)

    def test_duplicate_images_labels_and_missing_rows_rejected(self):
        a,b=row(frame='a'),row(frame='b')
        for rows,count in (([a,a],2),([a,{**b,'processed_label':a['processed_label']}],2),([a],2)):
            with self.assertRaises(ValueError):select_test(rows,count)

    def test_all_4630_class_totals_are_enforced(self):
        with self.assertRaisesRegex(ValueError,'class totals'):
            select_test([row(frame=str(i),label='0') for i in range(4630)])

    def test_ap_assigns_one_gt_to_max_iou_not_max_score(self):
        r=record(predictions=[pred(score=.99,iou=.6),pred(score=.7,iou=.9),pred(cls=0,iou=.99)])
        flags,scores,classes,targets=ap_inputs([r])
        self.assertFalse(any(flags[0]));self.assertEqual(flags[1],[True]*9+[False]);self.assertFalse(any(flags[2]))
        self.assertEqual(scores,[.99,.7,.8]);self.assertEqual(targets,[1]);self.assertEqual(classes,[1,1,0])

    def test_ap_handles_no_predictions_and_exact_iou_boundary(self):
        flags,*_=ap_inputs([record(),record(predictions=[pred(iou=.5)])])
        self.assertEqual(flags,[[True]+[False]*9])

    def test_confusion_keeps_background_and_uses_strict_confidence(self):
        records=[record(0,[]),record(1,[pred(score=.65)]),record(0,[pred(1,score=.8,iou=.5)])]
        cm=detection_confusion(records)
        self.assertEqual(cm,[[0,0,0],[1,0,0],[1,1,0]])

    def test_confusion_agnostic_matching_differs_from_class_aware(self):
        cm=detection_confusion([record(1,[pred(0,iou=.95),pred(1,iou=.9)])])
        self.assertEqual(cm,[[0,1,0],[0,0,1],[0,0,0]])

    def test_raw_capture_returns_original_but_copy_survives_mutation(self):
        class Predictor:
            def __init__(self):self.result=(torch.ones((1,6,7)),{'metadata':'same'})
            def inference(self,*args,**kwargs):return self.result
        p=Predictor();capture=RawHeadCapture(p);result=p.inference(None)
        self.assertIs(result,p.result);result[0].zero_()
        self.assertTrue(torch.all(capture.raw==1));self.assertEqual(capture.calls,1)

    def test_capture_rejects_wrong_batch_or_classes(self):
        for shape in ((2,6,7),(1,84,7),(1,6,6)):
            class Predictor:
                def inference(self):return torch.zeros(shape)
            p=Predictor();RawHeadCapture(p)
            with self.subTest(shape=shape),self.assertRaises(ValueError):p.inference()

    def test_ap_matches_pinned_library_for_ties_duplicates_missing_predictions(self):
        from ultralytics.utils.metrics import ap_per_class
        records=[record(0,[pred(0,.9,.99),pred(1,.8,.2)]),record(1,[pred(1,.8,.9),pred(1,.8,.6)]),record(1,[])]
        before=deepcopy(records)
        rows,_=calculate_ap(records);flags,scores,classes,targets=ap_inputs(records)
        official=ap_per_class(np.asarray(flags,dtype=bool),np.asarray(scores),np.asarray(classes),np.asarray(targets),plot=False)
        for i,cls in enumerate(official[6]):
            r=next(r for r in rows if r['class']==('nofall','fall')[cls])
            np.testing.assert_allclose([r[f'ap_iou_{(50+5*k)/100:.2f}'] for k in range(10)],official[5][i],atol=1e-12,rtol=0)
        self.assertEqual(before,records)

    def test_ap_missing_entire_class_is_zero(self):
        rows,curves=calculate_ap([record(0,[pred(0)]),record(1,[])])
        self.assertEqual(rows[1]['ap50_95'],0.)
        self.assertTrue(all(v==0 for v in curves['precision_at_iou50']['fall']))


if __name__=='__main__':unittest.main()
