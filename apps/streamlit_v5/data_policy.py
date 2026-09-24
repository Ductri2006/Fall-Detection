"""Development provenance and a strict guard for FUTURE split manifests."""
import hashlib
import json
import os
from pathlib import Path


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def validate_splits(records):
    """Reject incomplete identity, shared identities/events, bytes or ancestors.

    Metadata must be independently audited. This does not detect mislabeled
    identities or visually similar re-encodings with missing lineage.
    """
    seen = {}
    for r in records:
        split = r['split']
        if split not in {'train', 'validation', 'test'}:
            raise ValueError('Unrecognized split')
        for field in ('subject_id', 'session_id', 'event_id', 'sha256', 'source_sha256'):
            if not r.get(field) or r[field] in {'unknown', 'unverified'}:
                raise ValueError(f'Missing audited {field}')
            value = str(r[field])
            # Raw and derived files share one namespace for source ancestry.
            key = ('content' if field in {'sha256', 'source_sha256'} else field, value)
            if key in seen and seen[key] != split:
                raise ValueError(f'Data leakage across {seen[key]} / {split}: {field}')
            seen[key] = split
        if r.get('used_for_development') and split == 'test':
            raise ValueError('Previously inspected development data cannot become fresh test')
    return True


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def development_lineage(source_hash):
    root = Path(os.environ.get('V5_SAMPLE_DIR',
                               str(Path(__file__).resolve().parent / 'samples')))
    audit_path = root / 'pilot_audit.json'
    if not audit_path.is_file():
        return {'event_group':'upload_'+source_hash,'original_source_sha256':source_hash,
                'all_camera_views_development':None,'is_resampled_preview':False}
    audit = json.loads(audit_path.read_text(encoding='utf-8'))
    for item in audit['archives']:
        group = item['file'].split('-cam0')[0]
        preview = root/f'{group}-cam0-preview.mp4'
        if source_hash == item['sha256'] or (preview.exists() and source_hash == sha256(preview)):
            return {'event_group':group, 'original_source_sha256':item['sha256'],
                    'all_camera_views_development':True, 'is_resampled_preview':source_hash != item['sha256']}
    return {'event_group':'upload_'+source_hash,'original_source_sha256':source_hash,
            'all_camera_views_development':None,'is_resampled_preview':False}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Validate an independently audited train/validation/test manifest')
    parser.add_argument('manifest',type=Path)
    args = parser.parse_args()
    validate_splits(json.loads(args.manifest.read_text(encoding='utf-8')))
    print('PASS: supplied identity/event/content/lineage metadata is disjoint. Metadata truth is not independently verified by this command.')
