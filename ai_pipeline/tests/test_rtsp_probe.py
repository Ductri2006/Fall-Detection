from ai_pipeline.src.capture.rtsp_probe import (
    ProbeResult,
    build_rtsp_url,
    redact_rtsp_url,
)


def test_build_rtsp_url_encodes_credentials() -> None:
    url = build_rtsp_url(
        "192.168.1.8",
        "ABC DEF",
        username="admin@example",
    )

    assert url == (
        "rtsp://admin%40example:ABC%20DEF@192.168.1.8:554/ch1/main"
    )


def test_redact_rtsp_url_removes_password() -> None:
    redacted = redact_rtsp_url(
        "rtsp://admin:ABCDEF@192.168.1.8:554/ch1/main"
    )

    assert redacted == "rtsp://admin:***@192.168.1.8:554/ch1/main"
    assert "ABCDEF" not in redacted


def test_probe_result_serialization_never_requires_raw_credentials() -> None:
    result = ProbeResult(
        source="rtsp://admin:***@192.168.1.8:554/ch1/main",
        backend="FFMPEG",
        reported_width=1920,
        reported_height=1080,
        reported_fps=12.0,
        measured_fps=11.9,
        successful_frames=714,
        failed_reads=0,
        reconnects=0,
        startup_seconds=0.2,
        elapsed_seconds=60.0,
        stopped_by_user=False,
    )

    payload = result.to_dict()

    assert payload["source"].startswith("rtsp://admin:***@")
    assert payload["measured_fps"] == 11.9
