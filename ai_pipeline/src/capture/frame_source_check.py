"""Validate the reusable RTSP frame source and preprocessing pipeline."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from getpass import getpass
import json
import os
import time
from typing import Any

try:
    from ai_pipeline.src.capture.frame_source import RtspFrameSource
    from ai_pipeline.src.capture.preprocess import preprocess_frame
    from ai_pipeline.src.capture.rtsp_probe import (
        DEFAULT_RTSP_PATH,
        DEFAULT_RTSP_PORT,
        DEFAULT_URL_ENV,
        _configure_console_encoding,
        build_rtsp_url,
    )
except ModuleNotFoundError:  # Support running this file directly.
    from frame_source import RtspFrameSource
    from preprocess import preprocess_frame
    from rtsp_probe import (
        DEFAULT_RTSP_PATH,
        DEFAULT_RTSP_PORT,
        DEFAULT_URL_ENV,
        _configure_console_encoding,
        build_rtsp_url,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Kiểm tra đọc và chuẩn hóa frame RTSP; không lưu ảnh hoặc video."
        )
    )
    parser.add_argument("--host", help="IP/hostname camera, ví dụ 192.168.1.8")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--port", type=int, default=DEFAULT_RTSP_PORT)
    parser.add_argument("--path", default=DEFAULT_RTSP_PATH)
    parser.add_argument("--duration", type=float, default=300.0)
    parser.add_argument("--timeout-ms", type=int, default=5_000)
    parser.add_argument("--reconnect-delay", type=float, default=1.0)
    parser.add_argument("--sample-every-n", type=int, default=1)
    parser.add_argument("--target-width", type=int, default=640)
    parser.add_argument("--target-height", type=int, default=640)
    parser.add_argument("--display", action="store_true")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--url-env", default=DEFAULT_URL_ENV)
    return parser


def _resolve_url(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
) -> str:
    environment_url = os.environ.get(args.url_env)
    if environment_url:
        return environment_url
    if not args.host:
        parser.error(
            f"hãy truyền --host hoặc đặt biến môi trường {args.url_env}"
        )
    verification_code = getpass("Mã xác thực camera (không hiển thị): ")
    try:
        return build_rtsp_url(
            args.host,
            verification_code,
            username=args.username,
            port=args.port,
            path=args.path,
        )
    except ValueError as exc:
        parser.error(str(exc))


def _validate_args(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
) -> None:
    if args.duration <= 0:
        parser.error("--duration phải lớn hơn 0")
    if args.timeout_ms <= 0:
        parser.error("--timeout-ms phải lớn hơn 0")
    if args.reconnect_delay < 0:
        parser.error("--reconnect-delay không được âm")
    if args.sample_every_n <= 0:
        parser.error("--sample-every-n phải lớn hơn 0")
    if args.target_width <= 0 or args.target_height <= 0:
        parser.error("kích thước đầu ra phải lớn hơn 0")
    if args.as_json and args.display:
        parser.error("không dùng đồng thời --json và --display")


def _print_summary(summary: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    print(f"Nguồn: {summary['source']}")
    print(f"Frame nguồn cuối: {summary['input_size']}")
    print(f"Frame sau chuẩn hóa: {summary['output_size']}")
    print(f"Frame ứng dụng đã xử lý: {summary['processed_frames']}")
    print(f"Frame camera đọc được: {summary['received_frames']}")
    print(f"Frame cũ bị thay thế: {summary['overwritten_frames']}")
    print(f"Lần đọc lỗi: {summary['failed_reads']}")
    print(f"Số lần reconnect: {summary['reconnects']}")
    print(f"FPS đo được: {summary['measured_fps']:.2f}")
    print(f"Thời gian kiểm tra: {summary['runtime_seconds']:.3f} giây")
    if summary["last_error"]:
        print(f"Lỗi cuối: {summary['last_error']}")


def main(argv: list[str] | None = None) -> int:
    _configure_console_encoding()
    parser = _build_parser()
    args = parser.parse_args(argv)
    _validate_args(args, parser)
    url = _resolve_url(args, parser)

    cv2: Any | None = None
    if args.display:
        try:
            import cv2 as imported_cv2
        except ImportError as exc:
            parser.error(f"OpenCV chưa được cài: {exc}")
        cv2 = imported_cv2

    source = RtspFrameSource(
        url,
        timeout_ms=args.timeout_ms,
        reconnect_delay_seconds=args.reconnect_delay,
        sample_every_n=args.sample_every_n,
    )
    started_at = time.monotonic()
    processed_frames = 0
    last_metadata = None
    stopped_by_user = False

    try:
        source.start()
        while time.monotonic() - started_at < args.duration:
            packet = source.read(timeout=1.0)
            if packet is None:
                continue
            processed, last_metadata = preprocess_frame(
                packet.frame,
                target_width=args.target_width,
                target_height=args.target_height,
            )
            processed_frames += 1
            if cv2 is not None:
                cv2.imshow("Frame source check - press q to stop", processed)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    stopped_by_user = True
                    break
    except KeyboardInterrupt:
        stopped_by_user = True
    finally:
        source.stop()
        if cv2 is not None:
            cv2.destroyAllWindows()

    stats = source.stats()
    input_size = "n/a"
    output_size = "n/a"
    if last_metadata is not None:
        input_size = (
            f"{last_metadata.original_width}x{last_metadata.original_height}"
        )
        output_size = (
            f"{last_metadata.output_width}x{last_metadata.output_height}"
        )
    summary = {
        **asdict(stats),
        "input_size": input_size,
        "output_size": output_size,
        "processed_frames": processed_frames,
        "stopped_by_user": stopped_by_user,
    }
    _print_summary(summary, as_json=args.as_json)
    return 0 if processed_frames > 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
