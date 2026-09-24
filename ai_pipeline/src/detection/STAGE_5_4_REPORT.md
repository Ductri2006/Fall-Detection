# Báo cáo bước 5.4 — Baseline đầy đủ YOLO11n trên CAUCAFall

> **Cập nhật 24/09/2026:** Phần dưới là ảnh chụp tiến độ ngày 04/09 khi lượt
> huấn luyện còn đang chạy. Sau đó baseline đã hoàn thành 15 epoch, dừng sớm,
> checkpoint tốt nhất ở epoch 7. Xem [báo cáo bước 5.5](STAGE_5_5_REPORT.md)
> để biết trạng thái sau khi hoàn thành; không dùng dòng “đang chạy” bên dưới
> làm trạng thái hiện tại.

Ngày triển khai: **04/09/2026**. Giờ trong tài liệu là giờ Việt Nam (UTC+7).

## 1. Trạng thái thực tế

**Đã triển khai và kiểm thử chương trình; lượt baseline đầy đủ đang chạy,
chưa có kết luận chất lượng cuối cùng.**

- Lượt chính: `ai_pipeline/runs/step5_4_20260904_baseline_b8/`.
- Khởi động lúc **12:10**, sau đó kiểm tra dữ liệu trước khi train.
- Epoch 1 hoàn tất và lưu checkpoint lúc **12:26:33**, mất **600,29 giây**
  (khoảng 10 phút, gồm train/validation và lưu ở ranh giới epoch).
- Tại **12:27**, tiến trình đang học epoch 2; `last_completed_epoch=1`.
- Bộ kiểm tra đã xác nhận đúng 13.244 ảnh train, 2.125 ảnh validation, không
  đưa ảnh/nhãn test vào loader. Cả hai loader khớp nhãn nguồn.
- Trạng thái cập nhật thực tế nằm trong `baseline_report.json` của lượt chạy.
  Đây là ghi nhận tại thời điểm trên, không phải cam kết tiến trình vẫn sống
  ở mọi thời điểm đọc tài liệu.

Chỉ kết luận hoàn thành khi báo cáo ghi `status: complete` sau khi đã huấn
luyện, lưu/nạp lại checkpoint và kiểm tra dữ liệu sau lượt chạy. Trạng thái
`training` hoặc có file `best.pt` chưa có nghĩa toàn bộ bước đã xong.

### Số liệu tạm thời của epoch 1, không phải kết quả cuối

| Metric detection trên toàn bộ validation | Giá trị |
|---|---:|
| Precision, trung bình hai lớp | 93,22% |
| Recall, trung bình hai lớp | 92,06% |
| mAP@50 | 96,86% |
| mAP@50–95 | 66,42% |

Các số này lấy từ `epoch_progress.json` và `baseline_report.json`; không
phải accuracy nhị phân hoặc tỷ lệ cảnh báo ngã đúng trên camera thật. Một
epoch chưa đủ để kết luận hội tụ, ổn định hoặc chọn phương án cuối.

Sau lần lưu này đã kiểm tra trong tiến trình Python mới trên CPU:
`resume_last.pt` khớp SHA256 trong `resume_state.json`, đúng epoch 1, còn
optimizer, đúng tên hai lớp và các tham số đều hữu hạn. `best.pt` và `last.pt`
đều tồn tại, mỗi file 16.060.001 byte tại mốc này. Hai checkpoint bằng nhau
ở epoch đầu là bình thường; chúng sẽ tiếp tục được cập nhật khi học.

Nếu giữ tốc độ khoảng 10 phút/epoch và chạy đủ 30 epoch, lượt chính cần
khoảng **5 giờ cộng phần chuẩn bị/kết thúc**; dự phòng khoảng 5–6 giờ.
Đây là ước lượng từ epoch đầu, không phải giờ hoàn tất chắc chắn. Các epoch
sau có thể nhanh/chậm khác nhau và cơ chế dừng sớm có thể kết thúc trước 30.

## 2. Bước này làm gì khác với bước 5.3?

| Nội dung | 5.3: smoke test | 5.4: baseline này |
|---|---|---|
| Mục tiêu | Kiểm tra luồng học, lưu, nạp model hoạt động | Tạo mốc chất lượng đầu tiên trên toàn bộ train/validation |
| Train | 280 ảnh | 13.244 ảnh |
| Validation | 80 ảnh cân bằng hai lớp | 2.125 ảnh theo phân phối đầy đủ của Subject 8 |
| Epoch | 3 | Tối đa 30; có dừng sớm |
| Batch train | 2 | 8, đã thử trên GPU thật |
| Augmentation | Tắt cho kiểm tra nhỏ | Biến đổi ánh sáng/hình học nhẹ, không xoay/lật dọc |
| Khởi tạo | YOLO11n COCO | Khởi tạo lại YOLO11n COCO, không nối tiếp checkpoint smoke |

Mốc khoảng **70% ở bước 5.3 là Recall trung bình hai lớp**, không phải
accuracy tổng thể, không phải xác suất cảnh báo ngã chính xác ngoài đời.
Baseline không có cam kết trước đạt 90% hay 95%. Tăng số ảnh, học lâu hơn và
augmentation có thể giúp, nhưng phải kiểm chứng bằng kết quả validation.

Hai lượt dùng validation khác nhau về số lượng và tỷ lệ lớp. Vì vậy không
lấy chênh lệch hai con số rồi kết luận mức cải thiện trong một thí nghiệm
được kiểm soát. Các thử nghiệm cải tiến tiếp theo cần giữ nguyên tập
validation, cách đo và protocol đã chốt.

## 3. Dữ liệu đã xác minh trước khi học

| Tập | Subject | nofall | fall | Tổng ảnh |
|---|---|---:|---:|---:|
| Train | 1–7 | 9.101 | 4.143 | 13.244 |
| Validation | 8 | 1.421 | 704 | 2.125 |

Tập test gồm **4.630 ảnh, Subject 9–10**, tiếp tục giữ riêng. Trainer loại
dòng test trước khi truy cập đường dẫn ảnh/nhãn, không tạo YAML chứa test và
không dùng test để lựa chọn model.

Kết quả trước lượt chính:

- **15.369 cặp ảnh/nhãn** đã đối chiếu SHA256, kiểm tra nhãn và giải mã ảnh.
- Không phát hiện ảnh trùng hash giữa train và validation.
- 56 bản lặp ảnh trong train, thuộc 39 nhóm hash, được giữ nguyên để không
  âm thầm đổi phiên bản dữ liệu đã chốt; validation không có ảnh lặp hash.
- Loader thực tế kiểm tra cả đường dẫn lẫn cặp ảnh–nhãn theo từng phần tử,
  không chỉ kiểm đếm số file.
- Lượt chính dùng danh sách đường dẫn tới dữ liệu processed có sẵn:
  **không sao chép lại hơn 6 GB ảnh/nhãn**. Chỉ cache nhãn dẫn xuất của
  train/val có thể được Ultralytics tạo lại; không sửa ảnh/nhãn nguồn.
- Không tải thêm dataset, không xóa dữ liệu, không đọc camera hay mã xác thực.

SHA256 manifest đầu vào:

```text
69fddf9c4a3416d0faa8387fb3e6faef114754e645e46b89462ee1ff73b88eaa
```

## 4. Cấu hình học đã chốt

- **YOLO11n detection**, hai lớp `0=nofall`, `1=fall`, đầu ra có bounding box.
- Trọng số COCO chính thức có SHA256 cố định; không tải hoặc thay model
  âm thầm khi thiếu file. Không dùng trọng số từ preflight.
- Tối đa **30 epoch**, `patience=8`, chọn checkpoint tốt theo validation.
- `imgsz=640`, train batch **8**, validation batch **16**, workers **0**.
- `nbs=16`: dùng tích lũy gradient, không giữ 16 ảnh train đồng thời trong VRAM.
- AdamW, learning rate đầu `0.001`, cosine schedule, warmup 3 epoch, seed 42.
- AMP trên CUDA sau khi kiểm tra tương thích; không tự chuyển sang CPU nếu lỗi GPU.
- Điều chỉnh nhẹ màu/độ sáng, dịch chuyển, co giãn và lật ngang khi train.
  Tắt xoay, lật dọc, mosaic, mixup, cutmix, copy-paste và multi-scale.

Máy thực nghiệm: RTX 3050 Laptop 4 GB; Python 3.11.9;
Torch 2.7.1+cu126; Ultralytics 8.3.200. Số 8.3.200 là phiên bản thư viện,
không có nghĩa kiến trúc model là YOLOv8.

## 5. Kiểm thử đã làm trước lượt dài

1. **97 test và 190 subtest đạt** trong bộ kiểm thử AI pipeline, gồm dữ liệu,
   cấu hình, chống dùng test, ghép ảnh–nhãn, lưu báo cáo và điều kiện resume.
2. Preflight GPU trên 280 train/80 validation, batch 8/16, hoàn thành 2 epoch
   trong **40,40 giây tổng thời gian**; riêng lời gọi training khoảng 27,71 giây.
3. Đỉnh bộ nhớ PyTorch: **allocated 1.144,30 MiB**, **reserved 1.246 MiB**.
   Đây không phải tổng VRAM toàn máy; màn hình/ứng dụng khác dùng thêm bộ nhớ.
4. Lưu được `best.pt`, `last.pt` và checkpoint phục hồi còn optimizer.
5. Trong một tiến trình Python mới: kiểm tra hash, nạp lại `best.pt` và chạy
   suy luận trên CPU thành công. Đây là kiểm tra kỹ thuật, không chứng minh
   độ chính xác hoặc tốc độ của mọi máy khác.

Lượt preflight thành công:
`ai_pipeline/runs/step5_4_20260904_preflight_b8_retry/`.

Lượt thử đầu `step5_4_20260904_preflight_b8/` phát hiện bộ kiểm tra giả định
metadata `shape` luôn còn trong loader validation. Ultralytics đã bỏ trường
này khi dùng validation dạng rectangular. Đã sửa kiểm tra phù hợp và thêm
test trước khi thử lại. Đây không phải lỗi OOM; log lỗi được giữ nguyên.

## 6. Những file đã bổ sung

| File | Trách nhiệm |
|---|---|
| `ai_pipeline/configs/caucafall_baseline.yaml` | Cấu hình cố định cho lượt baseline |
| `ai_pipeline/src/detection/baseline_data.py` | Kiểm tra tính toàn vẹn train/val, tạo danh sách file không sao chép ảnh |
| `ai_pipeline/src/detection/baseline_train.py` | Đối chiếu loader, preflight, huấn luyện, checkpoint, resume và báo cáo |
| `ai_pipeline/tests/test_baseline_data.py` | Kiểm thử lớp dữ liệu của baseline |
| `ai_pipeline/tests/test_baseline_training.py` | Kiểm thử cấu hình, trạng thái, loader và phục hồi |
| `ai_pipeline/src/detection/BASELINE_GUIDE.md` | Hướng dẫn chạy, theo dõi, dừng và tiếp tục |
| `ai_pipeline/src/detection/STAGE_5_4_REPORT.md` | Báo cáo triển khai và mốc kiểm tra thực tế này |

README gốc và README detection có liên kết tới bước mới. Không đổi code
Flutter, không triển khai backend, không commit/push GitHub trong lần này.
Branch vẫn là `codex/docker-development-environment`. Giữ nguyên các thay đổi
chưa commit của người dùng.

## 7. Theo dõi và kết quả sẽ có khi hoàn tất

Trong thư mục lần chạy chính:

- `baseline_report.json`: trạng thái, dữ liệu, môi trường, epoch đã lưu, metric.
- `epoch_progress.json`: metric và thời gian từng epoch sau khi lưu model.
- `train/results.csv`: diễn biến loss, Precision, Recall, mAP qua các epoch.
- `train/weights/best.pt`, `last.pt`: trọng số tốt nhất/cuối theo validation.
- `resume_last.pt`, `resume_state.json`: checkpoint còn optimizer và hash.
- `final_validation.json`: kết quả đánh giá cuối, chỉ có sau bước tương ứng.
- `train/`: biểu đồ training/validation và confusion matrix do thư viện tạo.
- `reload_predictions/`: dự đoán minh họa sau khi nạp lại model tốt nhất.
- `source_snapshot/` và thông tin môi trường: truy vết mã/cấu hình lần chạy.

Log chạy nền là hai file cùng cấp thư mục:
`step5_4_20260904_baseline_b8.stdout.log` và
`step5_4_20260904_baseline_b8.stderr.log`.

Không chạy thêm một lượt baseline thứ hai trong khi lượt này còn hoạt động.
Giữ máy cắm sạc, tránh sleep/hibernate và các tác vụ GPU nặng. Chương trình
không tự thay đổi thiết lập nguồn của Windows. Hướng dẫn yêu cầu dừng sau
epoch và resume nằm trong [BASELINE_GUIDE.md](BASELINE_GUIDE.md).

Sau khi hoàn tất mới tổng hợp chất lượng tốt nhất, Recall riêng lớp fall,
Precision, mAP và các lỗi bỏ sót/báo nhầm trên validation. Ma trận nhầm lẫn
của **detection** có thể chứa thêm background; không gọi nó là ma trận nhị
phân bốn ô nếu chưa định nghĩa rõ quy tắc đánh giá tương ứng.

Chưa dùng test để chốt số liệu, chưa đánh giá trên EZVIZ và chưa đo hiệu quả
cảnh báo ngã theo thời gian thực. Những kết luận đó cần bước thực nghiệm riêng.
