from pathlib import Path
import os
import sys
import tempfile
import threading
import time
import csv
import io
import json
import gzip
import hashlib
import shutil

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(PROJECT))
if os.name == 'nt' and sys.maxsize > 2**32:
    os.environ.setdefault('PROCESSOR_ARCHITECTURE', 'AMD64')
import cv2
import streamlit as st
import imageio_ffmpeg
from ai_pipeline.src.detection.frame_detector import FrameDetector, InferenceConfig
from pose_bridge import run_pose, run_pose_v2, run_pose_v5_multi
from pose_core import draw_pose
from data_policy import sha256, write_json
from temporal_runtime_v4 import TemporalV4Runtime
from temporal_runtime_v5 import TemporalV5Runtime
from multi_temporal_v5 import predict_tracks
from multi_observability_v5 import summarize_observability
from multi_video_render import render_multi_video

PROFILE = PROJECT / 'ai_pipeline/configs/caucafall_inference_frozen.json'
WEIGHTS = Path(os.environ.get('V5_FRAME_DETECTOR_FILE',
                              str(PROJECT / 'ai_pipeline/runs/step5_4_20260904_baseline_b8/train/weights/best.pt')))
ROOT.joinpath('runtime').mkdir(exist_ok=True)

@st.cache_resource
def detector():
    run = Path(tempfile.mkdtemp(prefix='model_', dir=ROOT / 'runtime'))
    return FrameDetector(WEIGHTS, InferenceConfig.from_file(PROFILE), runtime_dir=run / 'inference'), threading.Lock()

@st.cache_resource
def processing_lock():
    return threading.Lock()

@st.cache_resource
def temporal_model():
    return TemporalV4Runtime()

@st.cache_resource
def temporal_model_v5():
    return TemporalV5Runtime(allow_experimental=True)

def process_video(source, output, model, update, limit_seconds, pose_records=None):
    cap = cv2.VideoCapture(str(source))
    writer = None
    rows = []
    try:
        if not cap.isOpened():
            raise ValueError('Không mở được video. Hãy thử xuất video thành MP4 H.264.')
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not 0 < fps <= 240:
            raise ValueError('Video không có tốc độ khung hình hợp lệ.')
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        maximum = len(pose_records) if pose_records is not None else max(1, int(limit_seconds * fps))
        while len(rows) < maximum:
            ok, frame = cap.read()
            if not ok:
                break
            if writer is None:
                h, w = frame.shape[:2]
                writer = imageio_ffmpeg.write_frames(str(output), (w, h), fps=fps, codec='libx264', pix_fmt_in='rgb24', pix_fmt_out='yuv420p', macro_block_size=2, output_params=['-movflags', '+faststart'])
                writer.send(None)
            started = time.perf_counter()
            result = model.predict(frame) if model is not None else {'detections': ()}
            elapsed = (time.perf_counter() - started) * 1000
            detections = result['detections']
            fall = [d for d in detections if d.class_id == 1]
            score = max((d.confidence for d in fall), default=0)
            index = len(rows)
            rows.append({'frame': index, 'video_seconds': round(index / fps, 3), 'fall_boxes': len(fall), 'total_boxes': len(detections), 'max_fall_confidence': score, 'predict_ms': elapsed})
            if pose_records is not None:
                pose = pose_records[index]
                if pose['frame'] != index or (pose['height'],pose['width']) != frame.shape[:2]:
                    raise ValueError('Khung xương không khớp với khung hình video')
                rows[-1].update(video_seconds=pose['source_time_ms']/1000,
                    pose_present=pose['pose_present'], valid_joints=pose['valid_joints'],
                    key_joint_fraction=pose['key_joint_fraction'], quality=pose['quality'],
                    torso_angle_deg=pose['torso_angle_deg'], hip_y_normalized=pose['hip_y_normalized'],
                    pose_ms=pose['pose_ms'], timestamp_source=pose['timestamp_source'], segment=pose['segment'])
            for d in detections:
                x1, y1, x2, y2 = map(int, d.bbox_xyxy)
                color = (55, 65, 235) if d.class_id == 1 else (70, 190, 75)
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(frame, f'{d.label} {d.confidence:.2f}', (x1, max(22, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, .65, color, 2)
            if pose_records is not None:
                draw_pose(frame, pose)
            cv2.putText(frame, f"{rows[-1]['video_seconds']:.2f}s | {'frame prediction' if model else 'pose only'}", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, .65, (255, 255, 255), 2)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            writer.send(rgb)
            if index % 10 == 0:
                update(rgb, min((index + 1) / max(1, min(total, maximum)), 1), index + 1)
        if not rows:
            raise ValueError('Không giải mã được khung hình nào trong video.')
        if pose_records is not None and len(rows) != len(pose_records):
            raise ValueError('Video kết thúc trước khi ghép đủ dữ liệu khung xương')
        return rows, fps, total
    finally:
        cap.release()
        if writer is not None:
            writer.close()


def process_temporal_video(source, output, update, limit_seconds, pose_records, temporal_result):
    """Render label-free V4 decisions back onto the original video timeline."""
    cap = cv2.VideoCapture(str(source)); writer = None; rows = []
    ordered_poses = sorted(pose_records, key=lambda row: int(row['source_frame']))
    windows = temporal_result['windows']; alerts = temporal_result['alerts']
    latest_pose = None; pose_index = 0; window_index = -1
    try:
        if not cap.isOpened():
            raise ValueError('Không mở được video. Hãy thử xuất video thành MP4 H.264.')
        fps = float(cap.get(cv2.CAP_PROP_FPS)); total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not 0 < fps <= 240:
            raise ValueError('Video không có tốc độ khung hình hợp lệ.')
        maximum = max(1, min(total, int(limit_seconds * fps)))
        for index in range(maximum):
            ok, frame = cap.read()
            if not ok: break
            if writer is None:
                h, w = frame.shape[:2]
                writer = imageio_ffmpeg.write_frames(str(output), (w, h), fps=fps, codec='libx264',
                    pix_fmt_in='rgb24', pix_fmt_out='yuv420p', macro_block_size=2,
                    output_params=['-movflags', '+faststart'])
                writer.send(None)
            # Carry the newest causal pose sample forward to the source frame.
            # Using <= keeps the overlay aligned even if a decoder skips a frame.
            while pose_index < len(ordered_poses) and int(ordered_poses[pose_index]['source_frame']) <= index:
                latest_pose = ordered_poses[pose_index]
                pose_index += 1
            video_ms = index / fps * 1000
            while window_index + 1 < len(windows) and windows[window_index + 1]['end_ms'] <= video_ms + 1e-6:
                window_index += 1
            current = windows[window_index] if window_index >= 0 else None
            active_alert = next((a for a in reversed(alerts) if a['end_ms'] <= video_ms < a['end_ms'] + 2500), None)
            if latest_pose is not None: draw_pose(frame, latest_pose)
            if active_alert:
                label, color = 'CANH BAO TE NGA', (40, 40, 235)
            elif current is None:
                label, color = 'Dang thu thap 2 giay ngu canh', (235, 180, 40)
            elif not current['quality_ok']:
                label, color = 'Khong du du lieu khung xuong', (60, 170, 235)
            else:
                label, color = 'Dang theo doi', (70, 190, 75)
            score_text = '' if current is None else f" | diem {current['score']:.3f}"
            cv2.rectangle(frame, (0, 0), (frame.shape[1], 52), (20, 20, 20), -1)
            cv2.putText(frame, f"{video_ms/1000:.2f}s | {label}{score_text}", (12, 34),
                cv2.FONT_HERSHEY_SIMPLEX, .72, color, 2)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB); writer.send(rgb)
            rows.append({'frame': index, 'video_seconds': video_ms/1000,
                         'temporal_score': None if current is None else current['score'],
                         'decision': 'warmup' if current is None else current['decision'],
                         'key_joint_fraction': 0 if latest_pose is None else latest_pose['key_joint_fraction'],
                         'torso_angle_deg': None if latest_pose is None else latest_pose['torso_angle_deg'],
                         'segment': None if latest_pose is None else latest_pose['segment']})
            if index % 10 == 0:
                update(rgb, min((index+1)/maximum, 1), index+1)
        if not rows: raise ValueError('Không giải mã được khung hình nào trong video.')
        return rows, fps, total
    finally:
        cap.release()
        if writer is not None: writer.close()

st.set_page_config(page_title='Thử video • Phát hiện té ngã', page_icon='🎥', layout='wide')
st.title('🎥 Thử nhận diện té ngã trên video')
st.write('Thử nhận diện chuyển động theo chuỗi khung xương trên video.')
st.info('V5 dùng 2 giây chuyển động khung xương và ba mô hình kiểm tra chéo theo người. V5 vẫn là mô hình nghiên cứu: kiểm chứng kỹ thuật đạt nhưng chưa qua cổng báo động giả để triển khai thực tế.')
with st.sidebar:
    st.subheader('Cấu hình nghiên cứu')
    st.write('Temporal V5 · ensemble 3 fold theo người')
    st.write('Cửa sổ 2 giây · 15 Hz · cảnh báo duy trì')
    st.caption('V5: 404/404 kiểm tra kỹ thuật đạt; 18,43 cảnh báo sai/giờ SAFER nên chưa được phép triển khai.')
    mode = st.radio('Chế độ phân tích', ['V5 theo từng người (thử nghiệm)', 'Nhận diện chuỗi V5 (thử nghiệm)', 'Nhận diện chuỗi V4 (đã thất bại locked test)', 'YOLO + khung xương (cũ)', 'Chỉ khung xương', 'Chỉ YOLO'])
    st.caption('V5 theo từng người dùng cùng trọng số và đặc trưng V5; lớp tìm người và theo dõi là phần thử nghiệm mới, tối đa 4 khung xương mỗi lần lấy mẫu.')
    seconds = st.number_input('Xử lý tối đa bao nhiêu giây đầu?', 1, 600, 60)
    st.caption('Video được xử lý và lưu trên máy này. Video kết quả không có âm thanh và phát theo FPS danh nghĩa; biểu đồ pose dùng thời gian đọc từ nguồn, có ghi chú nếu phải ước lượng.')
    st.warning('Video xem tại demo được dùng để phát triển, không còn là tập kiểm thử độc lập. Chưa dùng giao diện này để chấm tập test đã giữ riêng.')

video_source = st.radio('Nguồn video', ['Video của bạn', 'Mẫu UR Fall'], horizontal=True)
if video_source == 'Video của bạn':
    upload = st.file_uploader('Kéo video vào đây (tối đa 200 MB)', type=['mp4', 'mov', 'avi', 'mkv', 'm4v'])
else:
    sample_files = {
        'fall-01 · Ngã mô phỏng · camera 0': 'fall-01-cam0-preview.mp4',
        'adl-01 · Sinh hoạt / hạ thấp người · camera 0': 'adl-01-cam0-preview.mp4',
    }
    sample = st.selectbox('Chọn mẫu để thử model', list(sample_files))
    sample_path = Path(os.environ.get('V5_SAMPLE_DIR', str(ROOT / 'samples'))) / sample_files[sample]
    st.caption('Hai mẫu dành cho phát triển, chưa phải tập đánh giá độc lập. Bản xem 30 FPS được chuyển từ chuỗi RGB gốc; dùng dữ liệu gốc và timestamp khi đánh giá chính thức.')
    st.markdown('[Nguồn: UR Fall Detection Dataset — Kwolek & Kępski (2014)](https://fenix.ur.edu.pl/~mkepski/ds/uf.html) · CC BY-NC-SA 4.0 · nghiên cứu phi thương mại.')
    upload = None
    if sample_path.is_file():
        upload = io.BytesIO(sample_path.read_bytes())
        upload.name = sample_path.name
        upload.size = sample_path.stat().st_size
    else:
        st.warning('Chưa tìm thấy video mẫu trong thư mục demo.')
if upload is None:
    st.session_state.pop('result', None)
    st.session_state.pop('selection_key', None)
if upload is not None:
    st.caption(f'Video đã chọn: {upload.name} · {upload.size / 1024**2:.1f} MB')
    st.video(upload)
    selection_key = (video_source, upload.name, hashlib.sha256(upload.getbuffer()).hexdigest(), mode, seconds)
    if st.session_state.get('selection_key') != selection_key:
        st.session_state.pop('result', None)
        st.session_state.selection_key = selection_key
    if st.button('Phân tích video', type='primary'):
        st.session_state.pop('result', None)
        preview = st.empty()
        progress = st.progress(0., text='Đang nạp mô hình…')
        try:
            lock = processing_lock()
            if not lock.acquire(blocking=False):
                st.warning('Máy đang xử lý một video khác. Vui lòng thử lại sau khi hoàn tất.')
            else:
                try:
                    if shutil.disk_usage(ROOT / 'runtime').free < 5 * 1024**3:
                        raise RuntimeError('Ổ đĩa còn dưới 5 GB trống; hãy dọn dung lượng trước khi xử lý thêm video.')
                    folder = Path(tempfile.mkdtemp(prefix='video_', dir=ROOT / 'runtime'))
                    source = folder / ('input' + Path(upload.name).suffix.lower())
                    source.write_bytes(upload.getbuffer())
                    write_json(folder/'development_use.json', {'data_role':'development_only',
                        'used_for_development':True, 'fresh_test_eligible':False,
                        'source_sha256':sha256(source), 'source_name':upload.name,
                        'event_group': sample.split(' · ')[0] if video_source == 'Mẫu UR Fall' else None,
                        'subject_id':None,'session_id':None,'mode':mode,'training_performed':False})
                    output = folder / 'result.mp4'
                    def update(rgb, fraction, count):
                        preview.image(rgb, caption=f'Đã xử lý {count} khung hình', width='stretch')
                        progress.progress(fraction, text=f'Đang xử lý · {count} khung hình')
                    pose_records, manifest_path, records_path, temporal_result = None, None, None, None
                    person_observability_path = None
                    multi_person = mode.startswith('V5 theo từng người')
                    temporal_mode = multi_person or mode.startswith('Nhận diện chuỗi V5') or mode.startswith('Nhận diện chuỗi V4')
                    if multi_person:
                        def pose_update(count):
                            progress.progress(0., text=f'Đang theo dõi từng người · {count} mẫu')
                        pose_records, manifest_path, records_path = run_pose_v5_multi(source, folder, seconds, pose_update)
                    elif temporal_mode:
                        def pose_update(count):
                            progress.progress(0., text=f'Đang trích xuất khung xương V2 · {count} mẫu')
                        pose_records, manifest_path, records_path = run_pose_v2(source, folder, seconds, pose_update)
                    elif mode != 'Chỉ YOLO':
                        def pose_update(count):
                            progress.progress(0., text=f'Đang trích xuất khung xương · {count} khung hình')
                        pose_records, manifest_path, records_path = run_pose(source, folder, seconds, pose_update)
                    if temporal_mode:
                        temporal_version = 'V5_multi' if multi_person else ('V5' if mode.startswith('Nhận diện chuỗi V5') else 'V4')
                        runtime = temporal_model_v5() if temporal_version in ('V5', 'V5_multi') else temporal_model()
                        if multi_person:
                            temporal_result = predict_tracks(runtime, pose_records, sha256(source))
                        else:
                            temporal_result = runtime.predict(pose_records, sha256(source))
                        temporal_result_path = folder/f'temporal_{temporal_version.lower()}_result.json'
                        write_json(temporal_result_path, temporal_result)
                        if multi_person:
                            pose_manifest = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
                            observations_path = Path(manifest_path).parent / pose_manifest['person_observations_file']
                            with gzip.open(observations_path, 'rt', encoding='utf-8') as observations_stream:
                                box_rows = [json.loads(line) for line in observations_stream]
                            person_observability = summarize_observability(box_rows, temporal_result['windows'])
                            person_observability_path = folder / 'person_observability_summary.json'
                            write_json(person_observability_path, person_observability)
                            rows, fps, total = render_multi_video(source, output, update, seconds, pose_records, temporal_result)
                        else:
                            rows, fps, total = process_temporal_video(source, output, update, seconds, pose_records, temporal_result)
                    else:
                        model = detector()[0] if mode != 'Chỉ khung xương' else None
                        rows, fps, total = process_video(source, output, model, update, seconds, pose_records)
                    st.session_state.result = {'output': str(output), 'rows': rows, 'fps': fps, 'total': total,
                        'name': upload.name, 'mode':mode,'pose_manifest':manifest_path,'pose_records':records_path,
                        'temporal_result': temporal_result,
                        'temporal_version': temporal_version if temporal_result is not None else None,
                        'multi_person': multi_person,
                        'person_observability_path': str(person_observability_path) if person_observability_path else None,
                        'temporal_result_path': str(temporal_result_path) if temporal_result is not None else None}
                    progress.progress(1., text='Hoàn tất')
                    preview.empty()
                finally:
                    lock.release()
        except Exception as exc:
            st.error(f'Chưa xử lý được video: {exc}')

if 'result' in st.session_state:
    r = st.session_state.result
    rows = r['rows']
    st.subheader('Kết quả: ' + r['name'])
    a, b, c = st.columns(3); a.metric('Khung hình đã xử lý', len(rows))
    is_temporal = r.get('temporal_result') is not None
    has_yolo = r.get('mode') in ('YOLO + khung xương (cũ)', 'Chỉ YOLO')
    if is_temporal:
        temporal = r['temporal_result']; valid = sum(w['quality_ok'] for w in temporal['windows'])
        b.metric('Sự kiện cảnh báo', len(temporal['alerts']))
        c.metric('Cửa sổ đủ chất lượng', f"{valid}/{len(temporal['windows'])}")
        st.caption('Một cảnh báo là kết quả của luật thời gian; nhiều khung hình màu đỏ vẫn chỉ thuộc cùng một cảnh báo. “Đang theo dõi” không phải cam kết an toàn.')
        if r.get('temporal_version') in ('V5', 'V5_multi'):
            st.warning('V5 là ứng viên development: chưa qua cổng báo động giả, chưa được dùng để khẳng định chất lượng thực tế hoặc phát cảnh báo an toàn.')
        if r.get('multi_person'):
            st.info('Mã N1, N2… là các đoạn theo dõi ẩn danh, không phải danh tính thật. Mã mới có thể xuất hiện khi người bị che khuất hoặc theo dõi không chắc chắn.')
            st.subheader('Theo dõi từng người')
            useful_tracks = [track for track in temporal['tracks'] if track['total_windows'] or track['alerts']]
            if useful_tracks:
                st.dataframe(useful_tracks, hide_index=True, width='stretch')
            else:
                st.write('Chưa có đoạn theo dõi nào đủ dài để chấm V5.')
            short_tracks = len(temporal['tracks']) - len(useful_tracks)
            if short_tracks:
                st.caption(f'{short_tracks} đoạn theo dõi quá ngắn để tạo cửa sổ 2 giây; vẫn có trong tệp kết quả tải xuống.')
            st.subheader('Thời điểm cảnh báo theo người')
            alert_table = [{'người': f"N{alert['track_id']}",
                            'giây': round(alert['end_ms'] / 1000, 2),
                            'điểm': round(alert['score'], 3),
                            'kiểu': alert['trigger']} for alert in temporal['alerts']]
            if alert_table:
                st.dataframe(alert_table, hide_index=True, width='stretch')
            else:
                st.write('Không có cảnh báo trong phần video đã xử lý.')
            alert_csv = io.StringIO()
            alert_writer = csv.DictWriter(alert_csv, fieldnames=['người', 'giây', 'điểm', 'kiểu'])
            alert_writer.writeheader()
            alert_writer.writerows(alert_table)
            st.download_button('Tải bảng cảnh báo CSV', alert_csv.getvalue().encode('utf-8-sig'),
                               'v5_canh_bao_theo_nguoi.csv', 'text/csv')
    else:
        b.metric('Khung hình có dự đoán fall', sum(x['fall_boxes'] > 0 for x in rows) if has_yolo else 'Không chạy YOLO')
        c.metric('Khung hình không có phát hiện YOLO', sum(x['total_boxes'] == 0 for x in rows) if has_yolo else 'Không chạy YOLO')
        st.caption('Nhãn YOLO là dự đoán từng khung hình cũ, không phải kết luận sự kiện ngã.')
    rendered_video = Path(r['output']).read_bytes()
    st.video(rendered_video)
    version_label = (r.get('temporal_version') or r['mode'].split(' ')[0]).lower()
    st.download_button(
        '⬇️ Tải video sau nhận diện',
        rendered_video,
        f"{Path(r['name']).stem}_{version_label}_nhan_dien.mp4",
        'video/mp4',
        type='primary',
    )
    if is_temporal and not r.get('multi_person'):
        st.line_chart(r['temporal_result']['windows'], x='end_ms', y='score', x_label='Thời gian video (ms)', y_label='Điểm ngã theo chuỗi')
        if r.get('temporal_version') == 'V5':
            st.caption('Điểm là trung bình ba GRU theo fold. Cảnh báo khi điểm ≥0,98 ngay lập tức hoặc ≥0,70 ở ba cửa sổ liên tiếp; cửa sổ thiếu pose không được phép phát cảnh báo.')
        else:
            st.caption('Điểm là trung bình của hai GRU. Cảnh báo xảy ra khi điểm ≥0,99 ngay lập tức hoặc ≥0,75 ở hai cửa sổ liên tiếp; cửa sổ thiếu pose không được phép phát cảnh báo.')
    elif has_yolo:
        st.line_chart(rows, x='video_seconds', y='max_fall_confidence', x_label='Thời gian video (giây)', y_label='Confidence fall cao nhất')
        st.caption('Giá trị 0 nghĩa là không có khung fall vượt ngưỡng 0,65; không phải xác suất ngã bằng 0. Các đỉnh cho biết đoạn cần xem lại trong video.')
    if r.get('pose_manifest') and r.get('multi_person'):
        manifest = json.loads(Path(r['pose_manifest']).read_text(encoding='utf-8'))
        st.subheader('Khả năng quan sát nhiều người')
        a, b, c = st.columns(3)
        a.metric('Khung hình đã lấy mẫu', manifest['sampled_frames'])
        b.metric('Lượt tìm thấy khung xương', manifest['tracked_observations'])
        c.metric('Lần phải tạo mã mới', manifest['track_count'])
        st.caption('Một người có thể nhận nhiều mã khi bị che khuất. Các con số này chưa phải độ chính xác theo dõi; cần đối chiếu bằng mắt và nhãn theo từng người.')
        if r.get('person_observability_path'):
            observability = json.loads(Path(r['person_observability_path']).read_text(encoding='utf-8'))
            total_boxes = observability['detected_person_box_samples']
            if total_boxes:
                pose_boxes = observability['box_samples_with_pose']
                quality_boxes = observability['box_samples_with_at_least_75pct_key_joints']
                scorable_boxes = observability['box_samples_with_recent_quality_v5_window']
                st.subheader('Quan sát theo từng ô người')
                first, second, third = st.columns(3)
                first.metric('Có pose', f'{pose_boxes}/{total_boxes} ({pose_boxes / total_boxes:.0%})')
                second.metric('Pose đủ ≥75% khớp', f'{quality_boxes}/{total_boxes} ({quality_boxes / total_boxes:.0%})')
                third.metric('Có cửa sổ V5 đủ chất lượng', f'{scorable_boxes}/{total_boxes} ({scorable_boxes / total_boxes:.0%})')
                st.caption('Mẫu số là các ô người do YOLO tìm thấy trong khung hình, tối đa 8 ô/mẫu. Đây là tỷ lệ quan sát gần đúng theo ô người, không phải nhãn người thật hay bằng chứng không bỏ sót người ngoài ô.')
                per_track = observability.get('per_track_box_samples', {})
                if per_track:
                    track_rows = [
                        {'Mã người': int(track_id),
                         'Ô ghép được': counts['box_samples'],
                         'Pose đủ khớp': counts['quality_pose_samples'],
                         'V5 chấm được': counts['scorable_samples']}
                        for track_id, counts in per_track.items()
                    ]
                    st.dataframe(sorted(track_rows, key=lambda row: row['Mã người']),
                                 hide_index=True, width='stretch')
                    st.caption('Bảng theo mã track chỉ gồm ô ghép được pose. Ô không có pose chưa thể quy cho một người thật; các mã có thể đổi khi che khuất.')
                if manifest.get('frames_at_detector_cap', 0):
                    st.warning(f"{manifest['frames_at_detector_cap']}/{manifest['sampled_frames']} khung đã chạm giới hạn 8 ô người. Tỷ lệ quan sát có thể bỏ sót người ngoài giới hạn này.")
                st.download_button('Tải bảng quan sát theo ô người',
                                   Path(r['person_observability_path']).read_bytes(),
                                   'v5_quan_sat_theo_nguoi.json', 'application/json')
        if manifest['max_visible_poses'] >= manifest['max_poses']:
            st.warning('Có khung hình chạm giới hạn số người đang tìm. Video này có thể còn người chưa được đánh giá.')
        st.download_button('Tải tọa độ theo từng mã người', Path(r['pose_records']).read_bytes(),
                           'pose_tracks.jsonl.gz', 'application/gzip')
        st.download_button('Tải hồ sơ nguồn và cấu hình', Path(r['pose_manifest']).read_bytes(),
                           'pose_manifest.json', 'application/json')
    elif r.get('pose_manifest'):
        manifest = json.loads(Path(r['pose_manifest']).read_text(encoding='utf-8'))
        st.subheader('Khung xương và chất lượng quan sát')
        a,b,c = st.columns(3)
        a.metric('Khung hình tìm được pose', f"{manifest['frames_with_pose']}/{manifest['frames']}")
        b.metric('Khung hình thiếu một số khớp', manifest['partial_frames'])
        c.metric('Khung hình mất pose', manifest['missing_frames'])
        st.caption('Đường xanh nối các khớp đủ điều kiện; chấm vàng là vị trí khớp. Những đoạn thiếu khớp không được tự nối hoặc coi là an toàn. Tìm được pose chưa có nghĩa các khớp đều đúng.')
        st.line_chart(rows,x='video_seconds',y='key_joint_fraction',x_label='Thời gian nguồn (giây)',y_label='Tỷ lệ khớp chính đủ điều kiện')
        st.caption('Theo dõi 8 khớp: hai vai, hai hông, hai đầu gối và hai cổ chân. 1 nghĩa là đủ cả 8; 0 nghĩa là không khớp nào đạt điều kiện. Đây là độ đầy đủ của quan sát, không phải độ chính xác hay xác suất ngã.')
        angle_rows, block, previous_valid = [], 0, False
        previous_segment = None
        for row in rows:
            valid = row['torso_angle_deg'] is not None
            if valid and (not previous_valid or row['segment'] != previous_segment):
                block += 1
            if valid:
                angle_rows.append({'seconds':row['video_seconds'],'angle':row['torso_angle_deg'],'block':str(block)})
            previous_valid, previous_segment = valid,row['segment']
        st.vega_lite_chart(angle_rows, {'mark':{'type':'line','point':True}, 'encoding':{
            'x':{'field':'seconds','type':'quantitative','title':'Thời gian nguồn (giây)'},
            'y':{'field':'angle','type':'quantitative','title':'Góc thân trên ảnh (độ)','scale':{'domain':[0,90]}},
            'detail':{'field':'block','type':'nominal'}}}, width='stretch')
        st.caption('Góc giữa đường nối giữa hông–vai và phương dọc của ảnh: gần 0° là dọc ảnh, gần 90° là ngang ảnh. Chỉ tính khi đủ hai vai và hai hông; chỗ thiếu để trống. Góc camera và động tác cúi người cũng làm góc thay đổi, nên không dùng riêng góc này để kết luận ngã.')
        if manifest['fallback_frames']:
            st.warning(f"{manifest['fallback_frames']} khung hình phải ước lượng thời gian từ FPS. Chưa dùng kết quả này để đo độ trễ sự kiện chính thức.")
        pose_name = 'pose_frames.jsonl.gz' if str(r['pose_records']).endswith('.gz') else 'pose_frames.jsonl'
        pose_type = 'application/gzip' if pose_name.endswith('.gz') else 'application/x-ndjson'
        st.download_button('Tải tọa độ 33 khớp và thời gian',Path(r['pose_records']).read_bytes(),pose_name,pose_type)
        st.download_button('Tải hồ sơ nguồn và cấu hình',Path(r['pose_manifest']).read_bytes(),'pose_manifest.json','application/json')
    data = io.StringIO()
    csv_writer = csv.DictWriter(data, fieldnames=list(rows[0]))
    csv_writer.writeheader()
    csv_writer.writerows(rows)
    st.download_button('Tải số liệu từng khung hình', data.getvalue().encode('utf-8-sig'), 'frame_results.csv', 'text/csv')
    if r.get('temporal_result_path'):
        version = (r.get('temporal_version') or 'V4').lower()
        st.download_button(f'Tải điểm và sự kiện Temporal {version}', Path(r['temporal_result_path']).read_bytes(), f'temporal_{version}_result.json', 'application/json')
