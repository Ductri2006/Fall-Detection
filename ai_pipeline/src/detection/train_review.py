"""Read-only, deterministic review sheets of relevant TRAIN labels for stage 5.6."""
from __future__ import annotations
import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path
import sys

try:
    from .tuning_metrics import select_train_review, original_label
    from .baseline_analyze import digest, save_json
except ImportError:
    from tuning_metrics import select_train_review, original_label
    from baseline_analyze import digest, save_json


def install_review_guard(repo, dataset, selected):
    allowed = {(dataset / row[key]).resolve() for row in selected for key in ('processed_image', 'processed_label')}
    counts = {'blocked_writes': 0, 'blocked_data_reads': 0}
    def guard(event, args):
        if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(args[0])).resolve()
            mode, flags = args[1:]
            write = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (
                isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
            if write and path.is_relative_to(repo):
                counts['blocked_writes'] += 1
                raise PermissionError('Train review cannot mutate repository')
            if ((path.is_relative_to(dataset / 'images') or path.is_relative_to(dataset / 'labels')) and path not in allowed
                    or path.is_relative_to(repo / 'ai_pipeline/data/raw')):
                counts['blocked_data_reads'] += 1
                raise PermissionError('Review can open only the preselected TRAIN pairs')
        elif event in ('os.remove', 'os.rename', 'os.rmdir', 'os.mkdir'):
            for value in args[:2 if event == 'os.rename' else 1]:
                if isinstance(value, (str, bytes, os.PathLike)):
                    p = Path(os.fsdecode(value)).resolve()
                    if p.is_relative_to(repo) and not (event == 'os.mkdir' and p.is_dir()):
                        counts['blocked_writes'] += 1
                        raise PermissionError('Read-only review')
    sys.addaudithook(guard)
    return counts


def run(args):
    repo, dataset, out = args.repo.resolve(), args.dataset.resolve(), args.output.resolve()
    if out.is_relative_to(repo):
        raise ValueError('Review output must be outside protected repository')
    out.mkdir(parents=True, exist_ok=False)
    manifest = dataset / 'prepared_manifest.csv'
    before = digest(manifest)
    baseline = json.loads((args.baseline / 'baseline_report.json').read_text(encoding='utf-8'))
    if before != baseline['source_manifest_sha256']:
        raise ValueError('Manifest changed since baseline')
    with manifest.open(encoding='utf-8-sig', newline='') as f:
        all_rows = list(csv.DictReader(f))
    train = [r for r in all_rows if r['split'] == 'train']
    if len(train) != 13244 or Counter(r['class_ids'] for r in train) != {'0': 9101, '1': 4143}:
        raise ValueError('Unexpected training distribution')
    selected = select_train_review(all_rows)
    guard = install_review_guard(repo, dataset, selected)
    from PIL import Image, ImageDraw, ImageFont
    font_path = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts/arial.ttf'
    font = ImageFont.truetype(str(font_path), 17)
    titlefont = ImageFont.truetype(str(font_path), 22)
    samples = []
    for index, row in enumerate(selected):
        for key, hash_key in [('processed_image', 'image_sha256'), ('processed_label', 'label_sha256')]:
            if digest(dataset / row[key]) != row[hash_key]:
                raise ValueError('Sample hash mismatch')
        values = [float(v) for v in (dataset / row['processed_label']).read_text(encoding='utf-8-sig').split()]
        if int(values[0]) != int(row['class_ids']):
            raise ValueError('Label class mismatch')
        box = original_label(values)
        with Image.open(dataset / row['processed_image']) as im:
            im.load()
            if im.size != (720, 480):
                raise ValueError('Unexpected training image size')
        samples.append({**row, 'review_index': index+1, 'bbox_xyxy': box,
            'normalized_width': values[3], 'normalized_height': values[4],
            'box_aspect_width_over_height': values[3]*720/(values[4]*480),
            'review_page': f'train_review_{index//16+1:02}.jpg'})
    for offset in range(0, len(samples), 16):
        group = samples[offset:offset+16]
        sheet = Image.new('RGB', (1920, 60+390*((len(group)+3)//4)), '#f3f5f7')
        draw = ImageDraw.Draw(sheet)
        draw.text((20, 15), f'TRAIN ONLY — Stage 5.6 label review — page {offset//16+1} — green=nofall / red=fall', font=titlefont, fill='#10253b')
        for j, row in enumerate(group):
            with Image.open(dataset / row['processed_image']) as source:
                frame = source.convert('RGB').resize((480, 320))
            d = ImageDraw.Draw(frame)
            d.rectangle([v*2/3 for v in row['bbox_xyxy']], outline='#00ec58' if row['class_ids']=='0' else '#ff4545', width=3)
            x, y = (j%4)*480, 60+(j//4)*390
            sheet.paste(frame, (x, y))
            draw.text((x+8, y+324), f"#{row['review_index']} S{row['subject_id']} {row['activity']} / {row['frame_id']}", font=font, fill='#10253b')
            draw.text((x+8, y+347), f"GT={'nofall' if row['class_ids']=='0' else 'fall'} | {row['review_reason'][:48]}", font=font, fill='#10253b')
        sheet.save(out / f'train_review_{offset//16+1:02}.jpg', quality=91)
    for row in selected:
        if digest(dataset / row['processed_image']) != row['image_sha256'] or digest(dataset / row['processed_label']) != row['label_sha256']:
            raise ValueError('Sample modified during review')
    if digest(manifest) != before:
        raise ValueError('Manifest modified during review')
    save_json(out / 'review_index.json', samples)
    inventory = [{'subject_id': s, 'activity': a, 'class_id': c, 'images': n}
        for (s, a, c), n in sorted(Counter((r['subject_id'], r['activity'], r['class_ids']) for r in train).items())]
    save_json(out / 'train_inventory.json', inventory)
    save_json(out / 'review_status.json', {'status': 'complete', 'selection': '3 temporal quartiles of Kneel/Sit down + before/first/middle fall for each train subject/activity',
        'sample_count': len(samples), 'subjects': sorted({r['subject_id'] for r in samples}),
        'class_counts': dict(Counter(r['class_ids'] for r in samples)), 'manifest_sha256': before,
        'full_train_metadata_count': len(train), 'train_images_decoded': len(samples),
        'test_images_used': 0, 'validation_images_used': 0, 'labels_modified': 0, 'guard': guard,
        'note': 'Sampling is targeted, not exhaustive label validation. Visual findings require separate human/agent review.'})
    print(f'Train review sheets ready: {len(samples)} samples', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('repo', 'dataset', 'baseline', 'output'):
        p.add_argument('--'+name, required=True, type=Path)
    run(p.parse_args())


if __name__ == '__main__':
    main()
