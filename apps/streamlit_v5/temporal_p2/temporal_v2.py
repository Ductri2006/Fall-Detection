"""Mask-tolerant development preparation and persistent experimental alert state."""
import json,math,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from core import build_windows,KEY
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/temporal_dev_v2'
OLD=ROOT/'outputs/temporal_dev_v1'
TRAIN=['adl-04','adl-05','fall-02','fall-03','fall-05']+[f'{k}-{i:02d}' for k in ('adl','fall') for i in (7,8,9)]
VALIDATION=['adl-06','fall-04','fall-06']+[f'{k}-{i:02d}' for k in ('adl','fall') for i in (10,11)]
QUALITY=dict(min_key_coverage=.5,min_normalized_fraction=.5,max_missing_run_ms=500,
             recent_samples=3,min_recent_key_coverage=.5)

def quality(w):
    reasons=[]
    for r in ('crosses_history_reset','unverified_timing','source_sync_requires_review'):
        if r in w['reasons']:reasons.append(r)
    normalized=sum(s['torso_scale_pixels'] is not None for s in w['samples'])/len(w['samples'])
    if w['key_coverage']<QUALITY['min_key_coverage']:reasons.append('low_key_coverage_v2')
    if normalized<QUALITY['min_normalized_fraction']:reasons.append('too_few_normalized_samples')
    if w['max_missing_run_ms']>QUALITY['max_missing_run_ms']:reasons.append('long_missing_run')
    if max(s['key_coverage'] for s in w['samples'][-QUALITY['recent_samples']:])<QUALITY['min_recent_key_coverage']:
        reasons.append('insufficient_recent_pose')
    return reasons,normalized

def windows(rows,annotation,config,name):
    ww=build_windows(rows,annotation,config,name)
    for w in ww:
        reasons,fraction=quality(w)
        w.update(v1_candidate=w['candidate_for_review'],v1_reasons=list(w['reasons']),
                 quality_reasons=reasons,quality_ok=not reasons,normalized_fraction=fraction,
                 candidate_for_review=not reasons and w['label'] is not None)
    return ww

def can_decide(w):return w['quality_ok']

class AlertState:
    """One video/track only. A negative or missing observation cannot clear an alert.

    Acknowledgement is an explicit caller action; it is never inferred from labels.
    No notification is sent. This class produces local state for the research demo.
    """
    def __init__(self,threshold=.5):
        self.threshold=threshold;self.latched=False;self.last_time=None;self.first_alarm_ms=None
    def update(self,t,score,quality_ok):
        if not math.isfinite(t) or (self.last_time is not None and t<=self.last_time):
            raise ValueError('State timestamps must strictly increase')
        if not math.isfinite(score) or not 0<=score<=1:raise ValueError('Invalid score')
        self.last_time=t
        if quality_ok and score>=self.threshold and not self.latched:
            self.latched=True;self.first_alarm_ms=t
            return 'fall_alert'
        if self.latched:return 'fall_alert_latched' if quality_ok else 'fall_alert_latched_pose_missing'
        return 'no_recent_fall' if quality_ok else 'insufficient_pose_data'
    def acknowledge(self):
        self.latched=False;self.first_alarm_ms=None

def causal_states(ww,prob):
    state=AlertState();result=[]
    for w,p in zip(ww,prob):result.append(state.update(w['end_ms'],float(p),can_decide(w)))
    return result
