# Bước 5.7 — đánh giá thành phần detection trên test đã giữ riêng

Đây là lượt đánh giá cuối của **thành phần YOLO theo ảnh** đã đóng băng ở bước
5.6. Không phải đánh giá toàn hệ thống RTSP, tracking, pose hoặc cảnh báo ngã.

## Giao thức

- Model: best.pt epoch 7 của baseline 5.4, kiểm tra SHA256 trước khi nạp.
- Profile: `ai_pipeline/configs/caucafall_inference_frozen.json`, confidence
  0,65, validation_aligned, CUDA/FP16, class-aware NMS IoU 0,70, batch 1.
- Test: Subject 9–10, đúng 4.630 ảnh (3.088 nofall, 1.542 fall), giữ nguyên
  nhãn và các ảnh trùng đã có trong bản dữ liệu 5.2.
- Kết quả chính lấy trực tiếp từ FrameDetector; ghép đúng lớp và IoU ≥0,50.
- Bản sao đầu ra thô của cùng một lượt forward dùng cho AP với confidence
  sàn 0,001. Không đổi ngưỡng của predictor đã đóng băng; kiểm tra tái dựng
  chính xác đầu ra 0,65 trên mỗi frame. AP không dùng để chọn ngưỡng mới.
- Báo cáo tổng, từng Subject, từng hoạt động và từng cặp Subject–hoạt động.
- Ma trận 3×3 là chẩn đoán ghép không xét lớp ở IoU ≥0,50, confidence >0,65;
  có background. Không suy TN hoặc accuracy nhị phân từ ma trận này.
- Không đặt mục tiêu accuracy để quyết định đánh giá “đạt”. Hoàn thành nghĩa
  là chạy đúng/đủ giao thức, kiểm tra tính toàn vẹn và báo cáo cả kết quả xấu.

## Thứ tự thực hiện

Trước khi mở test, kiểm thử mã bằng dữ liệu tổng hợp và kiểm chứng cơ chế thu
đầu ra trên các ảnh validation đã có kết quả. Sau đó tạo `test_plan.json` cùng
hash nguồn, profile, checkpoint, dữ liệu và thư viện. Kế hoạch được ghi trước
khi đọc ảnh/nhãn test hoặc chạy model trên test.

Chạy từ gốc dự án bằng `.venv` đã xác minh. Thư mục output mới phải nằm ngoài
repo để đánh giá không ghi vào dự án/dataset. Không chạy lệnh dưới đây để dò
kết quả nhiều lần; đây là cú pháp tái lập giao thức trong bối cảnh nghiên cứu
được quản lý, không phải lời khuyên dùng lại test cho lựa chọn model.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.heldout_test plan `
  --repo D:\Topic4-NCKH `
  --baseline D:\Topic4-NCKH\ai_pipeline\runs\step5_4_20260904_baseline_b8 `
  --dataset D:\Topic4-NCKH\ai_pipeline\data\processed\caucafall_yolo `
  --stage56 C:\results\step5_6_final_20260906 `
  --output C:\results\new_step5_7

.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.heldout_test capture `
  --output C:\results\new_step5_7

.\.venv\Scripts\python.exe -B -X utf8 -m ai_pipeline.src.detection.heldout_report `
  --output C:\results\new_step5_7
```

`--stage56` là thư mục hồ sơ hoàn thành 5.6; thư mục 5.5 tương ứng cần giữ ở
cùng cấp theo cấu trúc bàn giao hiện tại. Các đường dẫn trong hồ sơ gốc cần
được giải quyết đúng khi chuyển máy; không mặc định cấu hình ổ D chạy ở mọi nơi.

Capture từ chối khi đã có `capture_status.json`, kể cả lượt trước bị lỗi.
Không tự resume hay xóa trạng thái để chạy lại. Nếu lỗi kỹ thuật, phải ghi
nhận đã đọc/chạy tới đâu và xử lý minh bạch, không chọn lần cho số đẹp nhất.
Việc tính lại báo cáo từ dự đoán đã lưu không phải chạy model lần nữa; nếu cần
điều chỉnh cách trình bày, giữ nguyên bằng chứng và ghi nhận phiên bản báo cáo.

## Tệp đầu ra

- `test_plan.json`, `plan_receipt.json`, `source_snapshot/`: kế hoạch trước test.
- `capture_status.json`: tiến độ, trạng thái và bằng chứng kiểm tra trước/sau.
- `test_predictions_frozen.jsonl`: kết quả chính ở 0,65 cho đủ 4.630 ảnh.
- `test_predictions_ap.jsonl`: nhánh hậu xử lý phụ phục vụ AP từ cùng forward.
- `timing.json`: thời gian lời gọi đã có thêm thao tác sao chép raw head;
  chưa gồm đọc file, xử lý AP phụ hoặc bất kỳ công đoạn camera/sự kiện nào.
- `analysis/`: TP/FP/FN, P/R/F1, AP, ma trận, bảng lỗi, biểu đồ, ảnh minh họa.
- `runtime/`: môi trường và thiết lập cục bộ, không upload vào dịch vụ theo dõi.
- `STAGE_5_7_REPORT.md`, `completion_verification.json`: báo cáo bàn giao cuối.

Lớp bảo vệ Python chặn ghi vào repo/dataset và đọc ảnh/nhãn train/validation
trong tiến trình test; đây là lớp bổ sung, không phải sandbox hệ điều hành.

## Kiểm thử

```powershell
$env:EXPECT_CUDA = '1'
.\.venv\Scripts\python.exe -B -m pytest ai_pipeline/tests -q -p no:cacheprovider
```

Không chạy kiểm thử bằng cách gọi evaluator trên test thật. Unit test dùng
dữ liệu giả cho kiểm tra split, đường dẫn, số lượng, ghép IoU, AP và raw head.

Sau lượt 5.7, Subject 9–10 đã là tập được đánh giá. Nếu dùng lỗi test để đổi
model/ngưỡng, cần một chu kỳ phát triển mới và tập đánh giá độc lập phù hợp;
không tiếp tục gọi cùng tập này là test chưa từng dùng cho lựa chọn.
