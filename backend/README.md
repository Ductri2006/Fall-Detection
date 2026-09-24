# Backend scaffold

Thư mục này định nghĩa trước kiến trúc backend của hệ thống phát hiện té ngã.
Hiện tại đây **chỉ là khung định hướng**: chưa cài FastAPI, chưa kết nối
database, chưa mở RTSP và chưa tải model AI khi chạy ứng dụng.

Việc giữ khung ở trạng thái chưa chạy giúp nhóm biết chính xác code tương lai
nằm ở đâu mà không kéo dự án sang giai đoạn tích hợp quá sớm.

## Ranh giới trách nhiệm

- `ai_pipeline/`: chuẩn bị dữ liệu, train/test, đánh giá và xuất model.
- `backend/app/services/inference.py`: nạp model đã xuất để chạy inference;
  không thực hiện huấn luyện production.
- `backend/`: đọc camera, điều phối AI, lưu sự kiện, phát WebSocket và gửi
  cảnh báo.
- `lib/`: ứng dụng Flutter; chỉ gọi hợp đồng HTTP/WebSocket và không giữ mật
  khẩu RTSP.

## Luồng dữ liệu mục tiêu

```text
EZVIZ RTSP
  -> camera_stream
  -> inference
  -> event_verifier
  -> database + media_storage
  -> WebSocket / Telegram / Flutter
```

Camera phải được đọc bởi một đầu vào trung tâm. Frame sau đó mới được chia cho
AI và live preview; không để mỗi thành phần tự mở một kết nối RTSP riêng.

## Cấu trúc

```text
backend/
├── app/
│   ├── main.py
│   ├── api/
│   │   ├── health.py
│   │   ├── cameras.py
│   │   ├── events.py
│   │   ├── streaming.py
│   │   └── websocket.py
│   ├── core/
│   │   └── config.py
│   ├── database/
│   │   ├── models.py
│   │   └── repositories.py
│   ├── schemas/
│   │   ├── camera.py
│   │   └── event.py
│   └── services/
│       ├── camera_stream.py
│       ├── inference.py
│       ├── event_verifier.py
│       ├── media_storage.py
│       └── telegram.py
├── tests/
├── requirements.txt
└── ROADMAP.md
```

## Quy tắc an toàn

- Không commit RTSP URL có username/password, mã xác thực camera, Telegram
  token hoặc khóa API.
- Bí mật runtime sẽ đi qua `backend/.env`; file này đã bị Git bỏ qua.
- Ảnh và video sự kiện không nằm trong Git.
- Backend lưu `model_version` cùng mỗi sự kiện để kết quả nghiên cứu có thể tái
  lập.
- Test set không được dùng để tự động cập nhật model production.

Xem `ROADMAP.md` để biết backend đang ở mốc nào và file nào được phép triển
khai ở từng mốc.
