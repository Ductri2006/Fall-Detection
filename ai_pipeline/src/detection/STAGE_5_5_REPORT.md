# Báo cáo bước 5.5 — phân tích baseline phát hiện té ngã

Ngày thực hiện: 05/09/2026. Phạm vi: mô hình tốt nhất của bước 5.4 và toàn bộ validation Subject 8.

**Kết luận:** baseline đủ tốt để làm mốc so sánh cho bước 5.6. Trên validation, khả năng tìm lớp té ngã cao; các vấn đề đáng ưu tiên là tư thế chuyển tiếp, quỳ/ngồi, khung bao chưa khớp sát nhãn và cách xử lý nhiều dự đoán trên cùng một người. Confidence **0,65** là ứng viên cân bằng để thử tiếp, chưa phải ngưỡng đã xác nhận cho camera thực tế.

## 1. Những việc đã hoàn thành

1. Xác nhận bước 5.4 đã kết thúc bình thường: 15 epoch, dừng sớm theo patience 8, checkpoint tốt nhất ở epoch 7.
2. Kiểm tra SHA256 checkpoint, manifest, danh sách validation, cấu hình và các tệp nguồn đã được ghi nhận trong baseline.
3. Kiểm tra trước và sau đánh giá đủ **2.125 cặp ảnh/nhãn validation**; giải mã toàn bộ 2.125 ảnh trước suy luận. Kiểm tra nhãn mà bộ nạp thực sự sử dụng khớp với nhãn nguồn.
4. Đánh giá lại best.pt với đúng phiên bản thư viện và tham số validation. Bốn metric tổng hợp và confusion matrix **khớp hoàn toàn** với kết quả cuối bước 5.4.
5. Lưu dự đoán từng ảnh, confidence, lớp, khung bao, IoU và trạng thái ghép đúng ở 10 mức IoU; giữ nguyên thứ tự nạp ảnh để tái tạo AP chính xác.
6. Xuất metric từng lớp, quét **101 mức confidence**, lập bảng theo 10 hoạt động và danh sách đầy đủ ảnh lỗi tại 8 ngưỡng tiêu biểu.
7. Phân tích đường học, chất lượng định vị, ảnh có nhiều dự đoán, lỗi gần thời điểm nhãn chuyển lớp; tạo và xem trực tiếp **8 trang ảnh minh chứng** cùng các biểu đồ phân tích.
8. Bổ sung 3 mô-đun phân tích, bộ kiểm thử và hướng dẫn chạy lại trong dự án; thực hiện **15 kiểm thử**, kiểm tra tái tạo AP/P/R/F1 và kiểm tra bảo vệ dữ liệu.

Không huấn luyện lại hoặc resume baseline. Không đổi checkpoint, nhãn, cấu hình huấn luyện hoặc bảy tệp nguồn của baseline. Không đọc ảnh/nhãn train hoặc test trong các lần đánh giá/phân tích; không commit/push. Bước 5.6, camera, tracking, backend và Flutter chưa được triển khai trong bước này.

## 2. Mô hình, dữ liệu và phương pháp

- Run nguồn: `D:\Topic4-NCKH\ai_pipeline\runs\step5_4_20260904_baseline_b8`.
- Checkpoint: `train/weights/best.pt`; SHA256 `fe619387005fbb232bcd5e462e6e2b9e4ad839d15ff882a60d4c54738065c140`.
- Dữ liệu: Subject 8, 2.125 ảnh, 1.421 đối tượng nofall và 704 đối tượng fall; mỗi ảnh có một người được gán nhãn. Tên hoạt động là ngữ cảnh video, không thay thế nhãn lớp của ảnh.
- Runtime: Python 3.11.9, PyTorch 2.7.1+cu126, Ultralytics 8.3.200, RTX 3050 Laptop, FP16. Đánh giá ảnh kích thước 640, batch 16, workers 0, rectangular batching, không augmentation.
- Thu dự đoán ở confidence > 0,001, NMS IoU 0,7, max_det 300, multi_label=True theo validator. Ngưỡng NMS này khác IoU dùng chấm chất lượng khung.
- Metric tại ngưỡng cố định: ghép đúng lớp, IoU ≥ 0,50, mỗi nhãn ghép tối đa một dự đoán; dự đoán dư tính FP. Ghép lại sau khi lọc confidence.
- Confusion matrix Ultralytics: hàng là lớp dự đoán, cột là lớp thật; ghép theo IoU cao nhất không xét lớp, IoU > 0,45, confidence > 0,25.
- Quét ngưỡng từ cùng bộ dự đoán đã lưu, không lặp huấn luyện. AP/P/R/F1 tái dựng từ dữ liệu lưu khớp validator trong sai số 1e-12.

Điểm kỹ thuật đã xử lý trong quá trình kiểm tra: FP16 tạo nhiều confidence bằng nhau; sắp lại ảnh theo tên trước khi tính AP có thể đổi thứ tự các điểm đồng hạng. Bản xuất cuối giữ `validation_index` đúng thứ tự bộ nạp và đã vượt kiểm tra tái dựng. Bản thử ban đầu được giữ riêng trong thư mục làm việc, không dùng cho kết luận.

## 3. Metric chính thức của best.pt

| Lớp | Số nhãn | Precision | Recall | F1 | AP50 | AP50–95 |
|---|---:|---:|---:|---:|---:|---:|
| Không té — nofall | 1.421 | 99,5155% | 96,4110% | 97,9387% | 99,4423% | 78,4692% |
| Té ngã — fall | 704 | 97,6397% | 99,8947% | 98,7543% | 99,3621% | 70,9776% |
| Trung bình hai lớp | 2.125 | 98,5776% | 98,1528% | — | 99,4022% | 74,7234% |

P/R/F1 trong bảng do thư viện nội suy tại confidence **0,6196196**, vị trí tối ưu trên đường F1 trung bình đã làm trơn. Vì vậy chúng không bắt buộc bằng phép chia từ số lượng nguyên ở ngưỡng làm tròn 0,62. AP được tính qua dải confidence, không phải “tỷ lệ số ảnh đúng” tại một ngưỡng.

AP50 cao cho thấy mô hình thường tìm được đúng lớp với mức chồng khung tương đối. Khi đòi hỏi khung sát hơn, lớp fall giảm rõ: AP75 **83,8840%**, AP90 **19,3206%**, trong khi nofall tương ứng **95,4628%** và **33,7777%**. Đây là hướng cải thiện định vị so với nhãn, không đồng nghĩa mô hình bỏ sót từng ấy sự kiện té ngã.

## 4. So sánh confidence bằng số lượng cụ thể

Tất cả dòng dưới chấm lớp fall với IoU ≥ 0,50. Trong lần đánh giá này, các FP fall ở các ngưỡng được liệt kê tương ứng với cùng số ảnh nofall có dự đoán fall. Đây là sự trùng số quan sát được, không phải quy tắc chung.

| Confidence > | Fall đúng / 704 | Fall bỏ sót | FP fall | Precision fall | Recall fall | F1 trung bình hai lớp |
|---|---:|---:|---:|---:|---:|---:|
| 0,25 | 704 | 0 | 49 | 93,49% | 100,00% | 97,70% |
| 0,50 | 704 | 0 | 29 | 96,04% | 100,00% | 98,23% |
| 0,62 | 703 | 1 | 17 | 97,64% | 99,86% | 98,35% |
| **0,65** | **703** | **1** | **13** | **98,18%** | **99,86%** | **98,49%** |
| 0,70 | 702 | 2 | 7 | 99,01% | 99,72% | 98,37% |
| 0,76 | 697 | 7 | 5 | 99,29% | 99,01% | 97,52% |
| 0,80 | 529 | 175 | 1 | 99,81% | 75,14% | 86,71% |
| 0,90 | 0 | 704 | 0 | Không xác định | 0,00% | 0,00% |

**Đề xuất cho thử nghiệm kế tiếp:** lấy 0,65 làm ứng viên cân bằng, giữ 0,50 và 0,70 làm các điểm so sánh. 0,65 đạt F1 trung bình hai lớp cao nhất trên lưới đã khảo sát; khác 0,6196 của thư viện vì một bên dùng số đếm thật trên lưới, bên kia tối ưu đường nội suy đã làm trơn.

Nếu chỉ tối đa precision fall với điều kiện recall fall ≥99% trên validation hiện tại, lưới chọn 0,76. Điều kiện 99% là kịch bản phân tích, chưa phải yêu cầu sản phẩm. Không chọn 0,76 chỉ vì đạt một cực trị trên một người; khi tăng gần 0,80, recall sụt mạnh. Confidence chưa được kiểm định là xác suất đúng đã hiệu chuẩn.

Ở 0,65, lớp nofall đạt TP=1.369, FP=5, FN=52, P=99,64%, R=96,34%. Một người có thể không được giữ lại nếu confidence thấp; do đó cần tính cả tác động lên bước tracking sau này, không chỉ nhìn recall fall.

## 5. Lỗi nằm ở đâu và ảnh cho thấy điều gì?

Chọn confidence 0,62 để xem ảnh quanh ngưỡng chính thức. Các ảnh minh chứng là mẫu chọn có chủ đích theo hoạt động và giãn các frame gần nhau, không thay thế danh sách lỗi đầy đủ.

| Hoạt động nguồn | Nhãn nofall | Nhãn fall | Ảnh nofall có dự đoán fall | Khung fall bỏ sót |
|---|---:|---:|---:|---:|
| Fall backwards | 64 | 149 | 2 | 0 |
| Fall forward | 40 | 83 | 0 | 0 |
| Fall left | 57 | 146 | 1 | 1 |
| Fall right | 59 | 171 | 4 | 0 |
| Fall sitting | 80 | 155 | 3 | 0 |
| Hop | 167 | 0 | 0 | 0 |
| Kneel | 257 | 0 | 4 | 0 |
| Pick up object | 267 | 0 | 0 | 0 |
| Sit down | 213 | 0 | 3 | 0 |
| Walk | 217 | 0 | 0 | 0 |

**Tư thế chuyển tiếp gần ranh giới nhãn:** 10/17 ảnh báo fall trên nhãn nofall nằm trong các chuỗi té, trước frame đầu tiên được gán fall từ 1–6 số thứ tự frame. Ví dụ `cas800063–064` đứng trước `cas800065`; `cds800056–059` đứng trước `cds800060`. Trong ảnh đã xem, người đang hạ thấp/nghiêng người hoặc chống xuống sàn. Có sự khó phân biệt từ một ảnh đơn gần ranh giới gán nhãn. Chưa kết luận nhãn sai hoặc mô hình “cảnh báo sớm đúng”; theo nhãn hiện tại chúng vẫn là FP.

**Hoạt động thường ngày dễ nhầm:** 7/17 ảnh còn lại thuộc quỳ (4) và ngồi xuống (3). Ảnh `ars800054` cho thấy người quỳ/thấp người; `ses800056` cho thấy người cúi khi ngồi xuống. Đây là các mẫu âm khó hữu ích để định hướng kiểm tra dữ liệu train và cải tiến, không phải lý do chuyển ảnh validation sang train.

**Một khung fall bị bỏ ở 0,62:** `Fall left / cis800058`, cũng là frame đầu tiên có nhãn fall của chuỗi. Confidence fall cao nhất là **0,6083984**, thấp hơn ngưỡng 0,62; vì vậy không còn khung fall sau lọc. Ở 0,50 khung này được nhận đúng. Đây là ví dụ trực tiếp về sự đánh đổi của confidence.

**Chất lượng khung:** các ảnh `cfs800035`, `cfs800038`, `cfs800041` và một số ảnh nằm trong chuỗi té ngửa cho thấy khung dự đoán và khung nhãn có chiều cao/diện tích khác nhau đáng kể. Cần rà soát quy tắc độ chặt của khung và dữ liệu tương tự trong train trước khi chọn cải tiến. Chưa có căn cứ để tự đổi nhãn validation. Ở confidence 0,62, số fall khớp IoU ≥0,50 là 703; yêu cầu ≥0,75 còn 606, ≥0,90 còn 206.

**Nhiều dự đoán trên một người:** tại 0,25 có 42 ảnh đồng thời có dự đoán fall và nofall; tại 0,62 còn 2, tại 0,65 còn 1, tại 0,70 không còn trong validation này. Ảnh `cams800067` cũng minh họa hai khung nofall trên cùng người. Hậu xử lý là một phần cần kiểm chứng trước tích hợp. Mã nguồn Ultralytics 8.3.200 dùng multi_label=True cho validator, còn đường `predict` mặc định dùng multi_label=False; không giả định các con số validation sẽ giữ nguyên khi đổi đường suy luận.

## 6. Vì sao confusion matrix và bảng threshold khác nhau?

Matrix chính thức ở confidence >0,25, IoU >0,45:

| Dự đoán \ Nhãn thật | nofall | fall | background |
|---|---:|---:|---:|
| nofall | 1.390 | 2 | 28 |
| fall | 28 | 702 | 23 |
| background | 3 | 0 | 0 |

Matrix ghép khung theo IoU mà không xét lớp. Khi có hai khung khác lớp cho cùng người, khung sai lớp có thể được ghép vì IoU nhỉnh hơn, khung đúng lớp trở thành khung không ghép. Metric AP và bảng threshold ghép có xét lớp. Vì thế matrix cho fall TP=702, FP=51, FN=2, nhưng bảng ghép đúng lớp tại IoU ≥0,50 cho TP=704, FP=49, FN=0. Cả hai được tái tạo trực tiếp từ dữ liệu, không phải sửa số để làm đẹp.

Các số FP là số khung; 51 FP từ matrix không có nghĩa 51 cảnh báo độc lập. Việc bảng threshold ở lần này có FP fall bằng số ảnh báo nhầm đã được kiểm tra riêng bằng quy tắc “có ít nhất một dự đoán fall trên ảnh nofall”. Chưa có cách gộp theo thời gian hoặc đánh giá sự kiện.

## 7. Đường học và dấu hiệu cần cải thiện

Từ epoch 7 đến epoch 15, train box loss giảm 15,25%, train classification loss giảm 21,95%, nhưng validation mAP50–95 giảm từ 74,714% xuống 72,617%, tức **2,097 điểm phần trăm**. Validation box loss tăng 5,23%, DFL loss tăng 3,72%; validation classification loss vẫn giảm nhẹ 2,07%.

Kết quả phù hợp với việc khả năng tổng quát hóa về định vị không tiếp tục cải thiện sau epoch 7, dù mô hình tiếp tục khớp dữ liệu train tốt hơn. Đây là dấu hiệu cần kiểm soát overfitting/dao động validation, không phải kết luận mọi thành phần đều overfit. Train và validation cũng khác augmentation nên không diễn giải độ chênh loss một cách máy móc. Giữ best.pt ở epoch 7; chưa có căn cứ chạy tiếp chỉ để đủ 30 epoch.

## 8. Giới hạn và việc tiếp theo

Validation chỉ có một người và nhiều ảnh liên tiếp của 10 chuỗi hoạt động; các ảnh không độc lập. Bộ này cũng không kiểm tra phòng trống hoặc nhiều người. Không suy ra độ nhạy trên dân số, cảnh báo giả/giờ, độ trễ phát hiện sự kiện hoặc độ tin cậy trên EZVIZ. Các ảnh minh chứng cùng bối cảnh phòng/góc camera không đại diện cho mọi môi trường thực tế.

Thời gian inference trung bình khoảng 3,64 ms/ảnh là phép đo theo batch 16 trong validator trên GPU; không phải FPS đầu cuối gồm RTSP, giải mã, tracking, xử lý thời gian và gửi cảnh báo.

**Bước 5.6 nên thực hiện theo từng thử nghiệm có kiểm soát:**

1. Giữ baseline epoch 7 làm mốc; xác định rõ đường suy luận sẽ dùng khi tích hợp và kiểm tra hậu xử lý một nhãn/khung, khung trùng, cùng các mức confidence 0,50 / 0,65 / 0,70 trên validation.
2. Rà soát các mẫu train quỳ, ngồi, chuyển tiếp và các kiểu khung tương tự lỗi đã thấy; giữ nguyên phân chia theo người. Nếu sửa dữ liệu, có danh sách thay đổi và lý do, không âm thầm sửa validation để tăng điểm.
3. Chỉ khi cần huấn luyện cải tiến, thay từng yếu tố, giữ split và seed để so sánh; theo dõi precision/recall fall, AP50–95, các trường hợp bỏ sót và báo nhầm. Chưa có lý do tự tăng kích thước model trong giới hạn GPU 4 GB.
4. Khi đã chọn và đóng băng model, ngưỡng và hậu xử lý, mới chuyển sang **5.7: đánh giá held-out test Subjects 9–10**. Không dùng test để dò ngưỡng.
5. Sau đánh giá mô hình mới tiến tới camera, tracking và logic xác nhận theo thời gian; đó là nơi đo cảnh báo theo sự kiện và độ trễ thực tế.

## 9. Hồ sơ bàn giao

Thư mục kết quả: `[đường dẫn bằng chứng cục bộ]`.

- `official_metrics.json`: metric đầy đủ, chưa làm tròn.
- `validation_predictions.jsonl`: dự đoán của đủ 2.125 ảnh, có chỉ số thứ tự đánh giá.
- `analysis/threshold_sweep.csv`, `operating_points.csv`, `per_activity.csv`: bảng ngưỡng và hoạt động.
- `analysis/all_frames_selected_thresholds.csv`, `errors_selected_thresholds.csv`: toàn bộ kết quả/ảnh lỗi ở các ngưỡng đã chọn.
- `analysis/errors_near_label_transition.csv`, `adjacent_error_spans.csv`: đối chiếu ranh giới nhãn và dãy frame lỗi liền kề; không phải số sự kiện hoặc giây.
- `analysis/gallery_*.jpg`, `gallery_index.json`: 8 trang minh chứng và chỉ mục truy về ảnh/nhãn.
- `analysis/threshold_tradeoff.png`, `errors_by_activity.png`, `localization_ap.png`: biểu đồ đã xem kiểm tra.
- `analysis_status.json`, `completion_verification.json`, `artifact_manifest.json`: tình trạng chạy, kiểm tra cuối và mã băm hồ sơ.
- `source/`: bản mã và hướng dẫn đã bàn giao; cùng các tệp mới tương ứng trong `ai_pipeline/src/detection` và bộ kiểm thử trong `ai_pipeline/tests`.

Toàn bộ số liệu dựa trên lần chạy tại máy này và mã nguồn Ultralytics 8.3.200 đã cài. [Tài liệu validation chính thức](https://docs.ultralytics.com/modes/val/) dùng làm tài liệu tham khảo chung; tài liệu trực tuyến có thể mô tả phiên bản mới hơn.
