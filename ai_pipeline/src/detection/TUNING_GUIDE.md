# Bước 5.6 — tinh chỉnh suy luận có kiểm soát

Bước này giữ nguyên model YOLO11n tốt nhất ở epoch 7 và split CAUCAFall. Phạm vi
là hậu xử lý, cách chuyển từ validation sang suy luận từng ảnh, rà soát một mẫu
train và đóng băng cấu hình của thành phần phát hiện. Không phải một cuộc tìm
kiếm toàn bộ siêu tham số huấn luyện hoặc một phép đo cảnh báo theo sự kiện.

## Các thí nghiệm

1. `controlled_tune.py`: cùng một tensor model, thử ba cách NMS: nhiều nhãn,
   một nhãn và một nhãn với NMS không phân biệt lớp. Tensor được sao chép trước
   từng phép thử vì NMS của phiên bản thư viện này thay đổi tọa độ tại chỗ.
2. Cũng trong công cụ đó: chạy `DetectionPredictor` từng ảnh BGR gốc, hai cách
   NMS, kiểm tra trực tiếp ngưỡng 0,50 / 0,65 / 0,70 trên đủ 2.125 ảnh. Ngưỡng
   0,25 / 0,62 chỉ là chẩn đoán bằng dự đoán đã lưu, không dùng để chọn cấu hình.
3. `geometry_experiment.py`: thí nghiệm tiếp theo được lập sau khi nhận thấy
   chuyển sang predict làm tăng lỗi. Chỉ đổi tiền xử lý sang hình học phù hợp
   validation và phép đổi tọa độ chính xác. So sánh từng pixel với bộ nạp thật,
   sau đó chạy lại ba ngưỡng. Không thay trọng số hoặc thêm augmentation.
4. `train_review.py`: chọn 147 ảnh train theo quy tắc cố định, tạo 10 bảng ảnh
   để xem nhãn quanh chuyển tiếp, quỳ và ngồi. Không sửa nhãn hoặc đào tạo model.

Mỗi lượt tạo thư mục mới; từ chối ghi đè. Kế hoạch, seed, cấu hình, dự đoán và
SHA256 được lưu cùng kết quả. Hai lượt đầu căn chỉnh hình học dừng trước suy luận
do import của bản staging và thư mục đầu ra mặc định của validator bị lớp bảo vệ
chặn. Bản sửa chỉ định rõ thư mục bên ngoài repo, chạy trong `_v3`; giữ lại log cũ.

## Dữ liệu và cách chấm

- Chỉ Subject 8 trong các phép suy luận: 2.125 ảnh, 1.421 nofall, 704 fall.
- TP/FP/FN ghép đúng lớp với IoU ≥0,50; mỗi nhãn ghép tối đa một dự đoán.
- Confidence lọc bằng dấu `>` trong phiên bản đang dùng. Ba ngưỡng chính của
  predict được chạy thật, không chỉ lọc số liệu sau NMS.
- AP tính qua toàn dải confidence >0,001. AP của validator dùng IoU trong
  không gian network giống 5.5. AP của predictor dùng tọa độ ảnh gốc, nhãn chưa
  làm tròn. Không quy hết chênh lệch AP giữa hai đường cho riêng NMS.
- NMS không phân biệt lớp chỉ là đối chứng: dữ liệu này không có nhiều người
  chồng lấp để xác nhận có nên loại khung của lớp khác hay không.
- Nhiều khung hoặc hai nhãn trong một ảnh vẫn có thể tồn tại khi dùng NMS
  phân biệt lớp. Không ép lấy duy nhất một khung cho cả ảnh: sẽ sai khi nhiều người.

## Chạy lại từ thư mục gốc dự án

Tạo đường dẫn đầu ra/runtime mới nằm ngoài repo. Dùng đúng `.venv`, Ultralytics
8.3.200, Torch 2.7.1 và GPU phù hợp. Các tham số `--analysis` và `--parent` là
thư mục hồ sơ đã hoàn thành tương ứng, không phải đường dẫn ảnh.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.controlled_tune `
  --repo D:\Topic4-NCKH `
  --baseline D:\Topic4-NCKH\ai_pipeline\runs\step5_4_20260904_baseline_b8 `
  --dataset D:\Topic4-NCKH\ai_pipeline\data\processed\caucafall_yolo `
  --analysis C:\results\step5_5 `
  --output C:\results\new_step5_6 --runtime C:\results\new_runtime --device 0

.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.tuning_report `
  --output C:\results\new_step5_6 --runtime C:\results\new_runtime

.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.geometry_experiment `
  --parent C:\results\new_step5_6 `
  --output C:\results\new_geometry --runtime C:\results\new_geometry_runtime

.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.train_review `
  --repo D:\Topic4-NCKH `
  --dataset D:\Topic4-NCKH\ai_pipeline\data\processed\caucafall_yolo `
  --baseline D:\Topic4-NCKH\ai_pipeline\runs\step5_4_20260904_baseline_b8 `
  --output C:\results\new_train_review

# Dùng profile đã được chọn và sao chép vào configs, chạy trong tiến trình mới.
.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.inference_check `
  --repo D:\Topic4-NCKH `
  --baseline D:\Topic4-NCKH\ai_pipeline\runs\step5_4_20260904_baseline_b8 `
  --dataset D:\Topic4-NCKH\ai_pipeline\data\processed\caucafall_yolo `
  --geometry C:\results\new_geometry `
  --profile D:\Topic4-NCKH\ai_pipeline\configs\caucafall_inference_frozen.json `
  --output C:\results\new_replay --runtime C:\results\new_replay_runtime

# Tính lại bảng cuối và sinh hình; runtime ở đây là thư mục đã có của lượt replay.
.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.finalize_tuning_report `
  --parent C:\results\new_step5_6 --geometry C:\results\new_geometry `
  --replay C:\results\new_replay --runtime C:\results\new_replay_runtime `
  --output C:\results\new_final_report
```

Nếu cần khôi phục `PROCESSOR_ARCHITECTURE`, chỉ làm trong phiên terminal sau
khi xác minh Windows x64, theo hướng dẫn baseline hiện có. Không bỏ qua kiểm
tra CPU hoặc đổi biến hệ thống toàn máy.

## Giao diện suy luận cho bước tích hợp

```python
from ai_pipeline.src.detection.frame_detector import InferenceConfig, FrameDetector

config = InferenceConfig.from_file("ai_pipeline/configs/caucafall_inference_frozen.json")
detector = FrameDetector(
    "ai_pipeline/runs/step5_4_20260904_baseline_b8/train/weights/best.pt",
    config,
    runtime_dir="C:/results/new_detector_runtime",
    device="0",
)
result = detector.predict(original_bgr_frame)
for box in result["detections"]:
    print(box.bbox_xyxy, box.label, box.confidence)
```

Đầu vào phải là frame BGR uint8 gốc. Đầu ra là các khung trong tọa độ frame gốc,
có thể rỗng hoặc có nhiều người. Không chuyển RGB thủ công, không chuẩn hóa về
0–1, không letterbox thêm một lượt bằng `preprocess_frame` trước khi gọi API này.
Các lớp vẫn là fall/nofall theo ảnh, không có quyết định gửi cảnh báo.

`validation_aligned` resize cạnh dài của nội dung về 640 bằng INTER_LINEAR và
làm tròn lên, sau đó đệm theo stride 32 và pad 0,5 của validation. Với ảnh
720×480, nội dung thành 640×427, tensor 672×448 (rộng×cao). Hàm đổi khung về
ảnh gốc dùng hai hệ số x/y thực tế, tránh suy sai tỷ lệ từ kích thước đã đệm.
Với tỷ lệ khác như 1920×1080, hình học được tính lại; test hình học không chứng
minh độ chính xác nhận diện trên camera có tỷ lệ hoặc bối cảnh mới.

Profile hiện đóng băng cho CUDA/FP16 và NMS torchvision. Không tự đổi CPU/FP32,
thư viện hoặc backend rồi dùng lại các con số này. Muốn đánh giá thành phần
trên test phải dùng chính profile và wrapper đã kiểm chứng, đồng thời lưu
hash. Nếu thay đổi model/tiền xử lý/ngưỡng sau đó, đây là phiên bản thí nghiệm mới.

## Kiểm thử và bảo vệ

```powershell
.\.venv\Scripts\python.exe -B -m pytest ai_pipeline/tests/test_controlled_tuning.py -q
```

Bộ kiểm thử gồm NMS không làm hỏng tensor dùng chung, giữ người ở vị trí khác,
ngưỡng, chọn cấu hình theo tiêu chí, chặn chọn mẫu train từ test, nhãn/hình học,
đổi tọa độ cho ảnh ngang/dọc/vuông/nhỏ, kiểu dữ liệu đầu vào và hash trước khi
nạp checkpoint. Lượt thực nghiệm còn kiểm tra toàn bộ cặp ảnh/nhãn trước/sau,
tái tạo đúng baseline và khớp pixel với bộ nạp validation.

`inference_check` đối chiếu chính xác từng bbox, class và confidence trên đủ
2.125 ảnh ở tiến trình mới. `finalize_tuning_report` sinh bảng số liệu, 6 biểu đồ
và 3 bảng ảnh; phần diễn giải bằng tiếng Việt nằm trong `STAGE_5_6_REPORT.md`.
Hồ sơ lần chạy ngày 06/09/2026 đã qua 135 test và 196 subtest của AI pipeline.

Audit hook chặn đọc ảnh/nhãn test và ghi vào repo là lớp bảo vệ bổ sung của
Python, không phải sandbox cấp hệ điều hành. Tệp sinh ra, ảnh minh chứng, dữ liệu
và trọng số giữ local. Bước này không commit/push, không đổi Notion tự động.

Tham khảo chung: [Ultralytics predict](https://docs.ultralytics.com/modes/predict/).
Mã nguồn phiên bản 8.3.200 đã cài là căn cứ cho hành vi thực tế; tài liệu web có
thể nói về phiên bản mới hơn.
