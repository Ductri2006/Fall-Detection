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
