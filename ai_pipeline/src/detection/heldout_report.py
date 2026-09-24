"""Analyze immutable held-out captures; never rerun model or select thresholds."""
from __future__ import annotations
import argparse
import csv
import json
import os
from pathlib import Path
try:
    from .heldout_metrics import calculate_ap,detection_confusion
    from .heldout_test import install_test_guard
except ImportError:
    from heldout_metrics import calculate_ap,detection_confusion
    from heldout_test import install_test_guard
from ai_pipeline.src.detection.analysis_metrics import summarize,flatten_summary,frame_result,validate_record
from ai_pipeline.src.detection.baseline_analyze import digest,save_json


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def write_csv(path,rows):
    if not rows:return
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def load_predictions(path,expected):
    if digest(path)!=expected:raise ValueError('Test prediction file changed')
    records=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    if len(records)!=4630 or len({r['processed_image'] for r in records})!=4630:raise ValueError('Incomplete test capture')
    if [r['test_index'] for r in records]!=list(range(4630)):raise ValueError('Test order changed')
    for r in records:
        if r['subject_id'] not in ('9','10'):raise ValueError('Unexpected subject')
        validate_record(r)
    return records


def build(args):
    out=args.output.resolve();status=read(out/'capture_status.json');plan=read(out/'test_plan.json')
    if status['status']!='complete' or digest(out/'test_plan.json')!=status['plan_sha256']:raise ValueError('Requires complete intact test run')
    repo,dataset=Path(plan['repo']),Path(plan['dataset']);guard=install_test_guard(repo,dataset,out)
    for path,h in plan['protected_hashes'].items():
        if digest(path)!=h:raise ValueError('Frozen input differs')
    destination=out/'analysis';destination.mkdir(exist_ok=False)
    os.environ.update(MPLCONFIGDIR=str(out/'runtime/matplotlib_cache'),YOLO_CONFIG_DIR=str(out/'runtime/ultralytics_settings'),
                      YOLO_OFFLINE='true',YOLO_AUTOINSTALL='false')
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    from PIL import Image,ImageDraw,ImageFont
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    records=load_predictions(out/'test_predictions_frozen.jsonl',status['primary_prediction_sha256'])
    ap_records=load_predictions(out/'test_predictions_ap.jsonl',status['ap_prediction_sha256'])
    if [r['processed_image'] for r in records]!=[r['processed_image'] for r in ap_records]:raise ValueError('Capture order differs')
    overall=summarize(records,.65)
    subjects=[{'subject_id':subject,**summarize([r for r in records if r['subject_id']==subject],.65)} for subject in ('9','10')]
    activities=[{'activity':a,**summarize([r for r in records if r['activity']==a],.65)} for a in sorted({r['activity'] for r in records})]
    combinations=[{'subject_id':s,'activity':a,**summarize([r for r in records if r['subject_id']==s and r['activity']==a],.65)}
                  for s in ('9','10') for a in sorted({r['activity'] for r in records})]
    for groups in (subjects,activities,combinations):
        for cls in ('fall','nofall'):
            for k in ('tp','fp','fn'):
                if sum(g[cls][k] for g in groups)!=overall[cls][k]:raise ValueError('Grouped counts do not reconcile')
    save_json(destination/'fixed_metrics.json',{'overall':overall,'subjects':subjects,'activities':activities,'subject_activity':combinations})
    for name,groups in (('overall',[overall]),('per_subject',subjects),('per_activity',activities),('per_subject_activity',combinations)):
        write_csv(destination/(name+'.csv'),[flatten_summary(s) for s in groups])
    frame_rows=[]
    for r in records:
        f=frame_result(r,.65)
        frame_rows.append({k:r[k] for k in ('test_index','subject_id','activity','frame_id','gt_class','processed_image')}|{
            'reason':f['reason'],'predictions':f['detections'],'both_classes':f['both_classes'],
            'fall_false_alert_frame':f['fall_false_alert_frame'],'fall_no_alert_frame':f['fall_no_alert_frame'],
            **{f'{name}_{k}':f[k][c] for c,name in enumerate(('nofall','fall')) for k in ('tp','fp','fn')}})
    write_csv(destination/'all_frames.csv',frame_rows)
    errors=[r for r in frame_rows if r['reason']!='correct'];write_csv(destination/'errors.csv',errors)
    aps,curves=calculate_ap(ap_records)
    subject_aps=[]
    for subject in ('9','10'):
        rows,_=calculate_ap([r for r in ap_records if r['subject_id']==subject])
        subject_aps.extend({'subject_id':subject,**r} for r in rows)
    write_csv(destination/'ap_by_class.csv',aps);write_csv(destination/'ap_by_subject.csv',subject_aps)
    save_json(destination/'pr_curve_data.json',curves)
    ap_summary={'map50':sum(r['ap50'] for r in aps)/len(aps),'map50_95':sum(r['ap50_95'] for r in aps)/len(aps),
                'classes':aps,'subjects':subject_aps,'confidence_floor':.001,'coordinate_protocol':'original_unrounded_labels',
                'threshold_optimization_performed':False}
    save_json(destination/'ap_metrics.json',ap_summary)
    cm=detection_confusion(records)
    if sum(row[0] for row in cm)!=3088 or sum(row[1] for row in cm)!=1542:raise ValueError('Confusion GT totals differ')
    save_json(destination/'confusion_matrix.json',{'matrix':cm,'axis':'predicted rows / true columns','classes':['nofall','fall','background'],
        'confidence':.65,'iou':.5,'iou_comparison':'>=','matching':'class-agnostic highest IoU','background_background':'not a true-negative count'})
    # Figures use fixed operating point or AP integration; no F1/threshold search.
    fig,ax=plt.subplots(figsize=(9,4.8));x=np.arange(3)
    for cls,shift,color in [('nofall',-.18,'#4a72a2'),('fall',.18,'#ca7656')]:
        vals=[overall[cls][key]*100 if overall[cls][key] is not None else 0 for key in ('precision','recall','f1')]
        bars=ax.bar(x+shift,vals,.34,label=cls,color=color);ax.bar_label(bars,fmt='%.2f%%',padding=3)
    ax.set(xticks=x,xticklabels=['Precision','Recall','F1'],ylim=(0,112),ylabel='%',title='Test Subject 9–10 | confidence 0,65; IoU ≥ 0,50');ax.legend()
    fig.tight_layout();fig.savefig(destination/'01_fixed_metrics.png',dpi=160);plt.close(fig)
    baseline=read(Path(plan['stage56'])/'final_analysis.json')['selected']
    fig,axs=plt.subplots(1,2,figsize=(11.2,4.8));grouped=[baseline,*subjects];x=np.arange(3)
    for ax,key,title in zip(axs,('precision','recall'),('Precision riêng lớp fall','Recall riêng lớp fall')):
        vals=[g['fall'][key]*100 if g['fall'][key] is not None else 0 for g in grouped]
        bars=ax.bar(x,vals,color=['#9aa5b5','#498f83','#587da5']);ax.bar_label(bars,fmt='%.2f%%',padding=3)
        ax.set(xticks=x,xticklabels=['S8 — validation','S9 — test','S10 — test'],ylim=(0,112),title=title)
    fig.suptitle('Khác biệt giữa người: cùng cấu hình, các tập có số ảnh và phân phối khác nhau')
    fig.tight_layout();fig.savefig(destination/'02_subject_comparison.png',dpi=160);plt.close(fig)
    fig,ax=plt.subplots(figsize=(6.7,5.5));data=np.asarray(cm);im=ax.imshow(data,cmap='Blues')
    for i in range(3):
        for j in range(3):ax.text(j,i,'—' if (i,j)==(2,2) else str(cm[i][j]),ha='center',va='center',fontsize=15,color='white' if data[i,j]>data.max()/2 else '#16314b')
    ax.set(xticks=range(3),yticks=range(3),xticklabels=['nofall','fall','background'],yticklabels=['nofall','fall','background'],
           xlabel='Nhãn thật',ylabel='Dự đoán',title='Ma trận detection | ghép không xét lớp\nconfidence >0,65; IoU ≥0,50')
    fig.colorbar(im,ax=ax,shrink=.8);fig.tight_layout();fig.savefig(destination/'03_confusion.png',dpi=160);plt.close(fig)
    fig,axs=plt.subplots(1,2,figsize=(11,4.8))
    for r,color in zip(aps,('#4a72a2','#ca7656')):
        cls=r['class'];axs[0].plot(curves['recall'],curves['precision_at_iou50'][cls],color=color,label=f"{cls}: AP50={r['ap50']*100:.2f}%")
        axs[1].plot([.5+.05*k for k in range(10)],[r[f'ap_iou_{(50+5*k)/100:.2f}']*100 for k in range(10)],'o-',color=color,label=cls)
    axs[0].set(xlim=(0,1.01),ylim=(0,1.03),xlabel='Recall',ylabel='Precision',title='Đường Precision–Recall tại IoU 0,50')
    axs[1].set(ylim=(0,105),xlabel='IoU yêu cầu',ylabel='AP (%)',title='AP khi yêu cầu bbox khớp chặt hơn')
    for ax in axs:ax.legend();ax.grid(alpha=.16)
    fig.suptitle('AP từ cùng lượt model | không chọn confidence mới trên test');fig.tight_layout();fig.savefig(destination/'04_ap_localization.png',dpi=160);plt.close(fig)
    fig,axs=plt.subplots(1,2,figsize=(12,6.2),sharey=True);y=np.arange(len(activities))
    for ax,key,title,color in zip(axs,('fp','fn'),('Fall báo sai (FP)','Fall bỏ sót (FN)'),('#ca7656','#587da5')):
        vals=[g['fall'][key] for g in activities];bars=ax.barh(y,vals,color=color);ax.bar_label(bars,padding=3)
        ax.set(title=title,xlim=(0,max(vals,default=0)*1.15+2),xlabel='Số lượng');ax.xaxis.set_major_locator(MaxNLocator(integer=True));ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True)
    axs[0].set_yticks(y,[f"{g['activity']} (n={g['images']})" for g in activities]);axs[0].invert_yaxis()
    fig.suptitle('Lỗi test theo hoạt động | số lượng, không phải tỷ lệ hay số sự kiện')
    fig.tight_layout();fig.savefig(destination/'05_activity_errors.png',dpi=160);plt.close(fig)
    # Deterministic evidence selection fixed in test_plan.json.
    selected=[];used=set()
    def add(r,reason):
        if r['processed_image'] not in used and len(selected)<16:
            selected.append((r,reason));used.add(r['processed_image'])
    for subject in ('9','10'):
        group=[r for r in records if r['subject_id']==subject]
        for reason in ('no_detection','wrong_class','localization_below_iou','matched_with_extra_boxes'):
            r=next((r for r in group if frame_result(r,.65)['reason']==reason),None)
            if r:add(r,'first '+reason+' in subject')
    for subject in ('9','10'):
        for activity in sorted({r['activity'] for r in records}):
            r=next((r for r in records if r['subject_id']==subject and r['activity']==activity and frame_result(r,.65)['fall_false_alert_frame']),None)
            if r:add(r,'first false-fall frame in subject/activity')
    if not selected:
        for subject in ('9','10'):
            for cls in (0,1):add(next(r for r in records if r['subject_id']==subject and r['gt_class']==cls),'success example; no errors')
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',16);gallery=[]
    for page,offset in enumerate(range(0,len(selected),4),1):
        subset=selected[offset:offset+4];sheet=Image.new('RGB',(1440,570*((len(subset)+1)//2)),'#f4f6f9');draw=ImageDraw.Draw(sheet)
        for i,(r,selection_reason) in enumerate(subset):
            with Image.open(dataset/r['processed_image']) as im:frame=im.convert('RGB')
            d=ImageDraw.Draw(frame);d.rectangle(r['gt_bbox'],outline='#00ed55',width=3)
            for p in r['predictions']:d.rectangle(p['bbox'],outline='#ff4444' if p['class']==1 else '#35b2ff',width=3)
            x,y=(i%2)*720,(i//2)*570;sheet.paste(frame,(x,y));f=frame_result(r,.65)
            preds=', '.join(f"{('nofall','fall')[p['class']]} {p['confidence']:.4f}" for p in r['predictions']) or 'khong co detection'
            for line,text in enumerate((f"S{r['subject_id']} | {r['activity']} | {r['frame_id']}",
                f"GT={('nofall','fall')[r['gt_class']]} | {f['reason']}",preds)):
                draw.text((x+10,y+486+line*23),text,font=font,fill='#15324a')
            gallery.append({k:r[k] for k in ('subject_id','activity','frame_id','gt_class','processed_image')}|{
                'reason':f['reason'],'selection_reason':selection_reason,'page':f'06_examples_{page:02}.jpg'})
        sheet.save(destination/f'06_examples_{page:02}.jpg',quality=93)
    save_json(destination/'gallery_index.json',gallery)
    info={'status':'complete','primary':overall,'subjects':subjects,'ap':ap_summary,'confusion':cm,
        'group_totals_reconciled':True,'all_frame_rows':len(frame_rows),'error_frame_rows':len(errors),
        'gallery_panels':len(gallery),'gallery_pages':(len(gallery)+3)//4,'plots':5,'guard':guard,
        'capture_hashes_verified':True,'threshold_optimization_performed':False}
    save_json(destination/'analysis_verification.json',info)
    print(json.dumps({k:v for k,v in info.items() if k not in ('ap','subjects')},indent=2),flush=True)
    print(json.dumps({'ap':ap_summary,'subjects':subjects},indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);build(p.parse_args())
