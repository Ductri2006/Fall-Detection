"""Frozen test selection and one-ground-truth detection evaluation rules."""
from collections import Counter
from pathlib import PurePosixPath

from ai_pipeline.src.detection.analysis_metrics import validate_record


def select_test(rows, expected_count=4630):
    selected=[]
    for row in rows:
        if row['split']!='test':
            continue
        if (row['subject_id'] not in ('9','10') or row['valid'].lower()!='true'
            or row['object_count']!='1' or row['class_ids'] not in ('0','1')):
            raise ValueError('Test must contain valid single-person Subject 9/10 frames')
        for key,prefix,suffix in (('processed_image','images/test/','.png'),('processed_label','labels/test/','.txt')):
            value=row[key].replace('\\','/')
            if (not value.startswith(prefix) or '..' in value.split('/') or not value.endswith(suffix)
                or ':' in value or PurePosixPath(value).is_absolute()):
                raise ValueError('Unexpected held-out data path')
        selected.append(row)
    if len(selected)!=expected_count or len({r['processed_image'] for r in selected})!=len(selected):
        raise ValueError('Incomplete or duplicate test manifest')
    if len({r['processed_label'] for r in selected})!=len(selected):
        raise ValueError('Duplicate test label path')
    if expected_count==4630 and Counter(r['class_ids'] for r in selected)!={'0':3088,'1':1542}:
        raise ValueError('Test class totals differ from frozen dataset')
    return sorted(selected,key=lambda r:(int(r['subject_id']),r['activity'],r['frame_id'],r['processed_image']))


def ap_inputs(records):
    """One GT per image: assign each IoU cutoff to the highest-IoU compatible box.

    Keep frozen image order and detector order, including FP16 confidence ties.
    Returning sufficient statistics allows repeat analysis without model access.
    """
    flags,scores,classes,targets=[],[],[],[]
    for r in records:
        validate_record(r)
        predictions=r['predictions'];targets.append(r['gt_class']);matches=[]
        for k in range(10):
            cutoff=(50+5*k)/100
            compatible=[i for i,p in enumerate(predictions) if p['class']==r['gt_class'] and p['iou']>=cutoff]
            matches.append(max(compatible,key=lambda i:predictions[i]['iou']) if compatible else None)
        for i,p in enumerate(predictions):
            flags.append([i==match for match in matches]);scores.append(p['confidence']);classes.append(p['class'])
    return flags,scores,classes,targets


def detection_confusion(records, confidence=.65, iou=.5):
    """Predicted rows / true columns, background last, class-agnostic IoU >= cutoff.

    This diagnostic differs from class-aware TP/FP/FN if overlapping labels exist.
    The bottom-right cell has no meaningful true-negative interpretation.
    """
    matrix=[[0]*3 for _ in range(3)]
    for r in records:
        preds=[p for p in r['predictions'] if p['confidence']>confidence]
        compatible=[i for i,p in enumerate(preds) if p['iou']>=iou]
        match=max(compatible,key=lambda i:preds[i]['iou']) if compatible else None
        matrix[2 if match is None else preds[match]['class']][r['gt_class']]+=1
        for i,p in enumerate(preds):
            if i!=match:matrix[p['class']][2]+=1
    return matrix


def calculate_ap(records):
    """Library-compatible AP integration only; does not optimize an F1 threshold."""
    import numpy as np
    from ultralytics.utils.metrics import compute_ap
    flags,scores,classes,targets=ap_inputs(records)
    tp=np.asarray(flags,dtype=bool).reshape(-1,10)
    scores=np.asarray(scores);classes=np.asarray(classes);targets=np.asarray(targets)
    order=np.argsort(-scores);tp,classes=tp[order],classes[order]
    x=np.linspace(0,1,1000);rows=[];curves={}
    unique,counts=np.unique(targets,return_counts=True)
    for cls,total in zip(unique,counts):
        mask=classes==cls;aps=[];curve=np.zeros_like(x)
        if mask.any():
            fpc=(1-tp[mask]).cumsum(0);tpc=tp[mask].cumsum(0)
            recall=tpc/(total+1e-16);precision=tpc/(tpc+fpc+1e-16)
            for j in range(10):
                ap,mpre,mrec=compute_ap(recall[:,j],precision[:,j]);aps.append(float(ap))
                if j==0:curve=np.interp(x,mrec,mpre)
        else:aps=[0.]*10
        name=('nofall','fall')[int(cls)]
        rows.append({'class':name,'ground_truth':int(total),'ap50':aps[0],'ap50_95':sum(aps)/10,
                     **{f'ap_iou_{(50+5*k)/100:.2f}':v for k,v in enumerate(aps)}})
        curves[name]=curve.tolist()
    return rows,{'recall':x.tolist(),'precision_at_iou50':curves}


class RawHeadCapture:
    """Observes one forward result before NMS mutates it; returns result unchanged."""
    def __init__(self,predictor):
        self.original=predictor.inference
        self.raw=None
        self.calls=0
        predictor.inference=self.inference

    def inference(self,*args,**kwargs):
        result=self.original(*args,**kwargs)
        tensor=result[0] if isinstance(result,(tuple,list)) else result
        if tensor.ndim!=3 or tensor.shape[0]!=1 or tensor.shape[1]!=6 or tensor.shape[2]<=6:
            raise ValueError('Unexpected two-class batch-one model head')
        self.raw=tensor.detach().clone()
        self.calls+=1
        return result
