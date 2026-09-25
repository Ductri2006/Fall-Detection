# V5.1 — giao thức tiền huấn luyện và cổng dữ liệu

**Lập ngày:** 23/09/2026

**Trạng thái:** đã chốt phương pháp trước V5.1; **chưa đủ dữ liệu mới để huấn luyện hoặc đánh giá V5.1 theo cổng dưới đây**. Nếu cần sửa giao thức, phải lưu phiên bản mới, lý do và thời điểm **trước** khi xem kết quả V5.1.

**Phạm vi:** mô hình phát hiện té ngã từ chuỗi pose; V5 tiếp tục là bản nghiên cứu, không làm bộ cảnh báo mặc định.

## 1. Bằng chứng đầu vào và giới hạn hiện tại

| Mục | Quan sát đã kiểm tra | Ý nghĩa |
|---|---:|---|
| Kiểm chứng V5 đã lưu | 404 đạt, 0 lỗi | Tính toàn vẹn của lần chạy V5 đã được kiểm tra; chưa phải kiểm chứng V5.1 |
| Cảnh báo sai SAFER ngoài fold V5 | 199 / 10,80 giờ = 18,43/giờ | Vượt cổng vận hành 5/giờ |
| Phát hiện sự kiện SAFER V5 | 367/458 = 80,13% | Cần giữ khả năng phát hiện khi giảm báo nhầm |
| Phát hiện theo camera–sự kiện SAFER V5 | 773/1256 = 61,54% | Phải báo riêng khả năng bao phủ từng góc nhìn |
| GMDCSA Subject 1–3 | 62 Fall, 61 ADL | Đã tham gia phát triển V5; không còn là phép thử mới |
| Thời lượng 61 video GMDCSA ADL | khoảng 8,85 phút; trung vị 9 giây/video | Không thể dùng làm thước đo cảnh báo sai mỗi giờ ổn định |
| Danh sách lỗi V5 | 14 video Fall bỏ sót, 10 ADL báo nhầm, 199 cảnh báo sai SAFER | Chỉ là danh sách ưu tiên xem lại; tệp chưa có nhãn loại hành động xác nhận bằng mắt |

Trong 14 video Fall mà luật cảnh báo bỏ sót, 10 video có ít nhất một cửa sổ đạt điểm `≥0,95`, nhưng không video nào đạt ngưỡng tức thì `0,98`. Điều này cho thấy cần kiểm tra **chuỗi điểm và thời lượng tín hiệu**, không chỉ điểm cao nhất của video. Không thể từ những con số này kết luận video thuộc loại chuyển động hay che khuất nào.

V5 dùng chính người validation để chọn epoch và chính điểm ngoài fold để chọn luật cảnh báo. Vì vậy những điểm V5 là **development**, không phải phép thử độc lập. Toàn bộ kết quả V5 và danh sách lỗi đã được xem để định hướng V5.1; lặp lại điểm trên đúng những người đó không tạo ra bằng chứng mới về khả năng tổng quát.

## 2. Vai trò dữ liệu và chống rò rỉ

1. **Lịch sử development đã lộ:** SAFER hiện có và GMDCSA Subject 1–3 có thể dùng để học, kiểm tra tương thích hoặc phân tích lỗi. Mọi kết quả mới trên chúng phải ghi là đánh giá lặp lại trên development đã lộ.
2. **Lịch sử test đã lộ:** GMDCSA Subject 4 và clip cầu thang cũ không tham gia huấn luyện, chọn kiến trúc, chọn ngưỡng, xác nhận cổng hay tuyên bố chất lượng mới.
3. **Development mới:** video của người và phiên quay mới, được phân vai trước khi trích pose hoặc xem điểm mô hình. Đây là nguồn cho phép đánh giá ngoài nhóm của V5.1.
4. **Test cuối chưa mở:** một tập khác biệt theo người **và** phiên quay, khóa hash và phân vai từ đầu. Danh mục test ở giai đoạn này chỉ chứa định danh ẩn danh, đường dẫn, hash và metadata kỹ thuật; nhãn Fall/ADL và thời điểm ngã phải được giữ riêng bởi người quản lý test. Không giải mã video, trích pose, xem điểm, video lỗi hay nhãn chi tiết của tập này để sửa V5.1. Chỉ mở sau khi V5.1 vượt cổng development và đã khóa mã, checkpoint, ngưỡng, luật cảnh báo.
5. Khóa định danh nhóm theo **người**; mọi phiên, camera và cửa sổ của cùng người đi cùng một phía của mỗi split. Cửa sổ chồng lấn không được tách sang hai phía. Nếu không xác định được người hoặc phiên, mẫu bị cách ly cho đến khi làm rõ.
6. So hash SHA-256 để loại video trùng với lịch sử V4/V5, giữa các vai trò mới và giữa những nguồn mang tên khác nhau. Hash là điều kiện cần; người/phiên/sự kiện trùng vẫn phải loại dù hash khác.
7. Chuẩn hóa đặc trưng, đào hard-negative, chọn epoch, kiến trúc, ngưỡng và luật cảnh báo chỉ dùng phần **train/inner validation** của fold đang xét. Không dùng kết quả outer fold hoặc test cuối để chọn lại.

## 3. Cổng dữ liệu trước khi chạy

Mỗi video **development mới** cần `clip_id`, đường dẫn cục bộ, hash SHA-256, `person_id` ẩn danh, `session_id`, `camera_id`, thời lượng, nhãn `fall`/`adl`, và thời điểm bắt đầu ngã nếu là Fall. Danh mục **test còn niêm phong** để trống nhãn và thời điểm ngã; chúng nằm trong tệp riêng do người quản lý test giữ. Chỉ development mới được kiểm tra pose dùng cùng MediaPipe Pose V2 và cấu hình lấy mẫu khi chạy thật. Không ghi IP camera, khóa truy cập hoặc thông tin định danh cá nhân vào manifest.

Để coi đánh giá V5.1 đủ cơ sở quyết định **có được mở test cuối hay không**, development mới cần tối thiểu **20 giờ ADL liên tục có thể chấm điểm** (chỉ cộng đoạn video ADL dài ít nhất 5 phút, từ ít nhất 5 người), **30 sự kiện Fall có nhãn thời điểm** (từ ít nhất 5 người), **10 người** tổng cộng, và **3 góc camera**. Đây là cổng thiết kế cho vòng V5.1, không phải khẳng định thống kê rằng lượng dữ liệu ấy đủ chứng minh an toàn ngoài đời. Nếu thiếu bất kỳ mục nào, vẫn có thể chạy thí nghiệm kỹ thuật, nhưng kết quả phải ghi **exploratory** và không dùng để mở test cuối.

ADL dài cần gồm ngồi nhanh, nằm xuống, cúi nhặt đồ, tập thể dục và che khuất, nhưng nhãn loại hành động phải được xác nhận từ video/metadata. Không suy nhãn loại hành động từ tên file hoặc điểm V5. Cần phân bố theo nhiều người, phiên, ánh sáng và góc nhìn; không chỉ cộng giờ từ một camera hoặc một người.

## 4. Thí nghiệm V5.1 đã giới hạn trước

Giữ biểu diễn pose, kiến trúc GRU nhân quả và loss đa miền của V5 để cô lập tác động của dữ liệu âm khó. Hai nhánh đều **khởi tạo mới**, không lấy checkpoint V5 làm trọng số đầu vào. Video mới có nhãn thời điểm được chuyển thành cửa sổ 2 giây/15 Hz theo đúng quy tắc nhãn nhân quả của SAFER; khi gộp vào phần nhãn mạnh, dùng cùng cách cân bằng trọng số theo nhãn/người của V5. GMD cũ vẫn dùng nhãn cấp video qua MIL, không gán mọi cửa sổ trong video Fall là dương. So đúng hai nhánh:

- **A — đối chứng V5:** huấn luyện lại cùng cấu hình V5 trong split mới.
- **B — hard-negative:** giữ mọi cấu hình A. Sau epoch 3, chỉ trên cửa sổ ADL của **train fold**, chấm điểm bằng checkpoint train fold hiện tại; lấy tối đa 10% cửa sổ ADL có điểm cao nhất **trong từng nguồn**, cách nhau ít nhất 2 giây. Nhân trọng số loss của các cửa sổ này 2 lần, rồi chuẩn hóa lại để tổng trọng số âm theo từng người không đổi. Không đưa cửa sổ của inner validation, outer validation hoặc test cuối vào danh sách âm khó. Danh sách ID/hash của âm khó được lưu theo fold để kiểm chứng.

Nếu dữ liệu mới chưa có nhãn/pose đủ chuẩn, nhánh B không được chạy. Không bổ sung nhánh kiến trúc, augmentation hay ngưỡng sau khi nhìn điểm outer fold. V5 `error_analysis.json` chỉ được dùng để lập danh sách hành động cần thu thập/xem lại; không dùng các ID trong đó làm danh sách âm khó cố định cho fold đánh giá.

## 5. Nested validation và cách chọn

1. Tạo **3 outer folds** theo người trên development mới; cân bằng số sự kiện và thời lượng ADL bằng metadata trước khi xem dự đoán. SAFER/GMD đã lộ chỉ là nguồn phụ trợ train, không đóng vai outer test mới.
2. Trong từng outer fold, dùng các người còn lại để tạo inner folds theo người. Mỗi nhánh A/B được chọn epoch bằng inner validation. Nếu một inner fold thiếu Fall hoặc thiếu ADL, dừng và sửa phân bố dữ liệu **trước huấn luyện** bằng phụ lục có truy vết.
3. Chỉ trên dự đoán inner, duyệt lưới luật cảnh báo V5 đã định sẵn: ngưỡng tức thì `{0,90; 0,95; 0,98; 0,99; 1,10}`, ngưỡng liên tiếp `{0,40; 0,50; 0,60; 0,70; 0,80}`, số cửa sổ `{2; 3}`, khoảng cách tối đa `750 ms`, cooldown `5 s`. Giá trị 1,10 vô hiệu hóa nhánh tức thì một cách có chủ ý.
4. Trong các cặp nhánh + luật đạt cổng inner ở mục 6, chọn số cảnh báo sai/giờ nhỏ nhất; hòa thì chọn recall cao hơn; còn hòa chọn nhánh A, rồi thứ tự tham số đã ghi. Nếu không có ứng viên qua cổng, ghi **FAIL**, không chọn phương án “gần đạt” làm ứng viên triển khai.
5. Fit lại nhánh đã chọn trên toàn bộ outer-train với số epoch là trung vị các epoch được chọn ở inner folds; áp dụng luật inner đã chọn lên outer fold **đúng một lần**. Không early-stop, hiệu chỉnh ngưỡng hoặc chọn lại nhánh bằng outer fold.
6. Báo từng outer fold và tổng hợp theo người/phiên. Sau đó, nếu cổng development đạt, chọn cấu hình cuối bằng cùng quy trình inner trên toàn bộ development, fit cuối, lưu hash, rồi mới xét mở test cuối một lần.

Với chỉ 3 người GMDCSA cũ, inner validation đa miền sẽ rất yếu. Không diễn giải một mức tăng trên ba người ấy là bằng chứng độc lập của V5.1.

## 6. Chỉ số và cổng đã định trước

**Chỉ số chính:** số cảnh báo sai / **giờ camera** ADL liên tục có thể chấm điểm, tính từ cảnh báo sau cooldown. Mẫu số là thời lượng ADL đã xác nhận có người quan sát/pose đạt chất lượng, trừ khoảng mất hình và khoảng thời gian không có nhãn đáng tin. Báo thêm số cảnh báo sai theo giờ thực tế của hệ thống nếu nhiều camera cùng theo dõi một phiên. Không dùng 61 clip GMD ngắn để tính chỉ số này.

**Cổng development mới:** đồng thời đạt cảnh báo sai `≤5/giờ`, recall sự kiện Fall `≥80%`, recall camera–sự kiện `≥70%`, và cổng dữ liệu mục 3. Nếu xét các video ngắn có nhãn video trong development mới, báo thêm tỷ lệ ADL video báo nhầm và recall Fall video; đây là chỉ số phụ, không thay thế số cảnh báo sai/giờ.

Báo số đếm thô, mẫu số, độ trễ cảnh báo, tỷ lệ quan sát pose và khoảng tin cậy bootstrap theo người/phiên cho các chỉ số chính. Báo theo từng người và từng góc camera để thấy nơi mô hình yếu; không chỉ đưa AUC hoặc một trung bình. Có thể báo AUC GMD cũ để đối chiếu lịch sử nhưng không dùng nó làm cổng chất lượng V5.1.

## 7. Điểm dừng và hồ sơ bắt buộc

- **Dừng trước train** nếu thiếu manifest/hợp đồng nhãn mới, có trùng người/phiên/hash giữa vai trò, chưa rõ nguồn video, hoặc không tái tạo được pose V2.
- **Dừng trước tuyên bố chất lượng** nếu chỉ có kết quả trên SAFER/GMD đã lộ, thiếu giờ ADL liên tục, hoặc outer fold đã được dùng để sửa mô hình/ngưỡng.
- Lưu manifest phiên bản và hash, mã nguồn/hash, mapping outer/inner folds, seed, checkpoint và log theo fold, danh sách hard-negative train-only, dự đoán outer, luật đã chọn từ inner, kiểm chứng replay, phân tích lỗi và quyết định PASS/FAIL. Không ghi đè artefact V5.
- Nếu V5.1 không qua cổng, vẫn giữ nhãn **thử nghiệm**, không thay mô hình mặc định và không mở test cuối.

### Quyết định theo bằng chứng

| Điều quan sát được | Quyết định tiếp theo |
|---|---|
| Chưa có video mới đủ người/phiên, ADL dài hoặc nhãn onset | Thu thập và kiểm định dữ liệu; chỉ làm phân tích thăm dò trên dữ liệu cũ |
| Pose V2 mất khớp nhiều trong góc camera/che khuất mới | Sửa quy trình trích pose và kiểm định lại dữ liệu trước khi thử loss hoặc ngưỡng mới |
| Nhánh B giảm báo nhầm nhưng làm recall tụt dưới cổng | Giữ nhánh A làm đối chứng; phân tích nơi mất recall, không chọn B theo một chỉ số đẹp |
| Không nhánh nào qua cổng outer development | Ghi FAIL; lập giả thuyết và giao thức vòng sau, không mở test cuối |
| Cổng outer development đạt và replay tái tạo được | Fit cuối theo quy tắc đã khóa, niêm phong checkpoint/luật, rồi mới mở test cuối một lần |
| Test cuối thất bại | Không triển khai; đánh dấu test đã lộ và thu thập test mới cho vòng sau |

Hai giả định rủi ro nhất cần kiểm tra sớm là: (1) có đủ ADL dài, đa dạng và được gắn đúng người/phiên để đo báo nhầm; (2) pose V2 còn theo dõi được cơ thể ở góc camera và mức che khuất mục tiêu. Nếu một giả định sai, huấn luyện GRU thêm chưa trả lời được câu hỏi vận hành.

**Bước hiện tại:** hoàn tất kiểm kê V5, lập giao thức và danh mục hash đã lộ. Chờ xác nhận nguồn video mới và manifest để khóa danh sách dữ liệu, chạy kiểm tra trùng lặp, rồi mới huấn luyện.

## 8. Cách dùng mẫu danh mục dữ liệu

`V5_1_MAU_MANIFEST.csv` là mẫu một hàng cho một video. `person_id`, `session_id`, `event_id`, `camera_id` và `location_id` là mã ẩn danh ổn định; cùng một người phải dùng cùng `person_id` qua mọi phiên và camera. `role` nhận `new_development` hoặc `sealed_test`. Với `new_development`, điền `label` là `fall` hoặc `adl`; Fall cần `event_id` và `onset_s`. Với `sealed_test`, để trống `label`, `event_id`, `onset_s`, `scored_duration_s` và `pose_version` trong bản danh mục dùng để phát triển; người quản lý test giữ nhãn ở nơi khác.

`scored_duration_s` chỉ được điền sau khi xem báo cáo chất lượng pose và loại các đoạn mất hình/không chắc nhãn. `pose_version` của development là `mediapipe_pose_v2`. `provenance_note` ghi nguồn và cách xác nhận người/phiên, không ghi thông tin riêng tư. Script `V5_1_KIEM_TRA_MANIFEST.py` kiểm tra cấu trúc, hash và tách vai trò; **PASS của script chỉ là PASS metadata**, không thay thế việc xem video, kiểm định nhãn, chất lượng pose và tính liên tục của ADL. Khi chạy script, truyền `--registry` trỏ tới danh sách hash nguồn đã lộ được quản lý riêng, gồm các nguồn phát triển và kiểm tra trước đó; danh sách này không kèm repo công khai. Các bản video biến đổi hoặc nguồn lịch sử khác vẫn phải rà nguồn gốc riêng.
