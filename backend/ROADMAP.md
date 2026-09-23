# Backend implementation roadmap

Tài liệu này là nguồn tham chiếu để trả lời hai câu hỏi:

1. Backend hiện đang ở bước nào?
2. Bước tiếp theo cần sửa file nào?

## Trạng thái hiện tại

**B0 — Architecture scaffold: hoàn thành.**

Backend runtime được chủ động hoãn. Điều kiện để bắt đầu B1/B3 là nhóm đọc ổn
định được camera EZVIZ bên ngoài EZVIZ Studio; điều kiện để bắt đầu B4 là đã có
baseline AI chạy được trên video lưu sẵn.

## Các mốc

| Mốc | Trạng thái | Kết quả phải đạt | File chính |
|---|---|---|---|
| B0 — Khung kiến trúc | Hoàn thành | Có ranh giới, cấu trúc và lộ trình | `backend/README.md`, `backend/ROADMAP.md` |
| B1 — FastAPI tối thiểu | Chưa bắt đầu | `/health` chạy và có test | `requirements.txt`, `app/main.py`, `app/api/health.py`, `tests/test_health.py` |
| B2 — Hợp đồng và database | Chưa bắt đầu | Lưu/đọc camera, event và audit action | `app/schemas/*`, `app/database/*` |
| B3 — Đọc camera | Chưa bắt đầu | RTSP chạy ổn định, tự reconnect, đo FPS/latency | `app/services/camera_stream.py`, `app/api/cameras.py` |
| B4 — Nạp model | Chưa bắt đầu | Model đã train chạy inference trên frame camera | `app/services/inference.py` |
| B5 — Tạo sự kiện | Chưa bắt đầu | Xác minh theo thời gian, lưu snapshot/clip và event | `app/services/event_verifier.py`, `app/services/media_storage.py`, `app/api/events.py` |
| B6 — Cập nhật thời gian thực | Chưa bắt đầu | Flutter nhận event qua WebSocket và REST | `app/api/websocket.py`, `app/api/events.py` |
| B7 — Cảnh báo Telegram | Chưa bắt đầu | Gửi cảnh báo có kiểm soát, retry và log kết quả | `app/services/telegram.py` |
| B8 — Live preview | Chưa bắt đầu | Flutter xem được snapshot/MJPEG; WebRTC là tùy chọn sau | `app/api/streaming.py`, `app/services/camera_stream.py` |
| B9 — Hoàn thiện | Chưa bắt đầu | Auth, retention, metrics, Docker và kiểm thử đầu-cuối | `app/core/*`, `tests/*`, `compose.yaml` |

## Điểm dừng bắt buộc

- Không làm B3 nếu VLC/OpenCV chưa đọc được RTSP ổn định.
- Không làm B4 nếu preprocessing và model artifact chưa được cố định.
- Không làm B6 nếu trạng thái event và audit action chưa được lưu nguyên tử.
- Không làm B7/B8 trước khi luồng event nội bộ B5 hoạt động ổn định.
- Chỉ thêm service backend vào `compose.yaml` ở B9 hoặc khi một mốc trước thật
  sự cần môi trường chạy lặp lại.

## Tiêu chí hoàn thành toàn backend

- Một kết nối camera được chia sẻ cho inference và preview.
- Event có snapshot, model version, confidence và latency.
- Các trạng thái `pending`, `needsHelp`, `confirmedSafe`, `falseAlarm` tuân theo
  hợp đồng Flutter hiện tại.
- Thao tác đổi trạng thái và audit log được ghi cùng một transaction.
- Flutter hoạt động qua repository HTTP/WebSocket thay cho mock nhưng không cần
  đổi màn hình.
- Có kiểm thử reconnect camera, lỗi model, mất database và lỗi Telegram.
