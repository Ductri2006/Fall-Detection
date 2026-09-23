# Giai đoạn 5.3 — Huấn luyện thử YOLO11n

## Kết quả mới nhất — bước 5.6

Đã hoàn thành tinh chỉnh đường suy luận từng ảnh và đóng băng cấu hình
confidence 0,65 với tiền xử lý phù hợp validation. Xem
[STAGE_5_6_REPORT.md](STAGE_5_6_REPORT.md) để đọc kết quả, biểu đồ và giới hạn;
[TUNING_GUIDE.md](TUNING_GUIDE.md) để chạy lại thí nghiệm hoặc dùng `FrameDetector`.
Profile nằm ở `ai_pipeline/configs/caucafall_inference_frozen.json`.

Để tiếp tục bước 5.4 trên toàn bộ train/validation, xem
[BASELINE_GUIDE.md](BASELINE_GUIDE.md). Công cụ smoke bên dưới vẫn giữ nguyên
giới hạn riêng, không dùng để thay thế baseline đầy đủ.

Báo cáo triển khai và trạng thái ghi nhận bước 5.4:
[STAGE_5_4_REPORT.md](STAGE_5_4_REPORT.md).

Đây là **smoke test**: kiểm tra chương trình có thể học trên GPU, lưu trọng số,
nạp lại trọng số và dự đoán. Không phải huấn luyện đầy đủ hay kết quả đánh giá
cuối cùng. Chưa nối model vào RTSP và chưa triển khai cảnh báo/backend.

## Chạy từ thư mục gốc dự án

Dùng Python trong môi trường `.venv` của dự án, không dùng nhầm Python toàn máy.

```powershell
# Chỉ xem kế hoạch chọn ảnh; không ghi file, tải model hay train.
.\.venv\Scripts\python.exe -m ai_pipeline.src.detection.smoke_train --dry-run

# GPU NVIDIA số 0. Nếu thiếu model, tải từ release chính thức đã ghim SHA256.
.\.venv\Scripts\python.exe -m ai_pipeline.src.detection.smoke_train --device 0 --download-weights

# Chỉ dùng khi chủ động muốn chạy trên máy không có CUDA (sẽ chậm hơn).
.\.venv\Scripts\python.exe -m ai_pipeline.src.detection.smoke_train --device cpu --download-weights
```

Mỗi lần tự tạo một thư mục có thời gian trong `ai_pipeline/runs/`. Có thể chỉ định
`--output ai_pipeline/runs/ten_lan_chay_moi`; chương trình từ chối thư mục đã tồn tại.
Lần chạy bị ngắt giữ lại báo cáo/log để chẩn đoán. Chạy lại vào thư mục mới, không
ghi đè và không tự resume checkpoint của một thí nghiệm khác.

## Cấu hình và cách chọn dữ liệu

`ai_pipeline/configs/caucafall_smoke.yaml` đặt:

- YOLO11n detection pretrained COCO, sau đó chuyển đầu ra sang 2 lớp: `0=nofall`,
  `1=fall`. `8.3.200` là phiên bản thư viện Ultralytics, không phải YOLOv8.
- 3 epoch, kích thước đầu vào 640, batch 2, workers 0 cho Windows, seed 42.
- Train: Subject 1–7, mỗi người 20 ảnh/lớp → 280 ảnh, 140 fall + 140 nofall.
- Validation: Subject 8, 40 ảnh/lớp → 80 ảnh. Không dùng Subject 9–10/test.
- AdamW, learning rate 0.001, `nbs=batch`, không warmup, tắt tăng cường ảnh cho
  lần thử nhỏ. Đây là cấu hình kiểm tra, chưa tối ưu cho lần huấn luyện đầy đủ.
- AMP bật khi dùng CUDA và phải qua kiểm tra tương thích của Ultralytics.
  Batch validation thực tế là 4 do thư viện dùng `2 × batch` cho detection.

Trong từng nhóm người/lớp, xếp hạng bằng SHA256(seed + đường dẫn) rồi lấy luân phiên
các hoạt động. Kết quả không phụ thuộc thứ tự dòng manifest. Loại ảnh trùng hash
trong subset, không sửa hay xóa ảnh trùng của bộ processed đầy đủ. Chọn theo nhãn
từng ảnh, **không suy nhãn từ tên video**: video ngã vẫn có ảnh trước khi ngã.
Subset cân bằng phục vụ kiểm tra kỹ thuật, không đại diện tần suất ngã thực tế.

Đọc metadata manifest bước 5.2 nhưng bỏ qua dòng test trước khi truy cập đường dẫn
ảnh/nhãn. Chỉ sao chép ảnh/nhãn đã chọn sang thư mục lần chạy; xác minh SHA256,
ảnh giải mã được 720×480 và nhãn YOLO hợp lệ. Dữ liệu gốc và processed không bị
thay đổi; cache YOLO nằm trong bản sao subset. YAML của subset không có khóa test.

`imgsz=640` là kích thước đầu vào resize/letterbox của YOLO, không đổi ảnh lưu
trên đĩa thành 640×640. Không nối thêm tiền xử lý camera vào training loader.

## Điều kiện báo hoàn thành

1. Chạy đủ số epoch cấu hình; các loss và metric đều hữu hạn.
2. Tạo được `best.pt` và `last.pt`.
3. Nạp lại `best.pt` thành model 2 lớp đúng tên.
4. Kiểm tra trọng số một lớp backbone đã đổi vượt sai số làm tròn FP16.
5. Dự đoán 6 ảnh validation (3 ảnh/lớp) với ngưỡng confidence cố định 0.25;
   lưu ảnh vẽ khung và dữ liệu dự đoán. Không có detection vẫn là đầu ra hợp lệ
   của kiểm tra chạy chương trình, nhưng không đồng nghĩa chất lượng model đạt.

Không đặt điều kiện mAP cao để tránh biến một kiểm tra kỹ thuật nhỏ thành quá
trình tối ưu trên validation. 3 epoch chưa chứng minh hội tụ hay dùng được để
cảnh báo té ngã. Một bbox `fall` trong ảnh cũng chưa xác nhận sự kiện ngã theo thời gian.

## File nào chịu trách nhiệm gì?

| File | Trách nhiệm |
|---|---|
| `smoke_data.py` | Đọc cấu hình, chọn subset, kiểm tra và sao chép ảnh/nhãn |
| `smoke_train.py` | Kiểm tra môi trường, tải model được ghim hash, train, reload, predict, báo cáo |
| `ai_pipeline/configs/caucafall_smoke.yaml` | Cấu hình nhỏ dành cho bước 5.3 |
| `ai_pipeline/tests/test_smoke_training.py` | Kiểm tra chọn dữ liệu, giới hạn chạy, chống rò rỉ và lỗi dữ liệu |
| `STAGE_5_3_REPORT.md` | Kết quả lần chạy thực tế và giới hạn cần lưu ý |

## Kết quả trong mỗi thư mục lần chạy

- `dataset/`: ảnh/nhãn subset, YAML, manifest truy vết và thống kê.
- `train/weights/best.pt`: checkpoint tốt nhất theo validation của chính subset.
- `train/weights/last.pt`: checkpoint cuối. Hai file có thể giống nhau nếu epoch
  cuối cũng là tốt nhất. Không hiểu `best` là model tốt nhất của toàn đồ án.
- `train/results.csv`, `train/args.yaml`, các biểu đồ loss/metric và confusion matrix.
- `reload_predictions/`: ảnh dự đoán và `predictions.json`; ground truth được ghi
  riêng để không nhầm với kết quả model.
- `smoke_report.json`, `epoch_progress.json`, `console.log`.
- `environment.json`, `package_versions.json`: môi trường thực tế, GPU, phiên bản,
  commit/branch và trạng thái working tree. Không thu thập biến môi trường/token.
- `ultralytics_settings/`, `matplotlib_cache/`: thiết lập/cache cục bộ của lần chạy;
  các tích hợp theo dõi/upload đám mây tùy chọn bị tắt.
- `source_snapshot/`: bản sao hai file thực thi và cấu hình dùng trong lần chạy,
  kèm SHA256 trong báo cáo để truy vết khi source tiếp tục thay đổi.

## Người khác chạy lại trên máy khác

Cần source code, dữ liệu CAUCAFall đã chuẩn bị đúng bước 5.1–5.2, Python 3.11 và
đúng bộ dependency. Source code trên Git **không kèm dataset, `.venv`, trọng số
hay kết quả runs**. Lần chạy mới sinh YAML theo đường dẫn máy đó; không sao chép
nguyên YAML chứa ổ `D:` rồi giả định chạy được ở mọi nơi.

Mã này kiểm tra Ultralytics 8.3.200 và Torch 2.7.1. GPU NVIDIA khác không yêu cầu
đổi kiến trúc YOLO; cần driver/PyTorch CUDA tương thích và đủ VRAM. Máy CPU dùng
Torch CPU và chỉ định `--device cpu`. Mac/AMD/MPS chưa được xác minh bằng lần thử
này; không hứa chạy giống hệt RTX 3050. Khi thiếu VRAM, tạo cấu hình riêng với batch
1 rồi chạy thư mục mới; không tự động chuyển CPU hay chạy dài ngoài dự kiến.

Seed/cấu hình/phiên bản/hash giúp truy vết và tái lập, nhưng không bảo đảm số đo
hay trọng số giống từng bit giữa GPU, driver và hệ điều hành khác nhau. Muốn hỗ
trợ một cấu hình khác cần chạy lại smoke test trên cấu hình đó.

Trọng số `.pt` được tải từ nguồn tin cậy, kiểm tra hash trước khi nạp. Không dùng
chức năng này để nạp các checkpoint không rõ nguồn gốc.

## Lỗi Polars `unknown feature flag: 'sse3'` trong terminal bị thiếu biến hệ thống

Lần chạy trên máy này ghi nhận `platform.machine()` rỗng vì cả
`PROCESSOR_ARCHITECTURE` và `PROCESSOR_ARCHITEW6432` đều thiếu trong tiến trình.
Windows và Python thực tế là x64. Polars 1.44.1 không nhận ra kiến trúc CPU,
nên lỗi lúc YOLO dùng Polars để đưa kết quả CSV vào checkpoint.

Không mặc định mọi lỗi SSE3 đều có nguyên nhân này. Trước tiên thử mở terminal
Windows/VS Code bình thường. Chỉ khi đã xác minh đúng trường hợp Windows x64:

```powershell
if ([System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString() -ne 'X64') {
    throw 'Đoạn kiểm tra này chỉ dành cho Windows x64 đã xác minh.'
}
$env:PROCESSOR_ARCHITECTURE = 'AMD64'
.\.venv\Scripts\python.exe -c "import platform, polars; print(platform.machine(), polars.__version__)"
```

Lệnh chỉ đặt thông tin kiến trúc trong phiên terminal hiện tại, không sửa Windows,
không cài/gỡ package và không đặt `POLARS_SKIP_CPU_CHECK`. Sau đó chạy lệnh smoke
ở trên trong cùng terminal. Mã đã kiểm tra Polars trước khi sao chép dữ liệu/train.

## Kiểm thử mã

```powershell
.\.venv\Scripts\python.exe -m pytest ai_pipeline/tests/test_smoke_training.py -q
# Với môi trường CUDA đang dùng của dự án:
$env:EXPECT_CUDA = '1'
.\.venv\Scripts\python.exe -m pytest ai_pipeline/tests -q
```

## Nguồn

- [YOLO11 — tài liệu Ultralytics](https://docs.ultralytics.com/models/yolo11/).
- [Chế độ huấn luyện](https://docs.ultralytics.com/modes/train/).
- [Trọng số chính thức được sử dụng](https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt).

Trước khi phân phối sản phẩm/model, kiểm tra điều kiện sử dụng của cả Ultralytics
và CAUCAFall; lần smoke test này không thực hiện đánh giá giấy phép.
