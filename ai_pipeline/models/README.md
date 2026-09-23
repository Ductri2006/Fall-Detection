# Model weights

Thu muc nay dung de luu model weights va artifact sinh ra khi huan luyen.
Noi dung model khong duoc commit vao Git; chi file huong dan nay duoc giu lai.

Vi du cac file cuc bo:

- `yolo11n.pt`
- `pose_landmarker.task`
- `fall_classifier.pt`

## Giai đoạn 5.3

Trọng số khởi tạo thực tế: `pretrained/yolo11n.pt` (YOLO11n detection pretrained
COCO). Công cụ `ai_pipeline/src/detection/smoke_train.py` tải từ release chính thức
và kiểm tra SHA256 trước khi nạp.

Trọng số đã huấn luyện thử nằm trong
`ai_pipeline/runs/<ten_lan_chay>/train/weights/best.pt` và `last.pt`, không phải
file pretrained ở trên. Model smoke test chưa dùng làm model cảnh báo chính thức.
