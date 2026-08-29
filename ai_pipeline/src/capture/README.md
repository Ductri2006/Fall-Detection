# RTSP camera probe

This folder covers the camera-connectivity milestone only. The probe checks
that OpenCV can read an EZVIZ RTSP stream reliably; it does not run a fall
detection model or save video.

From the repository root, run:

```powershell
py -3.11 ai_pipeline/src/capture/rtsp_probe.py `
  --host <CAMERA_IP> `
  --duration 60 `
  --display
```

When prompted, enter the camera verification code. The code is hidden while
typing and is redacted from the reported RTSP URL.

The command reports resolution, camera FPS, measured FPS, successful and
failed frame reads, reconnect count, stream startup time, and total probe
time. The preview closes automatically when the duration ends; press `q` to
stop it earlier.

Use `--help` to list all options. To return machine-readable output, add
`--json` and omit `--display`.

## Reusable frame source and preprocessing

The next capture milestone reads RTSP in a background thread and keeps only
the newest frame. This prevents a slow consumer or model from building an
ever-growing queue of stale frames. Each frame includes a sequence number, a
UTC timestamp, and a monotonic timestamp.

The preprocessing step letterboxes each image to a configurable size without
distorting its aspect ratio. Its metadata records the scale and padding so a
later detection stage can map coordinates back to the original frame.

Run a five-minute validation from the repository root:

```powershell
py -3.11 ai_pipeline/src/capture/frame_source_check.py `
  --host <CAMERA_IP> `
  --duration 300 `
  --target-width 640 `
  --target-height 640 `
  --display
```

The command does not save frames or video. It reports captured, processed,
overwritten, failed, and reconnected frame counts. The verification code is
entered through a hidden prompt and is redacted from the output.
