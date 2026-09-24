"""Build final stage 5.6 tables, scientific plots and replay-backed evidence."""
from __future__ import annotations
import argparse
import csv
import json
import os
from pathlib import Path

from ai_pipeline.src.detection.analysis_metrics import summarize, flatten_summary, frame_result
from ai_pipeline.src.detection.tuning_report import load_records, write_csv
from ai_pipeline.src.detection.baseline_analyze import digest, save_json, install_guard


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def build(args):
    parent, geometry, replay, out = args.parent, args.geometry, args.replay, args.output
    ps, gs, verification = read(parent/'status.json'), read(geometry/'status.json'), read(replay/'verification.json')
    if ps['status'] != 'complete' or gs['status'] != 'complete' or not gs['promoted']:
        raise ValueError('Experiments must be complete and promoted')
    if verification['status'] != 'complete' or not verification['exact_predictions'] or verification['replayed_frames'] != 2125:
        raise ValueError('A complete exact replay is required')
    repo = Path(ps['baseline_run']).parents[2]
    dataset = Path(ps['dataset_root'])
    if out.resolve().is_relative_to(repo.resolve()):
        raise ValueError('Report output must be outside repo')
    out.mkdir(parents=True, exist_ok=False)
    guard = install_guard(repo, dataset)
    old = read(Path(ps['previous_analysis'])/'completion_verification.json')
    protected = {**old['frozen_source_files'], **old['new_project_files'], **ps['protected_after']}
    for path, expected in protected.items():
        if digest(path) != expected:
            raise ValueError(f'Protected source changed: {path}')
    lib = repo/'.venv/Lib/site-packages/ultralytics'
    for path, expected in old['library_source_hashes'].items():
        if digest(lib/path) != expected:
            raise ValueError(f'Installed library source changed: {path}')
    profile = repo/'ai_pipeline/configs/caucafall_inference_frozen.json'
    if digest(profile) != verification['config_sha256']:
        raise ValueError('Installed config differs from replay')
    os.environ.update(YOLO_CONFIG_DIR=str(args.runtime/'ultralytics_settings'),
                      MPLCONFIGDIR=str(args.runtime/'matplotlib_cache'), YOLO_OFFLINE='true', YOLO_AUTOINSTALL='false')
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    from matplotlib.patches import Rectangle
    from ultralytics.utils.metrics import ap_per_class
    from ultralytics.data.augment import LetterBox
    from ai_pipeline.src.detection.aligned_predictor import aligned_letterbox
    from PIL import Image, ImageDraw, ImageFont
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10, 'axes.spines.top':False,'axes.spines.right':False})
    cutoffs = [.5,.65,.7]
    baseline = load_records(parent/'val_multi/predictions.jsonl',ps['prediction_hashes']['val_multi'])
    default = {t:load_records(parent/f'predict_single/predictions_conf_{t}.jsonl',ps['direct_prediction_hashes']['predict_single'][str(t)]) for t in cutoffs}
    aligned = {t:load_records(geometry/f'predictions_conf_{t}.jsonl',gs['prediction_hashes'][str(t)]) for t in cutoffs}
    summaries = []
    for name in ('val_multi','predict_single','predict_validation_aligned'):
        for t in cutoffs:
            group = baseline if name=='val_multi' else (default if name=='predict_single' else aligned)[t]
            summaries.append({'variant':name, **summarize(group,t)})
    selected = next(s for s in summaries if s['variant']=='predict_validation_aligned' and s['confidence']==.65)
    expected = read(geometry/'decision.json')['candidate']
    if selected != expected:
        raise ValueError('Final recomputation differs from promoted decision')
    save_json(out/'operating_points.json',summaries)
    write_csv(out/'operating_points.csv',[flatten_summary(s) for s in summaries])
    final = aligned[.65]
    activities = sorted({r['activity'] for r in final})
    activity_summaries = [{'activity':a,**summarize([r for r in final if r['activity']==a],.65)} for a in activities]
    for label in ('fall','nofall'):
        for counter in ('tp','fp','fn'):
            if sum(s[label][counter] for s in activity_summaries)!=selected[label][counter]:
                raise ValueError('Activity subtotals differ')
    write_csv(out/'per_activity.csv',[flatten_summary(s) for s in activity_summaries])
    all_rows=[]
    for r in final:
        f=frame_result(r,.65)
        all_rows.append({k:r[k] for k in ('frame_id','activity','gt_class','processed_image')} | {
            'reason':f['reason'], **{f'{name}_{k}':f[k][c] for c,name in enumerate(('nofall','fall')) for k in ('tp','fp','fn')},
            'both_classes':f['both_classes']})
    write_csv(out/'all_frames.csv',all_rows)
    errors=[r for r in all_rows if r['reason']!='correct']
    write_csv(out/'remaining_errors.csv',errors)
    # AP for both predictors uses the SAME original, unrounded-label coordinate protocol.
    ap_rows=[]
    for name,records in (
        ('predict_single',load_records(parent/'predict_single/predictions.jsonl',ps['prediction_hashes']['predict_single'])),
        ('predict_validation_aligned',load_records(geometry/'predictions_conf_0.001.jsonl',gs['prediction_hashes']['0.001']))):
        flags,scores,classes=[],[],[]
        for r in records:
            predictions=r['predictions'];matches=[]
            for threshold in np.linspace(.5,.95,10):
                compatible=[i for i,p in enumerate(predictions) if p['class']==r['gt_class'] and p['iou']>=threshold]
                matches.append(max(compatible,key=lambda i:predictions[i]['iou']) if compatible else None)
            for i,p in enumerate(predictions):
                flags.append([i==m for m in matches]);scores.append(p['confidence']);classes.append(p['class'])
        m=ap_per_class(np.asarray(flags,dtype=bool).reshape(-1,10),np.asarray(scores),np.asarray(classes),
                       np.asarray([r['gt_class'] for r in records]),plot=False,names={0:'nofall',1:'fall'})
        for i,c in enumerate(m[6]):
            ap_rows.append({'variant':name,'class':('nofall','fall')[int(c)],'ap50':float(m[5][i,0]),
                            'ap50_95':float(m[5][i].mean()),'matching_space':'original_unrounded_label'})
    write_csv(out/'ap_original_coordinates.csv',ap_rows)
    # Plot 1: actual resize / padding geometry, dimensions are width x height.
    probe=np.full((480,720,3),200,dtype=np.uint8)
    measured=[]
    for padded in (LetterBox(new_shape=(640,640),auto=True,stride=32)(image=probe),aligned_letterbox(probe)[0]):
        yy,xx=np.where(np.all(padded==200,axis=2))
        measured.append((padded.shape[1],padded.shape[0],int(yy.max()-yy.min()+1),int(xx.min()),int(yy.min())))
    save_json(out/'measured_preprocessing_geometry.json',{'default':measured[0],'aligned':measured[1],
        'fields':['tensor_width','tensor_height','content_height','pad_left','pad_top'],'probe':'720x480 BGR constant color through actual transforms'})
    fig,axs=plt.subplots(1,2,figsize=(11,4.6))
    for ax,label,dimensions,color in zip(axs,
        ('Predict mặc định','Predict đã căn chỉnh'),measured,('#db8742','#238879')):
        w,h,content_h,pad_left,pad_top=dimensions
        ax.add_patch(Rectangle((0,0),w,h,facecolor='#e3e7ed',edgecolor='#273f54',linewidth=1.5))
        ax.add_patch(Rectangle((pad_left,pad_top),640,content_h,facecolor=color,alpha=.85))
        ax.text(w/2,h/2,f'Nội dung: 640 × {content_h}\nTensor: {w} × {h}',ha='center',va='center',color='white',fontsize=13)
        ax.set(xlim=(-25,700),ylim=(485,-35),aspect='equal',title=label);ax.axis('off')
    fig.suptitle('Cùng ảnh gốc 720 × 480: kích thước nội dung và phần đệm khác nhau',fontsize=13)
    fig.text(.5,.04,'Đơn vị: pixel; rộng × cao. Xám = phần đệm. Bản căn chỉnh khớp pixel với loader trên 2.125/2.125 ảnh.',ha='center',fontsize=10)
    fig.tight_layout(rect=(0,.08,1,.93));fig.savefig(out/'01_preprocessing.png',dpi=160);plt.close(fig)
    # Plot 2: threshold tradeoffs, the validation reference often overlaps aligned.
    fig,axs=plt.subplots(2,2,figsize=(11.5,7.2))
    series=[('val_multi','Validation tham chiếu','#436a9b','--'),('predict_single','Predict mặc định','#da8745','-'),
            ('predict_validation_aligned','Predict đã căn chỉnh','#188775','-')]
    for name,label,color,style in series:
        group=[s for s in summaries if s['variant']==name]
        data=[[s['fall']['fp'] for s in group],[s['fall']['fn'] for s in group],
              [s['nofall']['fn'] for s in group],[s['macro_f1']*100 for s in group]]
        for ax,values in zip(axs.flat,data):
            ax.plot(cutoffs,values,marker='o' if name!='val_multi' else 's',linestyle=style,label=label,color=color,
                    markersize=7 if name=='val_multi' else 4,linewidth=1.8)
            ax.axvline(.65,color='#666666',linestyle=':',alpha=.3)
    for i,(ax,title) in enumerate(zip(axs.flat,('Dự đoán fall báo sai (FP)','Nhãn fall bị bỏ sót (FN)','Nhãn nofall bị bỏ sót (FN)','Macro F1 hai lớp (%)'))):
        ax.set(title=title,xlabel='Ngưỡng confidence',xticks=cutoffs);ax.grid(alpha=.16)
        if i<3:ax.set_ylim(bottom=0);ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        else:ax.set_ylim(97,99)
    axs[0,0].legend(fontsize=9)
    fig.suptitle('Đánh đổi khi tăng ngưỡng | Subject 8, ghép đúng lớp và IoU ≥ 0,50',fontsize=13)
    fig.tight_layout();fig.savefig(out/'02_threshold_tradeoff.png',dpi=160);plt.close(fig)
    # Plot 3: hold threshold fixed to isolate pipeline change.
    fig,ax=plt.subplots(figsize=(9,4.7));x=np.arange(3)
    for name,label,shift,color in [('predict_single','Mặc định',-.18,'#da8745'),('predict_validation_aligned','Đã căn chỉnh',.18,'#188775')]:
        row=next(s for s in summaries if s['variant']==name and s['confidence']==.65)
        bars=ax.bar(x+shift,[row['fall']['fp'],row['fall']['fn'],row['nofall']['fn']],.34,label=label,color=color)
        ax.bar_label(bars,padding=3)
    ax.set(xticks=x,xticklabels=['Fall báo sai (FP)','Fall bỏ sót (FN)','Nofall bỏ sót (FN)'],ylim=(0,78),ylabel='Số lượng',
           title='Cùng checkpoint và confidence 0,65: hiệu quả của căn chỉnh pipeline')
    ax.legend();ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    fig.tight_layout();fig.savefig(out/'03_fixed_threshold.png',dpi=160);plt.close(fig)
    # Plot 4: remaining errors with denominators visible.
    fig,axs=plt.subplots(1,2,figsize=(12.3,5.8),sharey=True);y=np.arange(len(activities))
    for ax,cls,metric,title,color in zip(axs,('fall','nofall'),('fp','fn'),
        ('Dự đoán fall báo sai (FP)','Nhãn nofall chưa ghép đúng (FN)'),('#cc684f','#526eae')):
        vals=[s[cls][metric] for s in activity_summaries]
        bars=ax.barh(y,vals,color=color);ax.bar_label(bars,padding=4)
        ax.set(title=title,xlim=(0,max(vals)+4),xlabel='Số lượng');ax.xaxis.set_major_locator(MaxNLocator(integer=True));ax.grid(axis='x',alpha=.15)
        ax.set_axisbelow(True)
    axs[0].set_yticks(y,[f"{a} (n={s['images']})" for a,s in zip(activities,activity_summaries)]);axs[0].invert_yaxis()
    fig.suptitle('Lỗi còn lại theo hoạt động | bản đã chốt, confidence 0,65')
    fig.tight_layout();fig.savefig(out/'04_activity_errors.png',dpi=160);plt.close(fig)
    # Plot 5: AP across confidence, same matching geometry for both predictors.
    fig,axs=plt.subplots(1,2,figsize=(10,4.7));x=np.arange(2)
    for ax,key,title in zip(axs,('ap50','ap50_95'),('AP50 (%)','AP50–95 (%)')):
        for name,label,shift,color in [('predict_single','Mặc định',-.18,'#da8745'),('predict_validation_aligned','Đã căn chỉnh',.18,'#188775')]:
            vals=[next(r[key] for r in ap_rows if r['variant']==name and r['class']==cls)*100 for cls in ('nofall','fall')]
            bars=ax.bar(x+shift,vals,.34,color=color,label=label);ax.bar_label(bars,fmt='%.2f',padding=3,fontsize=9)
        ax.set(xticks=x,xticklabels=['nofall','fall'],ylim=(0,110),title=title);ax.legend(fontsize=9)
    fig.suptitle('AP tính trên tọa độ ảnh gốc; dùng toàn dải confidence > 0,001')
    fig.tight_layout();fig.savefig(out/'05_ap_comparison.png',dpi=160);plt.close(fig)
    # Plot 6: fresh-process latency, excludes file decoding and downstream stages.
    fig,ax=plt.subplots(figsize=(9.5,4.7));keys=['preprocess','inference','postprocess','call_ms'];x=np.arange(4)
    for stat,label,shift,color in [('median','Trung vị',-.18,'#188775'),('p95','P95',.18,'#5275a4')]:
        bars=ax.bar(x+shift,[verification['latency_ms'][k][stat] for k in keys],.34,label=label,color=color)
        ax.bar_label(bars,fmt='%.2f',padding=3)
    ax.set(xticks=x,xticklabels=['Tiền xử lý','Model','Hậu xử lý','Toàn lời gọi'],ylabel='Mili giây / frame',
           title='Suy luận offline trên RTX 3050 Laptop | 2.105 frame sau warmup')
    ax.set_ylim(0,max(verification['latency_ms'][k]['p95'] for k in keys)*1.25);ax.legend()
    fig.tight_layout();fig.savefig(out/'06_latency.png',dpi=160);plt.close(fig)
    # Evidence sheets: rank deterministic changed frames, then cover residual reasons.
    lookup={r['processed_image']:r for r in default[.65]}
    differences=[]
    for r in final:
        a,b=frame_result(lookup[r['processed_image']],.65),frame_result(r,.65)
        if (a['tp'],a['fp'],a['fn']) != (b['tp'],b['fp'],b['fn']):
            differences.append({'frame_id':r['frame_id'],'activity':r['activity'],'processed_image':r['processed_image'],
                'old_reason':a['reason'],'new_reason':b['reason'],'fall_fn_reduction':a['fn'][1]-b['fn'][1],
                'fall_fp_reduction':a['fp'][1]-b['fp'][1]})
    write_csv(out/'changed_frames_same_threshold.csv',differences)
    prioritized=sorted(differences,key=lambda r:(-r['fall_fn_reduction'],-r['fall_fp_reduction'],r['activity'],r['frame_id']))[:6]
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',17)
    final_lookup={r['processed_image']:r for r in final}
    def annotate(r):
        with Image.open(dataset/r['processed_image']) as im:frame=im.convert('RGB')
        d=ImageDraw.Draw(frame);d.rectangle(r['gt_bbox'],outline='#00ff66',width=3)
        for p in r['predictions']:
            if p['confidence']>.65:
                d.rectangle(p['bbox'],outline='#ff5050' if p['class']==1 else '#29b8ff',width=3)
        return frame
    def description(r):
        predictions=[f"{('nofall','fall')[p['class']]} {p['confidence']:.4f}" for p in r['predictions'] if p['confidence']>.65]
        return ', '.join(predictions) if predictions else 'khong co detection'
    gallery=[]
    for page,offset in enumerate(range(0,len(prioritized),3),1):
        items=prioritized[offset:offset+3];sheet=Image.new('RGB',(1440,len(items)*565),'#f4f6f9');d=ImageDraw.Draw(sheet)
        for row,item in enumerate(items):
            for col,(name,r) in enumerate((('MAC DINH',lookup[item['processed_image']]),('DA CAN CHINH',final_lookup[item['processed_image']]))):
                x,y=col*720,row*565;sheet.paste(annotate(r),(x,y))
                for line,text in enumerate((f"{name} | {r['activity']} | {r['frame_id']}",
                    f"GT={('nofall','fall')[r['gt_class']]} | {frame_result(r,.65)['reason']}",description(r))):
                    d.text((x+10,y+486+line*23),text,font=font,fill='#16314b')
            gallery.append({**item,'page':f'07_changed_examples_{page:02}.jpg'})
        sheet.save(out/f'07_changed_examples_{page:02}.jpg',quality=93)
    residual=[]
    predicates=[lambda r:frame_result(r,.65)['fn'][1]>0,
        lambda r:frame_result(r,.65)['fp'][1]>0 and r['activity']=='Kneel',
        lambda r:frame_result(r,.65)['fp'][1]>0 and r['activity']=='Sit down',
        lambda r:frame_result(r,.65)['reason']=='localization_below_iou']
    for pred in predicates:
        match=next((r for r in final if pred(r) and r not in residual),None)
        if match:residual.append(match)
    sheet=Image.new('RGB',(1440,565*2),'#f4f6f9');d=ImageDraw.Draw(sheet)
    for i,r in enumerate(residual):
        x,y=(i%2)*720,(i//2)*565;sheet.paste(annotate(r),(x,y))
        for line,text in enumerate((f"{r['activity']} | {r['frame_id']} | GT={('nofall','fall')[r['gt_class']]}",
            frame_result(r,.65)['reason'],description(r))):d.text((x+10,y+486+line*23),text,font=font,fill='#16314b')
    sheet.save(out/'08_remaining_examples.jpg',quality=93)
    save_json(out/'gallery_index.json',{'changed':gallery,'remaining':[{k:r[k] for k in ('frame_id','activity','processed_image','gt_class')} for r in residual]})
    output={'status':'analysis_complete','selected':selected,'ap':ap_rows,'replay':verification,
        'remaining_fall_misses':[r for r in all_rows if r['fall_fn']], 'changed_frames_same_threshold':len(differences),
        'activities':activity_summaries,'protected_hashes_unchanged':True,'protected_file_count':len(protected),
        'library_source_hashes_unchanged':True,'library_files_verified':len(old['library_source_hashes']),
        'guard':guard,'gallery_panels':len(gallery)*2+len(residual),'plot_count':6,'test_images_used':0}
    save_json(out/'final_analysis.json',output)
    print(json.dumps({k:v for k,v in output.items() if k not in ('activities','replay')},indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('parent','geometry','replay','runtime','output'):p.add_argument('--'+name,type=Path,required=True)
    build(p.parse_args())
