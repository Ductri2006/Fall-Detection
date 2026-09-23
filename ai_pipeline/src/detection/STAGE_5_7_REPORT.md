# Báo cáo hoàn thành bước 5.7 — đánh giá test thành phần phát hiện té ngã

Ngày thực hiện: 06/09/2026. Dự án: D:/Topic4-NCKH.

**Bước 5.7 đã hoàn thành: đánh giá đủ 4.630 ảnh test Subject 9–10 bằng model và profile đã chốt ở bước 5.6.**
Ở confidence 0,65, lớp fall nhận đúng **1.531/1.542 nhãn**, bỏ sót **11**, có **79 dự đoán fall sai/dư**.
Precision fall **95,0932%**, Recall **99,2866%**, F1 **97,1447%**.

Đây là kết quả **thành phần detection theo từng ảnh**. Không phải tỷ lệ phát hiện sự kiện ngã, số cảnh báo giả mỗi giờ hoặc kết quả toàn hệ thống camera.
Việc hoàn thành nghĩa là giao thức đã được thực hiện và kiểm chứng đầy đủ; không đồng nghĩa đạt mọi yêu cầu triển khai thực tế.

## 1. Những việc đã làm

| Công việc | Bằng chứng |
|---|---|
| Kiểm tra cấu hình đóng băng | Model, profile, nguồn 5.4–5.6 và thư viện được đối chiếu hash trước/sau |
| Viết bộ đánh giá test riêng | heldout_metrics.py, heldout_test.py, heldout_report.py; không sửa predictor đã chốt |
| Kiểm thử trước khi mở test | 15 test mới, 12 subtest; toàn AI pipeline 150 test, 208 subtest đều đạt |
| Kiểm tra cơ chế thu raw head | 13 ảnh validation đã đánh giá trước đó; đầu ra 0,65 và nhánh AP khớp chính xác với 5.6 |
| Ghi kế hoạch trước test | test_plan.json, thời điểm UTC 2026-09-06T16:09:07.788770+00:00, kèm hash mã và profile |
| Kiểm tra dữ liệu | Đủ 4.630 cặp ảnh/nhãn đúng SHA256; giải mã toàn bộ trước suy luận, kiểm tra lại sau |
| Chạy model | 4630 lượt forward dữ liệu thật, một lần mỗi ảnh; không đổi confidence 0,65 |
| Kiểm tra đầu ra trên từng ảnh | 4630/4630 ảnh tái dựng chính xác bbox/class/confidence từ raw head |
| Phân tích | Kết quả gộp, từng Subject, từng hoạt động, từng cặp Subject–hoạt động; bảng lỗi và AP |
| Minh họa | 5 biểu đồ, 4 bảng ảnh với 14 ô minh chứng |

Nguồn kiểm thử: log toàn bộ AI pipeline (bằng chứng lưu cục bộ; không kèm trong repo), kiểm chứng trước test (bằng chứng lưu cục bộ; không kèm trong repo).
Kế hoạch: test_plan.json (bằng chứng lưu cục bộ; không kèm trong repo). Trạng thái lượt chạy: capture_status.json (bằng chứng lưu cục bộ; không kèm trong repo).

## 2. Giao thức đã cố định trước khi chạy

- **Trọng số:** YOLO11n best.pt epoch 7, baseline 5.4. SHA256: `fe619387005fbb232bcd5e462e6e2b9e4ad839d15ff882a60d4c54738065c140`.
- **Profile:** confidence 0,65; validation_aligned; batch 1; CUDA/FP16; seed 42; imgsz 640; NMS phân biệt lớp, IoU 0,70; max_det 300.
- **Đầu vào:** frame BGR uint8 gốc 720×480; letterbox đúng một lần bên trong predictor. Bbox xuất ra trong tọa độ frame gốc.
- **Test:** Subject 9–10, 4.630 ảnh, 3.088 nofall và 1.542 fall. Không lọc lại ảnh dựa vào kết quả model.
- **Chấm chính:** confidence >0,65; ghép đúng lớp và IoU ≥0,50, mỗi nhãn ghép tối đa một dự đoán. Khung dư bị tính FP.
- **AP bổ sung:** confidence sàn 0,001; cùng raw head của lượt forward chính, NMS phân biệt lớp; tọa độ ảnh gốc và nhãn chưa làm tròn. Không chọn confidence mới.
- **Thứ tự:** Subject theo số, hoạt động, frame_id và đường dẫn. Giữ thứ tự khi có confidence FP16 bằng nhau để kết quả AP có thể truy vết.

IoU 0,70 của NMS dùng để xử lý khung trùng; IoU 0,50 dùng để chấm phát hiện đúng. Hai tham số này có mục đích khác nhau.
Capture từ chối chạy lại nếu đã có trạng thái bắt đầu, không tự xóa kết quả hoặc resume. Chỉ đọc dữ liệu test trong lượt capture;
việc kiểm chứng trên 13 ảnh validation đã kết thúc trước khi mở test. Không có huấn luyện, thay model, thay ngưỡng hoặc đổi nhãn trong bước này.

AP cần nhiều mức điểm tin cậy để tích phân precision–recall, nhưng ở đây chỉ thêm hậu xử lý trên một bản sao đầu ra thô.
Predictor chính vẫn ở 0,65; không chạy model lần thứ hai trên cùng ảnh để chọn kết quả. Mã tính AP chỉ tích phân, không tối ưu F1 để tìm ngưỡng test.

## 3. Kết quả chính và cách đọc

| Chỉ số — confidence 0,65 | Fall | Nofall |
| --- | --- | --- |
| Nhãn thật | 1.542 | 3.088 |
| TP | 1.531 | 2.985 |
| FP | 79 | 14 |
| FN | 11 | 103 |
| Precision | 95,0932% | 99,5332% |
| Recall | 99,2866% | 96,6645% |
| F1 | 97,1447% | 98,0779% |

**Macro F1 hai lớp: 97,6113%. Micro F1: 97,7595%.**

TP là nhãn được phát hiện đúng lớp và vị trí. FP là dự đoán sai hoặc dư. FN là nhãn thật chưa ghép với dự đoán đúng;
một FN có thể do thiếu detection, sai lớp hoặc khung không đạt IoU, không nhất thiết là ảnh không có bbox nào.
Precision = TP/(TP+FP), cho biết mức đúng trong các dự đoán. Recall = TP/(TP+FN), cho biết tìm được bao nhiêu nhãn thật.
F1 cân bằng precision và recall. Macro F1 cho hai lớp trọng số ngang nhau; micro gộp các số đếm trước khi tính.

**Hình minh chứng: Chỉ số ở ngưỡng cố định** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Giải thích biểu đồ 1:** mỗi nhóm cột là Precision, Recall hoặc F1; màu xanh biểu diễn nofall, cam biểu diễn fall.
Cột cao hơn tốt hơn theo đúng chỉ số đang xét. Chỉ nhìn Precision có thể bỏ qua bỏ sót; chỉ nhìn Recall có thể bỏ qua báo nhầm.
Tất cả các cột dùng ngưỡng 0,65 đã chốt trên validation, không phải ngưỡng chọn lại để làm test đẹp hơn.

## 4. Kết quả theo người và so với validation

| Nhóm | Ảnh | Fall TP / nhãn thật | Fall FP | Fall FN | Precision fall | Recall fall | F1 fall |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Subject 8 — validation | 2.125 | 703/704 | 13 | 1 | 98,1844% | 99,8580% | 99,0141% |
| Subject 9 — test | 2.142 | 644/649 | 62 | 5 | 91,2181% | 99,2296% | 95,0554% |
| Subject 10 — test | 2.488 | 887/893 | 17 | 6 | 98,1195% | 99,3281% | 98,7201% |
| Test gộp | 4.630 | 1531/1542 | 79 | 11 | 95,0932% | 99,2866% | 97,1447% |

**Hình minh chứng: Khác biệt giữa các Subject** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Giải thích biểu đồ 2:** Subject 8 là validation đã dùng để phát triển; Subject 9–10 là test của lượt này.
Ô trái là Precision fall, ô phải là Recall fall. Các nhóm dùng cùng model và profile, nhưng khác người, số ảnh, hoạt động và điều kiện ghi hình.
Do đó chênh lệch phản ánh kết quả trên từng nhóm dữ liệu, không phải một thí nghiệm chứng minh cải tiến model.
Không lấy trung bình đơn giản hai recall theo người để thay recall gộp; recall gộp tính từ tổng TP và tổng nhãn thật.

**Phát hiện chính:** Precision fall của Subject 9 là 91,22%, thấp hơn Subject 10 (98,12%); Recall của cả hai vẫn trên 99%.
Subject 9 chiếm 62/79 dự đoán fall sai (78,48%). Riêng Subject 9 / Fall forward có 50 FP, tương đương 63,29% toàn test;
nhóm nhỏ này có 47 TP và Precision fall chỉ 48,45%. Vì vậy điểm gộp cao vẫn che khuất một nhóm dữ liệu khó.
Đây là mô tả lỗi quan sát được, không phải cơ sở đổi ngưỡng hoặc chọn lại model trong bước 5.7.

Chỉ có hai người test. Nhiều frame thuộc cùng diễn biến, không phải hàng nghìn quan sát độc lập về khả năng tổng quát sang người mới.
Báo cáo không tính khoảng tin cậy nhị thức coi tất cả frame là độc lập, không tuyên bố kết quả này đại diện mọi camera/người/bối cảnh.
Số liệu đầy đủ hai lớp từng Subject: per_subject.csv (bằng chứng lưu cục bộ; không kèm trong repo).

## 5. Ma trận nhầm lẫn detection

**Hình minh chứng: Ma trận nhầm lẫn** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Giải thích biểu đồ 3:** cột là nhãn thật, hàng là dự đoán. Confidence >0,65; ghép theo IoU cao nhất ≥0,50 nhưng không xét lớp trước khi ghép.
Có hai lớp fall/nofall và thêm background để ghi đối tượng không được ghép hoặc khung dư. Background không phải lớp được huấn luyện.

- Cột nofall: 2.985 ghép với nofall; 79 ghép với fall; 24 không có khung ghép. Tổng 3.088.
- Cột fall: 1.531 ghép với fall; 4 ghép với nofall; 7 không có khung ghép. Tổng 1.542.
- Cột background: 10 khung nofall và 0 khung fall không ghép với nhãn thật.

Số ở ma trận có thể khác TP/FP/FN chính nếu một đối tượng có nhiều khung khác lớp: ma trận ghép không xét lớp, bảng chính ghép đúng lớp.
Đây là hai phép chấm đã được định nghĩa trước. Không cắt bỏ background để gọi ma trận này là phân loại nhị phân;
ô background/background không phải TN và không được dùng để tính accuracy nhị phân.

## 6. AP và chất lượng định vị

| Lớp / tập test | AP50 | AP50–95 |
| --- | --- | --- |
| nofall | 98,6692% | 69,7352% |
| fall | 95,4814% | 72,8295% |
| Trung bình hai lớp | 97,0753% | 71,2823% |

**Hình minh chứng: Precision–Recall và AP theo IoU** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Giải thích biểu đồ 4:** bên trái là Precision–Recall tại IoU 0,50; đường càng gần góc trên phải càng tốt.
Mỗi đoạn đường phản ánh việc giữ dự đoán theo điểm tin cậy khác nhau để tính AP, không phải đề xuất đổi ngưỡng vận hành trên test.
Bên phải là AP khi tăng yêu cầu IoU từ 0,50 đến 0,95: khung phải ôm nhãn chặt hơn nên tiêu chuẩn khó hơn.
AP50–95 là trung bình mười mức đó. AP thấp hơn ở IoU cao cho thấy hạn chế định vị so với annotation, không tự kết luận nhãn hoặc dự đoán là phía sai.

AP không phải accuracy, tỷ lệ số ảnh đúng ở 0,65 hoặc tỷ lệ phát hiện sự kiện. Các P/R/F1 chính vẫn là số đếm ở 0,65.
Không báo điểm F1 tối ưu trên test làm kết quả chính. AP của lượt này dùng cùng hệ tọa độ gốc như predictor cuối bước 5.6;
metric validator chính thức 5.5 sử dụng không gian network, nên cần nêu rõ khác biệt giao thức khi so sánh.
Nguồn: ap_metrics.json (bằng chứng lưu cục bộ; không kèm trong repo), AP từng Subject (bằng chứng lưu cục bộ; không kèm trong repo).

## 7. Lỗi theo hoạt động và theo ảnh

| Hoạt động | Ảnh | Nhãn fall | Fall TP | Fall FP | Fall FN | Nofall FN |
| --- | --- | --- | --- | --- | --- | --- |
| Fall backwards | 528 | 385 | 385 | 6 | 0 | 7 |
| Fall forward | 393 | 238 | 236 | 50 | 2 | 52 |
| Fall left | 421 | 316 | 311 | 5 | 5 | 13 |
| Fall right | 393 | 262 | 262 | 8 | 0 | 9 |
| Fall sitting | 506 | 341 | 337 | 7 | 4 | 8 |
| Hop | 462 | 0 | 0 | 0 | 0 | 0 |
| Kneel | 479 | 0 | 0 | 3 | 0 | 3 |
| Pick up object | 514 | 0 | 0 | 0 | 0 | 0 |
| Sit down | 474 | 0 | 0 | 0 | 0 | 6 |
| Walk | 460 | 0 | 0 | 0 | 0 | 5 |

**Hình minh chứng: Lỗi theo hoạt động** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

**Giải thích biểu đồ 5:** thanh trái là fall FP, bên phải là fall FN; n ghi tổng số ảnh hoạt động đó.
Đây là số lượng, không phải tỷ lệ. Tên “Fall left” hoặc “Fall sitting” vẫn có frame trước lúc ngã mang nhãn nofall.
Không suy nhãn từ tên video, không so thanh dài hơn rồi kết luận tỷ lệ lỗi cao hơn khi mẫu số khác nhau.
Các bảng theo hoạt động và theo Subject–hoạt động đã được cộng lại, khớp bảng tổng.

11 FN fall phân bố ở Fall left (5), Fall sitting (4) và Fall forward (2).
Trong 79 FP fall, 76 nằm ở các video có tên hoạt động bắt đầu bằng Fall nhưng chính frame đó có nhãn nofall; 3 còn lại thuộc Kneel.
Tên hoạt động không thay thế nhãn theo frame. Các số này cũng không tương đương 79 sự kiện báo giả hoặc 11 sự kiện ngã bị bỏ lỡ.
Nhóm hoạt động không có nhãn fall thì Recall fall không xác định (ô trống trong CSV); không diễn giải FN = 0 thành Recall = 100%.

| Loại kết quả theo ảnh | Số ảnh |
| --- | --- |
| Không có lỗi theo tiêu chuẩn chấm | 4513 |
| Sai lớp | 83 |
| Không có detection đủ ngưỡng | 24 |
| Khung đúng kèm khung dư | 3 |
| Không đạt IoU | 7 |

Có **117 ảnh chứa ít nhất một lỗi** theo cách chia loại này.
**79 ảnh nofall có ít nhất một dự đoán fall**, và **11 ảnh fall không có dự đoán fall nào vượt ngưỡng**.
Hai tín hiệu theo ảnh này không luôn bằng FP/FN detection: khung sai vị trí hoặc khung dư cũng ảnh hưởng FP/FN.
Có **0 ảnh có cả hai lớp**. Không ép duy nhất một bbox cho cả ảnh vì giao diện sau này cần hỗ trợ nhiều người.

## 8. Ảnh minh chứng và cách hiểu

Khung **xanh lá = nhãn thật**, **đỏ = dự đoán fall**, **xanh lam = dự đoán nofall**. Nhãn, confidence và loại lỗi ghi phía dưới ảnh.
Chọn ảnh theo quy tắc đã ghi trước test: phủ lỗi đầu tiên theo từng loại và Subject, sau đó thêm ảnh báo fall sai đầu tiên theo hoạt động, tối đa 16 ảnh.
Các ảnh có chủ đích để minh họa lỗi, không phải mẫu ngẫu nhiên đại diện cho toàn bộ tập test.

**Hình minh chứng: Ảnh minh chứng 06_examples_01.jpg** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

| Vị trí | Subject / hoạt động | Frame | Nhãn thật | Kết quả |
| --- | --- | --- | --- | --- |
| Trên trái | S9 / Fall forward | cfs900051 | nofall | Không có detection đủ ngưỡng |
| Trên phải | S9 / Fall backwards | cas900065 | nofall | Sai lớp |
| Dưới trái | S9 / Walk | cams900225 | nofall | Không đạt IoU |
| Dưới phải | S9 / Sit down | ses900040 | nofall | Khung đúng kèm khung dư |

**Nhận xét ảnh 1:** cfs900051 có người chống tay xuống sàn nhưng không có detection vượt ngưỡng; đây vẫn là nhãn nofall trong dataset. Ở cas900065, bbox đỏ bao khá sát người đang ngồi thấp nhưng model gán fall trong khi nhãn là nofall. cams900225 cho thấy bbox dự đoán rộng hơn bbox nhãn khi người sát mép trên ảnh, nên dù đúng lớp nofall vẫn không đạt IoU. ses900040 có hai bbox nofall trên cùng một người, trong đó một bbox được tính là khung dư.

**Hình minh chứng: Ảnh minh chứng 06_examples_02.jpg** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

| Vị trí | Subject / hoạt động | Frame | Nhãn thật | Kết quả |
| --- | --- | --- | --- | --- |
| Trên trái | S10 / Fall backwards | cas1000073 | nofall | Không có detection đủ ngưỡng |
| Trên phải | S10 / Fall backwards | cas1000074 | nofall | Sai lớp |
| Dưới trái | S10 / Sit down | ses1000091 | nofall | Không đạt IoU |
| Dưới phải | S10 / Sit down | ses1000008 | nofall | Khung đúng kèm khung dư |

**Nhận xét ảnh 2:** hai frame cas1000073 và cas1000074 đều mang nhãn nofall, tư thế khá giống nhau; frame đầu không có detection, frame sau có fall confidence 0,8418. Điều này minh họa vì sao cần kiểm chứng tính ổn định theo thời gian ở bước hệ thống. ses1000091 có bbox nofall rộng xuống cả vùng ghế/chân so với nhãn, làm IoU không đạt. ses1000008 xuất ra hai bbox nofall cho một người đang thao tác với ghế, nên có khung dư.

**Hình minh chứng: Ảnh minh chứng 06_examples_03.jpg** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

| Vị trí | Subject / hoạt động | Frame | Nhãn thật | Kết quả |
| --- | --- | --- | --- | --- |
| Trên trái | S9 / Fall forward | cfs900053 | nofall | Sai lớp |
| Trên phải | S9 / Fall right | cds900050 | nofall | Sai lớp |
| Dưới trái | S9 / Fall sitting | css900087 | nofall | Sai lớp |
| Dưới phải | S10 / Fall left | cis1000044 | nofall | Sai lớp |

**Nhận xét ảnh 3:** cả bốn ảnh có nhãn thật nofall nhưng được dự đoán fall. Người trong ảnh đang ở tư thế thấp, chống tay hoặc gần sàn; chỉ nhìn một frame chưa đủ xác định diễn biến ngã. Đây là quan sát từ các ví dụ được chọn, không phải bằng chứng rằng mọi báo nhầm có chung nguyên nhân. Đặc biệt cfs900053 thuộc nhóm Subject 9 / Fall forward, nhóm đóng góp 50 trong 79 dự đoán fall sai của toàn test.

**Hình minh chứng: Ảnh minh chứng 06_examples_04.jpg** (lưu trong hồ sơ nghiên cứu cục bộ; không phân phối cùng mã nguồn)

| Vị trí | Subject / hoạt động | Frame | Nhãn thật | Kết quả |
| --- | --- | --- | --- | --- |
| Trên trái | S10 / Fall sitting | css1000072 | nofall | Sai lớp |
| Trên phải | S10 / Kneel | ars1000259 | nofall | Sai lớp |

**Nhận xét ảnh 4:** css1000072 và ars1000259 tiếp tục minh họa trường hợp nofall bị gán fall khi cơ thể cúi thấp. ars1000259 thuộc hoạt động Kneel (quỳ) và có confidence fall 0,6738, đủ vượt ngưỡng 0,65 đang được kiểm thử. Báo cáo ghi nhận lỗi theo cấu hình đã chốt; không tăng ngưỡng sau khi thấy ảnh này.


“Không có detection” không có nghĩa model đã xác nhận nofall. “Sai lớp” vẫn có thể có khung đúng vị trí nhưng nhãn khác.
“Không đạt IoU” nghĩa không có khung đúng lớp đạt độ chồng cần thiết. “Khung đúng kèm khung dư” vẫn bị phạt cho các khung dư.
Chỉ đánh giá theo nhãn của dataset hiện tại; không tự đổi một false positive trước ranh giới nhãn thành “cảnh báo sớm đúng”.

Danh sách đầy đủ: all_frames.csv (bằng chứng lưu cục bộ; không kèm trong repo), errors.csv (bằng chứng lưu cục bộ; không kèm trong repo), gallery_index.json (bằng chứng lưu cục bộ; không kèm trong repo).

## 9. Dữ liệu trùng và giới hạn

Test có **7 nhóm ảnh trùng nguyên nội dung**, với **43 bản lặp ngoài bản đầu**,
khớp tình trạng đã ghi ở bước chuẩn bị dữ liệu. Lượt này giữ toàn bộ 4.630 ảnh đúng bản dataset đã đóng băng, không tự loại ảnh để đổi mẫu số.
Hash chỉ phát hiện trùng nguyên nội dung; không phát hiện mọi ảnh gần giống nhau. Các frame sát nhau và sự lặp này làm số ảnh khác số quan sát độc lập.

Đây là dữ liệu ngã diễn lại trong bối cảnh CAUCAFall, mỗi ảnh test có một người được gán nhãn. Chưa đánh giá phòng trống,
nhiều người chồng lấp, camera EZVIZ ở không gian quán, hoặc ngã thật trong điều kiện vận hành. Không suy số cảnh báo giả/giờ hoặc độ trễ phát hiện sự kiện từ bảng theo ảnh.

## 10. Thời gian chạy

Lượt capture gồm kiểm tra dữ liệu trước/sau và suy luận mất khoảng **344,32 giây**.
Đỉnh bộ nhớ PyTorch allocated: **48,13 MiB**; không phải tổng VRAM toàn máy.

| Thành phần | Trung vị (ms) | P95 (ms) |
| --- | --- | --- |
| Tiền xử lý | 2,30 | 3,48 |
| Model + sao chép raw head | 14,38 | 19,33 |
| Hậu xử lý chính | 4,98 | 7,34 |
| Toàn lời gọi predict(frame) | 21,84 | 28,55 |

Loại 20 frame warmup, còn 4610 mẫu. Thời gian predict đã bao gồm sao chép raw head để kiểm chứng,
chưa gồm đọc ảnh từ đĩa hoặc nhánh hậu xử lý AP phụ. Chưa gồm RTSP, queue, tracking, pose hoặc gửi cảnh báo.
Không dùng nghịch đảo thời gian này để cam kết FPS camera. P95 là mốc mà khoảng 95% mẫu không chậm hơn;
trung vị/P95 từng công đoạn không cộng trực tiếp thành trung vị/P95 toàn lời gọi.

## 11. Tệp bàn giao và tái lập

Mã mới: `ai_pipeline/src/detection/heldout_metrics.py`, `heldout_test.py`, `heldout_report.py`, `TEST_GUIDE.md`;
test mới: `ai_pipeline/tests/test_heldout_evaluation.py`. Báo cáo này có bản trong thư mục detection của dự án.
Không sửa FrameDetector, aligned_predictor, trọng số hoặc profile 5.6; không commit/push.

- Kế hoạch trước test (bằng chứng lưu cục bộ; không kèm trong repo), biên nhận hash (bằng chứng lưu cục bộ; không kèm trong repo), trạng thái hoàn thành capture (bằng chứng lưu cục bộ; không kèm trong repo).
- Kết quả chính từng ảnh (bằng chứng lưu cục bộ; không kèm trong repo), đầu ra AP (bằng chứng lưu cục bộ; không kèm trong repo).
- Số liệu tổng và theo nhóm (bằng chứng lưu cục bộ; không kèm trong repo), bằng chứng phân tích (bằng chứng lưu cục bộ; không kèm trong repo).
- Kiểm chứng hoàn tất (bằng chứng lưu cục bộ; không kèm trong repo), danh sách hash artifact (bằng chứng lưu cục bộ; không kèm trong repo).

Môi trường: Python 3.11.9, Torch 2.7.1+cu126, Ultralytics 8.3.200, GPU RTX 3050 Laptop, NMS torchvision.
Thông tin thực tế của lần chạy nằm trong runtime/environment.json và runtime/package_versions.json.
Nguồn thư viện và nguồn dự án đã được kiểm tra hash theo hồ sơ trước test. Audit hook chặn ghi repo/dataset và đọc ảnh/nhãn ngoài test trong capture;
đây là lớp bảo vệ bổ sung của Python, không phải sandbox hệ điều hành.
Biểu đồ 1 được dời chú giải sau khi kiểm tra hình ảnh để không che giá trị F1; số liệu giữ nguyên.
Ảnh gốc và biên bản thay đổi trình bày được lưu trong presentation_originals và presentation_revision.json (bằng chứng lưu cục bộ; không kèm trong repo).

## 12. Việc tiếp theo

**Giữ nguyên profile đã đánh giá và chuyển sang giai đoạn 6: tích hợp suy luận live trên RTSP để đo hoạt động thực tế.**
Đưa frame BGR gốc từ nguồn đọc vào FrameDetector, tránh letterbox hai lần; đo độ trễ đầu cuối, FPS, frame bị thay thế,
VRAM và reconnect trong thời gian đủ dài. Chưa tự khởi động camera hoặc gửi cảnh báo trong bước 5.7.

Tracking người, trích xuất khung xương/pose và xác nhận ngã theo thời gian vẫn là các bước tiếp theo của hệ thống.
Một detection fall chưa phải sự kiện; cần tiêu chí và dữ liệu đánh giá riêng cho hệ thống cảnh báo hoàn chỉnh.

Sau lượt này, Subject 9–10 đã là tập test được đánh giá. Nếu dùng các lỗi ở đây để đổi model hoặc ngưỡng,
đó là vòng phát triển mới và cần một tập đánh giá độc lập phù hợp. Không dùng đi dùng lại test để chọn kết quả cao nhất.
