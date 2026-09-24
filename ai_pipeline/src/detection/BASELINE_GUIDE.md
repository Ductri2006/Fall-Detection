# Giai đoạn 5.4 — Hướng dẫn huấn luyện baseline YOLO11n

Tài liệu này mô tả cách chạy và kiểm tra **baseline đầu tiên trên toàn bộ tập
train/validation**. Đây không phải thông báo một lần huấn luyện đã hoàn thành.
Trạng thái và số liệu thực tế phải lấy từ báo cáo của từng thư mục lần chạy.

Mục tiêu là tạo một mốc thực nghiệm có cấu hình, dữ liệu và trọng số truy vết
được. Không bảo đảm trước một mức độ chính xác; kết quả validation không phải
độ chính xác cảnh báo ngã ngoài đời hoặc kết quả trên tập test độc lập.

### Mốc kiểm tra ngày 04/09/2026

- GPU preflight đã hoàn thành 2 epoch trong **40,40 giây**; validation batch
  thực tế là 16, không gặp OOM. Nạp lại checkpoint trên CPU trong tiến trình
  mới cũng đã kiểm tra thành công.
- Đỉnh bộ nhớ PyTorch báo cáo: **allocated 1.144,30 MiB**, **reserved
  1.246 MiB**. Đây không phải tổng VRAM của toàn máy; driver, màn hình và ứng
  dụng khác có thể dùng thêm. Thời gian preflight không phải FPS camera.
- Baseline đầy đủ đã được khởi động chạy nền lúc **12:10 ngày 04/09/2026,
  giờ Việt Nam**, tại `ai_pipeline/runs/step5_4_20260904_baseline_b8/`.
  Mốc khởi động không chứng minh lượt dài đã hoàn thành hoặc vẫn còn đang
  chạy ở thời điểm đọc tài liệu: hãy kiểm tra `baseline_report.json` và log
  mới nhất. Kết quả đầy đủ chưa được kết luận trong hướng dẫn này.
- Lúc **12:26:33**, epoch 1 đã được lưu; kiểm tra riêng trên CPU xác nhận
  checkpoint phục hồi khớp hash, còn optimizer và đúng hai lớp. Báo cáo chi
  tiết, gồm các metric tạm thời: [STAGE_5_4_REPORT.md](STAGE_5_4_REPORT.md).

## 1. Đầu vào và phạm vi dữ liệu

Chạy terminal tại **thư mục gốc của bản sao dự án**, nơi có `ai_pipeline/` và
`.venv/`. Các lệnh bên dưới dùng đường dẫn tương đối nên không phụ thuộc ổ D.
Môi trường `.venv` phải được tạo/cài đặt trên chính máy đang dùng; không sao chép
nguyên môi trường ảo từ máy khác.

| Thành phần | Đường dẫn mặc định / giá trị |
|---|---|
| Cấu hình baseline | `ai_pipeline/configs/caucafall_baseline.yaml` |
| Dataset đã chuẩn bị | `ai_pipeline/data/processed/caucafall_yolo/` |
| Manifest đầu vào | `prepared_manifest.csv` trong thư mục dataset |
| Trọng số khởi đầu | `ai_pipeline/models/pretrained/yolo11n.pt` |
| Model | YOLO11n detection, chuyển sang `0=nofall`, `1=fall` |
| Phiên bản đã kiểm tra | Python 3.11; PyTorch 2.7.1; Ultralytics 8.3.200 |

`8.3.200` là phiên bản thư viện Ultralytics, **không phải tên YOLOv8**.
Máy phát triển dùng PyTorch `2.7.1+cu126` và RTX 3050 Laptop 4 GB. Chương trình
kiểm tra phiên bản thư viện và khả năng dùng thiết bị, không âm thầm đổi từ GPU
sang CPU khi GPU không hoạt động.

Baseline mới luôn khởi tạo từ **trọng số COCO chính thức**, không dùng checkpoint
3 epoch của bước 5.3 hay checkpoint của lượt preflight. File pretrained được
kiểm tra SHA256 trước khi nạp:

```text
0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1
```

Trainer 5.4 **không tự tải trọng số** và không có tùy chọn `--download-weights`.
Nếu file thiếu hoặc sai hash, dừng để khôi phục đúng file đã được kiểm tra;
không thay bằng một file `.pt` không rõ nguồn gốc. File này đã được chuẩn bị ở
giai đoạn trước trên máy phát triển.

### Chia tập được giữ nguyên từ bước 5.2

| Tập | Người | nofall | fall | Tổng ảnh |
|---|---|---:|---:|---:|
| Train | Subject 1–7 | 9.101 | 4.143 | 13.244 |
| Validation | Subject 8 | 1.421 | 704 | 2.125 |
| Test — giữ riêng | Subject 9–10 | Không đọc nhãn trong trainer 5.4 | Không đọc nhãn trong trainer 5.4 | 4.630 |

Trainer đọc manifest rồi loại dòng test **trước khi truy cập đường dẫn ảnh/nhãn
của dòng đó**. Nó không mở ảnh/nhãn test, không tạo YAML test và không dùng test
để chọn model hoặc điều chỉnh cấu hình. Việc bước 5.2 đã kiểm tra/chuẩn bị toàn
bộ dataset trước đây không có nghĩa trainer 5.4 đang đánh giá test.

56 lần lặp ảnh chính xác trong train, thuộc 39 nhóm hash lặp, được **giữ lại** để
baseline dùng nguyên phiên bản dữ liệu đã chốt; không tự xóa hoặc gán lại nhãn.
Kiểm tra manifest không phát hiện hash ảnh trùng giữa train và validation.

## 2. Cấu hình baseline đang chốt

| Tham số | Giá trị | Ý nghĩa |
|---|---:|---|
| `epochs` | 30 | Số epoch tối đa của kế hoạch này, không bắt buộc chạy đủ nếu dừng sớm |
| `patience` | 8 | Dừng sớm khi tiêu chí chọn model trên validation không cải thiện trong khoảng kiên nhẫn này |
| `imgsz` | 640 | YOLO resize/letterbox khi nạp; không đổi file ảnh gốc 720×480 |
| Train batch | 8 | Số ảnh mỗi batch train |
| Validation batch | 16 | Ultralytics detection dùng 2 × train batch; báo cáo ghi lại giá trị thực tế |
| `nbs` | 16 | Batch danh nghĩa cho tích lũy gradient/chuẩn hóa; không có nghĩa giữ 16 ảnh train cùng lúc trong VRAM |
| `workers` | 0 | Nạp dữ liệu trong tiến trình chính, cấu hình đã chọn cho Windows |
| Optimizer | AdamW | Learning rate đầu `0.001`, momentum `0.9`, weight decay `0.0005` |
| Lịch learning rate | Cosine, `lrf=0.01` | Hệ số cuối lịch bằng 0,01 lần learning rate đầu |
| Warmup | 3 epoch | Tăng dần ở đầu training; số bước tích lũy gradient có thể thay đổi trong warmup |
| Seed | 42 | Ghi nhận seed, bật tùy chọn deterministic; không bảo đảm mọi máy cho số liệu bit-for-bit giống nhau |
| AMP | Bật với CUDA nếu qua kiểm tra | Giảm bộ nhớ/tăng hiệu quả tính toán; tắt khi chủ động chọn CPU |

Với batch 8 và nbs 16, mốc tích lũy thông thường tương ứng hai batch trước một
bước cập nhật; không nên suy ra mọi bước trong warmup đều có cùng tích lũy.
Không có tự động tăng batch hoặc giảm cấu hình âm thầm khi thiếu VRAM. Nếu gặp
OOM, giữ log, chọn cấu hình mới phù hợp rồi tạo lần chạy mới và làm lại preflight.

### Tăng cường ảnh có giới hạn

- Thay đổi sắc độ nhẹ `hsv_h=0.01`, độ bão hòa `hsv_s=0.2`, độ sáng
  `hsv_v=0.3`; đây là biên độ cấu hình phép biến đổi, không phải tỷ lệ cải thiện.
- Dịch chuyển `translate=0.05`, co giãn `scale=0.1`, lật ngang với xác suất
  `fliplr=0.5`.
- Tắt xoay (`degrees=0`), lật dọc (`flipud=0`), shear và perspective.
- Tắt mosaic, mixup, cutmix, copy-paste, multi-scale.

Giới hạn này giúp đa dạng hóa ánh sáng/vị trí vừa phải mà không tùy tiện biến
tư thế đứng thành nằm bằng phép xoay/lật dọc vẫn giữ nguyên nhãn. Không sửa ảnh
nguồn; augmentation chỉ được áp dụng khi nạp batch train.

## 3. Các lệnh chạy theo thứ tự

### 3.1. Xem kế hoạch, chưa huấn luyện

```powershell
.\.venv\Scripts\python.exe -m ai_pipeline.src.detection.baseline_train --dry-run
```

Lệnh chỉ đọc cấu hình/metadata manifest và kiểm tra split, số lượng, đường dẫn,
định dạng hash. Không tạo thư mục output, không tải model, không import model
để train và không giải mã ảnh. Vì vậy, dry-run thành công **chưa xác nhận GPU,
tính nguyên vẹn toàn bộ nội dung ảnh hay VRAM đủ**.

### 3.2. Preflight phần cứng — lượt ngắn trước baseline

```powershell
.\.venv\Scripts\python.exe -m ai_pipeline.src.detection.baseline_train --preflight --device 0 --output ai_pipeline/runs/step5_4_preflight_lan01
```

- Chạy 2 epoch trên 280 ảnh train và 80 ảnh validation; không phải baseline
  đầy đủ và không phải tiếp tục lượt thử 5.3.
- Dùng batch 8, validation batch 16, kích thước 640 và augmentation của cấu
  hình 5.4. Warmup preflight được giới hạn tối đa 1 epoch, patience đặt 3 để
  không kết thúc sớm trước kế hoạch 2 epoch.
- Chọn subset cân bằng từ train/validation đã xác minh, tạo bản sao nhỏ độc
  lập trong lần chạy; cache của subset không lẫn vào cache dataset đầy đủ.
- Kiểm tra hash, nhãn, giải mã ảnh, loader thực tế, lưu/nạp model và dự đoán
  mẫu. Quan sát thời gian và bộ nhớ GPU thực tế trước lượt dài.

Preflight thành công là kiểm tra kỹ thuật có giới hạn, không bảo đảm mọi thời
điểm của lượt dài đều không gặp thiếu bộ nhớ hoặc sự cố hệ thống.

### 3.3. Baseline đầy đủ — lần chạy mới

Sau khi đã xem kết quả preflight:

```powershell
.\.venv\Scripts\python.exe -m ai_pipeline.src.detection.baseline_train --device 0 --output ai_pipeline/runs/step5_4_baseline_lan01
```

Lượt này dùng toàn bộ 13.244 ảnh train và 2.125 ảnh validation, khởi đầu lại từ
COCO, tối đa 30 epoch theo cấu hình đã chốt. Không lấy model tốt nhất trên test.

`--output` phải là thư mục chưa tồn tại. Nếu bỏ tùy chọn này, chương trình tự
tạo thư mục có thời gian trong `ai_pipeline/runs/`. Không chạy lại lệnh tạo mới
vào thư mục đã tồn tại; dùng tên mới hoặc quy trình resume bên dưới.

Thời gian hoàn thành **chưa thể chốt trước khi đo**. Nó phụ thuộc GPU, VRAM đang
bị ứng dụng khác dùng, tốc độ ổ đĩa, tản nhiệt và việc dừng sớm. Preflight dùng
ít ảnh không đại diện chính xác thời gian một epoch đầy đủ; cần dựa thêm vào
những epoch đầu của baseline để ước lượng.

### 3.4. Chọn CPU hoặc đường dẫn khác một cách tường minh

```powershell
# Chỉ chọn CPU khi thực sự muốn chạy trên CPU; thường chậm hơn nhiều.
.\.venv\Scripts\python.exe -m ai_pipeline.src.detection.baseline_train --preflight --device cpu

# Các tùy chọn đường dẫn có thể dùng với dataset/config đã được chuẩn bị đúng.
.\.venv\Scripts\python.exe -m ai_pipeline.src.detection.baseline_train --config ai_pipeline/configs/caucafall_baseline.yaml --dataset ai_pipeline/data/processed/caucafall_yolo --dry-run
```

`--device 0` là GPU CUDA đầu tiên, không phải tên card cụ thể. Máy dùng card
NVIDIA khác cần môi trường tương thích và đủ tài nguyên, rồi chạy preflight
của chính máy đó. Không có cam kết mọi máy chạy cùng tốc độ hoặc cho số liệu
giống hệt. Không hỗ trợ nhiều GPU trong giao diện cấu hình này.

## 4. Dữ liệu không bị nhân bản thêm cho baseline đầy đủ

Lượt đầy đủ tạo một **view không sao chép ảnh/nhãn** trong `dataset/` của lần
chạy:

```text
dataset/
  train.txt
  val.txt
  caucafall_baseline.yaml
  selected_manifest.csv
  training_view_report.json
```

Hai file danh sách chứa đúng đường dẫn tuyệt đối tới ảnh processed đã chọn;
YAML chỉ có train/validation và tên hai lớp, không có khóa test. Nhờ đó tránh
tạo thêm một bản sao train/validation dung lượng cỡ 6 GB. Số byte được xác minh
thực tế được lưu trong báo cáo, không suy từ dung lượng trống ổ đĩa.

Ảnh/nhãn processed và dữ liệu raw giữ nguyên. Ngoại lệ được cho phép là
Ultralytics có thể đọc/tạo lại các **cache nhãn dẫn xuất**
`labels/train.cache` và `labels/val.cache` trong processed. `cache=False` không
có nghĩa mọi loại cache của thư viện đều bị tắt. Các `.npy` bên cạnh ảnh được
chọn sẽ bị từ chối để tránh dùng dữ liệu ảnh cache cũ.

Loader còn được đối chiếu với manifest và nhãn nguồn: đúng danh sách ảnh,
class, bounding box chuẩn hóa và kích thước ảnh. Cache sai hoặc loader bỏ ảnh
không được coi là thành công. Hash ảnh/nhãn được kiểm tra trước training và
kiểm tra lại sau training; không xóa ảnh lặp hay tự sửa nhãn khi phát hiện lỗi.

Đường dẫn tuyệt đối trong view phục vụ kiểm toán lần chạy trên máy đó. Khi
chuyển dự án sang máy khác, hãy tạo một lần chạy/view mới; không chỉnh thủ công
view của lần cũ để lách kiểm tra resume.

## 5. Theo dõi kết quả và điều kiện hoàn thành

| Đầu ra trong thư mục lần chạy | Dùng để làm gì? |
|---|---|
| `baseline_report.json` | Trạng thái planned/training/complete/failed/interrupted, cấu hình, kiểm tra dữ liệu, metric, lý do dừng |
| `console.log` | Nhật ký chạy và chi tiết lỗi |
| `environment.json`, `package_versions.json` | Thiết bị, thư viện, môi trường thực tế |
| `source_snapshot/` | Bản chụp các file thực thi/cấu hình liên quan để truy vết |
| `planned_train_args.json` | Các đối số training dự kiến |
| `epoch_progress.json` | Các epoch đã lưu, metric/loss, thời gian epoch, đỉnh bộ nhớ được ghi nhận |
| `train/results.csv` | Chuỗi loss/metric theo epoch, phải liên tục và hữu hạn |
| `train/weights/best.pt` | Checkpoint tốt nhất theo tiêu chí validation của thư viện |
| `train/weights/last.pt` | Checkpoint cuối; không mặc định coi là file resume đầy đủ |
| `train/weights/epoch*.pt` | Checkpoint định kỳ theo `save_period=5` của thư viện ở baseline |
| `final_validation.json` | Metric validation cuối của quy trình |
| `reload_predictions/` | Dự đoán mẫu sau nạp lại model, không phải một tập đánh giá độc lập |
| `resume_last.pt`, `resume_state.json` | Trạng thái phục hồi riêng được kiểm tra hash |

Chỉ coi lượt này hoàn thành khi `baseline_report.json` có `status=complete`:
đã chạy đến số epoch kế hoạch hoặc dừng sớm hợp lệ, có metric/loss hữu hạn,
checkpoint tồn tại, nạp lại đúng hai lớp, dự đoán mẫu chạy được và kiểm tra
nguồn cuối không phát hiện thay đổi. File checkpoint xuất hiện một mình không
đủ chứng minh toàn bộ quy trình đã hoàn tất.

Trong lượt chạy nền đã khởi động, còn có hai log đặt **cạnh thư mục lần chạy**:

```text
ai_pipeline/runs/step5_4_20260904_baseline_b8.stdout.log
ai_pipeline/runs/step5_4_20260904_baseline_b8.stderr.log
```

`stderr.log` có thể chứa thanh tiến độ/cảnh báo của thư viện, không phải mọi
dòng trong đó đều là lỗi. Có thể đọc trạng thái hiện tại từ thư mục gốc dự án:

```powershell
Get-Content -LiteralPath ai_pipeline/runs/step5_4_20260904_baseline_b8/baseline_report.json
Get-Content -LiteralPath ai_pipeline/runs/step5_4_20260904_baseline_b8.stdout.log -Tail 20
```

Một trạng thái `training` cũ không tự chứng minh tiến trình còn hoạt động;
khi nghi ngờ cần đối chiếu thời gian cập nhật, epoch gần nhất và tiến trình.
Không có cam kết tự theo dõi hoặc tự báo hoàn thành chỉ vì tiến trình chạy nền.

Để máy tiếp tục tính toán, cần tránh cho máy sleep/hibernate. Nếu đóng nắp
laptop làm Windows chuyển sang sleep thì training sẽ tạm ngừng tiến triển
cho đến khi máy thức; shutdown/mất điện có thể làm tiến trình kết thúc. Chương
trình không tự đánh thức máy và không tự thay đổi thiết lập nguồn/đóng nắp.

Không đặt ngưỡng mAP tối thiểu để ép một lần thử phải “đạt”. Model có thể chạy
đúng kỹ thuật nhưng còn bỏ sót/nhầm nhiều. Không có bounding box trong ảnh mẫu
không tự động có nghĩa ảnh đó là nofall. Một khung `fall` cũng chưa xác nhận
một sự kiện ngã theo thời gian.

## 6. Tiếp tục một baseline bị gián đoạn

### Dừng có lưu checkpoint ở ranh giới epoch

Khi người dùng muốn dừng lượt đang chạy, có thể yêu cầu cơ chế
`STOP_AFTER_EPOCH`: tạo một tệp rỗng có đúng tên đó **bên trong chính thư mục
lần chạy cần dừng**. Ví dụ dưới đây chỉ thực hiện khi chủ động muốn dừng lượt
`step5_4_20260904_baseline_b8`, không chạy để kiểm tra trạng thái:

```powershell
New-Item -ItemType File -Path ai_pipeline/runs/step5_4_20260904_baseline_b8/STOP_AFTER_EPOCH
```

Trainer nhận tín hiệu sau lần hoàn tất epoch và lưu checkpoint kế tiếp; nó
không cắt ngang batch đang xử lý. Vì vậy thời gian chờ có thể kéo dài đến hết
epoch hiện tại. Sau đó vẫn có bước đánh giá validation cuối, nạp lại model và
kiểm tra dữ liệu; không nên tắt cưỡng bức ngay khi vừa tạo tệp.

Nếu quy trình dừng này kết thúc bình thường, báo cáo ghi `status=interrupted`
và `stop_reason=user_stop_requested`, không giả làm `complete`. Nếu các bước
kết thúc gặp lỗi, trạng thái có thể là `failed` và cần xem log. Checkpoint phục
hồi riêng vẫn tuân thủ các điều kiện kiểm tra ở dưới.

**Chỉ khi đã xác nhận lượt cũ dừng và chủ động muốn tiếp tục**, xóa đúng tệp
cờ trước khi dùng `--resume-run`; nếu cờ vẫn tồn tại, trainer từ chối khởi chạy:

```powershell
Remove-Item -LiteralPath ai_pipeline/runs/step5_4_20260904_baseline_b8/STOP_AFTER_EPOCH
.\.venv\Scripts\python.exe -m ai_pipeline.src.detection.baseline_train --device 0 --resume-run ai_pipeline/runs/step5_4_20260904_baseline_b8
```

Lệnh xóa trên chỉ dành cho **tệp cờ yêu cầu dừng**, không xóa checkpoint, log
hay thư mục lần chạy. Nếu tệp cờ không tồn tại thì không cần bước xóa.

### Resume có kiểm tra

Chỉ dùng đường dẫn đúng lần baseline đã chạy trên máy này, ví dụ:

```powershell
.\.venv\Scripts\python.exe -m ai_pipeline.src.detection.baseline_train --device 0 --resume-run ai_pipeline/runs/step5_4_baseline_lan01
```

Không kết hợp `--resume-run` với `--output` hoặc `--preflight`. Nếu lần đầu dùng
`--config`/`--dataset` khác mặc định, cung cấp lại đúng các đường dẫn đó.

Ở callback **`on_model_save`**, sau khi mỗi epoch lưu model, chương trình sao
checkpoint cuối sang `resume_last.pt` trước khi bước đánh giá cuối của thư viện
loại optimizer khỏi các trọng số dùng cho suy luận. File phục hồi riêng đi
kèm hash và số epoch trong `resume_state.json`.

Resume chỉ được chấp nhận khi:

- Lần chạy thuộc baseline 5.4, đang ở trạng thái training/failed/interrupted
  và còn epoch trong kế hoạch; không phải preflight hoặc lượt đã complete.
- Cấu hình, hash manifest, các file nguồn thực thi/cấu hình đã chụp giữ nguyên.
- Hash checkpoint và các file view/YAML/manifest đã chọn giữ nguyên; nguồn
  train/validation tiếp tục qua kiểm tra.
- Checkpoint còn optimizer, thuộc đúng thư mục và dataset của lần chạy.
- `results.csv` liên tục, hữu hạn, số epoch khớp checkpoint. Không tự cắt/sửa
  CSV nếu bị lệch vì mất điện hoặc ngắt giữa thao tác ghi.
- Không có tiến trình khác đang giữ khóa cùng thư mục lần chạy.

Nếu kiểm tra từ chối, giữ nguyên file/log để rà soát. Không sửa hash, không
đổi trạng thái complete thành interrupted và không tự bỏ kiểm tra an toàn.
Chưa lưu xong epoch đầu thì có thể chưa có checkpoint hợp lệ để resume.

Nếu tiến trình bị tắt cứng đúng lúc báo cáo còn ở `starting` hoặc
`verifying_data`, bộ kiểm tra trạng thái nghiêm ngặt có thể từ chối resume
**ngay cả khi còn file checkpoint phục hồi**. Trường hợp này cần rà soát thủ
công tính nhất quán của báo cáo/checkpoint/log; không tự sửa JSON để giả nhận
đã hoàn thành hoặc lách điều kiện trạng thái.

**Resume sau gián đoạn không được cam kết bit-exact với một lượt chạy liên
tục**, dù cấu hình và seed giống nhau: trạng thái lấy mẫu/augmentation và
runtime không được bảo toàn đầy đủ theo cam kết đó. Cần ghi nhận lần gián đoạn
trong báo cáo. Resume là tiếp tục phần còn lại của kế hoạch, **không dùng để
kéo dài một lượt đã hoàn thành lên nhiều epoch hơn**.

Một giới hạn cụ thể của phiên bản Ultralytics đang dùng: resume phục hồi
`trainer.best_fitness` từ checkpoint, nhưng không phục hồi đầy đủ
`EarlyStopping.best_epoch` và `EarlyStopping.best_fitness`. Vì vậy lịch sử
kiên nhẫn dừng sớm được khởi tạo lại sau resume; thời điểm dừng do patience có
thể khác lượt liên tục. **Trần 30 epoch của kế hoạch vẫn được giữ**, không
phải bắt đầu thêm 30 epoch. Giới hạn này không ảnh hưởng lượt baseline mới
chạy liên tục chưa resume, nhưng phải ghi nhận nếu thực tế có phục hồi.

## 7. Lỗi kiến trúc Windows/Polars đã gặp ở bước trước

Một terminal bị thiếu thông tin kiến trúc CPU có thể làm Polars lỗi ở thao tác
lưu checkpoint. Trainer kiểm tra điều kiện này sớm; không tắt kiểm tra tập lệnh
CPU của Polars và không tự sửa biến môi trường toàn hệ thống.

Ưu tiên mở terminal Windows bình thường. Nếu cần chẩn đoán:

```powershell
[System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture
.\.venv\Scripts\python.exe -c "import platform, sysconfig; print('Machine:', platform.machine()); print('Python platform:', sysconfig.get_platform())"
```

**Chỉ khi đã xác minh OS trả về `X64`, Python trả về `win-amd64`, nhưng Machine
rỗng do thiếu biến môi trường của terminal**, mới khôi phục trong chính phiên
terminal đó:

```powershell
$env:PROCESSOR_ARCHITECTURE = 'AMD64'
.\.venv\Scripts\python.exe -c "import platform; print(platform.machine())"
```

Không áp dụng mù quáng trên ARM/x86 hoặc khi kiến trúc chưa được xác minh. Biến
trên chỉ tác động phiên PowerShell hiện tại và tiến trình con, không đổi thiết
lập Windows toàn máy.

## 8. Bước này chưa làm những gì?

Không mở camera RTSP, không cần IP/mã xác thực EZVIZ, không lưu credentials,
không triển khai backend, không gửi cảnh báo thật và không đánh giá tập test.
Sau baseline mới phân tích lỗi và chọn cải tiến bằng validation; test độc lập
chỉ dùng ở giai đoạn đánh giá cuối sau khi chốt phương án. Kết nối camera và
đánh giá cảnh báo theo thời gian là các công việc tiếp theo, không thể suy ra
đã hoàn thành từ các biểu đồ training.
