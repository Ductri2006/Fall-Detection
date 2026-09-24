# Báo cáo hoàn thành bước 5.6 — tinh chỉnh suy luận phát hiện té ngã

Ngày thực hiện: 06/09/2026. Dự án: `D:\Topic4-NCKH`.

**Đã hoàn thành bước 5.6 trong phạm vi tinh chỉnh có kiểm soát và đóng băng thành phần phát hiện theo ảnh.** Kết quả bàn giao là cấu hình confidence **0,65**, tiền xử lý `validation_aligned` và giao diện `FrameDetector`. Chạy lại bằng mã đã cài vào dự án trong một tiến trình mới cho kết quả khớp chính xác trên toàn bộ **2.125 ảnh validation**.

Trọng số được chọn vẫn là YOLO11n `best.pt` ở epoch 7 của bước 5.4. Bước này không huấn luyện thêm. Đóng góp chính là tìm và khắc phục chênh lệch giữa đường đánh giá validation với đường suy luận từng frame, rồi tạo một cấu hình có thể dùng nhất quán ở bước đánh giá tiếp theo.

## 1. Những việc đã làm và kết quả kiểm chứng

| Công việc | Bằng chứng / kết quả |
|---|---|
| Khôi phục mốc đối chứng 5.5 | Dự đoán tham chiếu khớp chính xác; chênh lệch bốn metric chính bằng 0 |
| So sánh hậu xử lý | 5 nhánh, 25 điểm đánh giá; ba ngưỡng chính 0,50 / 0,65 / 0,70 |
| Kiểm tra phép lọc theo confidence | 12.750 đối chiếu dự đoán trực tiếp với dự đoán đã lưu; không có khác biệt |
| Tìm nguyên nhân giảm chất lượng khi chuyển sang predict | Tensor mặc định 640×448, trong khi validation dùng 672×448, theo thứ tự rộng×cao |
| Xây tiền xử lý phù hợp validation | Khớp từng pixel với bộ nạp validation thật trên 2.125/2.125 ảnh |
| Thử lại cấu hình căn chỉnh | Chạy trực tiếp đủ ba ngưỡng trên toàn bộ validation; chọn 0,65 theo quy tắc đã ghi trong kế hoạch lượt tiếp theo |
| Rà soát mẫu train | Xem 147 ảnh của Subject 1–7, gồm 77 nofall và 70 fall, trên 10 bảng ảnh |
| Kiểm thử mã trong dự án | 135 test và 196 subtest đều đạt; bao gồm 23 test mới cho bước 5.6 |
| Chạy lại cấu hình đã đóng băng | 2.125 ảnh khớp chính xác từng bbox, class và confidence với kết quả thí nghiệm căn chỉnh |
| Kiểm tra tính toàn vẹn | 23 tệp nguồn/hồ sơ được bảo vệ và 5 tệp nguồn thư viện giữ nguyên hash |
| Đầu ra báo cáo cuối | 6 biểu đồ, 3 bảng ảnh với 16 ô minh họa, bảng toàn bộ frame, bảng lỗi và số liệu theo hoạt động |

Log kiểm thử: step5_6_full_tests.log (bằng chứng lưu cục bộ; không kèm trong repo). Bằng chứng chạy lại: verification.json (bằng chứng lưu cục bộ; không kèm trong repo). Số liệu tính lại cuối cùng: final_analysis.json (bằng chứng lưu cục bộ; không kèm trong repo).

## 2. Dữ liệu và cách hiểu các chỉ số

Validation chỉ dùng **Subject 8: 2.125 ảnh**, với **704 nhãn fall** và **1.421 nhãn nofall**. Train có 13.244 ảnh thuộc Subject 1–7; bước này chỉ đọc ảnh trong mẫu rà soát 147 ảnh. Các phép đánh giá không dùng ảnh/nhãn test Subject 9–10.

Một dự đoán được tính đúng khi đúng lớp và có IoU ≥0,50 với nhãn thật. IoU đo mức chồng lấp giữa khung dự đoán và khung nhãn. Mỗi nhãn chỉ được ghép với tối đa một dự đoán; khung dư vẫn bị tính lỗi.

- **TP:** phát hiện đúng một đối tượng thuộc lớp đang xét.
- **FP:** dự đoán thuộc lớp đó nhưng không ghép đúng với nhãn. Có thể do sai lớp, sai vị trí hoặc khung dư.
- **FN:** nhãn thật chưa được ghép với một dự đoán đúng; không nhất thiết là hoàn toàn không có bbox trong ảnh.
- **Precision = TP / (TP + FP):** trong những lần model dự đoán lớp đó, có bao nhiêu lần đúng.
- **Recall = TP / (TP + FN):** trong những nhãn thật thuộc lớp đó, model tìm được bao nhiêu.
- **F1:** cân bằng precision và recall. Macro F1 là trung bình F1 của hai lớp, cho hai lớp trọng số ngang nhau.

Confidence ở đây là điểm do model xuất ra, **không phải xác suất ngã đã được hiệu chuẩn**. Phiên bản thư viện đang dùng giữ dự đoán có confidence **lớn hơn** ngưỡng. NMS dùng IoU 0,70 để xử lý khung trùng; ngưỡng này khác IoU 0,50 dùng để chấm đúng/sai.

Các kết quả dưới đây là đo theo ảnh. Nhiều frame liên tiếp có thể thuộc cùng một diễn biến; 13 frame báo sai không có nghĩa là 13 sự kiện hay 13 thông báo gửi đến người dùng.

## 3. Vì sao phải sửa đường suy luận?

**Hình minh chứng: Hình học tiền xử lý** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Cách đọc biểu đồ 1:** vùng màu là nội dung ảnh sau resize; vùng xám là phần đệm. Với ảnh CAUCAFall 720×480, cả hai đường đều tạo nội dung 640×427. Khác biệt nằm ở phần đệm: predict mặc định cho tensor 640×448, còn validation cho tensor 672×448, gồm thêm 16 pixel mỗi bên trái/phải. Các kích thước đã được kiểm tra qua chính hai hàm biến đổi thực tế, không chỉ tính bằng công thức.

Vì hình ảnh đặt trên lưới đầu vào khác nhau, cùng trọng số vẫn có thể cho confidence và bbox khác. `imgsz=640` không có nghĩa mọi đường chạy đều nhận tensor vuông 640×640 hoặc tensor giống nhau.

Mã mới resize bằng INTER_LINEAR, làm tròn lên như loader, thêm đệm theo stride 32 và hệ số pad của validation. Bbox được đổi về ảnh gốc bằng hai tỷ lệ x/y thực tế, sau đó giới hạn trong biên ảnh. Toàn bộ ảnh đầu vào sau biến đổi đã khớp từng pixel với loader thật. Điều này **không có nghĩa mọi dự đoán batch 1 khớp từng bit với validator batch 16**; điều đã chứng minh là đầu vào khớp và số đếm ở ngưỡng 0,65 được khôi phục.

Lượt tiếp theo thay cả tiền xử lý và phép đổi tọa độ về ảnh gốc. Vì vậy, phép so sánh đánh giá thay đổi của đường suy luận đã căn chỉnh; không tách riêng phần đóng góp của padding và phép đổi tọa độ.

Giao diện predict và định dạng ảnh NumPy được mô tả trong [tài liệu Ultralytics](https://docs.ultralytics.com/modes/predict/). Hành vi cụ thể của thí nghiệm được xác định từ mã nguồn **Ultralytics 8.3.200 đã cài**, vì tài liệu web có thể nói về phiên bản mới hơn.

## 4. Thử nghiệm hậu xử lý và lựa chọn ngưỡng

Năm nhánh ban đầu gồm validation nhiều nhãn, validation một nhãn, validation một nhãn với NMS không phân biệt lớp, predict mặc định một nhãn và predict mặc định một nhãn với NMS không phân biệt lớp. Mỗi nhánh có ba ngưỡng chính và hai ngưỡng chẩn đoán 0,25 / 0,62. Hai ngưỡng chẩn đoán không tham gia chọn cấu hình.

Ở cùng tiền xử lý validation, chuyển từ nhiều nhãn sang một nhãn không đổi TP/FP/FN tại cả ba ngưỡng chính. NMS không phân biệt lớp loại được xung đột lớp, nhưng trong predict ở ngưỡng 0,50 làm số fall tìm đúng giảm từ 703 xuống 702. Vì vậy, nhánh này không được chọn. “Một nhãn” là cách xử lý mỗi ứng viên, không phải ép cả ảnh chỉ được có một người hoặc một bbox.

Sau khi thấy predict mặc định giảm chất lượng, mình lập một kế hoạch thí nghiệm tiếp theo để căn chỉnh hình học. Đây là lựa chọn có điều chỉnh dựa trên validation, được ghi nhận trong hồ sơ; không phải toàn bộ thiết kế đã được cố định trước lần đọc validation đầu tiên.

**Hình minh chứng: Đánh đổi giữa các ngưỡng** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Cách đọc biểu đồ 2:** trục ngang là confidence. Hai biểu đồ trên là fall báo sai và fall bỏ sót; biểu đồ dưới trái là nofall bỏ sót, dưới phải là Macro F1. Đường xanh lá là bản căn chỉnh; cam là mặc định; xanh lam là validation tham chiếu. Nhiều điểm xanh lá/lam chồng nhau vì số đếm bằng nhau. Trục F1 chỉ hiển thị 97–99% để thấy chênh lệch nhỏ, không bắt đầu từ 0.

| Đường chạy | Confidence | Fall TP | Fall FP | Fall FN | Nofall FN | Macro F1 |
|---|---:|---:|---:|---:|---:|---:|
| Predict mặc định | 0,50 | 703 | 32 | 1 | 39 | 97,8431% |
| Predict mặc định | 0,65 | 702 | 17 | 2 | 68 | 97,8966% |
| Predict mặc định | 0,70 | 702 | 12 | 2 | 92 | 97,6411% |
| Predict căn chỉnh | 0,50 | 704 | 29 | 0 | 35 | 98,2272% |
| **Predict căn chỉnh — chọn** | **0,65** | **703** | **13** | **1** | **52** | **98,4874%** |
| Predict căn chỉnh | 0,70 | 702 | 7 | 2 | 71 | 98,3477% |

Quy tắc lựa chọn ưu tiên giữ fall TP ≥703/704 rồi chọn Macro F1 cao nhất trong ba ngưỡng đã định. Lượt căn chỉnh còn phải tăng Macro F1 ít nhất 0,003 so với ứng viên predict mặc định đã chọn ở lượt đầu. Ngưỡng 0,70 không đạt điều kiện fall TP; giữa 0,50 và 0,65, ngưỡng 0,65 có Macro F1 tốt hơn. Ngưỡng 0,50 vẫn là một đánh đổi đáng chú ý: không bỏ sót nhãn fall nào trên validation này, nhưng có 29 fall FP thay vì 13.

Ở ngưỡng 0,70, bản căn chỉnh có 71 nofall FN, còn validation tham chiếu có 70. Không tuyên bố mọi đường chạy cho kết quả hoàn toàn giống nhau ở mọi ngưỡng.

## 5. Kết quả đã chốt và đóng góp thực tế

**Hình minh chứng: So sánh tại cùng ngưỡng** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Cách đọc biểu đồ 3:** cả hai cột dùng cùng trọng số và confidence 0,65. Sau căn chỉnh, fall FP giảm **17 → 13**; fall FN giảm **2 → 1**; nofall FN giảm **68 → 52**. Đây là phép so sánh giữ nguyên ngưỡng để đánh giá thay đổi đường suy luận. Fall FP giảm khoảng 23,53%, nhưng cỡ mẫu nhỏ và chỉ gồm một người validation nên không suy rộng tỷ lệ này ra camera thực tế.

Nếu so với ứng viên mặc định ở ngưỡng 0,50, fall FP giảm **32 → 13**, trong khi fall FN vẫn bằng 1. So sánh đó thay cả ngưỡng lẫn hình học, nên không được quy toàn bộ mức giảm 59,38% cho riêng tiền xử lý.

| Chỉ số tại cấu hình cuối | Fall | Nofall |
|---|---:|---:|
| Nhãn thật | 704 | 1.421 |
| TP | 703 | 1.369 |
| FP | 13 | 5 |
| FN | 1 | 52 |
| Precision | **98,1844%** | 99,6361% |
| Recall | **99,8580%** | 96,3406% |
| F1 | **99,0141%** | 97,9606% |

Macro F1: **98,4874%**. Số đếm ở ngưỡng 0,65 khớp mốc validation của bước 5.5. Vì vậy, kết quả quan trọng là **giữ được chất lượng đã đo khi chuyển sang một API suy luận từng frame có thể tích hợp**, không phải chứng minh trọng số mới tốt hơn baseline.

## 6. AP cho biết thêm điều gì?

**Hình minh chứng: AP của hai đường predict** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Cách đọc biểu đồ 5:** AP tổng hợp quan hệ precision–recall qua dải confidence, không chỉ tại 0,65. AP50 chấp nhận IoU từ 0,50; AP50–95 lấy trung bình ở mười mức IoU từ 0,50 đến 0,95, nên yêu cầu vị trí khung chặt hơn và thường thấp hơn. Ở đây cả hai đường predict được chấm trên tọa độ ảnh gốc và nhãn chưa làm tròn, dùng dự đoán confidence >0,001.

| Đường chạy / lớp | AP50 | AP50–95 |
|---|---:|---:|
| Mặc định — nofall | 98,9217% | 77,3640% |
| Căn chỉnh — nofall | 99,3000% | 79,0509% |
| Mặc định — fall | 98,4334% | 70,6087% |
| Căn chỉnh — fall | 99,1088% | 72,2377% |

Hai lớp đều cải thiện AP khi so hai predictor trong cùng cách chấm này. AP50 cao nhưng AP50–95 thấp hơn rõ rệt cho thấy vẫn còn khó khăn khi đòi bbox ôm sát hơn, nhất là tư thế ngã. AP không phải accuracy hay tỷ lệ phát hiện sự kiện.

Metric chính thức của validator bước 5.5 dùng phép ghép trong không gian network. Do khác giao thức tọa độ, không lấy chênh lệch giữa AP mới và AP chính thức 5.5 để tuyên bố mức tăng model. Bảng đối chứng đầy đủ vẫn giữ trong ap_comparison.csv của lượt đầu (bằng chứng lưu cục bộ; không kèm trong repo).

## 7. Lỗi còn lại và minh họa cụ thể

**Hình minh chứng: Lỗi theo hoạt động** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Cách đọc biểu đồ 4:** mỗi hàng là một chuỗi hoạt động; `n` là tổng số ảnh của hoạt động đó, gồm cả nhãn fall và nofall. Thanh đỏ là fall FP, thanh xanh là nofall FN. Một chuỗi tên “Fall right” vẫn có các ảnh trước khi ngã mang nhãn nofall; tên hoạt động không được dùng thay nhãn từng ảnh.

13 fall FP phân bố: Fall backwards 2, Fall right 4, Fall sitting 3, Kneel 2, Sit down 2. Không nên so độ dài thanh rồi kết luận tỷ lệ lỗi của hoạt động nào cao nhất, vì số ảnh và số nhãn từng lớp khác nhau. Mẫu số theo lớp nằm trong per_activity.csv (bằng chứng lưu cục bộ; không kèm trong repo).

Có **56 ảnh chứa ít nhất một lỗi**: 38 ảnh không có detection đủ ngưỡng, 12 ảnh sai lớp, 3 ảnh có khung đúng kèm khung dư, 3 ảnh không đạt IoU. Đây là cách chia loại theo ảnh, khác với tổng số FP/FN theo lớp. Có **1 ảnh chứa cả hai lớp** ở ngưỡng cuối; bản này không ép triệt tiêu mọi xung đột lớp.

**Hình minh chứng: Các trường hợp thay đổi — trang 1** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Cách đọc ảnh:** mỗi hàng là cùng một frame; bên trái predict mặc định, bên phải bản căn chỉnh, cùng confidence 0,65. Khung **xanh lá là nhãn thật**, **đỏ là dự đoán fall**, **xanh lam là dự đoán nofall**. Nhãn, confidence và kết quả chấm được ghi dưới ảnh để tránh chữ che người.

Frame `cfs800041` được khôi phục từ không có detection thành fall 0,6748, đạt tiêu chuẩn IoU ≥0,50. Khung chưa bao hết mọi phần cơ thể nên “đúng” ở tiêu chuẩn này không có nghĩa định vị hoàn hảo. Hai ví dụ `cds800055` và `ars800190` bỏ được dự đoán fall sai nhưng chuyển thành không có detection: giảm báo sai fall vẫn chưa đồng nghĩa đã nhận đúng nofall.

**Hình minh chứng: Các trường hợp thay đổi — trang 2** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

Ở các frame Sit down `ses800057`, `ses800059`, `ses800066`, dự đoán fall sai chuyển sang nofall đúng. Sáu cặp ảnh được chọn theo quy tắc ưu tiên thay đổi FN/FP của fall; đây là minh họa, không phải một mẫu ngẫu nhiên đại diện mọi khác biệt. Toàn bộ **50 ảnh thay đổi số đếm lỗi ở cùng ngưỡng** có trong changed_frames_same_threshold.csv (bằng chứng lưu cục bộ; không kèm trong repo).

**Hình minh chứng: Ví dụ lỗi còn lại** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

Frame fall còn bị bỏ sót là **`cis800058` — Fall left**, không có detection vượt 0,65. `ars800055` — Kneel vẫn bị nhận là fall. `ses800058` — Sit down có cả fall và nofall; nofall ghép đúng nhưng fall dư vẫn bị phạt. `cis800040` có dự đoán nofall nhưng bbox chưa đạt IoU yêu cầu. Các ví dụ này cho thấy giai đoạn theo dõi người, phân tích khung xương và xác nhận theo thời gian vẫn có vai trò ở các bước sau.

Danh sách đầy đủ: remaining_errors.csv (bằng chứng lưu cục bộ; không kèm trong repo), all_frames.csv (bằng chứng lưu cục bộ; không kèm trong repo), gallery_index.json (bằng chứng lưu cục bộ; không kèm trong repo).

## 8. Rà soát train và quyết định chưa huấn luyện thêm

Mẫu train được chọn bằng quy tắc cố định: ba mốc của Kneel/Sit down và ba vị trí quanh diễn biến ngã trong mỗi chuỗi, phủ Subject 1–7. Mỗi người 21 ảnh, tổng 147 ảnh. Đã xem đủ 10 bảng ảnh, kiểm tra hash các cặp ảnh/nhãn trước và sau.

Train đã có tư thế quỳ, ngồi, cúi, đứng dậy và chuyển tiếp sát thời điểm nhãn đổi. Nhiều cặp trước/sau nhãn fall đầu tiên trông gần giống nhau, nên chưa có cơ sở tự kết luận nhãn sai. Có ví dụ người bị ghế che một phần; mẫu Subject 6 có ảnh xám, nên không thể mặc định model chưa từng gặp kiểu ảnh này trước Subject 8.

Vì lỗi chuyển đường suy luận đã có nguyên nhân kỹ thuật và được cải thiện bằng căn chỉnh, mình chưa thay sampler, loss weighting, augmentation hoặc huấn luyện thêm một đợt. Việc chỉ tăng số epoch lúc này không trực tiếp sửa chênh lệch tiền xử lý. Mẫu rà soát không đủ để kết luận toàn bộ nhãn train sạch hoặc mọi nhóm khó đã đủ dữ liệu.

Nhận xét chi tiết và chỉ mục ảnh nằm tại báo cáo rà soát train (bằng chứng lưu cục bộ; không kèm trong repo) và review_index.json (bằng chứng lưu cục bộ; không kèm trong repo). Không sửa nhãn hoặc chuyển ảnh validation sang train.

## 9. Tốc độ đo được và giới hạn phép đo

**Hình minh chứng: Thời gian suy luận** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Cách đọc biểu đồ 6:** trung vị là mốc giữa của các lần đo; P95 là mốc mà khoảng 95% mẫu có thời gian không lớn hơn nó. Số liệu lấy từ lần chạy lại độc lập, bỏ 20 frame đầu để warmup, còn 2.105 mẫu trên RTX 3050 Laptop GPU.

| Thành phần | Trung vị | P95 |
|---|---:|---:|
| Tiền xử lý | 1,52 ms | 2,99 ms |
| Chạy model | 10,02 ms | 18,01 ms |
| Hậu xử lý | 2,88 ms | 6,10 ms |
| Toàn bộ lời gọi `predict(frame)` | **15,36 ms** | **25,57 ms** |

Phép đo bắt đầu sau khi ảnh đã được đọc vào bộ nhớ. Chưa gồm giải mã video/RTSP, xếp hàng, tracking, pose, quyết định sự kiện hoặc gửi cảnh báo. Không dùng nghịch đảo thời gian này để cam kết FPS toàn hệ thống. Trung vị/P95 của từng công đoạn không cộng trực tiếp thành trung vị/P95 của toàn lời gọi. Độ trễ có thể thay đổi theo tải máy và chế độ điện; lượt thử trước có thời gian khác, được giữ trong log thay vì chọn số đẹp nhất.

## 10. Mã và cấu hình bàn giao

Mã nằm trong `D:\Topic4-NCKH\ai_pipeline\src\detection`. Hướng dẫn chạy: [TUNING_GUIDE.md](D:/Topic4-NCKH/ai_pipeline/src/detection/TUNING_GUIDE.md).

| Tệp | Vai trò |
|---|---|
| `controlled_tune.py`, `tuning_metrics.py` | Chạy các đối chứng và áp dụng quy tắc chấm/chọn |
| `tuning_report.py` | Bảng số liệu và biểu đồ của lượt so sánh ban đầu |
| `geometry_experiment.py` | Thử căn chỉnh, xác minh pixel và chọn cấu hình lượt tiếp theo |
| `aligned_predictor.py` | Resize/đệm phù hợp validation, chuyển bbox về tọa độ gốc |
| `frame_detector.py` | API nhận frame BGR uint8 gốc, kiểm tra config/hash và xuất detection |
| `inference_check.py` | Chạy lại toàn bộ validation từ profile cuối trong tiến trình mới |
| `train_review.py` | Chọn và kiểm tra mẫu train theo quy tắc cố định |
| `finalize_tuning_report.py` | Tính lại số liệu cuối, kiểm tra hash và sinh biểu đồ/ảnh minh họa |
| `ai_pipeline/tests/test_controlled_tuning.py` | 23 test mới: NMS, hình học, tọa độ, cấu hình, đầu vào và chọn mẫu |
| `ai_pipeline/configs/caucafall_inference_frozen.json` | Cấu hình đã chốt cho bước đánh giá thành phần tiếp theo |

Profile cuối: checkpoint SHA256 `fe619387005fbb232bcd5e462e6e2b9e4ad839d15ff882a60d4c54738065c140`; confidence 0,65; imgsz 640; NMS IoU 0,70; class-aware; max_det 300; batch 1; CUDA/FP16; seed 42; `validation_aligned`. SHA256 file cấu hình: `8c4da9070df01a03332d60e818aff63611c729e795e88b47ff64874a1e5fa57e`.

Môi trường đã xác minh: Python 3.11.9, Torch 2.7.1+cu126, Ultralytics 8.3.200, NMS từ torchvision. API nhận **frame BGR uint8 gốc**, trả về các bbox trong tọa độ ảnh gốc, class, confidence và thời gian. Không đưa frame đã letterbox qua `preprocess_frame` thêm một lượt. Đầu ra rỗng hoặc nhiều người là hợp lệ. API không tự chuyển profile FP16 sang CPU.

Hai lần thiết lập thí nghiệm hình học đầu tiên dừng trước suy luận: một lỗi import khi chạy bản staging, một lần validator định ghi vào thư mục mặc định và bị lớp bảo vệ chặn. Đã sửa import và chỉ định output ngoài repo; lần `_v3` hoàn tất. Log cũ vẫn được giữ. Lớp bảo vệ là Python audit hook hỗ trợ phát hiện truy cập sai phạm vi, không phải sandbox hệ điều hành.

## 11. Hồ sơ đối chiếu và bước tiếp theo

- Lượt so sánh ban đầu (bằng chứng lưu cục bộ; không kèm trong repo): giữ baseline, cấu hình và hash từng nhánh.
- Lượt căn chỉnh đã hoàn thành (bằng chứng lưu cục bộ; không kèm trong repo), quyết định chọn (bằng chứng lưu cục bộ; không kèm trong repo).
- Chạy lại độc lập (bằng chứng lưu cục bộ; không kèm trong repo): xác minh từng đầu ra của profile đã cài vào repo.
- Bảng số liệu cuối (bằng chứng lưu cục bộ; không kèm trong repo), AP cùng hệ tọa độ (bằng chứng lưu cục bộ; không kèm trong repo), kiểm tra hoàn tất (bằng chứng lưu cục bộ; không kèm trong repo).

Phạm vi đã xong: hậu xử lý, thử nghiệm tiền xử lý, rà soát mẫu train, API suy luận, cấu hình cuối, kiểm thử và báo cáo. Bước này không tạo checkpoint mới, không mở test, không nối camera/backend/Flutter, không triển khai pose và không commit/push.

**Bước tiếp theo là 5.7: đánh giá thành phần phát hiện trên tập test Subject 9–10 bằng đúng checkpoint, wrapper và profile đã chốt.** Cần ghi kế hoạch chấm trước khi chạy, báo cáo cả hai lớp và các lỗi, không dùng test để dò lại ngưỡng. Nếu kết quả dẫn tới thay đổi model hoặc pipeline, phải quản lý thành một vòng phát triển mới và không tiếp tục gọi tập đã dùng để chọn là test độc lập.

Sau đánh giá thành phần, tiếp tục phần camera, tracking người, trích xuất khung xương/pose và xác nhận ngã theo thời gian theo lộ trình dự án. Ngưỡng detection 0,65 hiện tại chưa phải chính sách cảnh báo cuối, cũng chưa thay thế các ngưỡng cần thiết cho tracker. Đánh giá hệ thống cảnh báo theo sự kiện cần được thiết kế riêng sau khi các thành phần đó hoàn thành.

Kết quả chỉ mới được kiểm chứng trên một Subject validation với các frame có tương quan thời gian. Chưa chứng minh độ khái quát cho người mới, nhiều người chồng lấp, camera khác hoặc số báo động giả mỗi giờ.
