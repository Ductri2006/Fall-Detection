"""Probe an RTSP camera without storing credentials or video.

This module belongs to the camera-connectivity milestone. It measures whether
OpenCV can read the stream reliably; model inference is intentionally out of
scope.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from getpass import getpass
import json
import os
import sys
import time
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit


DEFAULT_RTSP_PORT = 554
DEFAULT_RTSP_PATH = "/ch1/main"
DEFAULT_URL_ENV = "CAMERA_RTSP_URL"


class ProbeError(RuntimeError):
    """Raised when the RTSP probe cannot start or continue safely."""


def _configure_console_encoding() -> None:
    """Allow Vietnamese CLI output on legacy Windows console encodings."""

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


@dataclass(frozen=True)
class ProbeResult:
    """Summary of one RTSP probe run."""

    source: str
    backend: str
    reported_width: int
    reported_height: int
    reported_fps: float
    measured_fps: float
    successful_frames: int
    failed_reads: int
    reconnects: int
    startup_seconds: float
    elapsed_seconds: float
    stopped_by_user: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_rtsp_url(
    host: str,
    verification_code: str,
    *,
    username: str = "admin",
    port: int = DEFAULT_RTSP_PORT,
    path: str = DEFAULT_RTSP_PATH,
) -> str:
    """Build an EZVIZ RTSP URL while safely encoding credentials."""

    clean_host = host.strip()
    clean_username = username.strip()
    clean_code = verification_code.strip()
    if not clean_host:
        raise ValueError("Camera host must not be empty")
    if not clean_username:
        raise ValueError("Camera username must not be empty")
    if not clean_code:
        raise ValueError("Camera verification code must not be empty")
    if not 1 <= port <= 65535:
        raise ValueError("RTSP port must be between 1 and 65535")

    normalized_path = f"/{path.lstrip('/')}"
    encoded_username = quote(clean_username, safe="")
    encoded_code = quote(clean_code, safe="")
    return (
        f"rtsp://{encoded_username}:{encoded_code}@"
        f"{clean_host}:{port}{normalized_path}"
    )


def redact_rtsp_url(url: str) -> str:
    """Remove credentials before a camera URL is printed or serialized."""

    parsed = urlsplit(url)
    if parsed.username is None:
        return url

    hostname = parsed.hostname or ""
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"
    port = f":{parsed.port}" if parsed.port is not None else ""
    username = quote(parsed.username, safe="")
    safe_netloc = f"{username}:***@{hostname}{port}"
    return urlunsplit(
        (parsed.scheme, safe_netloc, parsed.path, parsed.query, parsed.fragment)
    )


def _open_capture(cv2: Any, url: str, timeout_ms: int) -> Any:
    params: list[int] = []
    open_timeout = getattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC", None)
    read_timeout = getattr(cv2, "CAP_PROP_READ_TIMEOUT_MSEC", None)
    if open_timeout is not None:
        params.extend((open_timeout, timeout_ms))
    if read_timeout is not None:
        params.extend((read_timeout, timeout_ms))

    try:
        if params:
            capture = cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)
        else:
            capture = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
    except (TypeError, cv2.error):
        capture = cv2.VideoCapture(url)

    if not capture.isOpened():
        capture.release()
        raise ProbeError(f"Không thể mở luồng {redact_rtsp_url(url)}")
    return capture


def probe_rtsp(
    url: str,
    *,
    duration_seconds: float = 60.0,
    display: bool = False,
    timeout_ms: int = 5_000,
    max_consecutive_failures: int = 12,
    reconnect_attempts: int = 2,
) -> ProbeResult:
    """Read an RTSP stream and report measured capture health."""

    if duration_seconds <= 0:
        raise ValueError("Probe duration must be greater than zero")
    if timeout_ms <= 0:
        raise ValueError("Timeout must be greater than zero")
    if max_consecutive_failures <= 0:
        raise ValueError("Failure threshold must be greater than zero")
    if reconnect_attempts < 0:
        raise ValueError("Reconnect attempts must not be negative")

    try:
        import cv2
    except ImportError as exc:
        raise ProbeError(
            "OpenCV chưa được cài; hãy cài ai_pipeline/requirements.txt"
        ) from exc

    os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
    safe_source = redact_rtsp_url(url)
    started_at = time.monotonic()
    capture = _open_capture(cv2, url, timeout_ms)
    opened_at = time.monotonic()

    reported_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    reported_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    reported_fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
    try:
        backend = capture.getBackendName()
    except (AttributeError, cv2.error):
        backend = "unknown"

    successful_frames = 0
    failed_reads = 0
    consecutive_failures = 0
    reconnects = 0
    first_frame_at: float | None = None
    last_frame_at: float | None = None
    stopped_by_user = False

    try:
        while time.monotonic() - started_at < duration_seconds:
            ok, frame = capture.read()
            now = time.monotonic()
            if ok and frame is not None:
                successful_frames += 1
                consecutive_failures = 0
                first_frame_at = first_frame_at or now
                last_frame_at = now

                if frame.ndim >= 2:
                    reported_height, reported_width = frame.shape[:2]

                if display:
                    cv2.imshow("RTSP probe - press q to stop", frame)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        stopped_by_user = True
                        break
                continue

            failed_reads += 1
            consecutive_failures += 1
            if consecutive_failures < max_consecutive_failures:
                time.sleep(0.01)
                continue

            if reconnects >= reconnect_attempts:
                break

            capture.release()
            reconnects += 1
            capture = _open_capture(cv2, url, timeout_ms)
            consecutive_failures = 0
    finally:
        capture.release()
        if display:
            cv2.destroyAllWindows()

    finished_at = time.monotonic()
    elapsed_seconds = finished_at - started_at
    if (
        successful_frames > 1
        and first_frame_at is not None
        and last_frame_at is not None
        and last_frame_at > first_frame_at
    ):
        measured_fps = (successful_frames - 1) / (last_frame_at - first_frame_at)
    else:
        measured_fps = 0.0

    return ProbeResult(
        source=safe_source,
        backend=backend,
        reported_width=reported_width,
        reported_height=reported_height,
        reported_fps=reported_fps,
        measured_fps=measured_fps,
        successful_frames=successful_frames,
        failed_reads=failed_reads,
        reconnects=reconnects,
        startup_seconds=opened_at - started_at,
        elapsed_seconds=elapsed_seconds,
        stopped_by_user=stopped_by_user,
    )


def _resolve_url(args: argparse.Namespace, parser: argparse.ArgumentParser) -> str:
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


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Đo độ ổn định của luồng RTSP bằng OpenCV, không lưu video."
    )
    parser.add_argument("--host", help="IP/hostname camera, ví dụ 192.168.1.8")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--port", type=int, default=DEFAULT_RTSP_PORT)
    parser.add_argument("--path", default=DEFAULT_RTSP_PATH)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--timeout-ms", type=int, default=5_000)
    parser.add_argument("--reconnect-attempts", type=int, default=2)
    parser.add_argument("--display", action="store_true")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument(
        "--url-env",
        default=DEFAULT_URL_ENV,
        help=f"biến môi trường chứa URL; mặc định {DEFAULT_URL_ENV}",
    )
    return parser


def _print_result(result: ProbeResult, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return

    print(f"Nguồn: {result.source}")
    print(f"Backend OpenCV: {result.backend}")
    print(f"Độ phân giải: {result.reported_width}x{result.reported_height}")
    print(f"FPS camera khai báo: {result.reported_fps:.2f}")
    print(f"FPS đo được: {result.measured_fps:.2f}")
    print(f"Frame đọc thành công: {result.successful_frames}")
    print(f"Lần đọc lỗi: {result.failed_reads}")
    print(f"Số lần reconnect: {result.reconnects}")
    print(f"Thời gian mở luồng: {result.startup_seconds:.3f} giây")
    print(f"Thời gian kiểm tra: {result.elapsed_seconds:.3f} giây")


def main(argv: list[str] | None = None) -> int:
    _configure_console_encoding()
    parser = _build_parser()
    args = parser.parse_args(argv)
    url = _resolve_url(args, parser)

    try:
        result = probe_rtsp(
            url,
            duration_seconds=args.duration,
            display=args.display,
            timeout_ms=args.timeout_ms,
            reconnect_attempts=args.reconnect_attempts,
        )
    except (ProbeError, ValueError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1

    _print_result(result, as_json=args.as_json)
    return 0 if result.successful_frames > 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
