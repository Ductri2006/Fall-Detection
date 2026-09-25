"""Annotated research video with anonymous pose IDs and per-person V5 alerts."""
from __future__ import annotations

from collections import defaultdict

from pose_core import CONNECTIONS, KEY_JOINTS

COLORS = ((43, 200, 255), (93, 220, 82), (250, 130, 198), (255, 190, 74))


def render_multi_video(source, output, update, limit_seconds, pose_records, temporal_result):
    import cv2
    import imageio_ffmpeg

    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        raise ValueError("Không mở được video nguồn")
    fps = float(cap.get(cv2.CAP_PROP_FPS))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not 0 < fps <= 240:
        cap.release()
        raise ValueError("Video không có tốc độ khung hình hợp lệ")
    maximum = max(1, min(total, int(limit_seconds * fps)))
    observations = defaultdict(list)
    for record in pose_records:
        observations[int(record["source_frame"])].append(record)
    alerts = temporal_result["alerts"]
    writer = None
    latest = {}
    rows = []
    try:
        for index in range(maximum):
            ok, frame = cap.read()
            if not ok:
                break
            if writer is None:
                height, width = frame.shape[:2]
                writer = imageio_ffmpeg.write_frames(str(output), (width, height), fps=fps,
                    codec="libx264", pix_fmt_in="rgb24", pix_fmt_out="yuv420p",
                    macro_block_size=2, output_params=["-movflags", "+faststart"])
                writer.send(None)
            for record in observations.get(index, []):
                latest[record["track_id"]] = record
            video_ms = index / fps * 1000
            # Source-frame indices are the reliable alignment for the overlay;
            # container timestamps can lead nominal FPS by a frame or two.
            visible = {tid: record for tid, record in latest.items()
                       if 0 <= index - int(record["source_frame"]) <= round(.3 * fps)}
            alert_ids = sorted({alert["track_id"] for alert in alerts
                                if alert["end_ms"] <= video_ms < alert["end_ms"] + 2500})
            for tid, record in sorted(visible.items()):
                points = record["landmarks"]
                color = COLORS[(tid - 1) % len(COLORS)]

                def xy(joint):
                    return (min(frame.shape[1] - 1, max(0, round(points[joint]["x"] * frame.shape[1]))),
                            min(frame.shape[0] - 1, max(0, round(points[joint]["y"] * frame.shape[0]))))

                for a, b in CONNECTIONS:
                    if points[a]["valid"] and points[b]["valid"]:
                        cv2.line(frame, xy(a), xy(b), color, 2, cv2.LINE_AA)
                for joint in KEY_JOINTS:
                    if points[joint]["valid"]:
                        cv2.circle(frame, xy(joint), 3, color, -1, cv2.LINE_AA)
                anchors = [xy(joint) for joint in (11, 12, 23, 24) if points[joint]["valid"]]
                if anchors:
                    x = min(point[0] for point in anchors)
                    y = max(72, min(point[1] for point in anchors) - 12)
                    label = f"N{tid}" + (" ALERT" if tid in alert_ids else "")
                    cv2.putText(frame, label, (x, y), cv2.FONT_HERSHEY_SIMPLEX,
                                .65, (0, 0, 255) if tid in alert_ids else color, 2)
            banner = ("CANH BAO: " + ", ".join(f"N{tid}" for tid in alert_ids)) if alert_ids else "Theo doi tung nguoi (thu nghiem)"
            cv2.rectangle(frame, (0, 0), (frame.shape[1], 57), (20, 20, 20), -1)
            cv2.putText(frame, f"{video_ms / 1000:.1f}s | {banner}", (12, 36),
                        cv2.FONT_HERSHEY_SIMPLEX, .66, (50, 60, 245) if alert_ids else (230, 230, 230), 2)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            writer.send(rgb)
            rows.append({"frame": index, "video_seconds": round(video_ms / 1000, 3),
                         "visible_track_ids": ",".join(str(tid) for tid in sorted(visible)),
                         "alert_track_ids": ",".join(str(tid) for tid in alert_ids)})
            if index % 10 == 0:
                update(rgb, min((index + 1) / maximum, 1), index + 1)
        if not rows:
            raise ValueError("Không giải mã được khung hình nào")
        return rows, fps, total
    finally:
        cap.release()
        if writer is not None:
            writer.close()
